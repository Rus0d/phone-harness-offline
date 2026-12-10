"""CLI help, bad flags, version, config and the doctor. No phone, no network.

Every `_run` goes through the real entry point, so it runs inside the sandbox.
"""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SRC = str(Path(__file__).resolve().parents[1] / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from phone_harness.run import USAGE, _run as run_main, _version_text  # noqa: E402


def _run(*args, stdin=None, env=None):
    merged = os.environ.copy()
    merged["PYTHONPATH"] = os.pathsep.join(
        p for p in (SRC, merged.get("PYTHONPATH")) if p)  # no empty entry: it means cwd
    merged.pop("NO_COLOR", None)
    with tempfile.TemporaryDirectory() as home:
        # Not the developer's own home: a phone remembered there changes what
        # `android connect` says. A test that needs saved state passes its own.
        merged["PHONE_HARNESS_HOME"] = home
        merged["PH_AGENT_WORKSPACE"] = str(Path(home) / "ws")
        if env:
            merged.update(env)
        return subprocess.run([sys.executable, "-m", "phone_harness.run", *args],
                              input=stdin, capture_output=True, text=True, env=merged)


class Tty(io.StringIO):
    def isatty(self):
        return True


class TopLevel(unittest.TestCase):
    def test_version_names_this_package(self):
        expected = _version_text() + "\n"
        self.assertTrue(expected.startswith("phone-harness-offline "))
        for args in (["--version"], ["-V"], ["android", "-V"], ["config", "--version"],
                     ["skill", "--version"], ["doctor", "-V"]):
            got = _run(*args)
            self.assertEqual(got.returncode, 0, (args, got.stderr, got.stdout))
            self.assertEqual(got.stdout, expected, args)

    def test_unknown_command_and_flag_exit_2_and_name_themselves(self):
        command = _run("no-such-command")
        self.assertEqual(command.returncode, 2)
        self.assertIn("no-such-command", command.stderr)
        self.assertEqual(command.stdout, "")

        flag = _run("--no-such-flag")
        self.assertEqual(flag.returncode, 2)
        self.assertIn("unrecognized arguments: --no-such-flag", flag.stderr)

        nested = _run("doctor", "--no-such-flag")
        self.assertEqual(nested.returncode, 2)
        self.assertIn("--no-such-flag", nested.stderr)

    def test_removed_commands_are_gone(self):
        for args in (["cloud", "ls"], ["update"], ["--session", "abc"]):
            got = _run(*args)
            self.assertEqual(got.returncode, 2, (args, got.stdout, got.stderr))
        top = _run("--help").stdout
        for word in ("cloud", "update", "--session"):
            self.assertNotIn(word, top)

    def test_every_top_level_command_has_help(self):
        cases = (
            (["doctor", "--help"], "ios|android"),
            (["skill", "--help"], "phone-harness skill"),
            (["config", "--help"], "config get"),
            (["config", "get", "--help"], "KEY"),
            (["config", "set", "-h"], "VALUE"),
            (["config", "path", "--help"], "config and state"),
            (["android", "--help"], "android pair"),
        )
        for args, needle in cases:
            got = _run(*args)
            self.assertEqual(got.returncode, 0, (args, got.stderr, got.stdout))
            self.assertIn(needle, got.stdout, args)
            got.stdout.encode("ascii")
        skill = _run("skill")
        self.assertEqual(skill.returncode, 0, skill.stderr)
        self.assertIn("Which phone", skill.stdout)

    def test_a_script_on_stdin_is_still_a_script(self):
        got = _run(stdin="print(6 * 7)\n", env={"PHONE_HARNESS_PLATFORM": "android"})
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("42", got.stdout)

    def test_no_args_on_a_tty_prints_usage_to_stderr_and_exits_2(self):
        err = io.StringIO()
        with mock.patch("sys.stdin", Tty()), mock.patch("sys.stderr", err):
            with self.assertRaises(SystemExit) as caught:
                run_main([])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(err.getvalue(), USAGE)

    def test_doctor_alias_still_dispatches(self):
        with mock.patch("phone_harness.admin.run_doctor", return_value=0) as doctor:
            for argv, platform in ((["--doctor"], None),
                                   (["--doctor", "ios"], "ios"),
                                   (["doctor", "android"], "android"),
                                   (["doctor"], None)):
                with self.assertRaises(SystemExit) as caught:
                    run_main(argv)
                self.assertEqual(caught.exception.code, 0, argv)
                self.assertEqual(doctor.call_args.args[0], platform)

    def test_config_set_and_get(self):
        with tempfile.TemporaryDirectory() as home:
            env = {"PHONE_HARNESS_HOME": home}
            bad = _run("config", "set", "platform", "nope", env=env)
            self.assertEqual(bad.returncode, 2)
            self.assertIn("platform must be ios or android", bad.stdout)
            good = _run("config", "set", "platform", "android", env=env)
            self.assertEqual(good.returncode, 0, good.stderr)
            got = _run("config", "get", "platform", env=env)
            self.assertEqual(got.stdout.strip(), '"android"')
            listing = _run("config", env=env).stdout
            for word in ("telemetry", "cloud"):
                self.assertNotIn(word, listing)


class Doctor(unittest.TestCase):
    def _doctor(self, ok, sandboxed=True):
        from phone_harness import admin, sandbox
        out = io.StringIO()
        with mock.patch.object(admin, "_doctor_android",
                               lambda: admin._check("adb found", ok)), \
                mock.patch.object(sandbox, "is_sandboxed", return_value=sandboxed), \
                contextlib.redirect_stdout(out):
            code = admin.run_doctor("android")
        return code, out.getvalue()

    def test_doctor_never_points_at_a_cloud(self):
        code, out = self._doctor(False)
        self.assertEqual(code, 1)
        self.assertNotIn("cloud", out)
        self.assertNotIn("https://", out)

    def test_doctor_fails_outside_the_sandbox(self):
        self.assertEqual(self._doctor(True)[0], 0)
        code, out = self._doctor(True, sandboxed=False)
        self.assertEqual(code, 1)
        self.assertIn("no-network sandbox", out)


class DoctorNamesTheHostApp(unittest.TestCase):
    def test_outermost_app_is_named(self):
        from phone_harness import admin
        chain = {50: "40 /bin/zsh", 40: "30 /Applications/Helper.app/Contents/MacOS/Helper",
                 30: "1 /Applications/Agent.app/Contents/MacOS/Agent"}

        def fake(cmd, **kw):
            return mock.Mock(stdout=chain[int(cmd[-1])])
        with mock.patch.object(admin.os, "getppid", return_value=50), \
                mock.patch.object(admin.subprocess, "run", fake):
            self.assertEqual(admin._host_app(), '"Agent"')

    def test_no_app_falls_back(self):
        from phone_harness import admin
        with mock.patch.object(admin.os, "getppid", return_value=50), \
                mock.patch.object(admin.subprocess, "run",
                                  lambda cmd, **kw: mock.Mock(stdout="1 /bin/zsh")):
            self.assertIn("terminal or agent app", admin._host_app())


if __name__ == "__main__":
    unittest.main()
