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

COPY --chown=dev:dev app/ /workspace/app/

# No binary cache in this layer, on purpose. The env layer installed every
# dependency, so the only spec left is stack-demo, a develop spec. Its hash
# does not change when its source does, and Spack 1.2.2 tries a configured
# mirror first for every spec, develop specs included. With the stack's cache
# (which autopush fills), a rebuild after a source change would install the
# previous build's binary and run no tests. Without a mirror, Spack builds the
# copied source. See docs/findings.md.
RUN spack -e /opt/spack-environment install --fail-fast --test root \
 && rm -rf /workspace/spack-build-* /workspace/spack-configure-args.txt \
 && echo "[app]" >> /opt/stack/info \
 && spack -e /opt/spack-environment find --format 'stack_demo = "{name}@{version} /{hash:7}"' stack-demo >> /opt/stack/info

CMD ["stack_demo"]
