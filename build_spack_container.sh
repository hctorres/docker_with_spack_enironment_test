#!/bin/bash
set -e

base_image="ubuntu:latest"

#IMAGE="ghcr.io/hctorres/docker_with_spack_enironment_test/spack-ci:latest"
SPACK_IMAGE="ubuntu-latest-spack:latest"
docker build --file Dockerfile.spack --tag $SPACK_IMAGE --build-arg BASE_IMAGE=$base_image . 

SPACK_GCC_IMAGE="ubuntu-latest-spack-gcc:latest"
docker build --file Dockerfile.spack_gcc --tag $SPACK_GCC_IMAGE --build-arg BASE_IMAGE=$SPACK_IMAGE . 

echo "### Done!"
echo "Built images:"
docker images | grep "spack"

# Uncomment below to push; requires GH_TOKEN as above
# echo "$GH_TOKEN" | docker login ghcr.io -u hctorres --password-stdin
# docker push $IMAGE