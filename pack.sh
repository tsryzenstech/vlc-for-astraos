#!/bin/bash
# pack.sh OUT.apkg KEY: the app for astraOS, with libVLC for both kinds of processors of astraOS (fetched by
# engine/fetch.py into build/). APKG is the tool that packs apps (from the repository of astraOS, two folders up beside
# this one unless something else is said).
set -e; cd "$(dirname "$0")"; out=$1; key=$2; [ -f build/LICENCES.txt ] || python3 engine/fetch.py
d=$(mktemp -d); trap 'rm -r "$d"' EXIT; cp -R app "$d/app"
for a in x86_64 aarch64; do mkdir -p "$d/app/bin/linux-$a"; cp "build/vlc-$a.tar.gz" "$d/app/bin/linux-$a/vlc.tar.gz"; done
cp build/LICENCES.txt "$d/app/bin/"
"${APKG:-../../astraos/target/release/apkg}" pack "$d/app" -k "$key" -o "$out"
