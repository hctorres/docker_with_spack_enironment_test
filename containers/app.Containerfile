# =============================================================================
# Layer 5 - app:  env layer  ->  our package, built and installed
#
# The same environment as the dev image, plus stack-demo itself, built by Spack
# from this repository's app/ (the package's develop path is /workspace) with
# its tests run. `stack_demo` is on PATH:
#
#   podman run --rm stack:app mpiexec -n 2 stack_demo
# =============================================================================
ARG BASE_IMAGE
FROM ${BASE_IMAGE}

ARG DEV_UID=1000
ARG DEV_GID=1000
COPY --chown=dev:dev app/ /workspace/app/
RUN --mount=type=cache,id=spack-stack-cache,target=/var/cache/spack,uid=${DEV_UID},gid=${DEV_GID} \
    spack -C /opt/stack/config/build-cache -e /opt/spack-environment install --fail-fast --test root \
 && rm -rf /workspace/spack-build-* /workspace/spack-configure-args.txt \
 && echo "[app]" >> /opt/stack/info \
 && spack -e /opt/spack-environment find --format 'stack_demo = "{name}@{version} /{hash:7}"' stack-demo >> /opt/stack/info

CMD ["stack_demo"]
