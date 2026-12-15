# Layered Spack development containers

A demonstrator for container-based development environments for scientific
(HPC) software: start a container on any machine and compile your code right
away, with every dependency already built by [Spack](https://spack.io).

The images are built in layers. Each one is a plain Containerfile, and each can
be swapped:

```
base OS image          docker.io/library/ubuntu:latest (any distro; Spack's own images later)
 └─ spack              OS prerequisites + Spack v1.2.2, pinned package recipes, a `dev` user
     └─ env            the Spack environment: GCC 16 (built by Spack), then MPI, AMReX,
         │             HDF5, GoogleTest, CMake, ... built with it
         ├─ dev        + ccache, gdb, sudo: mount your checkout at /workspace and build
         └─ app        + our package, built and tested: `stack_demo` is on PATH
```

The software being developed is a toy AMReX/HDF5/MPI code in [`app/`](app/).
It is packaged for Spack in
[`spack-repo/.../stack_demo/package.py`](spack-repo/spack_repo/stackdemo/packages/stack_demo/package.py),
and that recipe is the one place its dependencies are listed: the dev image
installs exactly the recipe's dependencies, and the app image builds the
package itself.

## Quick start

Needs Podman (or Docker with BuildKit) and Python 3.11+.

```console
$ ./stack build ubuntu-latest-gcc16-groups   # ~1 h the first time (16 cores), minutes from the build cache
$ ./stack shell ubuntu-latest-gcc16-groups   # this checkout mounted at /workspace
dev@container:/workspace$ cmake -S app -B build/cmake && cmake --build build/cmake -j && ctest --test-dir build/cmake
dev@container:/workspace$ spack install      # or let Spack build the package from /workspace
$ ./stack test ubuntu-latest-gcc16-groups    # both paths above, plus the app image
$ ./stack lock ubuntu-latest-gcc16-groups    # save spack.lock and provenance in build/<stack>/
```

In the container, nothing needs activating:
- `CC`, `CXX` and `FC` point at the compiler that built the stack;
- `PATH` and `CMAKE_PREFIX_PATH` point at the environment's view, `/opt/view`;
- `SPACK_ENV` selects the environment.

These are plain `ENV` settings, so `podman run IMAGE cmd`, `podman exec`, CI
jobs and VS Code all see the same environment. Interactive shells also load
Spack's shell support (`spack env activate`, `spack load`).

You run as the unprivileged `dev` user (UID 1000), who owns the Spack
installation. With rootless Podman your host user is mapped onto `dev`
(`--userns=keep-id:uid=1000,gid=1000`), so files written to `/workspace` stay
yours, and `spack install` works without root.

### Adding a package

To try another package in a running container, add it to the `apps` group in
`/opt/spack-environment/spack.yaml` like the other roots (for example
`- fmt %gcc@16.1.0`), then:

```console
dev@container:/workspace$ spack concretize -f && spack install fmt
```

Installed packages keep their hashes, so only the new package is built. Two
shortcuts fail in Spack 1.2.2:
- `spack add` puts the spec outside the groups, so it never reaches
  `/opt/view`;
- a plain `spack concretize` fails on this edit, so `-f` is needed.

To keep the package, add it to `package.py` (or to the environment in
`environments/`) and rebuild the image.

### VS Code

Open the repository and pick **Reopen in Container**. Then choose the
`podman` or `docker` configuration in [`.devcontainer/`](.devcontainer/). For
Podman, set `"dev.containers.dockerPath": "podman"` in your VS Code settings.

### Without the driver

`./stack` only chains plain builds and prints every command it runs.
`./stack build STACK --dry-run` shows them. For this stack they are:

```sh
podman build -f containers/spack.Containerfile -t localhost/spack-stacks/ubuntu-latest-gcc16-groups:spack \
  --build-arg BASE_IMAGE=docker.io/library/ubuntu:latest --build-arg SPACK_REF=v1.2.2 \
  --build-arg SPACK_PACKAGES_REF=v2026.10.1 --build-arg SPACK_TARGET=x86_64 .
podman build -f containers/env.Containerfile -t localhost/spack-stacks/ubuntu-latest-gcc16-groups:env \
  --build-arg BASE_IMAGE=localhost/spack-stacks/ubuntu-latest-gcc16-groups:spack \
  --build-arg ENV_DIR=environments/stack-demo-groups --build-arg DEVELOP_SPECS=stack-demo .
podman build -f containers/dev.Containerfile -t localhost/spack-stacks/ubuntu-latest-gcc16-groups:dev \
  --build-arg BASE_IMAGE=localhost/spack-stacks/ubuntu-latest-gcc16-groups:env .
podman build -f containers/app.Containerfile -t localhost/spack-stacks/ubuntu-latest-gcc16-groups:app \
  --build-arg BASE_IMAGE=localhost/spack-stacks/ubuntu-latest-gcc16-groups:env .
```

## Stacks

A stack is a small TOML file in [`stacks/`](stacks/). It names:
- the base image;
- the Spack and package-recipe versions;
- where the compiler comes from;
- the Spack environment;
- the package(s) under development.

| Stack | Base | Compiler | Status |
|---|---|---|---|
| `ubuntu-latest-gcc16-groups` | `ubuntu:latest` (26.04) | GCC 16.1.0, built by Spack in a spec group | Phase 1 |

Planned:
- the OS compiler, and a Spack-built compiler in its own layer;
- other bases (Rocky Linux, Spack's images);
- an MPICH variant;
- CI that pushes the images and a Spack binary cache to GHCR.

## Repository layout

```
stack                       driver: build / shell / test / lock / list (Python, stdlib only)
stacks/*.toml               stack definitions
containers/*.Containerfile  one file per layer
containers/config/          Spack configuration files used by the layers
containers/scripts/         helpers run during builds (and the in-container self-test)
environments/               Spack environments (spack.yaml)
spack-repo/                 Spack package repository with the stack-demo recipe
app/                        the software being developed (CMake)
docs/                       design notes and findings
tests/                      unit tests for the driver: python3 -m unittest discover -s tests
```

Builds keep a Spack build cache (sources and binaries) in a cache mount outside
the images. Rebuilding the env layer after a change installs the packages built
before from binaries, instead of compiling them again. A new recipes tag
(`packages_ref`) changes nearly every package hash, so it means a near-full
rebuild. The app layer never uses the cache: it always builds `stack-demo` from
your source.

See [`docs/findings.md`](docs/findings.md) for what we learned building this
(Spack 1.2.2 behaviour that matters for containers).
