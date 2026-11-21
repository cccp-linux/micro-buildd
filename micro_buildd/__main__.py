import argparse, signal, sys

from pathlib import Path
from subprocess import check_output

from .build  import build
from .create import create
from .watch  import watch

def stop(signal, _):
    print("Received signal", signal, "- exiting");
    sys.exit(0)

signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)

def raise_invalid(value):
    raise argparse.ArgumentTypeError(f"invalid value '{value}'")

def parse_suites(value):
    suites = []
    for item in value.split(","):
        if not item: raise_invalid(value)

        suite, sep, codename = item.partition(">")
        if not sep: suites.append((suite, None))
        elif not suite or not codename: raise_invalid(value)
        else: suites.append((suite, codename))

    return tuple(dict.fromkeys(suites))

def get_suite(): return check_output(["lsb_release", "-cs"], text=True).strip()

def parse_arches(value):
    arches = []
    for arch in value.split(","):
        if not arch: raise_invalid(value)
        arches.append(arch)
    return tuple(dict.fromkeys(arches))

def get_arch(): return check_output(["dpkg", "--print-architecture"], text=True).strip()

def main():
    parser = argparse.ArgumentParser(description="Micro build daemon")
    parser.add_argument(
        "-d", "--directory", type=Path, metavar="path", default=Path.cwd(),
        help="repository path (default: current dir)"
    )

    ####################
    subparsers = parser.add_subparsers(dest="command", metavar="{create, watch}")

    create_parser = subparsers.add_parser("create", help="create repository structure",
        formatter_class=argparse.RawTextHelpFormatter
    )
    create_parser.add_argument(
        "-o", "--origin", metavar="name", default="Deep Thought",
        help="repository origin name (default: Deep Thought)"
    )
    create_parser.add_argument(
        "-s", "--suites", type=parse_suites, metavar="suites", default=[get_suite()],
        help="comma-separated list of suites (default: current suite)"
    )
    create_parser.add_argument(
        "-a", "--arches", type=parse_arches, metavar="arches", default=[get_arch()],
        help="comma-separated list of architectures (default: current arch)"
    )
    create_parser.add_argument(
        "-k", "--sign-key", metavar="key", default=None,
        help="GPG signing key (optional)"
    )
    create_parser.add_argument(
        "-p", "--pull-from", metavar="name", default=None,
        help="suite that all others will pull from (optional)"
    )
    create_parser.epilog="""\
suite syntax:
  suite             same Suite and Codename (e.g. resolute)
  suite>codename    distinct Suite and Codename (e.g. unstable>sid, stable>trixie)
  debian            current Debian stable & unstable releases
  ubuntu            supported Ubuntu releases
"""

    subparsers.add_parser("watch", help="watch repository for changes")

    add_parser = subparsers.add_parser("add")
    add_parser.add_argument("add_pos", nargs=argparse.REMAINDER)

    ####################
    args = parser.parse_args()

    command = args.command or "watch"
    basedir = args.directory.resolve()

    if command == "add":
        try:
            suite, dsc = args.add_pos[0], args.add_pos[args.add_pos.index("--") + 1]
            build(basedir, suite, dsc)
        except (ValueError, IndexError):
            print("Invalid 'add' command:", args.add_pos)
    elif command == "create":
        create(basedir, args.origin, args.suites, args.arches, args.sign_key, args.pull_from)
    elif command == "watch": watch(basedir)

if __name__ == "__main__": main()
