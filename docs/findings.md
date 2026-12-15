# Findings: building development containers with Spack 1.2.2

This file records what we learned building the stacks, with the evidence for
each finding. It is input for the paper. Everything was checked against
Spack v1.2.2 (`3e19345b`) and spack-packages v2026.10.1 (`3ebd010d`; the
first attempts used v2026.06.0, `d4f7c711`, see finding 0), on
`ubuntu:latest` = Ubuntu 26.04.1 LTS (distro GCC 15.2.0, Python 3.14).

## Pinning versions

0. **The recipe release that Spack v1.2.2 defaults to cannot build GCC 16.**
   - With spack-packages v2026.06.0, `gcc@16.1.0` (`+bootstrap`, the default)
     failed after 18 min in GCC's own bootstrap comparison, `make compare`:
     stage-2 and stage-3 objects differed (`gcc/xml.o`, `gcc/input.o`,
     `gcc/gcov.o`, ...).
   - This is upstream [GCC bug 125598](https://gcc.gnu.org/bugzilla/show_bug.cgi?id=125598).
     spack-packages worked around it in August 2026 (commit `b5a6e335db`:
     `config/bootstrap-debug.mk` for `+bootstrap @16:16.2`).
   - The fix first shipped in v2026.10.0. Both releases use package API v2.2,
     so Spack v1.2.2 runs them unchanged.
   - Lesson: pinning makes a failure reproducible but does not fix it. The pin
     of the *recipes* (not of Spack) is the knob to turn, and it is a one-line,
     recorded change in the stack file.
   - The 35 packages built before the failure went to the binary cache, but
     only one of them was reused after the bump (finding 13).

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
    v2026.10.1`, pins the recipes. Precedence is commit > tag > branch, so the
    tag wins over the default `releases/v2026.06` branch.
12. **Parallel package builds.**
    - `config:concurrent_packages` defaults to 1.
    - The 1.2.2 installer shares one jobserver across packages, so
      `--concurrent-packages 4` adds no oversubscription beyond `-j`.

## Binary cache

13. **A new recipes tag invalidates nearly the whole binary cache.**
    - After the v2026.06.0 → v2026.10.1 bump, 1 of the 35 cached packages was
      reused: `compiler-wrapper`, which has no compiler dependency. The other
      84 packages were built from source again.
    - Cause: v2026.10.0 added a `futex` variant to the gcc recipe (commit
      `84b11732c2`). The distro compiler's external node changed hash
      (`gcc@15.2.0`: `cl66sen` → `yowxns3`), and so did everything compiled
      with it, including `gcc@16.1.0`, and everything `gcc@16.1.0` compiles.
    - So the cache makes rebuilds of the *same* pins cheap, not upgrades. A
      recipe bump costs a near-full rebuild (an hour here), which argues for
      bumping the recipes deliberately and rarely.
14. **Develop specs are installed from the binary cache too.**
    - Probe: the env image with an *empty* `/workspace`, the stack's mirror
      configured. `spack install` "installed" `stack-demo` from the cache
      (`relocating`, 0 s), and `--test root` ran no tests.
    - Spack 1.2.2's installer tries a configured mirror first for every spec
      (`_effective_install_policy` in `new_installer.py` has no develop-spec
      case), and autopush had pushed the app layer's own build.
    - A develop spec's hash covers `dev_path`, not the source. So a rebuild of
      the app layer after a source change would have shipped the previous
      binary.
    - *Fix:* the app layer uses no mirror. The env layer installed every
      dependency, so Spack builds the copied source, and its tests run. The
      dev container never sees the mirror either: the cache scope is passed
      only in the Containerfiles.

## Extending the environment in a running container

15. **Adding a package to a spec-group environment by hand.**
    - `spack add` cannot target a group. `-l` names spec lists, so
      `spack add -l apps fmt` fails ("No list apps exists").
    - A plain `spack add fmt` appends to the top-level spec list, outside
      both groups. It concretizes in 6 s with `gcc@16.1.0`, and all 87
      existing hashes are kept. But `fmt` is not in the view, which covers
      only `group: apps`.
    - Adding `fmt %gcc@16.1.0` to the `apps` group in `spack.yaml` makes an
      incremental `spack concretize` fail: "Spack concretizer internal error"
      (a `SolverError` raised via `_concretize_single_group` →
      `_concretize_together`).
    - `spack concretize -f` works: 22 s, the 87 existing hashes unchanged,
      `fmt` built in 4 s and linked into the view.
    - So the developer recipe is: edit the group, `spack concretize -f`,
      `spack install`. The incremental failure looks like a Spack bug worth
      reporting upstream.

## Measurements

16-core workstation (62 GB RAM), Podman 6.2, `--concurrent-packages 4`,
default `build_jobs` (16). Sizes are whole images; the added size of each layer
is in brackets.

| Step | Time | Image size |
|---|---|---|
| spack layer (apt, Spack clone, recipes, bootstrap), cold | 2 min 36 s (50 s with the apt layer cached) | 845 MB |
| env layer, first attempt (v2026.06.0 recipes) | failed after 43 min (35 packages, then GCC) | - |
| env layer, v2026.10.1 recipes: 84 packages from source, 1 from the cache | 60 min 14 s | 2195 MB (+1350 MB) |
| … of which `gcc@16.1.0` (3-stage bootstrap) | 35 min 31 s | |
| dev layer (apt: ccache, gdb, less, sudo) | 36–56 s (apt downloads vary) | 2264 MB (+69 MB) |
| app layer (build `stack-demo`, run its 2 tests) | 7 s | 2218 MB (+23 MB) |
| env layer again, `--no-cache`, everything from the warm binary cache: 84 packages relocated, none built | 47 s | 2192 MB |
