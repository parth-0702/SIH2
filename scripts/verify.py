"""Run the API and ML tests with local, short-lived infrastructure."""
import argparse
import contextlib
import hashlib
import json
import os
import secrets
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextlib.contextmanager
def service(command, ready):
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 60
        while True:
            if process.poll() is not None:
                raise RuntimeError(f"{command[0]} exited during startup")
            try:
                with ready():
                    break
            except OSError:
                if time.monotonic() > deadline:
                    raise TimeoutError(f"{command[0]} startup timed out")
                time.sleep(0.25)
        yield
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


class VerificationResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.integration_passes = 0

    def addSuccess(self, test):
        super().addSuccess(test)
        if test.id().startswith("mongo_integration_test.TestMongoIntegration."):
            self.integration_passes += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mongod", default="mongod", help="MongoDB server executable")
    parser.add_argument("--mongo-port", type=int, help="Use an existing dedicated loopback test server")
    parser.add_argument("--coverage", action="store_true", help="Require at least 60%% branch-aware backend coverage")
    parser.add_argument("--browser", action="store_true", help="Also test the built doctor queue and portrait player in Chromium")
    args = parser.parse_args()
    os.chdir(ROOT)
    out = ROOT / "tmp/verification.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text('{"status":"incomplete"}\n', encoding="utf-8")
    os.environ.update(LOG_LEVEL="WARNING", PYTHON_DOTENV_DISABLED="1", ENVIRONMENT="development", MONGODB_URI="",
                      RAG_ENABLED="false", NOTIFICATIONS_ENABLED="false", SMTP_HOST="",
                      SENDGRID_API_KEY="", GEMINI_API_KEY="", D_ID_API_KEY="", ML_DEVICE="cpu",
                      MODEL_PATH="services/ml/models/robust_efficientnet_b4_dr.pth")
    os.environ["PATIENT_DATA_KEY"] = secrets.token_urlsafe(32)
    with contextlib.ExitStack() as stack:
        port = args.mongo_port or free_port()
        if not args.mongo_port:
            db = stack.enter_context(tempfile.TemporaryDirectory())
            stack.enter_context(service(
                [args.mongod, "--dbpath", db, "--bind_ip", "127.0.0.1", "--port", str(port)],
                lambda: socket.create_connection(("127.0.0.1", port), timeout=1)))
        ml_port = free_port()
        url = f"http://127.0.0.1:{ml_port}"
        os.environ.update(TEST_MONGODB_URI=f"mongodb://127.0.0.1:{port}/?directConnection=true",
                          ML_SERVICE_URL=url)
        stack.enter_context(service(
            [sys.executable, "-m", "uvicorn", "--app-dir", "services/ml", "app:app",
             "--host", "127.0.0.1", "--port", str(ml_port)],
            lambda: urlopen(url + "/health", timeout=2)))
        if args.browser:
            subprocess.run([sys.executable, "tests/walkthrough_browser.py"], check=True)
            subprocess.run(["node", "tests/report-browser.cjs"], check=True)
        measured = None
        if args.coverage:
            from coverage import Coverage
            measured = Coverage(branch=True, source=["services/backend"],
                                data_file=str(out.parent / ".coverage"))
            measured.start()
        try:
            suite = unittest.defaultTestLoader.discover("tests", pattern="*_test.py")
            result = unittest.TextTestRunner(verbosity=2, resultclass=VerificationResult).run(suite)
        finally:
            if measured is not None:
                measured.stop()
                measured.save()
        passed = result.integration_passes >= 6 and result.wasSuccessful() and not result.skipped
        report = {
            "status": "passed" if passed else "failed",
            "suite": "Python discovery including MongoDB, GridFS and CPU inference",
            "tests": result.testsRun, "integrationPassed": result.integration_passes, "skipped": len(result.skipped),
            "failures": len(result.failures), "errors": len(result.errors),
            "checkpointSha256": hashlib.sha256(Path(os.environ["MODEL_PATH"]).read_bytes()).hexdigest(),
        }
        if measured is not None:
            coverage = measured.report(show_missing=False)
            measured.json_report(outfile=str(out.parent / "backend-coverage.json"))
            report["backendCoveragePercent"] = round(coverage, 2)
            report["backendCoverageTargetPercent"] = 60
            passed = passed and coverage >= 60
            report["status"] = "passed" if passed else "failed"
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report))
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
