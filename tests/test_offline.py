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
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PACKAGE = SRC / "phone_harness"

NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx",
                   "aiohttp", "ftplib", "smtplib", "telnetlib", "xmlrpc", "webbrowser",
                   "asyncio"}
REMOVED_MODULES = {"telemetry", "cloud", "remote", "transfer", "update"}


def _run(script, *args, env=None):
    merged = os.environ.copy()
    merged["PYTHONPATH"] = str(SRC) + os.pathsep + merged.get("PYTHONPATH", "")
    with tempfile.TemporaryDirectory() as home:
        merged["PHONE_HARNESS_HOME"] = home
        merged["PH_AGENT_WORKSPACE"] = str(Path(home) / "ws")
        merged["PHONE_HARNESS_PLATFORM"] = "android"
        if env:
            merged.update(env)
        return subprocess.run([sys.executable, "-m", "phone_harness.run", *args],
                              input=script, capture_output=True, text=True,
                              env=merged, timeout=60)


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


@unittest.skipUnless(sys.platform == "darwin", "the sandbox is macOS-only")
class Sandbox(unittest.TestCase):
    def test_every_run_is_sandboxed(self):
        got = _run("from phone_harness import sandbox\nprint(sandbox.is_sandboxed())\n")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(got.stdout.strip(), "True")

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

    def test_localhost_stays_open_for_adb(self):
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        accepted = []
        thread = threading.Thread(target=lambda: accepted.append(server.accept()))
        thread.start()
        try:
            got = _run(f"import socket\nsocket.create_connection(('127.0.0.1', {port}), timeout=5)\n"
                       "print('connected')\n")
            thread.join(10)
        finally:
            server.close()
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("connected", got.stdout)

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
        text = sandbox.profile(adb="/opt/homebrew/bin/adb")
        self.assertIn("(deny network*)", text)
        self.assertIn("(deny process-exec)", text)
        self.assertIn('(allow network* (remote ip "localhost:*"))', text)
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
