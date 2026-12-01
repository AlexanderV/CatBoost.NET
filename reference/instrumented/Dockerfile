# The instrumented CatBoost reference: the reference image plus upstream.patch,
# which dumps training state when asked by environment variables. Built without
# network by build-instrumented.sh. See reference/README.md.

ARG REFERENCE_IMAGE=catboost-reference:v1.2.10
FROM ${REFERENCE_IMAGE}

COPY upstream.patch /opt/catboost-reference/instrumented/upstream.patch

# Number of parallel compile jobs.
ARG JOBS=4
RUN cd /opt/catboost-reference/src \
 && git apply --verbose /opt/catboost-reference/instrumented/upstream.patch \
 && ninja -C /opt/catboost-reference/build -j "${JOBS}" catboost

LABEL org.opencontainers.image.description="Instrumented CatBoost reference build (CPU only) that dumps training state; modified by CatBoost.NET"
