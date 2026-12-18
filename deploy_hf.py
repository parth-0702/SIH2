"""Run uv run deploy_hf.py to create a new private Docker Space."""
# /// script
# requires-python = ">=3.10"
# dependencies = ["huggingface_hub>=1,<2"]
# ///
import argparse
import hashlib
import json
import os
import shutil
import tempfile
from getpass import getpass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL = Path("services/ml/models/robust_efficientnet_b4_dr.pth")


def prepare(folder):
    files = [MODEL, MODEL.with_suffix(".calibration.json"), Path("shared/dr-grades.json")]
    for name in ("app", "ml_config", "inference", "quality", "gradcam", "safety", "calibration"):
        files.append(Path("services/ml") / (name + ".py"))
    for path in files:
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, folder / path)
    sidecar = MODEL.with_suffix(".meta.json")
    meta = json.loads((ROOT / sidecar).read_text(encoding="utf-8"))
    digest = hashlib.sha256((folder / MODEL).read_bytes()).hexdigest()
    if digest != meta["checkpointSha256"]:
        raise ValueError("Checkpoint hash mismatch")
    clean = {k: meta[k] for k in ("checkpointSha256", "grades", "clinicallyValidated")}
    clean["contract"] = {k: meta["contract"][k] for k in ("architecture", "preprocessing")}
    (folder / sidecar).write_text(json.dumps(clean), encoding="utf-8")
    (folder / "README.md").write_text("""---
title: Netra Screen
sdk: docker
app_port: 7860
---
# Netra Screen
Research only. EfficientNet-B4 classifier. Requires clinician review.
Use only approved, de-identified research images.
GET /health reports weight presence. POST /predict accepts multipart field file.
""", encoding="utf-8")
    (folder / "Dockerfile").write_text("""FROM python:3.12-slim
RUN useradd -m -u 1000 user
RUN pip install --no-cache-dir torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir numpy pillow fastapi uvicorn python-multipart
USER user
WORKDIR /home/user/app
COPY --chown=user:user . .
WORKDIR /home/user/app/services/ml
ENV ML_DEVICE=cpu
RUN python -c "import app, inference; inference.get_inference_engine()"
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860"]
""", encoding="utf-8")
    print("Verified checkpoint", digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", type=Path, help="Only build a local bundle in a new directory")
    parser.add_argument("--name", default="netra-screen")
    args = parser.parse_args()
    if args.prepare:
        args.prepare.mkdir()
        prepare(args.prepare)
        return
    from huggingface_hub import HfApi, get_token
    token = os.getenv("HF_TOKEN") or get_token() or getpass("Hugging Face write token (hidden): ")
    api = HfApi(endpoint="https://huggingface.co", token=token)
    repo = api.whoami()["name"] + "/" + args.name
    with tempfile.TemporaryDirectory() as directory:
        prepare(Path(directory))
        url = api.create_repo(repo, repo_type="space", space_sdk="docker", private=True)
        print(url)
        if not api.space_info(repo).private:
            raise RuntimeError("Refusing to upload to a public Space")
        api.upload_folder(repo_id=repo, repo_type="space", folder_path=directory)
        print("Uploaded. Check build logs at", url)
        print("ML_SERVICE_URL=https://" + repo.lower().replace("/", "-") + ".hf.space")


if __name__ == "__main__":
    main()
