FROM ubuntu:latest

RUN apt-get update && apt-get install -y \
    curl git python3 python3-pip make gcc g++ \
    && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/spack/spack.git /opt/spack
ENV SPACK_ROOT=/opt/spack
ENV PATH=/opt/spack/bin:$PATH

RUN . /opt/spack/share/spack/setup-env.sh && \
    spack install hdf5 fftw

RUN rm -rf /opt/spack/var/spack/cache