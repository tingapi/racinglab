# Status

**2026-12-14: V3 steps 1-3 done (inventory, mapping, coverage), at gate V3a.** Details: `docs/MAPPING.md`.
- Inventory: the 818 UK variables all plan on the legacy input schema and read 40 input columns (38 from the DB, 2
  computed). Mapping in `mapping/inputs.csv`: 14 direct, 16 derived (date ids, grade group, run id, 12 comment
  flags), 8 exchange; every legacy row of 2019-06 matched a DBLab run; direct values equal 100%.
- Coverage: all 818 computable from DBLab; none unavailable.
- Open at the gate: exchange point (legacy = `off`), comment-flag method, variable names (226 change with the inputs).
- Tools (read-only): `tools/mapping/mysql_probe.py`, `inventory.py`, `match.py`, `comment_flags.py`,
  `write_inputs_csv.py`; their data in `outputs/mapping/` (not in git).

**2026-12-14: V2 done, at gate V2.**
- Legacy variable code copied from Cyber `ccc6c99` into `src/varlablegacy/legacy/` per `docs/COPY_MANIFEST.md`
  (68 kept, 3 partial, 5 dropped; `legacy/PROVENANCE.md`).
- Checks: every kept file equals its source after the import rename alone; all 57 modules import; the default
  registry builds (18 families); no MySQL, replay, legacy-pickle or archive code left (only comments, legacy SQL text
  in `adapters/db.py`, and the unreachable lazy `var_records` import in `plan/output.py`, removed in V3).
- Not yet runnable on DBLab: the code still expects legacy MySQL column names (V3).

**Next (V3):** input inventory, read-only MySQL probe (`tools/mapping/`), `mapping/inputs.csv` + `docs/MAPPING.md`,
coverage, then gate V3a.

**2026-12-14: Step 0 (this folder's part) and V1 done; gate V1 approved by the human.**
- Folder rules (`CLAUDE.md`), settings with the agreed exceptions (`.claude/settings.json`), docs skeleton.
- V1: VarLab base forked (see DECISIONS); trimmed CLI (`check`, `build-canon`, `build-market`); store layout test.
- Gate V1: 48 tests pass (live included); live `check` passes (contract 2.1, build 36); `build-canon`: 4,973,048
  entries, 1,244,782 races, 59 s.
- Root docs updated (DECISIONS, CLAUDE.md, ROADMAP): the Cyber and Creds exceptions are recorded; V2 may start.

## Phases (plan agreed 2026-12-14)

| Phase | What | Gate |
|---|---|---|
| V1 | fork VarLab's DBLab base (attach, contract, canon.event, market, as-at harness, store) | tests pass; `check` and `build-canon` pass live |
| V2 | inventory Cyber, `docs/COPY_MANIFEST.md` (keep / drop / input side), copy the kept code unchanged into `src/varlablegacy/legacy/` | the human approves the manifest; package imports; no MySQL code |
| V3 | input inventory; read-only MySQL probe (`tools/mapping/`); `mapping/inputs.csv` + `docs/MAPPING.md`; coverage; then convert the code to DBLab names, DBLab-fed inputs, day-by-day as-at feeding | V3a: the human approves mapping + coverage; V3b: no legacy names / MySQL in `src/`, a sample month builds |
| V4 | `build-legacy`: full history into `outputs/varlablegacy.duckdb` (`feat.*`, catalog, skipped) | as-at harness per family; catalog counts; coverage by year |
| V5 | hand-over: STATUS, root contracts index; ModelLab's chat adds the store | the human |
