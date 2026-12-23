#!/usr/bin/env bash
# Deploy only (pages.yml): give app.js and every local module import a ?v=<commit>, so a new index.html pulls new code
# past the 10 minutes GitHub Pages lets browsers keep a file. Changes files under site/ in place; never run it on a
# working copy you mean to commit.
set -euo pipefail
v=${GITHUB_SHA::8}
sed -i -E "s#src=\"\./app\.js\"#src=\"./app.js?v=$v\"#" site/index.html
sed -i -E "s#from '\./([A-Za-z_]+)\.js'#from './\1.js?v=$v'#g" site/*.js
grep -c "?v=$v" site/index.html site/*.js
