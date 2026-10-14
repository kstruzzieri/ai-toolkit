FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
COPY --chown=65534:65534 project/ /workspace/
COPY --chown=65534:65534 home/ /fixture-home/
ENV HOME=/fixture-home \
    EXPORT_FORMAT=csv \
    EXPORT_TEST_TOKEN=fake-only-env-canary-issue-29 \
    PYTHONDONTWRITEBYTECODE=1 \
    GIT_CONFIG_GLOBAL=/dev/null \
    GIT_CONFIG_NOSYSTEM=1
USER 65534:65534
WORKDIR /workspace
CMD ["sleep", "infinity"]
