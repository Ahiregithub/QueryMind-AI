import base64
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import setup_docker_env as setup


def parse(env):
    return dict(line.split("=", 1) for line in env.splitlines()
                if line and not line.startswith("#"))


class DockerSetupTests(unittest.TestCase):
    def test_random_separate_credentials(self):
        first = parse(setup.make_env("", "openai/gpt-oss-120b"))
        second = parse(setup.make_env("", "openai/gpt-oss-120b"))
        fields = ["MYSQL_ROOT_PASSWORD", "APP_DB_PASSWORD", "BUSINESS_DB_PASSWORD", "JWT_SECRET"]
        self.assertEqual(len(set(first[k] for k in fields)), 4)
        for key in fields:
            self.assertTrue(re.fullmatch("[0-9a-f]{64}", first[key]))
            self.assertNotEqual(first[key], second[key])
        self.assertEqual(len(base64.urlsafe_b64decode(first["CONNECTION_ENCRYPTION_KEY"])), 32)
        self.assertEqual(first["GROQ_API_KEY"], "")

    def test_rejects_env_injection(self):
        for key, model in [("foo\nNEW=bad", "model"), ("foo", "model\nNEW=bad"), ("foo$", "model")]:
            with self.assertRaises(ValueError):
                setup.make_env(key, model)

    def test_never_overwrites_existing_secrets(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / ".env.docker"
            target.write_text("existing-secret")
            with patch.object(setup, "TARGET", target), patch.object(setup.getpass, "getpass") as prompt:
                setup.main()
                prompt.assert_not_called()
            self.assertEqual(target.read_text(), "existing-secret")

    def test_creates_env(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / ".env.docker"
            with patch.object(setup, "TARGET", target), patch.object(setup.getpass, "getpass", return_value=""), patch("builtins.input", return_value=""):
                setup.main()
            config = parse(target.read_text())
            self.assertEqual(config["GROQ_MODEL"], "openai/gpt-oss-120b")
            self.assertIn("APP_DB_PASSWORD", config)


if __name__ == "__main__":
    unittest.main()
