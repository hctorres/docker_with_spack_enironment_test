# A stand-in for "the software I am developing": the top of the stack.
#
# Nothing here knows about Spack or containers. Inside the dev image every
# dependency is found through CMAKE_PREFIX_PATH / PATH (the environment view),
# and CC/CXX/FC already point at the compiler the dependencies were built with.
cmake_minimum_required(VERSION 3.20)
project(stack_demo LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Spack passes -DBUILD_TESTING=ON only when asked to run tests (--test).
option(BUILD_TESTING "Build the tests (needs GoogleTest)" ON)

find_package(MPI REQUIRED COMPONENTS C CXX)
find_package(AMReX REQUIRED)
find_package(HDF5 REQUIRED COMPONENTS C)

# The "science": explicit heat diffusion on a periodic AMReX MultiFab.
add_library(heat STATIC src/heat.cpp)
target_include_directories(heat PUBLIC src)
target_link_libraries(heat PUBLIC AMReX::amrex)

add_executable(stack_demo src/main.cpp)
target_link_libraries(stack_demo PRIVATE heat HDF5::HDF5 MPI::MPI_C MPI::MPI_CXX)

include(GNUInstallDirs)
install(TARGETS stack_demo RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})

if(BUILD_TESTING)
  find_package(GTest REQUIRED)
  enable_testing()

  add_executable(unit_tests tests/test_heat.cpp)
  target_link_libraries(unit_tests PRIVATE heat GTest::gtest)

  add_test(NAME unit_tests COMMAND unit_tests)
  add_test(NAME mpi_2_ranks
           COMMAND ${MPIEXEC_EXECUTABLE} ${MPIEXEC_NUMPROC_FLAG} 2 ${MPIEXEC_PREFLAGS}
                   $<TARGET_FILE:stack_demo> ${MPIEXEC_POSTFLAGS})
endif()
