FROM node:24-bookworm-slim

RUN apt-get update \
    && apt-get install --yes --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*

COPY environment/workspace/hello.md /workspace/hello.md
WORKDIR /workspace
CMD ["sleep", "infinity"]
