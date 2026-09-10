FROM debian:bookworm-slim
RUN useradd --create-home benchmark \
    && mkdir -p /workspace /workspace-two \
    && chown benchmark:benchmark /workspace /workspace-two
USER benchmark
WORKDIR /workspace
CMD ["sleep", "infinity"]
