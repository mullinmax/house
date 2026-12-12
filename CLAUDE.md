# Notes for Claude sessions

- `site/models/house.json`, `equipment.json`, `bom.json` and `docs/hvac-bom.*` are generated and NOT committed.
  Run `python3 model/build.py` after cloning, pulling or merging, and before screenshots, tools or tests that read them.
  Never `git add` them (the PR check fails). Change `model/config.toml` or the `model/make_*.py` scripts instead.
- Merging `main` into a branch made before 12/12/2026: if git reports these files as "deleted in HEAD/main", resolve with
  `git rm site/models/house.json site/models/equipment.json site/models/bom.json docs/hvac-bom.md docs/hvac-bom.csv`.
