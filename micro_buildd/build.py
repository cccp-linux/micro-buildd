from debian.deb822 import Deb822
from os import environ
from subprocess import run

def build(basedir, code, dsc):
    distros = basedir / "conf/distributions"
    with open(distros) as fp:
        for p in Deb822.iter_paragraphs(fp):
            if p["Codename"] == code:
                arches = [arch for arch in p["Architectures"].split() if arch != "source"]
                break

    build = basedir / "build" / code
    build.mkdir(exist_ok=True)

    path = basedir / "archive" / dsc
    for arch in arches:
        print("* Building:", code, arch, dsc)
        run(["sbuild", "-d", code, "--arch", arch, path], env={**environ, "HOME": basedir}, cwd=build)
