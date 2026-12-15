"""Point fixed compiler names at the compiler that built the stack.

Run with Spack's Python, inside the environment:

    spack -e /opt/spack-environment python stack_compiler.py /opt/stack/compiler/bin

Code a developer compiles in the container must use the same compiler (and so
the same C++ standard library and Fortran module format) as the libraries it
links against. Instead of trusting PATH, ask the concretized environment which
compiler built its root packages. That works whether the compiler came from the
OS, from a Spack-built compiler layer, or from a `compiler` spec group in the
environment itself.

The script creates symlinks with fixed, generic names (cc, c++, f95) plus the
compiler's own names (gcc, g++, gfortran, gcov, ...). The image can then set
CC/CXX/FC and PATH once, statically, with ENV:

    PATH=/opt/stack/compiler/bin:$PATH  CC=.../cc  CXX=.../c++  FC=.../f95
"""

import argparse
import collections
import os

import spack.environment as ev

# language virtual -> (generic name, CompilerPackage property)
LANGUAGES = {"c": ("cc", "cc"), "cxx": ("c++", "cxx"), "fortran": ("f95", "fortran")}

# Tools that must match the compiler version (coverage, LTO archives).
COMPANIONS = ["cpp", "gcov", "gcov-dump", "gcov-tool", "gcc-ar", "gcc-nm", "gcc-ranlib", "lto-dump"]


def check_roots_installed(env):
    """Every root except the packages under development must be installed.

    A root that is not installed is silently left out of the view (and an
    uninstalled compiler leaves nothing to link to), so fail loudly instead.
    """
    develop = set(env.dev_specs)
    missing = [
        root.format("{name}@{version} /{hash:7}")
        for root in env.concrete_roots()
        if root.name not in develop and not root.installed
    ]
    if missing:
        raise SystemExit("stack_compiler.py: roots not installed: " + ", ".join(missing))


def compiler_of_roots(env):
    """Return the compiler node that built most of the environment's roots."""
    votes = collections.Counter()
    nodes = {}
    for root in env.concrete_roots():
        if any(root.package.provides(lang) for lang in LANGUAGES):
            continue  # a compiler itself, e.g. the `compiler` spec group
        for lang in LANGUAGES:
            for dep in root.dependencies(virtuals=[lang]):
                votes[dep.dag_hash()] += 1
                nodes[dep.dag_hash()] = dep
    if not votes:
        raise SystemExit("stack_compiler.py: no root in the environment uses a compiler")
    return nodes[votes.most_common(1)[0][0]]


def link(target, name, bindir, made):
    if not target or not os.path.exists(target):
        return
    path = os.path.join(bindir, name)
    if os.path.lexists(path):
        os.remove(path)
    os.symlink(target, path)
    made[name] = target


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bindir", help="directory to create the symlinks in")
    parser.add_argument("--info", help="TOML file to append [env] and [compiler] sections to")
    parser.add_argument("--env-source", default="", help="where the environment came from (recorded in --info)")
    args = parser.parse_args()

    env = ev.active_environment()
    if env is None:
        raise SystemExit("stack_compiler.py: run it in an environment (spack -e ENV python ...)")

    check_roots_installed(env)
    compiler = compiler_of_roots(env)
    if not (compiler.external or compiler.installed):
        raise SystemExit(f"stack_compiler.py: compiler {compiler.format('{name}@{version}')} is not installed")
    pkg = compiler.package
    os.makedirs(args.bindir, exist_ok=True)

    made = {}
    for lang, (generic, attribute) in LANGUAGES.items():
        path = getattr(pkg, attribute, None)
        if not path:
            print(f"warning: {compiler.name} has no {lang} compiler")
            continue
        link(path, generic, args.bindir, made)                      # cc, c++, f95
        link(path, os.path.basename(path), args.bindir, made)       # gcc, g++, gfortran
    if "cc" not in made:
        raise SystemExit(f"stack_compiler.py: no C compiler found for {compiler.format('{name}@{version}')}")
    compiler_dir = os.path.dirname(pkg.cc)
    for tool in COMPANIONS:
        link(os.path.join(compiler_dir, tool), tool, args.bindir, made)

    spec = compiler.format("{name}@{version}")
    origin = "external" if compiler.external else "built by Spack"
    print(f"Stack compiler: {spec} ({origin}, {compiler.prefix})")
    for name, target in made.items():
        print(f"  {os.path.join(args.bindir, name)} -> {target}")

    if args.info:
        roots = ", ".join(f'"{r.format("{name}@{version}")}"' for r in env.concrete_roots())
        installed = sum(1 for s in env.all_specs() if s.installed)
        with open(args.info, "a") as info:
            info.write(f'[env]\nsource = "{args.env_source}"\nroots = [{roots}]\ninstalled = {installed}\n\n')
            info.write(f'[compiler]\nspec = "{spec}"\norigin = "{origin}"\nprefix = "{compiler.prefix}"\n\n')


if __name__ == "__main__":
    main()
