# Findings: building development containers with Spack 1.2.2

This file records what we learned building the stacks, with the evidence for
each finding. It is input for the paper. Everything was checked against
Spack v1.2.2 (`3e19345b`) and spack-packages v2026.06.0 (`d4f7c711`), on
`ubuntu:latest` = Ubuntu 26.04.1 LTS (distro GCC 15.2.0, Python 3.14).

## Installing "everything except the package I develop"

A development image needs the dependencies of the package under development,
but not the package itself. Spack has `spack install --only dependencies` for
this. With a compiler built by a spec group, the obvious recipe fails in three
separate ways.

1. **A bare `--only dependencies` skips every root, including the compiler.**
   - With spec groups, the compiler (`gcc@16.1.0` in group `compiler`) is a
     root of the environment.
   - Spack 1.2.2's installer prunes *all* requested roots from the build graph
     when `--only dependencies` is given
     (`lib/spack/spack/new_installer.py`: `if not install_package:
     self.pruned.update(...)`). It then rewires each root's dependents to the
     root's own dependencies.
   - Fake installs therefore "succeed" without ever building the compiler. A
     real build would fail compiling the first package that needs it.
   - *Fix:* name the develop spec: `spack install --only dependencies stack-demo`.
2. **With a binary mirror configured, build-only dependencies are skipped
   whenever packages come from the cache.**
   - Build dependencies are added to the graph only after a cache miss.
   - Probe with an empty mirror and `--fake`:
     - 30 of 87 specs installed;
     - neither `gcc@16.1.0` nor `cmake` among them;
     - the image's contents would depend on how warm the cache was.
   - *Fix:* `--include-build-deps`: 86 of 87 installed (everything except
     `stack-demo`) whatever the cache holds.
   - `containers/scripts/stack_compiler.py` now fails the build if any root
     other than the develop specs is missing.
3. **`--test root` means every root of the environment.**
   - `spack/cmd/install.py` computes `tests = [s.name for s in env.user_specs]`.
     That list includes the compiler group's `gcc`, so its test dependencies
     (DejaGnu, ...) are concretized in and its test suite would run.
   - *Fix:* GoogleTest is a `("build", "link")` dependency of `stack-demo`
     rather than `type="test"`. The environment is concretized and installed
     without `--test`.

## Views, garbage collection and what a developer sees

4. **Views contain link and run dependencies only.**
   - In 1.2.2, `link: all` (the default) traverses `LINK | RUN`
     (`ViewDescriptor.specs_for_view`), so build tools such as CMake are never
     in `/opt/view` unless they are roots.
   - The environment lists `cmake` as a root of the `apps` group. With
     `unify: true` it is the same node as `stack-demo`'s build dependency.
   - The compiler is not in the view. `stack_compiler.py` links `cc`, `c++`,
     `f95` (and `gcc`, `g++`, `gfortran`, `gcov`, ...) in
     `/opt/stack/compiler/bin`, choosing the compiler that built the
     environment's roots.
5. **`spack gc` would delete the whole stack.**
   - In an environment, gc keeps only what is reachable through link/run edges
     from roots that are installed *explicitly*.
   - After `--only dependencies` nothing is explicit, and a dry run lists 76
     packages to uninstall.
   - So dev images skip the `spack gc` step that `spack containerize` uses.
   - Developers should not run it in the container either (Phase 2 may mark
     the roots explicit).
6. **Spec groups for the compiler** (concretization probes, Phase 0):
   - `override: require: [gcc@X]` on `c`/`cxx`/`fortran` in the apps group is
     unsatisfiable.
   - `%gcc@X` on the roots works.
   - Without `concretizer: compiler_mixing: false`, apps reuse libraries built
     by the distro compiler for the compiler group (zlib-ng, zstd).
   - The groups share 27 package names (each built with a different compiler),
     so the view must be restricted to `group: apps`.
   - Result for Phase 1:
     - 87 nodes: 46 built with gcc@16.1.0, 31 with the distro's gcc@15.2.0
       (GCC's own dependencies), 10 without a compiler;
     - concretization takes about 24 s.
7. **A Spack-built GCC adds its own RPATH.**
   - The gcc recipe writes a `specs` file that passes `-rpath <prefix>/lib64`
     to every link.
   - So programs built *outside* Spack with it (the plain CMake path) load
     GCC 16's `libstdc++`, not the distro's older one.
   - The self-test checks this with `ldd`.

## Shell support, users and images

8. **No activation needed.** With `bin/` on `PATH` and `SPACK_ENV` set,
   `spack` works in any process without `setup-env.sh`.
   - Only `spack env activate`/`load` need shell support. An interactive-only
     profile hook provides it.
   - The view's variables are static `ENV`. So `podman run`, `podman exec`, CI
     and VS Code all see the same environment, with no entrypoint script.
9. **Spack's official images interpret `CMD` as a Spack command**
   (`podman run spack/ubuntu-noble:1.2.2 bash` gives "bash is not a recognized
   Spack command"). The spack layer resets `ENTRYPOINT []` so any base behaves
   the same.
10. **Spack as an unprivileged user.**
    - The image's `dev` account (UID 1000) owns `/opt/spack`, `/opt/software`,
      `/opt/views` and the environment, so neither the build nor the developer
      needs root, and no multi-GB `chown` layer is needed.
    - Rootless Podman maps the host user onto UID 1000 with
      `--userns=keep-id:uid=1000,gid=1000`.
    - Buildah and BuildKit expand build ARGs in `COPY --chown` and in
      cache-mount `uid=`/`gid=`.
11. **Pinning the package recipes.** A site-scope `repos.yaml` entry with
    `destination: /opt/spack-packages`, plus `spack repo update --tag
    v2026.06.0`, pins the recipes. Precedence is commit > tag > branch, so the
    tag wins over the default `releases/v2026.06` branch.
12. **Parallel package builds.**
    - `config:concurrent_packages` defaults to 1.
    - The 1.2.2 installer shares one jobserver across packages, so
      `--concurrent-packages 4` adds no oversubscription beyond `-j`.

## Measurements

| Step (cold, 16-core workstation, Podman 6.2) | Time | Image size |
|---|---|---|
| spack layer (apt, Spack clone, recipes, bootstrap) | 2 min 36 s | 842 MB |
| env layer (GCC 16 + 86 packages from source) | *pending* | *pending* |
