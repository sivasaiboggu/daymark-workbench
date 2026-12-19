"""Check the private VM Compose contract without starting any container."""
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "deploy" / "compose.private.yaml"


class PrivateComposeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        docker = shutil.which("docker")
        if not docker:
            raise unittest.SkipTest("Docker Compose is not installed")
        version = subprocess.run(
            [docker, "compose", "version"], capture_output=True, text=True, timeout=10
        )
        if version.returncode:
            raise unittest.SkipTest("Docker Compose is not installed")
        cls.command = [docker, "compose", "-f", str(CONFIG)]
        # A real key is never needed. These sentinels must not reach the app.
        cls.env = dict(
            os.environ,
            COMPOSE_PROFILES="",
            OPENAI_API_KEY="test-sentinel-not-a-key",
            OPENAI_MODEL="unexpected-cloud-model",
        )

    def compose_config(self, *options):
        return subprocess.check_output(
            self.command + list(options),
            cwd=ROOT, env=self.env, text=True, timeout=15,
        )

    def test_default_starts_only_the_app(self):
        services = self.compose_config("config", "--services").split()
        self.assertEqual(services, ["app"])

    def test_ports_identity_persistence_and_no_key(self):
        options = "--profile", "local-model", "config", "--format", "json"
        spec = json.loads(self.compose_config(*options))
        self.assertEqual(set(spec["services"]), {"app", "ollama"})
        app, model = (spec["services"][name] for name in ("app", "ollama"))
        ports = [
            (p["host_ip"], str(p["published"]), p["target"])
            for p in app["ports"]
        ]
        self.assertEqual(ports, [("127.0.0.1", "4867", 4867)])
        self.assertFalse(model.get("ports"))
        self.assertNotIn("network_mode", app)
        self.assertNotIn("network_mode", model)
        self.assertEqual(app["user"], "10001:10001")
        self.assertIs(app["read_only"], True)
        for service in (app, model):
            self.assertNotIn("privileged", service)
            self.assertIn("ALL", service["cap_drop"])
            self.assertIn("no-new-privileges:true", service["security_opt"])
            self.assertEqual(service["restart"], "unless-stopped")
            self.assertTrue(service.get("healthcheck", {}).get("test"))
        self.assertEqual(app["environment"]["OPENAI_API_KEY"], "")
        self.assertEqual(app["environment"]["OPENAI_MODEL"], "")
        self.assertEqual(model["environment"]["OLLAMA_NO_CLOUD"], "1")
        self.assertEqual(
            {(v["type"], v["source"], v["target"]) for v in app["volumes"]},
            {("volume", "daymark-data", "/data")},
        )
        self.assertEqual(
            {(v["type"], v["source"], v["target"]) for v in model["volumes"]},
            {("volume", "daymark-models", "/root/.ollama")},
        )


if __name__ == "__main__":
    unittest.main()
