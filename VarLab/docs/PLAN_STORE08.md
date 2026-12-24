# Plan: store 0.8, the field-rule rebuild (draft for the human, 2026-12-24)

- **Status:** proposed. Nothing is built.
- **Follows:**
  - the root note `docs/requests/VARLAB_store07_08.md`;
  - the STATUS entry of 2026-12-23 ("field rule changed");
  - the human's answers of 2026-12-24 in `docs/DECISIONS.md`.

## What 0.8 is

A full rebuild in a fresh file, like 0.4 and 0.5. It brings VarLab in line with the root field rule: a race's field
is the dogs that took part (ran, dnf or disqualified), today's race included. It also publishes the run-level tables
`meas.feat` and `meas.speed_par` for ModelLab's phase C.

**Already agreed:**
- **No refits:** PLW, SEG, REC, place2 and the GRU network are not refitted.
- **Version:** the name stays 0.8, and STORE.md will say that while the major is 0 a minor version may change a
  column's meaning.
- **Not published:** the GRU's lag arrays and the `cmp.*` tables.

## The design: the field is chosen in one place

**The finding:** every feature module takes its targets and today's field from its `events` argument.
- `build.build` passes `canon.event`, which holds every declared entry, so each module sees non-runners as field
  members and as target rows.
- Past history is already clean: the run measures (`meas.run`, `meas.feat`, `meas.speed_par`) hold only runners that
  took part, in resulted races.

**The proposal:** a new table, `canon.runner`, holding the entries of `canon.event` where both:
- `entry_status` is `ran`, `dnf` or `disqualified`; and
- `race_status` is `resulted` or `qa_excluded`.

It covers races and trials, and has the same columns. It is built right after the screen, in `quality.screen`, so
the screened values are what it holds.

**How the build changes:**
- `build.build`, the fits and the as-at harness all use `events = "canon.runner"`.
- Each module's field, its target rows, and every count, mean, rank, share and normalisation then follow the rule
  with no change to the module's code. That covers e4 `shp` / `h2h` / `mup`, e7 `FIELD_WHERE`, e9's target rows,
  e10, e11, e12, e13, e20 and lattice.
- Declared non-runners never reach a feature.

**Why it is as-at safe:**
- Whether a runner is in the field is known before the off. Non-runners are withdrawn before the race. A dog that
  finishes dnf or is disqualified started, so it took part.
- The harness still blanks `entry_status` for today's race, because it is a result. The row set is chosen before any
  feature code runs, so no feature can read it.
- The harness and the synthetic tests run on `canon.runner` the same way.
- For production (P7), the field becomes the declared runners less the withdrawals known at the decision time. That
  is noted, not built now.

**Size of the change:**
- `feat.*` goes from 4,077,048 rows to 3,983,465.
- The 93,583 rows that go:
  - 78,655 non-runners (in resulted, no-result, void and qa_excluded races);
  - 14,890 void entries;
  - 38 dnf entries in void races.
- 21 entries in `qa_excluded` races stay, as now.

## Decisions needed from the human

- **A. Does `canon.event` keep the non-runner rows?**
  - **Recommended: yes.** It is the canonical record of the source: declarations and statuses, with the screens run
    on every entry. No feature reads it once `canon.runner` exists.
  - **Alternative:** drop them from `canon.event` too. This is stricter, but the screens' counts and `qa.flag` would
    lose those entries.
  - In both cases STORE.md says that the field and the target rows are `canon.runner`.
- **B. The fitted settings of E9-E13** (fitted once on 2015-2016).
  - Some objectives use today's field: E9's `OUTCOME` (p_win, already renormalised over the runners that took
    part), E10's `lam`, and the race-level fits in E11 and E12. Step 1 below confirms which.
  - **Recommended:** rerun those fits on the field of runners that took part and report how far each value moves.
    Keep the current constant unless a value moves by more than 2%; otherwise use the new value and record it.
  - **Alternative:** refit them all whatever they show.

## Steps

**1. Code, about 3-4 h**

- **canonical / quality:**
  - `canon.runner`, built in `quality.screen`, plus a cli step;
  - `canonical.result_columns` unchanged.
- **build, asat and the fits:**
  - the default `events = "canon.runner"`;
  - `report.py` and `core.py` keep scoring from `canon.event` (they already score only runners that took part);
  - check which E9-E13 fits read today's field (decision B).
- **The feature modules:**
  - no logic change is expected, but each is read for anything that adds a field member back, such as a join to
    `canon.event` or `n_declared`;
  - their catalog descriptions and docstrings change from "declared field" to "field (runners that took part)":
    e4, e7, e9, e10, e11, e13, e20;
  - e9's `fit_outcome` renormalisation becomes the identity and is simplified.
- **The market features (e6):** check that today's normalisation and rank run over the target rows (now the field),
  not over every runner priced.
- **Publishing the run tables:**
  - a STORE.md section listing the columns of `meas.feat` and `meas.speed_par`;
  - the rule that a run row counts only from the next day;
  - the rule that a column change needs a version and a note;
  - an entry in the contract.
- **Tests:**
  - the conftest helpers build `canon.runner`;
  - rewrite the tests that assume declared fields (conftest, test_measures and test_quality mention non-runners);
  - new tests: no non-runner row in `feat.*`; field counts equal the runners that took part; a synthetic race with a
    non-runner gives the same features as the race without it; `canon.runner` against `canon.event`.
- **Docs:**
  - VARIABLE_NOTES: every "declared field" passage;
  - DATA_QUALITY: Q1 and Q5 still screen every entry, but the field is `canon.runner`;
  - CANONICAL (`canon.runner`);
  - STORE (0.8, the run tables, the version wording);
  - DECISIONS and STATUS.

**2. Full build in a fresh file, about 2.5-3 h**

- Built from DBLab's live build: check `model.contract` first.
- The steps: canon, screen and `canon.runner`, the m060 market, measures, geometry, speed_par, comments, then every
  feature table, including `massey_s`.
- Not during DBLab's 06:00 update, and logged with `python -u`.
- 0.7 is kept as `outputs/varlab_store07.duckdb`.

**3. Checks, about 1.5 h**

- No `feat.*` row for a non-runner, and every table's row count equals `canon.runner`'s race rows.
- Field counts equal the runners that took part, race by race.
- The as-at harness on every changed table, synthetic and live.
- The full suite on the live 0.8.
- **Against 0.7:** which features changed, and by how much.
  - **Expected to move:** field-relative features: `shp`, `h2h`, `trf`, the shares and ranks in E9-E13 and E20, the
    market normalisations.
  - **Expected unchanged:** history-only features (every run in the history already took part).
  - Anything else moving is investigated before publishing.
- **Benchmark steps 0-6 re-scored** (clogit and LightGBM; `tools/benchmark`), so ModelLab can re-match. The race set
  should be unchanged: scoring was already on runners that took part.

**4. Publish, about 45 min**

- Swap the files in.
- Write a note to ModelLab: what changed meaning, the new run tables, the benchmark scores.
- Update the docs, then commit when the human agrees.

**Total:** about 8-9 h of work, in two sittings. The build runs unattended and must finish before 06:00.

## Not in 0.8

- **Refits:** the complex research in `tools/` (agreed). Its outputs stay on the old field rule until ModelLab's
  phase C.
- **The `ent__` features:** they exist only in `tools/entropy`, a research tool, and are not in the store. They are
  not changed.
- **Production fields** (withdrawals known at the decision time): P7.
