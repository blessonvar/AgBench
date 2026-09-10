FROM node:24-trixie-slim AS builder
WORKDIR /build
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
RUN npm install --global "$(node -p 'require("./package.json").packageManager')" \
    && apt-get update && apt-get install -y --no-install-recommends ripgrep fd-find \
    && rm -rf /var/lib/apt/lists/*
COPY agents/sc/mcp ./agents/sc/mcp
RUN pnpm install --frozen-lockfile --filter @agbench/architecture-sc-mcp \
    && node agents/sc/mcp/package-bundle.mjs /opt/agbench/mcp
RUN mkdir -p /opt/agbench/mcp/bin /opt/agbench/mcp/libexec /opt/agbench/mcp/lib \
    && cp /usr/local/bin/node /opt/agbench/mcp/libexec/node \
    && cp /usr/bin/rg /opt/agbench/mcp/libexec/rg \
    && cp /usr/bin/fdfind /opt/agbench/mcp/libexec/fd \
    && ldd /usr/local/bin/node /usr/bin/rg /usr/bin/fdfind \
       | awk '/=> \/.* \(/ {print $3} /^[[:space:]]*\/.* \(/ {print $1}' \
       | sort -u | xargs -I '{}' cp -L '{}' /opt/agbench/mcp/lib/ \
    && cp -L "$(ldd /usr/local/bin/node | awk '/ld-linux/ {print $1}')" /opt/agbench/mcp/lib/ld.so \
    && for name in node rg fd; do \
         cp agents/sc/mcp/run-tool.sh /opt/agbench/mcp/bin/$name; \
       done \
    && cp agents/sc/mcp/serve.sh /opt/agbench/mcp/bin/serve \
    && chmod +x /opt/agbench/mcp/bin/* \
    && /opt/agbench/mcp/bin/node --version \
    && /opt/agbench/mcp/bin/rg --version \
    && /opt/agbench/mcp/bin/fd --version

FROM scratch
COPY --from=builder /opt/agbench/mcp /opt/agbench/mcp
