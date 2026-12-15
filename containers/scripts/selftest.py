#!/usr/bin/env python3
"""Checks run inside a dev image (by `./stack test`, or by hand):

    podman run --rm --userns=keep-id:uid=1000,gid=1000 --security-opt label=disable \
        -v "$PWD":/src:ro IMAGE:dev \
        python3 /src/containers/scripts/selftest.py

1. environment: everything works without an entrypoint or sourcing anything,
   and CC/CXX/FC are the compiler that built the stack.
2. cmake: the turnkey path; configure, build and test app/ with plain CMake.
3. spack: the Spack path; `spack install` builds the package from /workspace,
   its develop path, with exactly the stack's dependencies.

The repository is mounted read-only at /src; app/ is copied to /workspace, so
nothing is written to the host checkout. Runs on the distro's python3.
"""

import os
import re
import shutil
import subprocess
import sys

SRC = "/src"
WORKSPACE = "/workspace"
CMAKE_BUILD = "/tmp/build-cmake"
failures = []


def sh(cmd, cwd=None):
    """Run a command, echo it and its output, and return the output."""
    print("+ " + cmd, flush=True)
    result = subprocess.run(cmd, shell=True, cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, universal_newlines=True)
    print(result.stdout, end="", flush=True)
    if result.returncode != 0:
        raise AssertionError("exit code {} from: {}".format(result.returncode, cmd))
    return result.stdout


def expect(condition, message):
    if not condition:
        raise AssertionError(message)
    print("ok: " + message, flush=True)


def stack_info(section, key):
    """Read one value from /opt/stack/info (TOML written by the image layers)."""
    current = None
    with open("/opt/stack/info") as f:
        for line in f:
            line = line.strip()
            if line.startswith("["):
                current = line.strip("[]")
            elif current == section and line.startswith(key + " ="):
                return line.split("=", 1)[1].strip().strip('"')
    return None


def check_environment():
    expect(os.environ.get("SPACK_ENV") == "/opt/spack-environment", "SPACK_ENV is the stack's environment")
    compiler = stack_info("compiler", "spec")  # e.g. gcc@16.1.0
    version = compiler.split("@", 1)[1]
    for var in ("CC", "CXX", "FC"):
        out = sh('"${}" --version'.format(var)).splitlines()[0]
        expect(version in out, "${} is {} ({})".format(var, compiler, os.environ[var]))
    expect(shutil.which("gcc") == "/opt/stack/compiler/bin/gcc", "plain `gcc` is the stack compiler")
    for tool in ("cmake", "mpicc", "mpiexec"):
        expect((shutil.which(tool) or "").startswith("/opt/view/bin/"), tool + " comes from the view")
    spack_version = sh("spack --version")
    ref = stack_info("spack", "spack_ref").lstrip("v")
    expect(spack_version.startswith(ref), "spack {} on PATH".format(ref))
    expect(os.environ.get("SPACK_PYTHON") and spack_python_in_use(), "spack runs on $SPACK_PYTHON")
    out = sh("bash -ic 'type -t spack; spack env status' 2>/dev/null")
    expect("function" in out and "/opt/spack-environment" in out,
           "interactive shells get Spack's shell support (spack env status)")


def spack_python_in_use():
    out = sh("spack python -c 'import sys; print(sys.executable)'").strip()
    return os.path.realpath(out) == os.path.realpath(os.environ["SPACK_PYTHON"])


def check_cmake_path():
    shutil.rmtree(CMAKE_BUILD, ignore_errors=True)
    sh("cmake -S {}/app -B {} -DCMAKE_BUILD_TYPE=Release".format(WORKSPACE, CMAKE_BUILD))
    sh("cmake --build {} --parallel".format(CMAKE_BUILD))
    sh("ctest --test-dir {} --output-on-failure".format(CMAKE_BUILD))
    expect(os.path.exists(os.path.join(CMAKE_BUILD, "heat_history.h5")), "the MPI run wrote heat_history.h5")
    libstdcxx = re.search(r"libstdc\+\+\.so\.6 => (\S+)", sh("ldd {}/stack_demo".format(CMAKE_BUILD)))
    expect(libstdcxx and not libstdcxx.group(1).startswith(("/usr/lib", "/lib")),
           "stack_demo uses the stack compiler's libstdc++, not the distro's ({})".format(
               libstdcxx.group(1) if libstdcxx else "not linked"))


def check_spack_path():
    sh("spack install --test root")
    sh("spack find -v stack-demo")
    out = sh("mpiexec -n 2 stack_demo", cwd="/tmp")
    expect("[conserved]" in out, "the Spack-built stack_demo runs on 2 ranks")


def main():
    if os.path.isdir(os.path.join(SRC, "app")):
        shutil.rmtree(os.path.join(WORKSPACE, "app"), ignore_errors=True)
        shutil.copytree(os.path.join(SRC, "app"), os.path.join(WORKSPACE, "app"))
    for name, check in (("environment", check_environment),
                        ("cmake", check_cmake_path),
                        ("spack", check_spack_path)):
        print("\n=== selftest: " + name, flush=True)
        try:
            check()
        except AssertionError as err:
            print("FAILED: {}".format(err), flush=True)
            failures.append(name)
    print("\n=== selftest: " + ("FAILED: " + ", ".join(failures) if failures else "all passed"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
