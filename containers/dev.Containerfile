# =============================================================================
# Layer 4 - dev:  env layer  ->  a development container
#
# Debugging and build tools and passwordless sudo, for working on a checkout
# that is bind-mounted at /workspace:
#
#   podman run --rm -it --userns=keep-id:uid=1000,gid=1000 \
#       --security-opt label=disable -v "$PWD":/workspace stack:dev
# =============================================================================
ARG BASE_IMAGE
FROM ${BASE_IMAGE}

USER root
RUN /opt/stack/scripts/os-packages.sh ccache gdb less sudo \
 && echo 'dev ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/dev \
 && chmod 0440 /etc/sudoers.d/dev
USER dev
WORKDIR /workspace

# CMake projects compile through ccache; the cache lives in the checkout, so it
# survives the container.
ENV CMAKE_C_COMPILER_LAUNCHER=ccache \
    CMAKE_CXX_COMPILER_LAUNCHER=ccache \
    CMAKE_Fortran_COMPILER_LAUNCHER=ccache \
    CCACHE_DIR=/workspace/.ccache
