import sys

from pathlib import Path
from subprocess import check_output, run

def get_names(name):
    cmd = [name + "-distro-info", "--supported"]
    codes = check_output(cmd, text=True).splitlines()
    names = check_output(cmd + ["--fullname"], text=True).splitlines()
    return dict(zip(codes, names))

def get_debian_code(name):
    return check_output(["debian-distro-info", "--" + name], text=True).strip()

_DEBIAN_NAME = get_names("debian")
_UBUNTU_NAME = get_names("ubuntu")

_DEBIAN_SUITE = {
    get_debian_code("stable"): "stable",
    get_debian_code("testing"): "testing",
    "sid": "unstable"
}

def get_suite(): return check_output(["lsb_release", "-cs"], text=True).strip()
def get_arch(): return check_output(["dpkg", "--print-architecture"], text=True).strip()

def create_distros(basedir, origin, suites, arches, sign_key=None, pull_from=None):
    micro_buildd = Path(sys.argv[0]).resolve()

    distros = basedir / "conf/distributions"
    with distros.open("w") as fp:
        for suite, code in suites.items():
            name = _DEBIAN_NAME.get(code, _UBUNTU_NAME.get(code, code.capitalize()))
            fp.write(f"""\
Origin: {origin}
Label: {origin} {code.capitalize()}
Suite: {suite}
Codename: {code}
Architectures: source {' '.join(arches)}
Components: main
Description: {origin} - {name}
Log:
 --type=dsc {micro_buildd}
""")
            if sign_key: fp.write(f"SignWith: {sign_key}\n");
            if pull_from and pull_from != code: fp.write(f"Pull: from-{pull_from}\n")
            fp.write("\n")

def create_incoming(basedir, suites):
    incoming=[]
    for suite, code in suites.items():
        if suite != code:
            incoming.extend([suite + '>' + code, code])
        else: incoming.append(code)

    (basedir / "conf/incoming").write_text(f"""\
Name: changes
IncomingDir: incoming
TempDir: temp
Allow: {' '.join(incoming)}
Options: multiple_distributions
Cleanup: on_deny on_error unused_buildinfo_files
""")

def create_pulls(basedir, pull_from):
    pulls = basedir / "conf/pulls"
    if pull_from: pulls.write_text(f"""\
Name: from-{pull_from}
From: {pull_from}
Architectures: source
""")
    else: pulls.touch()

def create_sbuild(basedir):
    (basedir / ".config/sbuild").mkdir(parents=True, exist_ok=True)
    (basedir / ".config/sbuild/config.pl").write_text(f"""\
# config.pl

#$build_dep_resolver = "aptitude";
$build_environment = {{
    "CCACHE_DIR"        => "/build/ccache",
    "RUSTC_WRAPPER"     => "/usr/bin/sccache",
    "SCCACHE_DIR"       => "/build/sccache",
    "SCCACHE_BASEDIRS"  => "/build",
    "SCCACHE_IDLE_TIMEOUT" => "0",
}};
$check_space = 0;
$chroot_mode = "unshare";

$path = "/usr/lib/ccache:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games";

$unshare_bind_mounts = [
    {{ directory => "{basedir}/.cache/ccache", mountpoint => "/build/ccache" }},
    {{ directory => "{basedir}/.cache/sccache", mountpoint => "/build/sccache" }},
];

my @ubuntu_distros = split(/\\n/, `ubuntu-distro-info --supported`);
$unshare_mmdebstrap_extra_args = [
    "*" => [ "--verbose",
        "--customize-hook=chroot \\$1 update-ccache-symlinks",
        "--include=aptitude,ccache,sccache",
    ],
    map {{ $_ => [ "--components=main,universe" ] }} @ubuntu_distros,
];
$unshare_mmdebstrap_keep_tarball = 1;

1;
""")
    for name in [".cache/ccache", ".cache/sccache"]:
        (basedir / name).mkdir(parents=True, exist_ok=True)
        (basedir / name).chmod(0o777)

def create(basedir, origin, suites, arches, sign_key=None, pull_from=None):
    if not suites: suites = { code: code for code in [get_suite()] }
    if not arches: arches = { arch: arch for arch in [get_arch ()] }

    basedir.mkdir(parents=True, exist_ok=True)
    for name in ["archive", "conf", "incoming", "temp"]: (basedir / name).mkdir(exist_ok=True)

    temp = suites
    suites = {}
    for suite, code in temp.items():
        if suite == "debian" and code == "debian":
            for code in reversed(_DEBIAN_NAME.keys()):
                if code != "rc-buggy": suites[_DEBIAN_SUITE.get(code, code)] = code
        elif suite == "ubuntu" and code == "ubuntu":
            for code in reversed(_UBUNTU_NAME.keys()):
                suites[code] = code
        else: suites[suite] = code

    pull_from = suites.get(pull_from, pull_from)

    create_distros(basedir, origin, suites, arches, sign_key, pull_from)
    create_incoming(basedir, suites)

    (basedir / "conf/options").write_text("outdir +b/archive\n")
    create_pulls(basedir, pull_from)
    create_sbuild(basedir)

    run(["reprepro", "export"], cwd=basedir)
    run(["reprepro", "createsymlinks"], cwd=basedir)
