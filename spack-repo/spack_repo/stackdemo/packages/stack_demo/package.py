# The recipe for "the software I am developing", the top of the container stack.
#
# Scaffolded with `spack create --template cmake --name stack-demo --namespace
# stackdemo` (Spack v1.2.2) and then edited. This file is the single place that
# lists what the software needs: the dev image installs exactly these
# dependencies (`spack install --only dependencies`), and the app image builds
# the package itself.

from spack_repo.builtin.build_systems.cmake import CMakePackage

from spack.package import *


class StackDemo(CMakePackage):
    """Toy heat-diffusion code on AMReX, MPI and HDF5, used to demonstrate
    layered, Spack-built development containers."""

    homepage = "https://github.com/hctorres/docker_with_spack_enironment_test"
    git = "https://github.com/hctorres/docker_with_spack_enironment_test.git"

    version("main", branch="main")

    # The CMake project lives in app/ of this repository.
    root_cmakelists_dir = "app"

    depends_on("c", type="build")
    depends_on("cxx", type="build")
    depends_on("cmake@3.20:", type="build")

    depends_on("mpi")
    depends_on("amrex +mpi dimensions=3")
    depends_on("hdf5 +mpi")

    # The unit tests link GoogleTest. It is a build/link dependency rather than
    # type="test" on purpose: developers always build the tests, and `--test root`
    # would also apply to the environment's other roots (e.g. run GCC's test suite).
    depends_on("googletest", type=("build", "link"))

    def cmake_args(self):
        return [self.define("BUILD_TESTING", self.run_tests)]
