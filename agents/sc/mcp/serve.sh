#!/bin/sh
# Preserve the task cwd; resolve only the runtime and server from the bundle.
set -eu
bundle=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
export PATH="$bundle/bin:$PATH"
export PI_OFFLINE=1
exec "$bundle/bin/node" "$bundle/server.mjs" "$@"
