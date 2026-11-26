#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
target="$root/infrastructure/minio/minio"
url="https://github.com/minio/minio/releases/download/RELEASE.2025-09-07T16-13-09Z/minio.linux-amd64.RELEASE.2025-09-07T16-13-09Z"
sum="7c5bd8512c6e966455b1d198209358b2d191c77a83ab377c4073281065fb855f"
if [ -f "$target" ]; then
  echo "MinIO binary already present"
  exit 0
fi
echo "Downloading MinIO"
curl -fL --retry 5 --retry-all-errors -o "$target" "$url"
echo "$sum  $target" | sha256sum -c -
chmod 0755 "$target"
