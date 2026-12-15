# Installed as /etc/profile.d/zz-spack.sh and sourced from the system bashrc.
#
# Interactive shells only: load Spack's shell integration so that
# `spack env activate`, `spack load` and `spack cd` work. Everything else the
# image provides (PATH, CMAKE_PREFIX_PATH, CC, SPACK_ENV, ...) is set with ENV
# in the Containerfiles and needs no sourcing at all.
if [ -n "${PS1:-}" ] && [ -z "${__spack_shell_hook:-}" ]; then
    __spack_shell_hook=1
    # shellcheck source=/dev/null
    . /opt/spack/share/spack/setup-env.sh
fi
