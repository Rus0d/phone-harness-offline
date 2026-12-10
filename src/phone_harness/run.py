"""The phone-harness CLI: exec Python from stdin with helpers pre-imported.

Every command runs inside the no-network sandbox (sandbox.py). Nothing here
sends anything anywhere: no telemetry, no update check, no cloud.
"""
import argparse
import sys
from pathlib import Path

from . import sandbox
from .term import Parser

USAGE = """Usage:
  phone-harness <<'PY'
  print(screen_info())
  PY

Commands:
  phone-harness --version, -V           print phone-harness <version>
  phone-harness --doctor [ios|android]   diagnose the phone the helpers would drive
  phone-harness doctor [ios|android]     same diagnosis as --doctor
  phone-harness skill       print the phone-harness skill text
  phone-harness android ... pair/connect/choose an Android phone
  phone-harness config ...  settings: `config set platform android`

Runs only on macOS, inside a sandbox with no network (see README).
"""


def _write_utf8(text):
    """Write text as UTF-8.

    Windows pipes and consoles often use cp1252 (`phone-harness skill > file`).
    Reconfigure the text stream when it allows it; if that still cannot encode
    the text, write UTF-8 bytes to the buffer.
    """
    out = sys.stdout
    try:
        out.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError, ValueError):
        pass
    try:
        out.write(text)
        out.flush()
        return
    except UnicodeEncodeError:
        pass
    data = text.encode("utf-8", errors="replace")
    buf = getattr(out, "buffer", None)
    if buf is not None:
        buf.write(data)
        buf.flush()
        return
    encoding = getattr(out, "encoding", None) or "ascii"
    out.write(data.decode(encoding, errors="replace"))
    out.flush()


def _skill_text():
    """SKILL.md: packaged alongside the code in a wheel; at the repo root in
    a checkout (where the launcher runs the working tree)."""
    from importlib import resources
    try:
        packaged = resources.files("phone_harness") / "SKILL.md"
        if packaged.is_file():
            return packaged.read_text(encoding="utf-8")
    except (ImportError, OSError, TypeError):
        pass
    repo_root = Path(__file__).resolve().parent.parent.parent
    return (repo_root / "SKILL.md").read_text(encoding="utf-8")


def main():
    args = sys.argv[1:]
    sandbox.enter(args)          # re-execs into the sandbox; never returns outside it
    _run(args)


# These two parse their own argv, including --help. A leading --help is
# the top-level parser, so only a bare command name takes this path.
# --version is handled before this, in any position.
_OWNED = {"android", "config"}


def _version_text():
    from importlib.metadata import PackageNotFoundError, version
    try:
        return f"phone-harness-offline {version('phone-harness-offline')}"
    except PackageNotFoundError:
        return "phone-harness-offline (not installed)"


def _build_parser():
    parser = Parser(
        prog="phone-harness",
        description=USAGE.strip("\n"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-V", "--version", action="version", version=_version_text())
    # Hidden alias of `doctor`. Help stays on the `doctor` subcommand.
    parser.add_argument("--doctor", nargs="?", const="", default=None, metavar="PLATFORM",
                        help=argparse.SUPPRESS)
    sub = parser.add_subparsers(
        dest="command", required=False,
        metavar="{doctor,skill,config,android}",
    )

    doctor = sub.add_parser(
        "doctor",
        help="diagnose the phone the helpers would drive",
        description="Diagnose the phone the helpers would drive.",
    )
    doctor.add_argument("platform", nargs="?", metavar="ios|android",
                        help="ios or android (default: the configured platform)")
    doctor.add_argument("extra", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)

    skill = sub.add_parser(
        "skill",
        help="print the phone-harness skill text",
        description="Print the phone-harness skill text.",
    )
    skill.add_argument("words", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)

    sub.add_parser(
        "config",
        help="settings: config set platform android",
        add_help=False,
    ).add_argument("rest", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)

    sub.add_parser(
        "android",
        help="pair, connect, or choose an Android phone",
        add_help=False,
    ).add_argument("rest", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)
    return parser, {"doctor": doctor, "skill": skill}


def _reject_dashed(subparser, words):
    bad = [w for w in words if str(w).startswith("-")]
    if bad:
        subparser.error("unrecognized arguments: " + " ".join(bad))


def _dispatch_owned(name, rest):
    if name == "android":
        from .android import cli
    else:
        from .config import cli
    sys.exit(cli(rest))


def _bind_globals(namespace):
    g = {k: v for k, v in namespace.items() if not k.startswith("_")}
    g["__name__"] = "__main__"
    return g


def _script_globals():
    from . import helpers
    return _bind_globals(vars(helpers))


def _exec_script():
    code = sys.stdin.read()
    if not code.strip():
        sys.exit(USAGE)
    exec(code, _script_globals())


def _run(args):
    args = list(args)
    if any(tok in {"-V", "--version"} for tok in args):
        print(_version_text())
        sys.exit(0)
    if not args:
        if sys.stdin.isatty():
            sys.stderr.write(USAGE)
            sys.exit(2)
        _exec_script()
        return
    # `--help` on these groups is their own usage text, not the top-level one.
    if args[0] in _OWNED:
        _dispatch_owned(args[0], args[1:])
        return
    parser, subs = _build_parser()
    ns = parser.parse_args(args)
    if ns.command == "doctor" or (ns.command is None and ns.doctor is not None):
        if ns.command == "doctor":
            _reject_dashed(subs["doctor"], ns.extra)
            platform = ns.platform
        else:
            platform = ns.doctor or None
        from .admin import run_doctor
        sys.exit(run_doctor(platform))
    if ns.command == "skill":
        _reject_dashed(subs["skill"], ns.words)
        _write_utf8(_skill_text())
        return
    if ns.command in _OWNED:
        _dispatch_owned(ns.command, list(ns.rest))
        return
    sys.stderr.write(USAGE)
    sys.exit(2)


if __name__ == "__main__":
    main()
