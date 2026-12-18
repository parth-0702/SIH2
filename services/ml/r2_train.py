"""Run from project root with services/ml/.venv/Scripts/python.exe -u services/ml/r2_train.py."""
import argparse
import json
from pathlib import Path
import torch
import sys
import traceback
import msvcrt
from r2_prepare import OUT
from train_robust import fit
from safety import sha256_file


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--resume", type=Path)
    source.add_argument("--initial", type=Path, help="Optional prior R2 classifier.pth")
    options = parser.parse_args()
    resume = options.resume
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA required")
    print("GPU:", torch.cuda.get_device_name(0), torch.__version__, flush=True)
    manifest = OUT/"mixed.json"
    data = json.loads(manifest.read_text())
    sets = data["splits"]
    train = {k: sets[k] for k in ("train", "validation")}
    cache = max(OUT.glob("robust-*/resized"), key=lambda p: len(list(p.glob("*.png"))), default=OUT/"cache")
    cache.mkdir(exist_ok=True)
    initial = options.initial
    if initial:
        old = json.loads((initial.parent/"run.json").read_text())["contract"]["splits"]
        for key in ("train","validation"):
            if not {r["sha256"] for r in old[key]} <= {r["sha256"] for r in sets[key]}:
                raise ValueError("Source checkpoint split mismatch")
    print("Mixed run", {k: len(v) for k,v in sets.items()}, flush=True)
    args = argparse.Namespace(dataset="APTOS+IDRiD+Messidor2", seed=42, runs_dir=OUT, epochs=24,
        fine_tune_from=None if resume else initial,
        lr=0.0004, warmup_epochs=0, batch_size=4, accumulate=4, patience=5,
        referable_threshold=.5, resume=resume, random_init=False, evaluate_test=False,
        selection="qwk", require_cuda=True, resize_cache=True, cache_dir=str(cache), class_weighting="sqrt-balanced")
    run = fit(args, train, {"manifest":str(manifest), "sha256":sha256_file(manifest),
                            "gpu":torch.cuda.get_device_name(0)}, data["audit"])
    from r2_report import report
    report(run, sets)


if __name__ == "__main__":
    class ConsoleLog:
        def __init__(self, stream, log):
            self.stream, self.log = stream, log
        def write(self, text):
            self.log.write(text)
            self.log.flush()
            return self.stream.write(text)
        def flush(self):
            self.stream.flush()
            self.log.flush()

    with (OUT/"trainer.lock").open("a+b") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        with (OUT/"live.log").open("a", encoding="utf8") as log:
            original = sys.stdout
            sys.stdout = ConsoleLog(original, log)
            try:
                from datetime import datetime
                print("Training started", datetime.now(), flush=True)
                main()
                print("Training and evaluation complete", flush=True)
            except BaseException:
                traceback.print_exc(file=sys.stdout)
                raise
            finally:
                sys.stdout = original
