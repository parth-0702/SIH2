"""Opt-in, quota-consuming integration check. Never print secrets or clinical text."""
import os
import sys
import time
import logging
import socket
import ssl

from live_personalization_check import PROFILES, generate_care_plan_options
from rag_indexer import build_index, load_passages
from care_rag import primary_care_model


def main():
    trace = logging.getLogger("netrascreen.gemini.transport")
    trace.setLevel(logging.DEBUG)
    trace.propagate = False
    trace.addHandler(logging.StreamHandler(sys.stdout))
    if not os.getenv("GEMINI_API_KEY"):
        raise SystemExit("Missing backend GEMINI_API_KEY")
    print("Configured primary", primary_care_model())
    _, store, _, version = build_index()
    if store.count() != len(load_passages()):
        raise SystemExit("Incomplete vector collection")
    print("Chroma collection", version[:16], store.count(), "chunks")
    for name in ("adult", "kidney_review"):
        started = time.monotonic()
        print(name, "requesting Gemini draft...", flush=True)
        try:
            draft = generate_care_plan_options(PROFILES[name], [], single=True)
        except Exception as exc:
            cause = exc.__cause__ or exc
            print(name, type(cause).__name__, "status", getattr(cause, "code", None),
                  f"after {time.monotonic() - started:.1f}s")
            while cause:
                if isinstance(cause, socket.gaierror):
                    print("DNS lookup failed. Check internet access and DNS for Google APIs or your configured proxy.")
                    break
                if isinstance(cause, ssl.SSLError):
                    print("TLS negotiation failed. Check the certificate trust chain and system clock.")
                    break
                cause = cause.__cause__ or cause.__context__
            return 1
        if (draft["retrieval_engine"] != "chroma_minilm" or not draft["draft_only"]
                or draft["generation_mode"] != "gemini_patient_specific"
                or len(draft["options"]) != 1):
            raise SystemExit("Expected one vector-backed Gemini draft")
        for option in draft["options"]:
            sections = {source["section_id"] for source in option["sources"]}
            if ("kdigo-ckd" in sections) != (name == "kidney_review"):
                raise SystemExit("Unexpected kidney evidence selection")
        if not draft.get("provider_model"):
            raise SystemExit("Missing provider model attribution")
        print(name, draft["provider_model"], draft["retrieval_engine"], len(draft["options"]), "draft",
              f"in {time.monotonic() - started:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
