# The toolchain every job runs in: GnuCOBOL 3.2 and gcobol 16.2 from Ubuntu
# 26.10, plus what projects' own builds and Daniel's compilers need.
#   docker build -t cobol-in-the-wild docker
#   docker run --rm -v $PWD:/w -w /w cobol-in-the-wild python3 harness/wild.py run cobolcraft gcobol-16
FROM ubuntu:26.10
COPY apt-packages.txt /tmp/
RUN apt-get update && DEBIAN_FRONTEND=noninteractive xargs -a /tmp/apt-packages.txt \
      apt-get install -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
RUN curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal
ENV PATH=/root/.cargo/bin:$PATH
