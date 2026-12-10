"""Every run happens inside a macOS sandbox with no network.

`main()` in run.py calls `enter()` first. Outside the sandbox it does the one
thing that needs the world (starting the adb server for Android), then
re-executes the same command under `sandbox-exec` with `profile()`.
Inside, it checks with the kernel (`sandbox_check`) that a sandbox really
applies: an environment variable could be forged, the kernel cannot.

What the profile closes:

  network       every socket except TCP to localhost (the adb server on
                127.0.0.1:5037); DNS lookups are refused too
  process-exec  every program except this Python, `screencapture`,
                `pbcopy`/`pbpaste`, `ps`, and the adb/scrcpy binaries found
                at start. `open`, `curl`, `osascript` and the rest fail.
  appleevent    no Apple Events to other apps

What it cannot close, and why (see README "What the sandbox does not stop"):
keystrokes and clicks posted to the Mac are the tool's job, and LaunchServices
(NSWorkspace) must stay reachable to find the iPhone Mirroring window. A script
written to misuse those could still reach other apps. Nothing in this package
does.
"""
import ctypes
import os
import shutil
import subprocess
import sys

SANDBOX_EXEC = "/usr/bin/sandbox-exec"

_BASE_EXECS = (
    "/usr/sbin/screencapture",
    "/usr/bin/pbcopy",
    "/usr/bin/pbpaste",
    "/bin/ps",
)

def _quote(path):
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _real(path):
    return os.path.realpath(path) if path else None


def allowed_execs(adb=None, scrcpy=None):
    """Literal paths a sandboxed run may start (symlinks and their targets)."""
    out = []
    for path in (*_BASE_EXECS, sys.executable, adb, scrcpy):
        if not path:
            continue
        for p in (os.path.abspath(path), _real(path)):
            if p and p not in out:
                out.append(p)
    return out


def profile(adb=None, scrcpy=None):
    """The SBPL text. Later rules win, so each deny comes before its exceptions."""
    execs = " ".join(f"(literal {_quote(p)})" for p in allowed_execs(adb, scrcpy))
    # A framework Python re-executes Python.app inside its own prefix.
    prefix = _real(sys.base_prefix)
    return "\n".join([
        "(version 1)",
        "(allow default)",
        "(deny network*)",
        '(allow network* (remote ip "localhost:*"))',
        # The adb client binds its socket before connecting to 127.0.0.1:5037.
        '(allow network-bind (local ip "localhost:*"))',
        '(deny mach-lookup (global-name "com.apple.dnssd.service"))',
        "(deny appleevent-send)",
        "(deny process-exec)",
        f"(allow process-exec {execs} (subpath {_quote(prefix)}))",
        "",
    ])


def is_sandboxed():
    """Ask the kernel whether this process runs under a sandbox profile."""
    try:
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        fn = lib.sandbox_check
        fn.restype = ctypes.c_int
        fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        return fn(os.getpid(), None, 0) != 0
    except (OSError, AttributeError):
        return False


def _tool(name):
    from . import config
    if name == "adb":
        configured = str(config.get("android.adb"))
        return shutil.which(configured)
    return shutil.which(name)


def _prepare_outside(platform):
    """What needs the world, done before the sandbox closes. Fixed commands only."""
    if platform == "android":
        adb = _tool("adb")
        if adb:
            # Wi-Fi phones are reached by the adb server, which must not inherit
            # the sandbox; the sandboxed client then talks to it over localhost.
            subprocess.run([adb, "start-server"], capture_output=True, timeout=20)

def _platform_for(args):
    from . import config
    # `android ...`, `doctor android`, `--doctor android`: the command names it.
    if "android" in args[:2]:
        return "android"
    return str(config.get("platform")).lower()


def enter(args):
    """Return when this process is sandboxed; otherwise re-exec into the sandbox.

    Never returns unsandboxed: off macOS, or when sandbox-exec is missing, it
    exits with an explanation instead of running without the guarantee.
    """
    if is_sandboxed():
        return
    if sys.platform != "darwin":
        sys.exit("phone-harness-offline runs only on macOS: its no-network "
                 "guarantee is a macOS sandbox profile.")
    if not os.path.exists(SANDBOX_EXEC):
        sys.exit(f"{SANDBOX_EXEC} is missing; refusing to run without the sandbox.")
    try:
        _prepare_outside(_platform_for(args))
    except Exception as exc:  # the sandboxed run reports what is still missing
        print(f"phone-harness: setup before the sandbox failed ({exc})", file=sys.stderr)
    text = profile(adb=_tool("adb"), scrcpy=_tool("scrcpy"))
    argv = [SANDBOX_EXEC, "-p", text, sys.executable, "-m", "phone_harness.run", *args]
    os.execv(SANDBOX_EXEC, argv)
