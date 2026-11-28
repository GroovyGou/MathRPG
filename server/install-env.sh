#!/bin/sh
# MR-0055: install a read-only Lean environment for the check provider. Run as root:
#   sh install-env.sh <name> <lake project with built packages> <toolchain folder>
# It copies the toolchain, every package's built library (.lake/packages/*/.lake/build/lib/lean) and the project's own
# (.lake/build/lib/lean, as `_project`) to
# /opt/mathrpg-check/envs/<name>/, owned by root and readable by all, and writes env.json. Nothing is downloaded.
set -eu
name=$1; project=$2; toolchain=$3
case "$name" in *[!a-z0-9-]*|"") echo "bad name" >&2; exit 2;; esac
dest=/opt/mathrpg-check/envs/$name
tmp=$dest.new
rm -rf "$tmp"
install -d -m 0755 "$tmp" "$tmp/lib"
cp -a "$toolchain" "$tmp/toolchain"
paths=""
for lib in "$project"/.lake/packages/*/.lake/build/lib/lean; do
    pkg=$(basename "$(dirname "$(dirname "$(dirname "$(dirname "$lib")")")")")
    mkdir -p "$tmp/lib/$pkg"
    cp -a "$lib/." "$tmp/lib/$pkg/"
    paths="$paths\"$dest/lib/$pkg\", "
done
if [ -d "$project/.lake/build/lib/lean" ]; then      # the root project's own modules (FLT's FLT.*), when built
    mkdir -p "$tmp/lib/_project"
    cp -a "$project/.lake/build/lib/lean/." "$tmp/lib/_project/"
    paths="$paths\"$dest/lib/_project\", "
fi
paths="${paths%, }"
chown -R root:root "$tmp"
chmod -R a+rX,go-w "$tmp"
printf '{"name": "%s", "toolchain": "%s/toolchain", "lean_path": [%s, "%s/toolchain/lib/lean"]}\n' \
    "$name" "$dest" "$paths" "$dest" > "$tmp/env.json"
rm -rf "$dest"
mv "$tmp" "$dest"
du -sh "$dest"
cat "$dest/env.json"
