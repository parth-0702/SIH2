"""Deployment binding contract for the private ML service."""
import os
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ML_DIR = ROOT / "services" / "ml"


class MlDeploymentConfigTest(unittest.TestCase):
    def _read_binding(self, extra_environment):
        environment = os.environ.copy()
        for name in ("RENDER", "PORT", "ML_HOST", "ML_PORT"):
            environment.pop(name, None)
        environment.update(extra_environment)
        command = [
            sys.executable,
            "-c",
            "import config; print(config.HOST); print(config.PORT)",
        ]
        result = subprocess.run(
            command,
            cwd=ML_DIR,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip().splitlines()

    def test_render_uses_public_bind_and_assigned_port(self):
        self.assertEqual(
            self._read_binding({"RENDER": "true", "PORT": "18473"}),
            ["0.0.0.0", "18473"],
        )

    def test_local_service_remains_loopback_only(self):
        self.assertEqual(self._read_binding({}), ["127.0.0.1", "5002"])


if __name__ == "__main__":
    unittest.main()
