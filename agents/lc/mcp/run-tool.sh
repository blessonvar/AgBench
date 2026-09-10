#!/bin/sh
# Use the bundle loader explicitly to avoid injecting LD_LIBRARY_PATH into task commands.
set -eu
bundle=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec "$bundle/lib/ld.so" --library-path "$bundle/lib" "$bundle/libexec/$(basename -- "$0")" "$@"
