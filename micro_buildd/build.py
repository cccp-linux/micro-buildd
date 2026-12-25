from datetime import datetime, timezone
from debian.deb822 import Deb822
from pathlib import Path
from os import environ
from shutil import copy, rmtree
from subprocess import check_output, PIPE, Popen, run, STDOUT

def build_package(basedir, code, tag, arch, dsc, buildir, progress):
    cmd = ["sbuild", "-n", "-d", code]
    if tag: cmd += (["--append-to-version", tag,
        # this makes binary packages with a tag refer to the source package with no tag
        "--starting-build-commands", "sed -i '1s/$/, binary-only=yes/' %p/debian/changelog"
    ])
    if arch == "all": cmd += ["--arch-all", "--no-arch-any"]
    else: cmd += ["--arch", arch, "--arch-any", "--no-arch-all"]

    key_file = basedir / "key.asc"
    trust = "signed-by=/archive/key.asc" if key_file.exists() else "trusted=yes"
    cmd += ["--extra-repository", f"deb [{trust}] file:///archive {code} main"]
    cmd += [basedir / dsc]

    print("* Building:", code, arch, dsc)
    buildog = buildir / f"{Path(dsc).stem}{tag}_{arch}.build"
    with buildog.open("w", buffering=1) as fp:
        env = {**environ, "XDG_CONFIG_HOME": basedir / "conf", "XDG_CACHE_HOME": basedir / "cache"}
        with Popen(cmd, stdout=PIPE, stderr=STDOUT, env=env, cwd=buildog.parent, text=True) as proc:
            for line in proc.stdout:
                fp.write(line) # line-buffered above
                if progress: print(line, end="", flush=True)
            proc.wait()

    return buildog

def get_build_needing(basedir, code):
    out = check_output(["reprepro", "build-needing", code, "any"], cwd=basedir, text=True)
    return [line.split() for line in out.splitlines()]

def build_suite(basedir, code, tag, failed, progress):
    buildir = basedir / "build"

    done = 0
    for name, vers, dsc, arch in get_build_needing(basedir, code):
        if (code, name, vers, arch) in failed:
            print("* Skipping:", code, arch, dsc)
            continue

        rmtree(buildir, ignore_errors=True)
        buildir.mkdir()

        build_time = datetime.now(timezone.utc)
        buildog = build_package(basedir, code, tag, arch, dsc, buildir, progress)
        done += 1

        if buildog.exists():
            changes = buildog.with_suffix(".changes")
            if changes.exists():
                run(["changestool", changes, "add", buildog], cwd=basedir)
                print("| Including:", changes.name)
                run(["reprepro", "include", code, changes], cwd=basedir)

            buildog_full = buildog.stem + build_time.strftime("_%Y-%m-%dT%H:%M:%SZ.build")
            copy(buildog, basedir / "logs" / buildog_full)

    return done

def build(basedir, progress):
    failed = basedir / "conf/failed"
    failed.touch()

    old_failed = set(tuple(line.split()) for line in failed.read_text().splitlines())
    new_failed = set()

    done = 0
    with open(basedir / "conf/distributions") as fp:
        for para in Deb822.iter_paragraphs(fp):
            code, tag = para["Codename"], para.get("Tag", "")
            done += build_suite(basedir, code, tag, old_failed, progress)

            for name, vers, _, arch in get_build_needing(basedir, code):
                new_failed.add((code, name, vers, arch))

    failed.write_text("".join(" ".join(args) + '\n' for args in sorted(new_failed)))

    temps = sorted((basedir / "logs").glob("*.build"),
        key=lambda p: p.stat().st_mtime, reverse=True)
    for temp in temps[1000:]: temp.unlink()

    if done: print("* DONE")
