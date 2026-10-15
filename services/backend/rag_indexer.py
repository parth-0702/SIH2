"""Versioned, local-only guideline index. Run directly to download MiniLM and index.

No case, patient identifier, or clinical note is written to Chroma. At request time
the service uses the already loaded model; startup downloads run in the background.
"""
import argparse
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import threading

BASE_DIR = Path(__file__).resolve().parent
GUIDELINES_DIR = BASE_DIR / "guidelines"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
logger = logging.getLogger("netrascreen.rag.index")
_lock = threading.Lock()
_index = None
_startup_started = False
_status = "not_started"


def chunk_text(text, size=550, overlap=100):
    """Whitespace-bound windows with a real overlap and no dropped characters."""
    if not 0 <= overlap < size:
        raise ValueError("overlap must be smaller than chunk size")
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            split = text.rfind(" ", start + size // 2, end)
            if split > start:
                end = split
        yield text[start:end].strip()
        if end == len(text):
            break
        start = end - overlap
        # Start at a word boundary while retaining overlap.
        while start > 0 and not text[start - 1].isspace():
            start -= 1


def load_passages(directory=None):
    passages = []
    for path in sorted(Path(directory or GUIDELINES_DIR).glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        header = raw.split("\n## ", 1)[0]
        fields = dict(re.findall(r"^([A-Za-z-]+): (.+)$", header, re.M))
        required = {"Source-ID", "URL", "Version", "Reviewed", "Kind"}
        if not required.issubset(fields):
            raise ValueError(f"Incomplete source metadata: {path.name}")
        title = raw.splitlines()[0].lstrip("# ")
        for match in re.finditer(r"^## ([\w-]+) \| ([^\n]+)\n(.*?)(?=^## |\Z)", raw, re.M | re.S):
            section_id, section, text = match.groups()
            text = " ".join(text.split())
            for i, chunk in enumerate(chunk_text(text)):
                digest = hashlib.sha256(chunk.encode()).hexdigest()[:12]
                chunk_id = f"{section_id}-{i}-{digest}"
                passages.append({"id": chunk_id, "text": chunk, "section_text": text, "metadata": {
                    "source": path.name, "source_id": fields["Source-ID"],
                    "title": title, "url": fields["URL"], "version_date": fields["Version"],
                    "reviewed_at": fields["Reviewed"], "kind": fields["Kind"],
                    "section_id": section_id, "section": section, "chunk_id": chunk_id,
                }})
    if not passages:
        raise ValueError("No curated clinical guidelines are available")
    return passages


def corpus_version(passages=None):
    payload = json.dumps(passages if passages is not None else load_passages(), sort_keys=True)
    return hashlib.sha256((MODEL_NAME + payload).encode()).hexdigest()


def index_directory():
    return Path(os.getenv("RAG_DB_DIR", str(BASE_DIR / "guideline_db"))).resolve()


def build_index():
    """Idempotent content-addressed collection; partially built indexes are rebuilt."""
    global _index, _status
    with _lock:
        if _index is not None:
            return _index
        _status = "building"
        try:
            import chromadb
            from chromadb.config import Settings
            from sentence_transformers import SentenceTransformer

            passages = load_passages()
            fingerprint = corpus_version(passages)
            model = SentenceTransformer(MODEL_NAME, device="cpu")
            client = chromadb.PersistentClient(path=str(index_directory()),
                settings=Settings(anonymized_telemetry=False))
            collection = client.get_or_create_collection(
                name=f"netra_guidelines_{fingerprint[:16]}",
                metadata={"corpus_version": fingerprint, "embedding_model": MODEL_NAME,
                          "hnsw:space": "cosine"}, embedding_function=None)
            if collection.count() != len(passages):
                embeddings = model.encode([p["text"] for p in passages],
                    normalize_embeddings=True, show_progress_bar=False).tolist()
                collection.upsert(ids=[p["id"] for p in passages],
                    documents=[p["text"] for p in passages],
                    metadatas=[p["metadata"] for p in passages], embeddings=embeddings)
            _index = (client, collection, model, fingerprint)
            _status = "ready"
            logger.info("Clinical guideline index ready: %s chunks, corpus %s", len(passages), fingerprint[:16])
            return _index
        except Exception:
            _status = "unavailable"
            raise


def query_index(query, n=12):
    if _index is None:
        raise RuntimeError("Guideline vector index is not ready")
    _, collection, model, fingerprint = _index
    if fingerprint != corpus_version():
        raise RuntimeError("Guideline corpus changed; rebuild the vector index")
    vector = model.encode([query], normalize_embeddings=True, show_progress_bar=False).tolist()
    result = collection.query(query_embeddings=vector, n_results=min(n, collection.count()),
                              include=["documents", "metadatas", "distances"])
    return [{"id": ident, "text": text, "metadata": meta, "distance": distance}
            for ident, text, meta, distance in zip(result["ids"][0], result["documents"][0],
                result["metadatas"][0], result["distances"][0])]


def start_background_index():
    global _startup_started
    if _startup_started or os.getenv("RAG_ENABLED", "true").lower() != "true":
        return
    # Vector models can exceed a small web instance's memory budget. Curated
    # lexical retrieval remains available without importing torch or Chroma.
    hosted = bool(os.getenv("RENDER")) or os.getenv("ENVIRONMENT", "").lower() in ("production", "prod")
    if os.getenv("RAG_VECTOR_ENABLED", "false" if hosted else "true").lower() != "true":
        _status_message = "Vector startup disabled; using reviewed lexical retrieval"
        logger.info(_status_message)
        return
    _startup_started = True

    def run():
        try:
            build_index()
        except Exception as exc:
            # Do not log URLs, payloads, or secrets from dependency errors.
            logger.warning("Vector index unavailable (%s); curated retrieval remains available", type(exc).__name__)

    threading.Thread(target=run, name="netra-guideline-index", daemon=True).start()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate curated files without downloading models")
    args = parser.parse_args()
    if args.check:
        rows = load_passages()
        print(json.dumps({"chunks": len(rows), "documents": len({p['metadata']['source'] for p in rows}),
                          "corpus_version": corpus_version(rows)}, indent=2))
    else:
        _, store, _, version = build_index()
        print(json.dumps({"collection": store.name, "chunks": store.count(),
                          "corpus_version": version, "path": str(index_directory())}, indent=2))
