import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SRC = str(Path(__file__).resolve().parents[1] / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from phone_harness import config  # noqa: E402


class ConfigSetBooleanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config_dir = Path(self.tmp.name)
        self.config_file = self.config_dir / "config.json"
        patcher = patch.object(config, "config_dir", return_value=self.config_dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("PHONE_HARNESS_ANDROID_MIRROR", None)

    def test_set_boolean_off_coerces_to_false(self):
        for off_val in ("off", "no", "false", "0"):
            with self.subTest(value=off_val):
                self.assertIs(config.set("android.mirror", off_val), False)
                self.assertIs(config.get("android.mirror"), False)
                data = json.loads(self.config_file.read_text(encoding="utf-8"))
                self.assertIs(data["android"]["mirror"], False)

    def test_set_boolean_on_coerces_to_true(self):
        for on_val in ("on", "yes", "true", "1"):
            with self.subTest(value=on_val):
                self.assertIs(config.set("android.mirror", on_val), True)
                self.assertIs(config.get("android.mirror"), True)

    def test_lookup_coerces_stale_string_in_config_file(self):
        self.config_file.write_text(json.dumps({"android": {"mirror": "off"}}), encoding="utf-8")
        val, source = config.lookup("android.mirror")
        self.assertIs(val, False)
        self.assertEqual(source, "file")

    def test_cli_set_prints_boolean(self):
        out = []
        with patch("builtins.print", side_effect=out.append):
            code = config.cli(["set", "android.mirror", "off"])
        self.assertEqual(code, 0)
        self.assertEqual(out, ["android.mirror = false"])

    def test_no_telemetry_or_cloud_settings(self):
        for key in config.known_keys():
            self.assertNotIn("telemetry", key)
            self.assertFalse(key.startswith("cloud"), key)

    def test_files_never_share_upstream_directories(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PHONE_HARNESS_HOME", None)
            os.environ.pop("XDG_STATE_HOME", None)
            self.assertEqual(config.state_dir().name, "phone-harness-offline")
        self.assertEqual(set(config.paths()), {"config", "devices", "run"})


if __name__ == "__main__":
    unittest.main()
