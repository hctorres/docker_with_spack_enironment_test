#!/bin/bash
set -e
set -x

echo "### Starting Spack Environment Setup ###"

# Check the machine dependent environment stuff that we expect to be set above.
if [[ -z "${COMPILER_SPEC:-}" ]]; then
    echo "Error: COMPILER_SPEC environment variable is not set or is empty." >&2
    exit 1
fi

if [[ -z "${MPI_SPEC:-}" ]]; then
    echo "Error: MPI_SPEC environment variable is not set or is empty." >&2
    exit 1
fi


###############################################################################
# Spack Environment Setup
###############################################################################

# Name the Spack environment based on the compiler and mpi specs... but remove the special characters (@ and .) that are not allowed in spack environment names.
spack_environment_name="my_environment"

spack_environment_config_file="spack.yaml"
if [[ ! -f "$spack_environment_config_file" ]]; then
    echo "Error: spack_environment_config_file does not point to a valid file. It should point to the spack.yaml file to use for this build." >&2
    exit 1
fi

spack env create "$spack_environment_name" "$spack_environment_config_file"

spack env activate $spack_environment_name 

spack config add packages:mpi:require:${MPI_SPEC}

spack config add packages:all:prefer:[\"%c=${COMPILER_SPEC}\"]
spack config add packages:all:prefer:[\"%cxx=${COMPILER_SPEC}\"]
spack config add packages:all:prefer:[\"%fortran=${COMPILER_SPEC}\"]

spack install

export SPACK_ENVIRONMENT_NAME=${spack_environment_name}

###############################################################################
# Error Checking Post-requirements
###############################################################################

if [[ -z "${SPACK_ENVIRONMENT_NAME:-}" ]]; then
  echo "Error: SPACK_ENVIRONMENT_NAME is not set." >&2
  exit 1
fi