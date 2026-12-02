#!/bin/bash
# Hood box blend mockups: build each variant's model, render tools/hoodshots/views.js with the GPU, write PNGs to $OUT.
#   tools/hoodshots/run.sh OUT_DIR [variant ...]      (run from the repo root; needs node + Playwright, see tools/lightshots)
set -e
OUT=${1:-/tmp/hoodshots}; shift || true
declare -A BL=( [before]="" [deep]="deep" [draft]="draft" [deepdraft]="deep,draft" [wide]="wide" [oak]="oak" [shelfled]="" [wash]="" [combo]="deep,draft" [cornerC]="deep,draft" [corner]="" [can]="" [deepcan]="deep" [deepdraftcan]="deep,draft" )
declare -A LI=( [before]="" [deep]="" [draft]="" [deepdraft]="" [wide]="" [oak]="" [shelfled]="shelf" [wash]="wash" [combo]="shelf" [cornerC]="corner" [corner]="corner" [can]="can" [deepcan]="can" [deepdraftcan]="can" )
VS=${@:-before deep draft deepdraft wide oak shelfled wash combo}
mkdir -p "$OUT"
for v in $VS; do
  rm -rf /tmp/hoodsite_$v; cp -r site /tmp/hoodsite_$v
  HOOD_BLEND="${BL[$v]}" python3 model/make_house.py >/dev/null
  HOOD_LIGHTS="${LI[$v]}" python3 model/make_equipment.py >/dev/null
  cp site/models/house.json site/models/equipment.json /tmp/hoodsite_$v/models/
  node tools/lightshots/shots.mjs --site /tmp/hoodsite_$v --out "$OUT" --prefix "${v}_" --views ${VIEWS:-tools/hoodshots/views.js} ${GPU_FLAG---gpu} --size ${SIZE:-1280x960}
done
git checkout -- site/models/house.json site/models/equipment.json
