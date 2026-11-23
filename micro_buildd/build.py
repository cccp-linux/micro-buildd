from debian.deb822 import Deb822

def build(basedir, code, dsc):
    distros = basedir / "conf" / "distributions"
    with open(distros) as fp:
        for p in Deb822.iter_paragraphs(fp):
            if p["Codename"] == code:
                arches = [arch for arch in p["Architectures"].split() if arch != "source"]
                break

    for arch in arches:
        print("build:", basedir, code, arch, dsc)
        pass
