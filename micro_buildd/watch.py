from subprocess import run
from time import sleep

from .build import build

_INTERVAL = 15

def watch(basedir, progress = False, once = False):
    incoming = basedir / "incoming"

    if not build(basedir, progress) and once: return
    print("* Watching:", incoming)

    prev = {}
    while True:
        sizes = {}

        for path in incoming.glob("*.changes"):
            try: sizes[path] = path.stat().st_size
            except FileNotFoundError: pass

        for path, size in sizes.items():
            if prev.get(path) == size:
                changes = path.relative_to(incoming)

                print("* Processing:", changes)
                run(["reprepro", "processincoming", "changes", changes], cwd=basedir)
                run(["reprepro", "pull"], cwd=basedir)

                if not build(basedir, progress) and once: return
                print("* Watching:", incoming)

        prev = sizes
        sleep(_INTERVAL)
