from debian.deb822 import Deb822
from os import environ
from shutil import copy, rmtree
from subprocess import check_output, run

def build_package(basedir, code, tag, arch, dsc):
    cmd = ["sbuild", "-q", "-d", code]
    if tag: cmd += (["--append-to-version", tag,
        # this makes binary packages with a tag refer to the source package with no tag
        "--starting-build-commands", "sed -i '1s/$/, binary-only=yes/' %p/debian/changelog"
    ])
    if arch == "all": cmd += ["--arch-all", "--no-arch-any"]
    else: cmd += ["--arch", arch, "--arch-any", "--no-arch-all"]

    key_file = basedir / "archive/key.asc"
    trust = "signed-by=/archive/key.asc" if key_file.exists() else "trusted=yes"
    cmd += ["--extra-repository", f"deb [{trust}] file:///archive {code} main"]

    cmd += [basedir / "archive" / dsc]

    print("* Building:", code, arch, dsc)
    buildir = basedir / "build"
    run(cmd, env={**environ, "HOME": basedir}, cwd=buildir)

def get_build_needing(basedir, code):
    out = check_output(["reprepro", "build-needing", code, "any"], cwd=basedir, text=True)
    return [line.split() for line in out.splitlines()]

def build_suite(basedir, code, tag, failed):
    buildir = basedir / "build"

    for name, vers, dsc, arch in get_build_needing(basedir, code):
        if (code, name, vers, arch) in failed:
            print("* Skipping:", code, arch, dsc)
            continue

        rmtree(buildir, ignore_errors=True)
        buildir.mkdir()

        build_package(basedir, code, tag, arch, dsc)

        for changes in buildir.glob("*.changes"):
            log = changes.with_suffix(".build")
            if not log.exists() and (temp := next(buildir.glob("*[!Z].build"), None)):
                temp.rename(log)
            if log.exists(): run(["changestool", changes, "add", log], cwd=basedir)

            print("* Including:", changes.name)
            run(["reprepro", "include", code, changes], cwd=basedir)

        for temp in buildir.glob("*Z.build"): copy(temp, basedir / "archive/logs")

def build(basedir):
    failed = basedir / "conf/failed"
    failed.touch()

    old_failed = set(tuple(line.split()) for line in failed.read_text().splitlines())
    new_failed = set()

    with open(basedir / "conf/distributions") as fp:
        for para in Deb822.iter_paragraphs(fp):
            code, tag = para["Codename"], para.get("Tag")
            build_suite(basedir, code, tag, old_failed)

            for name, vers, _, arch in get_build_needing(basedir, code):
                new_failed.add((code, name, vers, arch))

    failed.write_text("".join(" ".join(args) + '\n' for args in sorted(new_failed)))

    temps = sorted((basedir / "archive/logs").glob("*.build"),
        key=lambda p: p.stat().st_mtime, reverse=True)
    for temp in temps[100:]: temp.unlink()
