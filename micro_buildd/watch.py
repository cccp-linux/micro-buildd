from pathlib import Path
from shutil import rmtree
from subprocess import run
from time import sleep

_INTERVAL = 15

def process(basedir, changes):
    print("* Processing", changes)

    build = basedir / "build"
    rmtree(build, ignore_errors=True)
    build.mkdir()

    run(["reprepro", "processincoming", "changes", changes], cwd=basedir)
    run(["reprepro", "pull"], cwd=basedir)

    for subdir in build.glob("*/"):
        code = subdir.name
        for changes in subdir.glob("*.changes"):
            log = changes.with_suffix(".build")
            if log.exists(): run(["changestool", changes, "add", log], cwd=basedir)
            run(["reprepro", "include", code, changes], cwd=basedir)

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

        sleep(_INTERVAL)
