#!/bin/bash
# OpenFOAM v1912 (Ubuntu 24.04 packages) unpacked into a private prefix, no root needed.
#   bash setup_openfoam.sh /cache/cfd/of1912
set -e
P=${1:-/cache/cfd/of1912}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$P/debs"
cd "$P/debs"
while read -r u; do f=$(basename "$u"); [ -f "$f" ] || curl -fsSL -o "$f" "$u"; done < "$HERE/debs.txt"
for d in *.deb; do dpkg-deb -x "$d" "$P"; done
export LD_LIBRARY_PATH=$P/usr/lib:$P/usr/lib/x86_64-linux-gnu:$P/usr/lib/x86_64-linux-gnu/openmpi/lib:${LD_LIBRARY_PATH:-}
echo "missing libraries (should be none):"
ldd "$P/usr/bin/buoyantBoussinesqSimpleFoam" "$P/usr/bin/scalarTransportFoam" "$P/usr/bin/subsetMesh" "$P/usr/bin/blockMesh" | grep "not found" | sort -u || true
