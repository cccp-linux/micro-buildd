from debian.deb822 import Deb822
from os import environ
from subprocess import run

def build(basedir, code, dsc):
    distros = basedir / "conf/distributions"
    with open(distros) as fp:
        for p in Deb822.iter_paragraphs(fp):
            if p["Codename"] == code:
                arches = [arch for arch in p["Architectures"].split() if arch != "source"]
                tag = p.get("Tag")
                break

    build = basedir / "build" / code
    build.mkdir(exist_ok=True, parents=True)

    path = basedir / "archive" / dsc
    for i, arch in enumerate(arches):
        cmd = ["sbuild", "--dist", code, "--arch", arch]

        if tag: cmd += (["--append-to-version", tag,
            "--starting-build-commands", "sed -i '1s/$/, binary-only=yes/' %p/debian/changelog"
        ])
        cmd += ["--extra-repository", f"deb [signed-by=/archive/key.asc] file:///archive {code} main"]
        cmd += ["--arch-all" if i == 0 else "--no-arch-all", "--arch-any"]
        cmd += [path]

        print("* Building:", code, arch, dsc)
        run(cmd, env={**environ, "HOME": basedir}, cwd=build)
