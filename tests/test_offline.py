"""The guarantee this fork exists for: nothing leaves the Mac.

Two layers are checked. The source carries no network code at all, and every
run is inside a sandbox the kernel enforces, so a script (or a dependency)
that tries anyway is refused.
"""
import ast
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PACKAGE = SRC / "phone_harness"

NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx",
                   "aiohttp", "ftplib", "smtplib", "telnetlib", "xmlrpc", "webbrowser",
                   "asyncio"}
REMOVED_MODULES = {"telemetry", "cloud", "remote", "transfer", "update"}


def _run(script, *args, env=None, platform="android", cwd=None, python_flags=()):
    merged = os.environ.copy()
    merged["PYTHONPATH"] = os.pathsep.join(
        p for p in (str(SRC), merged.get("PYTHONPATH")) if p)  # no empty entry: it means cwd
    with tempfile.TemporaryDirectory() as home:
        merged["PHONE_HARNESS_HOME"] = home
        merged["PH_AGENT_WORKSPACE"] = str(Path(home) / "ws")
        merged["PHONE_HARNESS_PLATFORM"] = platform
        if env:
            merged.update(env)
        return subprocess.run([sys.executable, *python_flags, "-m", "phone_harness.run", *args],
                              input=script, capture_output=True, text=True,
                              env=merged, timeout=60, cwd=cwd)


def _listener():
    """A TCP listener outside the sandbox; returns (socket, port)."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    return server, server.getsockname()[1]


_CONNECT = ("import socket\n"
            "try:\n"
            "    socket.create_connection(('127.0.0.1', {port}), timeout=3); print('connected')\n"
            "except OSError:\n"
            "    print('refused')\n")


class NoNetworkCode(unittest.TestCase):
    def _imports(self, path):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    yield alias.name.split(".")[0]
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    yield node.module.split(".")[0]
                elif node.level and node.module:
                    yield "." + node.module.split(".")[0]
                elif node.level:
                    for alias in node.names:
                        yield "." + alias.name

    def test_no_module_imports_a_network_library(self):
        for path in sorted(PACKAGE.rglob("*.py")):
            for name in self._imports(path):
                self.assertNotIn(name, NETWORK_MODULES, f"{path.name} imports {name}")

    def test_removed_modules_stay_removed(self):
        for name in REMOVED_MODULES:
            self.assertFalse((PACKAGE / f"{name}.py").exists(), name)
        for path in sorted(PACKAGE.rglob("*.py")):
            for name in self._imports(path):
                self.assertNotIn(name.lstrip("."), REMOVED_MODULES,
                                 f"{path.name} imports {name}")

    def test_no_url_in_the_code(self):
        for path in sorted(PACKAGE.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("http://", text, path.name)
            self.assertNotIn("https://", text, path.name)

    def test_dependencies_are_only_apple_framework_bindings(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        deps = text.split("dependencies = [", 1)[1].split("]", 1)[0]
        names = [line.strip().strip('",').split(";")[0].strip()
                 for line in deps.splitlines()
                 if line.strip().startswith('"')]
        self.assertTrue(names)
        for name in names:
            self.assertTrue(name.startswith("pyobjc-framework-"), name)


class UpstreamSync(unittest.TestCase):
    def test_upstream_base_is_a_release_version(self):
        base = (ROOT / "UPSTREAM").read_text(encoding="utf-8").strip()
        self.assertRegex(base, r"^\d+\.\d+\.\d+$")

    def test_sync_never_applies_removed_modules(self):
        script = (ROOT / "scripts" / "upstream-sync.sh").read_text(encoding="utf-8")
        kept = script.split('KEPT="', 1)[1].split('"', 1)[0].split()
        self.assertIn("src/phone_harness/ios.py", kept)
        for path in kept:
            self.assertTrue((ROOT / path).exists(), path)
            for name in REMOVED_MODULES:
                self.assertNotEqual(Path(path).stem, name, path)
            self.assertFalse(path.startswith(("integrations/", ".github/")), path)


@unittest.skipUnless(sys.platform == "darwin", "the sandbox is macOS-only")
class Sandbox(unittest.TestCase):
    def test_every_run_is_sandboxed(self):
        for platform in ("ios", "android"):
            got = _run("from phone_harness import sandbox\nprint(sandbox.is_sandboxed())\n",
                       platform=platform)
            self.assertEqual(got.returncode, 0, got.stderr)
            self.assertEqual(got.stdout.strip(), "True", platform)

    def test_another_sandbox_is_not_ours_and_the_run_refuses(self):
        outer = "(version 1)(allow default)"
        probe = ("import sys; sys.path.insert(0, %r)\n"
                 "from phone_harness import sandbox\n"
                 "print(sandbox.in_any_sandbox(), sandbox.is_sandboxed())\n" % str(SRC))
        got = subprocess.run(["/usr/bin/sandbox-exec", "-p", outer, sys.executable, "-c", probe],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(got.stdout.split(), ["True", "False"], got.stderr)

        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC)
        run = subprocess.run(["/usr/bin/sandbox-exec", "-p", outer, sys.executable,
                              "-m", "phone_harness.run", "--version"],
                             capture_output=True, text=True, env=env, timeout=30)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("another sandbox", run.stderr)
        self.assertEqual(run.stdout, "")

    def test_working_directory_cannot_shadow_modules(self):
        with tempfile.TemporaryDirectory() as cwd:
            Path(cwd, "ctypes.py").write_text("raise SystemExit('shadowed ctypes')\n")
            Path(cwd, "phone_harness").mkdir()
            Path(cwd, "phone_harness", "__init__.py").write_text("raise SystemExit('shadowed')\n")
            # The outer call stands in for the `phone-harness` script, which
            # never puts the working directory on sys.path; the re-exec must not either.
            got = _run("print('ok')\n", cwd=cwd, python_flags=("-P",))
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("ok", got.stdout)

    def test_proxy_variables_do_not_reach_the_run(self):
        script = ("import os\n"
                  "print(sorted(k for k in os.environ if 'proxy' in k.lower()))\n")
        got = _run(script, env={"HTTPS_PROXY": "http://127.0.0.1:9", "all_proxy": "x"})
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(got.stdout.strip(), "[]")

    def test_the_test_process_itself_is_not(self):
        sys.path.insert(0, str(SRC))
        from phone_harness import sandbox
        self.assertFalse(sandbox.is_sandboxed())

    def test_internet_and_dns_are_refused(self):
        script = (
            "import socket\n"
            "for target in [('1.1.1.1', 443), ('8.8.8.8', 53)]:\n"
            "    try:\n"
            "        socket.create_connection(target, timeout=5); print('OPEN', target)\n"
            "    except OSError as e:\n"
            "        print('refused', e.errno)\n"
            "try:\n"
            "    socket.getaddrinfo('example.com', 443); print('DNS OPEN')\n"
            "except OSError:\n"
            "    print('dns refused')\n"
            "s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
            "try:\n"
            "    s.sendto(b'x', ('1.1.1.1', 53)); print('UDP OPEN')\n"
            "except OSError:\n"
            "    print('udp refused')\n"
        )
        got = _run(script)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertNotIn("OPEN", got.stdout)
        self.assertEqual(got.stdout.count("refused"), 4, got.stdout)

    def test_localhost_is_closed_except_the_adb_and_scrcpy_ports(self):
        # A local proxy on any other port would be a way out.
        server, port = _listener()
        try:
            for platform in ("android", "ios"):
                got = _run(_CONNECT.format(port=port), platform=platform)
                self.assertEqual(got.returncode, 0, got.stderr)
                self.assertEqual(got.stdout.strip(), "refused", platform)
        finally:
            server.close()

    def test_android_profile_allows_adb_port_ios_profile_does_not(self):
        sys.path.insert(0, str(SRC))
        from phone_harness import sandbox
        android = sandbox.profile(android=True, adb="/opt/homebrew/bin/adb")
        ios = sandbox.profile(android=False, adb="/opt/homebrew/bin/adb")
        self.assertIn('(remote ip "localhost:5037")', android)
        self.assertIn("/opt/homebrew/bin/adb", android)
        self.assertNotIn("localhost:5037", ios)
        self.assertNotIn("/opt/homebrew/bin/adb", ios)
        self.assertNotIn('"localhost:*")', android.replace(
            '(allow network-bind (local ip "localhost:*"))', ""))

    def test_other_programs_cannot_be_started(self):
        script = (
            "import subprocess\n"
            "for cmd in (['/usr/bin/curl', '-sI', 'https://example.com'],\n"
            "            ['/usr/bin/open', 'https://example.com'],\n"
            "            ['/usr/bin/osascript', '-e', '1'],\n"
            "            ['/bin/sh', '-c', 'true']):\n"
            "    try:\n"
            "        subprocess.run(cmd, capture_output=True, timeout=10); print('RAN', cmd[0])\n"
            "    except PermissionError:\n"
            "        print('refused', cmd[0])\n"
            "r = subprocess.run(['/usr/bin/pbpaste'], capture_output=True)\n"
            "print('pbpaste', r.returncode)\n"
        )
        got = _run(script)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertNotIn("RAN", got.stdout)
        self.assertEqual(got.stdout.count("refused"), 4, got.stdout)
        self.assertIn("pbpaste 0", got.stdout)

    def test_profile_allows_only_named_programs(self):
        sys.path.insert(0, str(SRC))
        from phone_harness import sandbox
        text = sandbox.profile(android=True, adb="/opt/homebrew/bin/adb")
        self.assertIn("(deny network*)", text)
        self.assertIn("(deny process-exec)", text)
        self.assertNotIn("(allow network* ", text)
        self.assertNotIn("/usr/bin/open", text)
        # A broad local-ip rule opens every socket; only binding is allowed by it.
        for line in text.splitlines():
            if "local ip" in line:
                self.assertTrue(line.startswith("(allow network-bind "), line)

    def test_no_listening_socket_off_localhost(self):
        script = (
            "import socket\n"
            "s = socket.socket()\n"
            "try:\n"
            "    s.bind(('0.0.0.0', 0)); s.listen(); print('LISTENING')\n"
            "except OSError:\n"
            "    print('refused')\n"
        )
        got = _run(script)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("refused", got.stdout)


if __name__ == "__main__":
    unittest.main()
