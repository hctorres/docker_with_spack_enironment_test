FROM ubuntu:latest

RUN apt-get update && \
    apt-get install -y file bzip2 ca-certificates g++ gcc gfortran git gzip lsb-release patch python3 tar unzip xz-utils zstd \
    && rm -rf /var/lib/apt/lists/*

ENV SPACK_ROOT=/opt/spack
RUN git clone --depth=1 https://github.com/spack/spack.git ${SPACK_ROOT}

RUN . ${SPACK_ROOT}/share/spack/setup-env.sh && \
    spack install zlib

RUN rm -rf ${SPACK_ROOT}/var/spack/cache
RUN . ${SPACK_ROOT}/share/spack/setup-env.sh && \
    spack load zlib