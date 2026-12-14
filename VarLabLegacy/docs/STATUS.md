# Status

**2026-12-14: Step 0 (this folder's part) and V1 done; gate V1 approved by the human.**
- Folder rules (`CLAUDE.md`), settings with the agreed exceptions (`.claude/settings.json`), docs skeleton.
- V1: VarLab base forked (see DECISIONS); trimmed CLI (`check`, `build-canon`, `build-market`); store layout test.
- Gate V1: 48 tests pass (live included); live `check` passes (contract 2.1, build 36); `build-canon`: 4,973,048
  entries, 1,244,782 races, 59 s.
- **Waiting on the root chat:** root `docs/DECISIONS.md`, `CLAUDE.md` (components, dependency diagram, contracts,
  isolation exception) and `docs/ROADMAP.md` (L1 / L2 -> V1–V5). The Cyber exception is not used until the root
  DECISIONS entry exists.

## Phases (plan agreed 2026-12-14)

| Phase | What | Gate |
|---|---|---|
| V1 | fork VarLab's DBLab base (attach, contract, canon.event, market, as-at harness, store) | tests pass; `check` and `build-canon` pass live |
| V2 | inventory Cyber, `docs/COPY_MANIFEST.md` (keep / drop / input side), copy the kept code unchanged into `src/varlablegacy/legacy/` | the human approves the manifest; package imports; no MySQL code |
| V3 | input inventory; read-only MySQL probe (`tools/mapping/`); `mapping/inputs.csv` + `docs/MAPPING.md`; coverage; then convert the code to DBLab names, DBLab-fed inputs, day-by-day as-at feeding | V3a: the human approves mapping + coverage; V3b: no legacy names / MySQL in `src/`, a sample month builds |
| V4 | `build-legacy`: full history into `outputs/varlablegacy.duckdb` (`feat.*`, catalog, skipped) | as-at harness per family; catalog counts; coverage by year |
| V5 | hand-over: STATUS, root contracts index; ModelLab's chat adds the store | the human |
