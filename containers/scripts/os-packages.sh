#!/usr/bin/env bash
# Install OS packages with whichever package manager the base image provides.
#
#   os-packages.sh pkg1 pkg2 ...      install the named packages
#   os-packages.sh --spack-prereqs    install Spack's prerequisites for this distro
#
# This is the only place that knows about distro differences, which is what
# makes the base image swappable (Ubuntu/Debian, RHEL-likes, Fedora, openSUSE).
set -euo pipefail

if command -v apt-get >/dev/null 2>&1; then pm=apt
elif command -v dnf >/dev/null 2>&1; then pm=dnf
elif command -v microdnf >/dev/null 2>&1; then pm=microdnf
elif command -v yum >/dev/null 2>&1; then pm=yum
elif command -v zypper >/dev/null 2>&1; then pm=zypper
else
    echo "os-packages.sh: no supported package manager (apt/dnf/yum/zypper) found" >&2
    exit 1
fi

if [ "${1:-}" = "--spack-prereqs" ]; then
    # https://spack.readthedocs.io/en/latest/getting_started.html#system-prerequisites
    # 'make' is not strictly required by Spack, but developers expect it for
    # the default CMake generator.
    case $pm in
        apt)
            set -- bzip2 ca-certificates file g++ gcc gfortran git gzip lsb-release \
                   make patch python3 tar unzip xz-utils zstd ;;
        dnf|microdnf|yum)
            set -- bzip2 ca-certificates diffutils file findutils gcc gcc-c++ gcc-gfortran \
                   git gzip make patch python3 tar unzip which xz zstd ;;
        zypper)
            set -- bzip2 ca-certificates diffutils file findutils gcc gcc-c++ gcc-fortran \
                   git gzip make patch python3 tar unzip which xz zstd ;;
    esac
fi

[ $# -eq 0 ] && exit 0
echo ">>> Installing OS packages with ${pm}: $*"

case $pm in
    apt)
        export DEBIAN_FRONTEND=noninteractive
        apt-get update
        apt-get install -y --no-install-recommends "$@"
        rm -rf /var/lib/apt/lists/* ;;
    dnf)
        dnf install -y --setopt=install_weak_deps=False "$@"
        dnf clean all ;;
    microdnf)
        microdnf install -y "$@"
        microdnf clean all ;;
    yum)
        yum install -y "$@"
        yum clean all ;;
    zypper)
        zypper --non-interactive install --no-recommends "$@"
        zypper clean --all ;;
esac
