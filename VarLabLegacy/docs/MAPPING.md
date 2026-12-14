# Mapping: legacy MySQL fields -> DBLab `model.*` (V3)

**Status: approved at gate V3a (2026-12-14) with the recommended options 1(a), 2(a), 3(a) (section 5). Grade groups and
comment flags stay legacy for now: open questions Q1, Q2 in `docs/QUESTIONS.md`.**

The table is `mapping/inputs.csv`: one row per input column, its DBLab source or derivation, and the check result.
It is documentation only; nothing reads it at run time. The grade lookup is `mapping/grade_groups.csv`.

## 1. Method

1. **Inventory** (`tools/mapping/inventory.py`):
   - one legacy month (2019-06, 29,654 rows) was pulled read-only through the legacy update-cell SQL
     (`tools/mapping/mysql_probe.py`);
   - it was fed through the copied stage-1 code, and the copied planner planned the UK master list on that schema;
   - each variable's dependency closure was walked back to its stage-1 source columns.

   **Result:** all 818 variables are produced (none missing, none "not yet ported"). Together they read **40 input
   columns**: 38 from the database and 2 computed by the code's own batch-row step. The other 29 update-cell columns
   are not read by any of the 818 variables: Betdaq, exacta, the second price level, sex, runner number,
   `pricesvalid`.
2. **Row match** (`tools/mapping/match.py`):
   - legacy rows were joined to DBLab runs on race date + race time + trap. Legacy `ra_racenumber` is the race time
     as HHMM, which equals DBLab `race.racetime_number`;
   - the track was then added, using a track-id correspondence learned from the data (21 tracks, one to one);
   - **every one of the 29,654 legacy rows matched.**
3. **Value checks** on the 29,595 matched rows of resulted races: each candidate DBLab column was compared with the
   legacy column (section 3). This is a mapping check only, not a comparison of variable values.
4. **Comment flags** (`tools/mapping/comment_flags.py`): every distinct legacy comment with its flags and run count,
   all years (748k comments, 5.3M runs), read-only.

## 2. Row set

Legacy rows correspond to DBLab `model.run` rows where:

- `race_kind = 'race'` (no trials);
- the race status is `resulted`;
- the run status is `ran`, `dnf` or `disqualified`.

In 2019-06 DBLab has 166 such runs (0.6%) that legacy lacks; legacy has none that DBLab lacks. Void first runnings of
re-run races (`no_result`) and non-runners are excluded, as legacy excludes them.

## 3. Columns (detail in `mapping/inputs.csv`)

| Class | Count | Columns (legacy -> DBLab) | Check (2019-06) |
|---|---|---|---|
| direct | 14 | race id -> `race_id`; trap -> `trap`; dog -> `dog_id`; distance -> `distance_m`; track -> `track_id`; finishing position -> `position`; seconds to finish -> `run_time`; trainer -> `trainer_id`; away time -> `sectional`; dam / sire -> `dam_id` / `sire_id`; total prize money -> `race.prize_total_stated`; owner -> `owner_group_id`; weight -> `weight_kg` | values equal on 100% of matched rows (distance, trap, position incl. disqualified and dnf, time, away time, weight, prize). Ids correspond one to one or DBLab is finer: race-day trainer (S6), owner groups, merged dogIds (D1, D3). Ids are only group keys |
| derived | 16 | date id = `race_date` as an Excel serial; date of birth = `dog_born_month` as an Excel serial (legacy is also the 1st of the month); **grade group** = lookup of `race.class_raw` (`mapping/grade_groups.csv`); **run id** = dense rank of (event order, race, trap); **12 comment flags** from `comment_raw` | date 100%, birth month 99.97%; `class_raw` equals the legacy grade text 100%. Each of the 95 grades has exactly one group; grades without a group (OR2, D6, HD1 …) and unseen grades give NULL, as legacy does |
| exchange | 8 | Betfair win: matched, back0, lay0, back0_vol, lay0_vol; place: matched, back0, lay0 | legacy's values are DBLab's **`off` point**: back0 equal 99.6% (win and place); every other point 5-32% |
| computed | 2 | starters per race; places paid | produced by the copied batch-row step from the rows themselves |

**Run id.** Legacy's `ru_csr_runid` orders a dog's runs in the days-since and last-run families (25 variables). Any
id that increases with run order gives the same order. It must stay below 2^24, because the dtype down-cast stores
ids as float32: DBLab has about 5M runs.

**Comment flags.** The legacy flags (middle, rails, lame, wide, clear run, trouble negative / very negative, start
positive / negative, attributes positive / negative, finish positive) were set from the run comment in the old csr
pipeline, which is not in Cyber:

- they are a function of the comment for 99.999% of legacy runs;
- DBLab's `comment_raw`, upper-cased, equals the legacy comment (2019-06);
- a **lookup** of legacy comment -> flags covers **99.86%** of DBLab race-run comments (by year 99.1% in 2017,
  otherwise 99.8-99.98%);
- a **token rule** works for comments the lookup lacks. Its tokens are the comma pieces with digits and fractions
  removed, and its flags are learned from one-token comments and OR-ed. On comments whose tokens are all known (97%
  of runs) it agrees with legacy on 98.8-100% of runs per flag (trouble negative 99.05%, attributes positive 98.8%).

A run without a comment gets 0 flags, as in legacy.

## 4. Names in the code (V3 step 5)

- The 38 database inputs get DBLab names (`name_in_code` in the CSV):
  - DBLab's own column names where they map directly: `race_id`, `trap`, `dog_id`, `position`, `run_time`,
    `sectional` …;
  - DBLab-style names for derived ones: `race_date_id`, `dog_born_month_id`, `grade_group`, `run_id`, `cmt_<flag>`,
    `bf_win_back0` …
- Names the code computes from them (e.g. `ru_nfp`, `ru_winner`, the grammar's prefixes) are the code's own and stay.
- Consequence: the grammar builds variable names from input names, so **226 of the 818 variable names change**, e.g.
  `hdgkp_rw120_sum_ru_runnerweight` -> `hdgkp_rw120_sum_weight_kg`.

## 5. Decisions for gate V3a

1. **Exchange prices (8 inputs, 122 variables).** Legacy used the `off` snapshot. Under the as-at rules the current
   race's market may not use `off`. 11 variables use the current race's prices; 111 are aggregates of past races'
   prices.
   - **(a), recommended:** `off` for past races (allowed: they are known from the next day), and the decision lead
     (m060) for the current race. The 111 aggregates keep legacy's meaning, and the 11 current-race variables become
     leak-free. Cost: the day-by-day driver feeds day D's batch with m060 prices, then swaps in `off` before the state
     rolls forward.
   - **(b):** m060 everywhere: simpler, but the aggregates no longer mean what they did in legacy.
2. **Comment flags.**
   - **(a), recommended:** the legacy lookup (`mapping/comment_flags.parquet`, 9.6 MB, in git), plus the token rule
     for unseen comments. This matches legacy wherever the comment was seen.
   - **(b):** the token rule only: small (about 30k tokens) and the same for every comment, but about 1% different
     from legacy on two flags.
3. **Variable names.**
   - **(a), recommended:** names follow the DBLab input names (226 change), consistent with "names generated by the
     variable code".
   - **(b):** inputs renamed in the code, but the 226 output names mapped back to their legacy names when written, so
     they match the names the trading model knows.

## 6. Done in V3 steps 5-6 (see docs/DECISIONS.md, docs/STATUS.md)

- A DBLab reader builds the stage-1 frame by SQL from `model.run` / `model.race`, plus `varlablegacy.market` for
  prices, under the row set of section 2.
- Every reference to the 38 legacy input names in the code and config CSVs is renamed.
- The update-cell SQL, the forced columns and the `var_records` remnants are removed.
- **As-at:** the runner is fed day by day. The variables for day D come from the state of earlier days plus day D's
  rows with their results blanked, and day D's results are rolled into the state after. How the monthly period
  machinery reads same-period rows is checked first; any same-day read is moved to the day boundary.

## 7. Known source differences (found in the V3b input check, 2019-06)

- **Matched pools:** legacy's win / place matched totals equal no DBLab snapshot; the closest is `off`, where DBLab is
  about 2.5% (win) and 5% (place) lower: legacy read the total later, after the off. DBLab has no later point, so
  `off` is used. Prices (back / lay, volumes) equal DBLab's `off` on 99.4-99.6% of runs.
- **Ids:** DBLab merges duplicate dogIds, sire and dam ids (D1, D3), splits trainers by race day (S6) and owners into
  finer groups; sire / owner / trainer aggregates differ accordingly (lowest agreement in the `hs_`, `ho_`, `ht_`
  families).
- **Rows:** DBLab has about 0.6% more race runs than legacy (2019-06: 166).
