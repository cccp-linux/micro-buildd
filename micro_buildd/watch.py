import shutil
import subprocess, time

from pathlib import Path

_INTERVAL = 15

def process(basedir, changes):
    print("* Processing", changes)

    build = basedir / "build"
    shutil.rmtree(build, ignore_errors=True)
    build.mkdir()

    subprocess.run(["reprepro", "processincoming", "changes", changes], cwd=basedir)
    subprocess.run(["reprepro", "pull"], cwd=basedir)

def watch(basedir):
    incoming = basedir / "incoming"
    print("* Watching", incoming)

    prev = {}
    while True:
        sizes = {}

        for path in incoming.glob("*.changes"):
            try: sizes[path] = path.stat().st_size
            except FileNotFoundError: pass

        for path, size in sizes.items():
            if prev.get(path) == size:
                changes = path.relative_to(incoming)
                process(basedir, changes)
        prev = sizes

        time.sleep(_INTERVAL)
