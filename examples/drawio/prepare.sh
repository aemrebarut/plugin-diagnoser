#!/bin/sh
set -eu
dest=${1:?Usage: prepare.sh NEW_DIRECTORY}
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
pin=a180a6306781f224fd7108e0c634b9a9d698202b
mkdir "$dest"
git init -q "$dest/healthy"
git -C "$dest/healthy" fetch -q --depth 1 https://github.com/jgraph/drawio-mcp.git "$pin"
git -C "$dest/healthy" checkout -q --detach FETCH_HEAD
git clone -q --no-checkout --local "$dest/healthy" "$dest/broken"
git -C "$dest/broken" checkout -q --detach "$pin"
git -C "$dest/broken" apply "$here/stale-diagram.patch"
for variant in healthy broken; do
  (cd "$dest/$variant/mcp-app-server" && npm ci --no-audit --no-fund)
done
