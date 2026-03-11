#!/bin/bash
set -e

base_image="ubuntu:latest"

#IMAGE="ghcr.io/hctorres/docker_with_spack_enironment_test/spack-ci:latest"
spack_base_image="ubuntu-latest-spack:latest"
docker build --file Dockerfile.spack --tag $spack_base_image --build-arg BASE_IMAGE=$base_image . 

#compiler_package_name="gcc"
#compiler_version="12.3.0"

compiler_package_name="llvm"

if [ -n "$compiler_version" ]; then
    COMPILER_SPEC="$compiler_package_name@$compiler_version"
    SPACK_COMPILER_IMAGE="ubuntu-latest-spack-$compiler_package_name-$compiler_version:latest"
else
    COMPILER_SPEC="$compiler_package_name"
    SPACK_COMPILER_IMAGE="ubuntu-latest-spack-$compiler_package_name:latest"
fi
docker build --file Dockerfile.spack_compiler --tag $SPACK_COMPILER_IMAGE --build-arg BASE_IMAGE=$spack_base_image --build-arg COMPILER_SPEC=$COMPILER_SPEC . 

echo "### Done!"
echo "Built images:"
docker images | grep "spack"

# Uncomment below to push; requires GH_TOKEN as above
# echo "$GH_TOKEN" | docker login ghcr.io -u hctorres --password-stdin
# docker push $IMAGE