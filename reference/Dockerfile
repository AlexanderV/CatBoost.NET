# CatBoost reference build (CPU only, Linux x64). See reference/README.md.

# ---- toolchain: pinned base image, pinned apt snapshot, pinned Conan ----
FROM ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b AS toolchain

# Keep in sync with the FROM line above; the image reports this value.
ENV REFERENCE_BASE_IMAGE=ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b \
    REFERENCE_APT_SNAPSHOT=20261130T000000Z \
    REFERENCE_CONAN_VERSION=2.35.0 \
    REFERENCE_HOME=/opt/catboost-reference \
    CONAN_HOME=/opt/catboost-reference/conan2

# The base image has no CA certificates yet, so TLS verification is off only to
# fetch them; apt still verifies the archive signatures.
RUN sed -i -E "s#^URIs: .*#URIs: https://snapshot.ubuntu.com/ubuntu/${REFERENCE_APT_SNAPSHOT}/#" /etc/apt/sources.list.d/ubuntu.sources \
 && apt-get -o Acquire::https::Verify-Peer=false -o Acquire::https::Verify-Host=false update \
 && DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::https::Verify-Peer=false -o Acquire::https::Verify-Host=false \
      install -y --no-install-recommends ca-certificates \
 && apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      binutils clang-18 cmake git libc6-dev libstdc++-13-dev lld-18 llvm-18 make ninja-build perl \
      pkg-config python3 python3-venv \
 && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /opt/conan-venv \
 && /opt/conan-venv/bin/pip install --no-cache-dir "conan==${REFERENCE_CONAN_VERSION}" \
 && ln -s /opt/conan-venv/bin/conan /usr/local/bin/conan

COPY --chmod=0755 image/check-sha.sh image/measure.sh ${REFERENCE_HOME}/

# ---- source: upstream checkout, verified against the pinned commit ----
FROM toolchain AS source

# CATBOOST_REF only selects what is fetched. The expected commit is not a build
# argument: any other commit fails the build before compilation.
ARG CATBOOST_REF=b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084
ENV CATBOOST_TAG=v1.2.10 \
    CATBOOST_SHA=b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084

RUN git init -q "${REFERENCE_HOME}/src" \
 && cd "${REFERENCE_HOME}/src" \
 && git remote add origin https://github.com/catboost/catboost.git \
 && git fetch -q --depth 1 origin "${CATBOOST_REF}" \
 && git checkout -q --detach FETCH_HEAD \
 && "${REFERENCE_HOME}/check-sha.sh" source "${CATBOOST_SHA}" "$(git rev-parse HEAD)" \
 && test -f LICENSE

# ---- build: configure (Conan dependencies) and compile the CLI ----
FROM source AS build

COPY conan.profile conan.lock ${REFERENCE_HOME}/conan/

# The same arguments upstream build/build_native.py passes for `--targets catboost`
# without CUDA, with the upstream clang 18 toolchain and the pinned Conan inputs.
RUN "${REFERENCE_HOME}/measure.sh" configure "${REFERENCE_HOME}/metrics" \
      cmake -S "${REFERENCE_HOME}/src" -B "${REFERENCE_HOME}/build" -G Ninja \
        -DCMAKE_BUILD_TYPE=Release \
        "-DCMAKE_TOOLCHAIN_FILE=${REFERENCE_HOME}/src/ci/toolchains/clangs.toolchain" \
        "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=${REFERENCE_HOME}/src/cmake/conan_provider.cmake" \
        -DCMAKE_POSITION_INDEPENDENT_CODE=On \
        -DCATBOOST_COMPONENTS=app \
        -DHAVE_CUDA=no \
        "-DCONAN_HOST_PROFILE=${REFERENCE_HOME}/conan/conan.profile" \
        "-DCONAN_BUILD_PROFILE=${REFERENCE_HOME}/conan/conan.profile" \
        "-DCONAN_INSTALL_ARGS=--build=missing;--lockfile=${REFERENCE_HOME}/conan/conan.lock" \
 && conan cache clean '*' --source --build --download --temp

# Number of parallel compile jobs.
ARG JOBS=4
RUN "${REFERENCE_HOME}/measure.sh" compile "${REFERENCE_HOME}/metrics" \
      ninja -C "${REFERENCE_HOME}/build" -j "${JOBS}" catboost \
 && echo "${JOBS}" > "${REFERENCE_HOME}/metrics/jobs" \
 && ln -s "${REFERENCE_HOME}/build/catboost/app/catboost" /usr/local/bin/catboost

# A build without VCS data silently reports an all-zero commit; reject it.
RUN "${REFERENCE_HOME}/check-sha.sh" binary "${CATBOOST_SHA}" \
      "$(catboost --version | sed -n -E 's/^[[:space:]]*Commit: ([0-9a-f]+).*/\1/p')"

# Thread count of reference runs; the CLI is always given -T explicitly.
ENV CATBOOST_REFERENCE_THREADS=1

COPY --chmod=0755 image/describe.sh image/entrypoint.sh ${REFERENCE_HOME}/

LABEL org.opencontainers.image.source="https://github.com/AlexanderV/CatBoost.NET" \
      org.opencontainers.image.description="CatBoost reference build (CPU only) for CatBoost.NET conformance" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.version="1.2.10" \
      org.opencontainers.image.revision="b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084"

WORKDIR /work
ENTRYPOINT ["/opt/catboost-reference/entrypoint.sh"]
CMD ["bash"]
