"""Every run happens inside a macOS sandbox with no network.

`main()` in run.py calls `enter()` first. Outside the sandbox it does the one
thing that needs the world (starting the adb server, for an Android run), then
re-executes the same command under `sandbox-exec` with `profile()`. Inside, it
checks that *this* profile applies (`is_sandboxed()`): not just "some sandbox"
— an outer sandbox with network would pass that — but the three things only
this profile denies.

What the profile closes:

  network       every socket. An Android run may reach only the adb server
                (localhost:5037) and scrcpy's tunnel (localhost:27183-27199);
                an iPhone run reaches nothing at all. DNS lookups are refused.
  process-exec  every program except this Python, `screencapture`,
                `pbcopy`/`pbpaste`, `ps` and, for an Android run, adb and
                scrcpy. `open`, `curl`, `osascript`, `sh`, `true` fail.
  appleevent    no Apple Events to other apps

What it cannot close is listed in README "What the sandbox does not stop".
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

ADB_PORT = 5037
SCRCPY_PORTS = range(27183, 27200)          # scrcpy's default tunnel range

# Never handed to the sandboxed run: with a proxy on an allowed localhost port
# they would be a way out, and nothing here needs them.
_DROPPED_ENV = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
                "http_proxy", "https_proxy", "all_proxy", "no_proxy")

# Denied by this profile and allowed by an ordinary one: what tells them apart.
_PROBE_PROGRAM = "/usr/bin/true"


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


def profile(android=False, adb=None, scrcpy=None):
    """The SBPL text. Later rules win, so each deny comes before its exceptions.

    adb and scrcpy, and the localhost ports they use, are allowed only for an
    Android run: the adb server is outside the sandbox and would be a path off
    the Mac for a run that has no use for it.
    """
    if not android:
        adb = scrcpy = None
    execs = " ".join(f"(literal {_quote(p)})" for p in allowed_execs(adb, scrcpy))
    # A framework Python re-executes Python.app inside its own prefix.
    prefix = _real(sys.base_prefix)
    lines = [
        "(version 1)",
        "(allow default)",
        "(deny network*)",
    ]
    if android:
        ports = [ADB_PORT, *SCRCPY_PORTS]
        remotes = " ".join(f'(remote ip "localhost:{p}")' for p in ports)
        lines += [
            f"(allow network-outbound {remotes})",
            # The adb client binds its socket before connecting to 127.0.0.1:5037.
            '(allow network-bind (local ip "localhost:*"))',
        ]
    lines += [
        '(deny mach-lookup (global-name "com.apple.dnssd.service"))',
        "(deny appleevent-send)",
        "(deny process-exec)",
        f"(allow process-exec {execs} (subpath {_quote(prefix)}))",
        "",
    ]
    return "\n".join(lines)


def _sandbox_check(operation):
    """sandbox_check(pid, operation, SANDBOX_FILTER_NONE): 1 when denied.
    None when the call is unavailable."""
    try:
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        fn = lib.sandbox_check
        fn.restype = ctypes.c_int
        fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        return fn(os.getpid(), operation, 0)
    except (OSError, AttributeError):
        return None


def in_any_sandbox():
    """True when some sandbox profile applies to this process, ours or not."""
    return bool(_sandbox_check(None))


def _exec_denied():
    try:
        pid = os.posix_spawn(_PROBE_PROGRAM, [_PROBE_PROGRAM], {})
    except PermissionError:
        return True
    except OSError:
        return False
    os.waitpid(pid, 0)
    return False


def is_sandboxed():
    """True only under this profile: network, Apple Events and an unlisted
    program are all denied. An outer sandbox that allows any of them is not
    this one, whatever else it denies."""
    if _sandbox_check(b"network-outbound") != 1:
        return False
    if _sandbox_check(b"appleevent-send") != 1:
        return False
    return _exec_denied()


def _tool(name):
    from . import config
    if name == "adb":
        return shutil.which(str(config.get("android.adb")))
    return shutil.which(name)


def _platform_for(args):
    from . import config
    # `android ...`, `doctor android`, `--doctor android`: the command names it.
    if "android" in args[:2]:
        return "android"
    return str(config.get("platform")).lower()


def _start_adb_server(adb):
    """Wi-Fi phones are reached by the adb server, which must not inherit the
    sandbox; the sandboxed client then talks to it on localhost:5037."""
    subprocess.run([adb, "start-server"], capture_output=True, timeout=20)


def enter(args):
    """Return when this process runs under this profile; otherwise re-exec
    into it. Never returns unsandboxed: when the profile cannot be applied it
    exits with the reason instead of running without the guarantee."""
    if is_sandboxed():
        return
    if in_any_sandbox():
        sys.exit("phone-harness: already inside another sandbox, which macOS "
                 "will not stack the no-network profile on. Run it from a "
                 "plain terminal (or the agent's unsandboxed shell).")
    if sys.platform != "darwin":
        sys.exit("phone-harness-offline runs only on macOS: its no-network "
                 "guarantee is a macOS sandbox profile.")
    if not os.path.exists(SANDBOX_EXEC):
        sys.exit(f"{SANDBOX_EXEC} is missing; refusing to run without the sandbox.")

    android = _platform_for(args) == "android"
    adb = _tool("adb") if android else None
    if adb:
        try:
            _start_adb_server(adb)
        except Exception as exc:  # the sandboxed run reports what is missing
            print(f"phone-harness: could not start the adb server ({exc})",
                  file=sys.stderr)
    text = profile(android=android, adb=adb,
                   scrcpy=_tool("scrcpy") if android else None)
    env = {k: v for k, v in os.environ.items() if k not in _DROPPED_ENV}
    # -P: the caller's working directory must not shadow the package or stdlib.
    argv = [SANDBOX_EXEC, "-p", text, sys.executable, "-P", "-m", "phone_harness.run", *args]
    try:
        os.execve(SANDBOX_EXEC, argv, env)
    except OSError as exc:
        sys.exit(f"phone-harness: could not start the sandbox ({exc}); "
                 "refusing to run without it.")
