#!/usr/bin/env python3

import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import repeat

BASH = shutil.which("bash")
EXTRA_RE = re.compile(r"[<>=:]")  # Remove version/description
PACKAGE_PREFIXES = {
    "UCRT64": "mingw-w64-ucrt-x86_64",
    "UCRTARM64": "mingw-w64-ucrt-aarch64",
    "CLANG64": "mingw-w64-clang-x86_64",
    "CLANGARM64": "mingw-w64-clang-aarch64",
    "MINGW64": "mingw-w64-x86_64",
    "MINGW32": "mingw-w64-i686",
}


@dataclass(slots=True)
class PackageInfo:
    directory: str
    deps: list[str]
    processed: bool = False


def run(*args: str, **kwargs) -> str:
    return subprocess.check_output(args, text=True, encoding="utf-8", **kwargs).strip()


def get_toplevel() -> str:
    path = run("git", "rev-parse", "--show-toplevel")
    return run("cygpath", "-m", path) if sys.platform == "win32" else path


def get_base_ref() -> str:
    for ref in ("upstream/master", "origin/master", "master"):
        res = subprocess.run(
            ("git", "rev-parse", "--verify", "--quiet", ref),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if res.returncode == 0:
            return ref
    return "HEAD^"


def list_changes(*git_args: str) -> list[str]:
    base = get_base_ref()
    out = run("git", "log", *git_args, f"{base}..").splitlines()
    out += run("git", "log", *git_args, "HEAD^..").splitlines()
    return list(dict.fromkeys(x.split("::")[-1] for x in sorted(out)))


def list_packages() -> list[str]:
    changes = list_changes("--pretty=format:", "--name-only")

    # if: block resolving from path like foo/bar/PKGBUILD to foo
    # and failing on: source "foo/PKGBUILD"
    return [
        x.split("/")[0]
        for x in changes
        if x.count("/") == 1 and x.endswith("/PKGBUILD") and os.path.exists(x)
    ]


def get_build_env(msystem: str | None) -> dict[str, str]:
    if msystem is None:
        # Keep the current environment when used by MSYS2-packages or locally.
        return {
            **os.environ,
            "MINGW_PACKAGE_PREFIX": os.environ.get("MINGW_PACKAGE_PREFIX") or "mingw-w64",
        }

    # PKGBUILDs can select different dependencies and split packages per MSYSTEM.
    package_prefix = PACKAGE_PREFIXES[msystem]
    arch = package_prefix.rsplit("-", 1)[1]
    host = f"{arch}-w64-mingw32"
    prefix = f"/{msystem.lower()}"
    # Fake /etc/msystem.d/* + /etc/makepkg_mingw.d/*.conf
    return dict(
        os.environ,
        MSYSTEM=msystem,
        CARCH=arch,
        CHOST=host,
        MSYSTEM_PREFIX=prefix,
        MSYSTEM_CARCH=arch,
        MSYSTEM_CHOST=host,
        MINGW_CHOST=host,
        MINGW_PREFIX=prefix,
        MINGW_PACKAGE_PREFIX=package_prefix,
    )


def get_pkginfo(
    package: str, env: dict[str, str]
) -> tuple[PackageInfo, tuple[str, ...], list[str]]:
    props = ("depends", "makedepends", "pkgname", "provides", "mingw_arch")

    # ignore potential stdout noise
    script = "source ./PKGBUILD >/dev/null || exit $?\n"

    for prop in props:
        script += f"echo \"${{{prop}[@]}}\" && printf '\\0'\n"

    results = run(BASH, "-c", script, cwd=package, env=env).split("\0")[:-1]

    info = {
        prop: [EXTRA_RE.split(x, 1)[0] for x in res.strip().split() if x]
        for prop, res in zip(props, results, strict=True)
    }

    deps = sorted({*info["depends"], *info["makedepends"]})
    pkg = PackageInfo(package, deps)
    aliases = (package, *info["pkgname"], *info["provides"])
    return pkg, aliases, info["mingw_arch"]


def get_build_order(
    packages: list[str],
    toadd: dict[str, PackageInfo] | None = None,
    ordered: list[str] | None = None,
    *,
    msystem: str | None = None,
) -> list[str]:
    if toadd is None or ordered is None:
        toadd, ordered = {}, []
        env = get_build_env(msystem)
        with ThreadPoolExecutor() as pool:
            for pkg, aliases, arches in pool.map(get_pkginfo, packages, repeat(env)):
                if msystem and msystem.lower() not in arches:
                    continue
                for alias in aliases:
                    toadd[alias] = pkg

    for package in packages:
        if package not in toadd:
            continue

        pkg = toadd[package]
        if pkg.directory in ordered:
            continue
        if pkg.processed:
            print("warning: dependency cycle detected on", package, file=sys.stderr)
            continue
        pkg.processed = True

        get_build_order(pkg.deps, toadd, ordered)
        ordered.append(pkg.directory)
    return ordered


def get_build_matrix(targets: list[str]) -> list[dict[str, str]]:
    matrix = []
    for msystem in PACKAGE_PREFIXES:
        packages = get_build_order(targets, msystem=msystem)
        if packages:
            matrix.append({"msystem": msystem, "packages": "\n".join(packages)})
    return matrix


if __name__ == "__main__":
    os.chdir(get_toplevel())
    if sys.argv[1:2] == ["--matrix"]:
        print(json.dumps(get_build_matrix(sys.argv[2:] or list_packages())))
        sys.exit(0)

    targets = sys.argv[1:] or list_packages()
    packages = "\n".join(get_build_order(targets))
    sys.stdout.buffer.write(packages.encode("utf-8"))  # Prevent CRLF newlines
