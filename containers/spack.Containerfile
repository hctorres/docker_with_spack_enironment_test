# =============================================================================
# Layer 1 - spack:  a plain OS image  ->  OS prerequisites + Spack
#
# Spack is installed at a pinned release with a pinned package repository, is
# configured for use in containers (site scope), and is owned by an unprivileged
# `dev` account, so neither the image build nor developers need root for Spack.
#
#   podman build -f containers/spack.Containerfile \
#       --build-arg BASE_IMAGE=docker.io/library/ubuntu:latest -t stack:spack .
# =============================================================================
ARG BASE_IMAGE=docker.io/library/ubuntu:latest
FROM ${BASE_IMAGE}

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

# --- OS prerequisites for Spack (compilers, git, python3, ...). The only shell
#     script in the stack: it knows the distro package managers, and it runs
#     before python3 exists.
COPY containers/scripts/os-packages.sh /opt/stack/scripts/
RUN /opt/stack/scripts/os-packages.sh --spack-prereqs

# --- The developer account and the directories it owns. UID/GID 1000 match the
#     first user on most Linux hosts (see create_dev_user.py). /workspace is
#     where the developer's checkout is mounted (the package's develop path).
ARG DEV_UID=1000
ARG DEV_GID=1000
COPY containers/scripts/create_dev_user.py /opt/stack/scripts/
COPY containers/config/spack-shell-hook.sh /etc/profile.d/zz-spack.sh
RUN python3 /opt/stack/scripts/create_dev_user.py --name dev --uid ${DEV_UID} --gid ${DEV_GID} \
        --own /opt/spack /opt/spack-packages /opt/spack-bootstrap /opt/software \
              /opt/spack-environment /opt/views /opt/stack /workspace \
 && ln -s /opt/views/view /opt/view \
 && for rc in /etc/bash.bashrc /etc/bashrc; do \
        if [ -f "$rc" ]; then echo '. /etc/profile.d/zz-spack.sh' >> "$rc"; fi; \
    done

USER dev
WORKDIR /home/dev

# --- Spack itself, at a pinned release. SPACK_PYTHON fixes the interpreter;
#     with bin/ on PATH, `spack` works in every shell without sourcing anything.
ARG SPACK_URL=https://github.com/spack/spack.git
ARG SPACK_REF=v1.2.2
ENV SPACK_ROOT=/opt/spack \
    PATH=/opt/spack/bin:${PATH} \
    SPACK_PYTHON=/usr/bin/python3
RUN git init --quiet ${SPACK_ROOT} \
 && git -C ${SPACK_ROOT} fetch --quiet --depth=1 ${SPACK_URL} ${SPACK_REF} \
 && git -C ${SPACK_ROOT} -c advice.detachedHead=false checkout --quiet FETCH_HEAD

# --- Site configuration, shared by every user of the image. The YAML files put
#     the install tree in /opt/software, the bootstrap store in
#     /opt/spack-bootstrap and the package recipes in /opt/spack-packages. Here we
#     pin the recipes to a tag, build for a generic CPU target, register the OS
#     compiler (Spack uses it to build the stack's own GCC) and fetch the solver.
ARG SPACK_PACKAGES_REF=v2026.06.0
ARG SPACK_TARGET=x86_64
COPY --chown=dev:dev containers/config/site/ ${SPACK_ROOT}/etc/spack/site/
RUN spack repo update --scope site --tag ${SPACK_PACKAGES_REF} builtin \
 && spack config --scope site add "packages:all:require:[target=${SPACK_TARGET}]" \
 && spack compiler find --scope site \
 && spack bootstrap now \
 && spack clean --downloads

# --- Provenance; every layer appends a section (TOML).
ARG BASE_IMAGE
ARG BASE_DIGEST=""
RUN . /etc/os-release \
 && { echo "[spack]"; \
      echo "base_image = \"${BASE_IMAGE}\""; \
      echo "base_digest = \"${BASE_DIGEST}\""; \
      echo "os = \"${PRETTY_NAME}\""; \
      echo "spack_ref = \"${SPACK_REF}\""; \
      echo "spack_commit = \"$(git -C ${SPACK_ROOT} rev-parse HEAD)\""; \
      echo "packages_ref = \"${SPACK_PACKAGES_REF}\""; \
      echo "packages_commit = \"$(git -C /opt/spack-packages rev-parse HEAD)\""; \
      echo "target = \"${SPACK_TARGET}\""; \
      echo "os_gcc = \"$(gcc -dumpfullversion)\""; \
      echo; } >> /opt/stack/info \
 && cat /opt/stack/info

# No entrypoint: the environment is set with ENV, so `podman run IMAGE cmd`,
# `podman exec` and VS Code all see the same thing. (Resets any ENTRYPOINT
# inherited from the base image, e.g. Spack's own images.)
ENTRYPOINT []
CMD ["/bin/bash"]
