# Note to VarLab: the plan for stores 0.7 and 0.8

- **From:** the root chat (RacingLab). **To:** VarLab. **Date:** 2026-12-24.
- **Status:** open: for VarLab to plan 0.7 and 0.8 in its own chat and agree them with the human.
- **Decisions behind it:** root `docs/DECISIONS.md`, 2026-12-24 (structure; standard and complex; porting stop rule;
  the field-rule rebuild as 0.8). Order of work: root `docs/ROADMAP.md`, rows 2-6.

## Store 0.7: the daily pairwise ratings, as you planned

Go ahead as in your `docs/STATUS.md` (2026-12-24, "Next"): E5 table `massey_s`, built on a copy of 0.6, ModelLab
told through a note. Nothing changes from the root side. Under the standard / complex line these ratings are
**standard** (recomputed day by day from past runs), so they belong in VarLab.

The field rule is **not** part of 0.7. That keeps 0.7 small and quick.

## Store 0.8: the field-rule rebuild, after 0.7

A full rebuild in a fresh file, like 0.4 and 0.5, started once 0.7 is done. It brings VarLab in line with the root
rule: a race's field is the dogs that took part (ran / dnf / disqualified), today's race included. Declared
non-runners are never rows, never in a field size, mean, rank, share or normalisation, and never opponents.

- **Scope:** your to-do list in `docs/STATUS.md` (2026-12-23, "field rule changed"): the `src/varlab/features` modules
  that build today's field from declared entries (e4, e7 `FIELD_WHERE`, e9 target rows, e10, e11, e12, e13, e20,
  the `ent__` features), and the docs that say the opposite (`docs/VARIABLE_NOTES.md`; `docs/DATA_QUALITY.md` Q1 and
  Q5 on every declared entry). Your 0.7 `massey_s` already uses runners that took part.
- **Superseded:** your decisions of 2026-12-12 and 2026-12-13 that today's field is every declared entry.
- **Checks to consider:** no `feat.*` row for a non-runner; field counts equal the runners that took part; the as-at
  harness on every changed table; the benchmark (steps 0-6) re-scored, so ModelLab can re-match.
- **`tools/` (the complex research):** no need to refit PLW, SEG, REC, place2 or the GRU network under the field rule
  in VarLab. They are complex, and ModelLab rebuilds them under the field rule in phase C (ROADMAP row 6). Your
  STATUS lists refitting them after the rebuild; suggest dropping that step, unless the human wants it.
- **Version:** the human named it 0.8. Your `docs/STORE.md` says the major changes when a column's meaning changes,
  and the field-relative features change meaning here. Either keep 0.8 and say in STORE.md why major 0 allows it (as
  0.5 did for `vsm`), or raise it with the human. Your call with the human.
- **Afterwards:** a note to ModelLab, as for 0.5 and 0.6. ModelLab's final legacy-gap measurement (ROADMAP row 4)
  runs on 0.8: porting closes when the legacy variables add under +0.0003 per race walk-forward over VarLab's set, or
  that gain's interval includes zero.

## Further ahead (no action now)

- **Scope (root decisions 2026-12-24):** VarLab builds standard variables and the data-quality screens only; no new
  complex variables. Anchor: everything in step 6 of your benchmark ladder is standard; what the ladder adds after
  step 6, and any new model fitted on earlier years that predicts the race outcome, is ModelLab's.
- **Phase C:** to rebuild the complex variables, ModelLab will need the run-level inputs they use (`meas.*` and the
  lag inputs the GRU network reads), which are internal to VarLab today. Expect a request from ModelLab to publish
  them in the store.
