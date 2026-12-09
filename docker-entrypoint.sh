#!/bin/sh
set -e

DATA_DIR="${BID_AUCTION_DATA_DIR:-/app/data}"

if [ "$(id -u)" = "0" ]; then
  mkdir -p "$DATA_DIR"
  # bind mount 的目录可能是 root 所有，启动时修正一次再降权
  chown -R appuser:appuser "$DATA_DIR" 2>/dev/null || true
  exec su-exec appuser "$@"
fi

exec "$@"
