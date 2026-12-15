# =============================================================================
# Layer 3 - env:  spack layer  ->  the stack's Spack environment
#
# Installs everything needed to build our package (compiler, CMake, libraries),
# but not the package itself: developers build that from their checkout (dev
# image), and the app image builds it from this repository.
#
#   podman build -f containers/env.Containerfile --build-arg BASE_IMAGE=stack:spack \
#       --build-arg ENV_DIR=environments/stack-demo-groups \
#       --build-arg DEVELOP_SPECS=stack-demo -t stack:env .
# =============================================================================
ARG BASE_IMAGE
FROM ${BASE_IMAGE}

# --- Our own package repository (the stack-demo recipe), for every user.
COPY --chown=dev:dev spack-repo/ /opt/stack/spack-repo/
RUN spack repo add --scope site /opt/stack/spack-repo/spack_repo/stackdemo

# --- The environment: spack.yaml, plus spack.lock if one is committed next to
#     it (the build then reproduces that lockfile instead of concretizing anew).
ARG ENV_DIR=environments/stack-demo-groups
COPY --chown=dev:dev ${ENV_DIR}/ /opt/spack-environment/

# --- 1. Concretize. No binary mirror is configured at this point, so the result
#        cannot depend on what happens to be in the build cache.
RUN spack -e /opt/spack-environment concretize

# --- 2. Install everything needed to build the packages under development
#        (DEVELOP_SPECS), but not those packages: developers build them from
#        their checkout. That includes the compiler from the `compiler` group
#        and CMake. Notes, from Spack 1.2.2's installer:
#        * The develop specs are named: a bare `--only dependencies` skips *all*
#          roots, and the compiler group's GCC is a root.
#        * --include-build-deps: build-only dependencies are otherwise skipped
#          when a package comes from the build cache, so a warm cache would give
#          an image without the compiler.
#        * No `spack gc`: nothing here is installed explicitly, so it would
#          remove the whole stack.
#        Sources and binaries are kept outside the image in a cache mount: a
#        rebuild of this layer installs from binaries instead of compiling.
#        SPACK_INSTALL_ARGS: e.g. "--jobs 16 --concurrent-packages 4".
ARG DEVELOP_SPECS=stack-demo
ARG DEV_UID=1000
ARG DEV_GID=1000
ARG SPACK_INSTALL_ARGS=""
COPY --chown=dev:dev containers/config/build-cache/ /opt/stack/config/build-cache/
RUN --mount=type=cache,id=spack-stack-cache,target=/var/cache/spack,uid=${DEV_UID},gid=${DEV_GID} \
    spack -C /opt/stack/config/build-cache -e /opt/spack-environment install --fail-fast \
        --include-build-deps --only dependencies ${SPACK_INSTALL_ARGS} ${DEVELOP_SPECS}

# --- 3. Check that every other root is installed (or it would be missing from
#        the view), point cc/c++/f95 (and gcc/g++/gfortran) at the compiler that
#        built the environment, and record the environment's provenance.
COPY --chown=dev:dev containers/scripts/stack_compiler.py /opt/stack/scripts/
RUN spack -e /opt/spack-environment python /opt/stack/scripts/stack_compiler.py \
        /opt/stack/compiler/bin --info /opt/stack/info --env-source ${ENV_DIR}

# --- The environment, set once for every process in the container: nothing to
#     activate, no entrypoint, nothing to source. Works the same for
#     `podman run IMAGE cmd`, `podman exec`, CI steps and VS Code.
ENV SPACK_ENV=/opt/spack-environment \
    PATH=/opt/stack/compiler/bin:/opt/view/bin:${PATH} \
    CMAKE_PREFIX_PATH=/opt/view \
    PKG_CONFIG_PATH=/opt/view/lib/pkgconfig:/opt/view/lib64/pkgconfig:/opt/view/share/pkgconfig \
    ACLOCAL_PATH=/opt/view/share/aclocal \
    MANPATH=/opt/view/share/man: \
    CC=/opt/stack/compiler/bin/cc \
    CXX=/opt/stack/compiler/bin/c++ \
    FC=/opt/stack/compiler/bin/f95 \
    OMPI_ALLOW_RUN_AS_ROOT=1 \
    OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1
