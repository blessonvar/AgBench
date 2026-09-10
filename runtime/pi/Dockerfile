FROM node:24-bookworm-slim
ENV PNPM_HOME=/pnpm
ENV PATH=/pnpm:$PATH
WORKDIR /opt/agbench
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
RUN npm install --global "$(node -p 'require("./package.json").packageManager')"
COPY runtime ./runtime
COPY agents ./agents
COPY mcp/pi-extension ./mcp/pi-extension
RUN pnpm install --frozen-lockfile
