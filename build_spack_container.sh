#!/bin/bash
set -e

#################################################################################
# Install Spack
#################################################################################
base_image="ubuntu:latest"
#IMAGE="ghcr.io/hctorres/docker_with_spack_enironment_test/spack-ci:latest"
spack_image="${base_image%%:*}-spack:latest"
#docker build --file Dockerfile.spack --tag $spack_image --build-arg BASE_IMAGE=$base_image . 
docker buildx build --platform linux/amd64 --file Dockerfile.spack --tag $spack_image --build-arg BASE_IMAGE=$base_image . 

#################################################################################
# Install Compiler with Spack
#################################################################################
#compiler_package_name="gcc"
#compiler_version="12.3.0"

compiler_package_name="llvm"

if [ -n "$compiler_version" ]; then
    compiler_spec="$compiler_package_name@$compiler_version"
    spack_compiler_image="${spack_image%%:*}-$compiler_package_name-$compiler_version:latest"
else
    compiler_spec="$compiler_package_name"
    spack_compiler_image="${spack_image%%:*}-$compiler_package_name:latest"
fi
#docker build --file Dockerfile.spack_compiler --tag $spack_compiler_image --build-arg BASE_IMAGE=$spack_image --build-arg COMPILER_SPEC=$compiler_spec . 
docker buildx build --platform linux/amd64 --file Dockerfile.spack_compiler --tag $spack_compiler_image --build-arg BASE_IMAGE=$spack_image --build-arg COMPILER_SPEC=$compiler_spec .

#################################################################################
# Install Spack Environment
#################################################################################
mpi_package_name="openmpi"
#mpi_version="4.1.5"
if [ -n "$mpi_version" ]; then
    mpi_spec="$mpi_package_name@$mpi_version"
    spack_environment_image="${spack_compiler_image%%:*}-$mpi_package_name-$mpi_version:latest"
else
    mpi_spec="$mpi_package_name"
    spack_environment_image="${spack_compiler_image%%:*}-$mpi_package_name:latest"
fi
environment_name="my_environment"
#docker build --file Dockerfile.spack_environment --tag $spack_environment_image --build-arg BASE_IMAGE=$spack_compiler_image --build-arg MPI_SPEC=$mpi_spec --build-arg SPACK_ENVIRONMENT_NAME=$environment_name .
#docker build --no-cache --file Dockerfile.spack_environment --tag $spack_environment_image --build-arg BASE_IMAGE=$spack_compiler_image --build-arg MPI_SPEC=$mpi_spec --build-arg SPACK_ENVIRONMENT_NAME=$environment_name .
docker buildx build --platform linux/amd64 --no-cache --file Dockerfile.spack_environment --tag $spack_environment_image --build-arg BASE_IMAGE=$spack_compiler_image --build-arg MPI_SPEC=$mpi_spec --build-arg SPACK_ENVIRONMENT_NAME=$environment_name .

echo "### Done!"
echo "Built images:"
docker images | grep "spack"

remote_image="hctorres/turbo-containers:ubuntu-spack-$compiler_package_name-$mpi_package_name"
docker tag $spack_environment_image $remote_image
docker push $remote_image

# Uncomment below to push; requires GH_TOKEN as above
# echo "$GH_TOKEN" | docker login ghcr.io -u hctorres --password-stdin
# docker push $IMAGE