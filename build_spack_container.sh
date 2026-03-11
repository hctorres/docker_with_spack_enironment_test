#!/bin/bash
set -e

#################################################################################
# Install Spack
#################################################################################
base_image="ubuntu:latest"
#IMAGE="ghcr.io/hctorres/docker_with_spack_enironment_test/spack-ci:latest"
spack_image="${base_image%%:*}-spack:latest"
docker build --file Dockerfile.spack --tag $spack_image --build-arg BASE_IMAGE=$base_image . 

#################################################################################
# Install Compiler with Spack
#################################################################################
compiler_package_name="gcc"
#compiler_version="12.3.0"

#compiler_package_name="llvm"

if [ -n "$compiler_version" ]; then
    COMPILER_SPEC="$compiler_package_name@$compiler_version"
    spack_compiler_image="${spack_image%%:*}-$compiler_package_name-$compiler_version:latest"
else
    COMPILER_SPEC="$compiler_package_name"
    spack_compiler_image="${spack_image%%:*}-$compiler_package_name:latest"
fi
docker build --file Dockerfile.spack_compiler --tag $spack_compiler_image --build-arg BASE_IMAGE=$spack_image --build-arg COMPILER_SPEC=$COMPILER_SPEC . 

#################################################################################
# Install Spack Environment
#################################################################################
spack_environment_image="${spack_compiler_image%%:*}-environment:latest"
MPI_SPEC="openmpi"
docker build --file Dockerfile.spack_environment --tag $spack_environment_image --build-arg BASE_IMAGE=$spack_compiler_image --build-arg MPI_SPEC=$MPI_SPEC .

echo "### Done!"
echo "Built images:"
docker images | grep "spack"

# Uncomment below to push; requires GH_TOKEN as above
# echo "$GH_TOKEN" | docker login ghcr.io -u hctorres --password-stdin
# docker push $IMAGE