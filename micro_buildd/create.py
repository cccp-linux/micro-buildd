import sys

from pathlib import Path
from subprocess import check_output, run

def get_distro_data(distro):
    cmd = [distro + "-distro-info", "--supported"]
    codes = check_output(cmd, text=True).splitlines()
    names = check_output(cmd + ["--fullname"], text=True).splitlines()
    releases = check_output(cmd + ["--release"], text=True).splitlines()

    data = {}
    for code, name, release in zip(codes, names, releases):
        vers = release.partition(" ")[0]
        data[code] = (name, vers)
    return data

def get_debian_code(alias):
    return check_output(["debian-distro-info", "--" + alias], text=True).strip()

def get_current_suite():
    return check_output(["lsb_release", "-cs"], text=True).strip()

def get_current_arch():
    return check_output(["dpkg", "--print-architecture"], text=True).strip()

def create_distros(basedir, origin, suites, arches, sign_key=None, pull_from=None):
    micro_buildd = Path(sys.argv[0]).resolve()

    distros = basedir / "conf/distributions"
    with distros.open("w") as fp:
        for suite, (code, tag, name) in suites.items():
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
Tracking: minimal includelogs
""")
            if tag: fp.write(f"Tag: {tag}\n");
            if sign_key: fp.write(f"SignWith: {sign_key}\n");
            if pull_from and pull_from != code: fp.write(f"Pull: from-{pull_from}\n")
            fp.write("\n")

def create_incoming(basedir, suites):
    incoming=[]
    for suite, (code, tag, name) in suites.items():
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

$maintainer_name = 'micro-buildd <micro-buildd@noreply.me>';

$path = "/usr/lib/ccache:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games";
$run_lintian = 0;

$unshare_bind_mounts = [
    {{ directory => "{basedir}/.cache/ccache", mountpoint => "/build/ccache" }},
    {{ directory => "{basedir}/.cache/sccache", mountpoint => "/build/sccache" }},
    {{ directory => "{basedir}/archive", mountpoint => "/archive" }},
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
    if not suites: suites = { code: (code, None) for code in [get_current_suite()] }
    if not arches: arches = { arch: arch for arch in [get_current_arch ()] }

    basedir.mkdir(parents=True, exist_ok=True)
    for name in ["archive", "conf", "incoming", "temp"]: (basedir / name).mkdir(exist_ok=True)

    if sign_key:
        key = check_output(["gpg", "--export", "--armor", sign_key])
        if key: (basedir / "archive/key.asc").write_bytes(key)
        else: print("* Key not found:", sign_key)

    temp = {}
    for suite, (code, tag) in suites.items():

        if suite == "debian" and code == "debian" and tag is None:
            aliases = { get_debian_code("stable"): "stable",
                get_debian_code("testing"): "testing", "sid": "unstable"
            }
            data = get_distro_data("debian")
            for code, (name, vers) in reversed(data.items()):
                if code == "rc-buggy": continue
                tag = None if code == "sid" else f"~deb{vers}"
                temp[aliases.get(code, code)] = (code, tag, name)

        elif suite == "ubuntu" and code == "ubuntu" and tag is None:
            data = get_distro_data("ubuntu")
            for code, (name, vers) in reversed(data.items()):
                temp[code] = (code, f"~ubuntu{vers}", name)

        else: temp[suite] = (code, tag, code.capitalize())

    suites = temp
    if pull_from in suites: pull_from = suites[pull_from][0]

    create_distros(basedir, origin, suites, arches, sign_key, pull_from)
    create_incoming(basedir, suites)

    (basedir / "conf/options").write_text("""\
ignore unknownfield
outdir +b/archive
""")
    create_pulls(basedir, pull_from)
    create_sbuild(basedir)

    run(["reprepro", "export"], cwd=basedir)
    run(["reprepro", "createsymlinks"], cwd=basedir)
