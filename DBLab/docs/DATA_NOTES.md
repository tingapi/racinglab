# GBGB results store: data notes for modellers

This is the permanent register of what is odd, missing or easy to misuse in the GBGB data, and how the store deals with it. **Read the rules first. Then look up the entry for any field you use.**

- **Scope:** GBGB MeetingPages results, 6 Jan 2014 to 7 Dec 2026. That covers 102,567 meeting files, 1,253,938 races and trials, and 4,970,478 dog entries.
- **Figures:** counts are from the build of 8 Dec 2026, unless an entry says otherwise. `qa` prints the current values on every run (see [Keeping this register up to date](#keeping-this-register-up-to-date)).
- **Code:** in `gbgb/`. The modelling views are defined in `gbgb/sql/model_views.sql`.

---

## Rules for modellers

1. **Query the `model` schema, not `core` or `raw`.** `model.run`, `model.run_race`, `model.race`, `model.dog` and the other `model.*` views apply the rules below for you. The views and their key columns also carry comments: see `duckdb_views()` and `duckdb_columns()`.
2. **A dog is `model.run.dog_id`,** which is the main dogId (`core.run.dog_uid`). Never use `source_dog_id` (`core.run.dog_id`) or the dog's name as a dog key. See [D1](#d1-a-dog-can-have-more-than-one-dogid) and [D2](#d2-dog-names-change-and-are-reused).
3. **Take pedigree from the dog, never from race day.** That covers sire, dam, sex, colour and birth month. `model.run.sire_id` and `dam_id` already come from `core.dog`. The race-day values are kept only for audit, as the `*_race_day` columns. See [D3](#d3-race-day-pedigree-can-be-missing-or-wrong).
4. **Decide about trials on purpose.** About 45% of races are trials (`race_kind = 'trial'`). Use `model.run_race` for races only. See [R1](#r1-trials).
5. **Use only the dogs that took part; they alone are the field.** `status = 'ran'` is a finisher. `disqualified` and `dnf` took part but have no proper finish. `non_runner` and `no_race` did not run. See [R2](#r2-entry-status).
6. **Use prize money only where `prize_check` is `ok_declared` or `ok_ran`.** See [P1](#p1-prize-money).
7. **Beaten distances are incremental.** Use `cum_btn_lengths` for the distance behind the winner. See [F1](#f1-beaten-distances).
8. **Joins to Betfair use UTC.** GBGB times are UK local time. Use `model.race.off_datetime_utc` or `racetime_number_utc`, plus `dog_name_key`. See [T1](#t1-off-time-and-the-betfair-join).
9. **Exchange prices: filter on the coverage flags.** Only about 60–94% of races per year have Betfair prices (Betdaq only Jun 2018 – Jun 2023), and not at every point. Use `model.race_bf` flags such as `bf_win_m060` or `bf_place_off` to choose races, and `model.bf_price` for the values. See [B5–B8](#exchange-prices-betfair-betdaq).
10. **Screen values yourself.** DBLab publishes values as GBGB gives them and does not judge whether they are plausible. See [What DBLab checks and does not check](#what-dblab-checks-and-does-not-check).

---

## What DBLab checks and does not check

**No plausibility screening.** A weight of 0 kg, a run time of 0.26 s or a race distance of 0 m reaches `model.*` exactly as GBGB published it. Screening values is the reader's job (VarLab). Known implausible values are listed in [F3](#f3-times-weights-and-going). Decided 2026-12-23 (DBLab `docs/DECISIONS.md`).

What DBLab does do, none of it a judgement on whether a value is believable:

- **Parsing.** Text that is not a valid number, date or known format becomes NULL and is logged in `core.parse_issue` ([S3](#s3-fields-that-failed-to-parse)). The original text always stays in `raw`. One source rule: a position of 0 is read as no position.
- **Restoring race-day values** ([S6](#s6-gbgb-rewrites-past-results-with-current-trainer-owner-and-dog-name)):
  - trainer, owner, dog name and season are taken as first published;
  - before Jun 2019, the trainer comes from thedogs.co.uk where GBGB's copy is late.

  Every other field comes from the latest scrape. Both rules are guarded by `tests/test_connection_rules.py`.
- **Identity:**
  - linking a dog's re-issued dogIds ([D1](#d1-a-dog-can-have-more-than-one-dogid));
  - merging name spellings through the review process ([D4](#d4-sires-and-dams-have-no-id-and-many-spellings)-[D6](#d6-owners-are-comma-separated-groups-of-people));
  - marking the same dog listed twice in a race as `duplicate_entry` and leaving those copies out of `model.*` ([R3](#r3-the-same-dog-listed-twice-in-one-race)).
- **Flags derived from the source** that readers can filter on, such as `dead_heat`, `prize_check`, `trainer_source`, `owner_source` and the exchange name-match flags (`name_ok`). Nothing is removed because of them.
- **Reference files DBLab curates itself,** such as track geometry, are range-checked when loaded, for example a circumference of 300-600 m ([G1-G3](#track-geometry)). This checks DBLab's own inputs, not GBGB's data.
- **QA checks the load** (`gbgb qa`, after every update). It looks for:
  - duplicate IDs;
  - races with no winner or two winners;
  - missing off times or SPs;
  - forecasts that disagree with the placings;
  - new JSON fields;
  - pending name reviews.

  It only reports; it never changes data.

---

## Identity: dogs, people, tracks

### D1. A dog can have more than one dogId
- **What:** GBGB sometimes gives a dog a new dogId. This usually happens after a break of a few days to a year (median 12 days). Once, a second dogId was used for a few weeks in the middle of a career, then the old one came back (Charlemagne, 2021). The newer dogId is sometimes the lower number.
- **Scale:** 76 dogs had 154 dogIds between them. Two dogs had three each (Boherdeel Jim, Shes Mine).
- **How it's found:** two dogIds that share a raced name, sire, dam and birth month, and never ran in the same race. Littermates can't share a name, so this almost always means one dog.
- **Handling:**
  - Confirmed pairs are listed in `ref/dog_alias.csv`. The build maps each to the main dogId, which is the one used most recently, and stores it as `core.run.dog_uid`.
  - `core.dog` is keyed on the main dogId. Its `source_dog_ids` column lists the originals.
  - `update` flags new dogIds that look like an existing dog and lists them in `review/dog_duplicates.csv`. QA warns while any are pending.
- **Rule:** use `model.run.dog_id` / `model.dog.dog_id` for all form, counts and features.
- **Not duplicates:** Snakes Night and Two In The Pump are two littermates whose names were swapped on their first trial day (26 Sep 2022, 2 trials). This is recorded as `different` in `ref/dog_alias.csv`.

### D2. Dog names change and are reused
- **What:** dogs are renamed, and a name can belong to different dogs over the years.
- **Scale:**
  - 1,765 dogs raced under more than one name; the history is in `core.dog_name_history`.
  - 550 name keys belong to more than one dog.
  - Some names in the source have trailing spaces.
- **Handling:** each run keeps the name as raced in three forms:
  - `dog_name_raw`: exact.
  - `dog_name_clean`: trimmed, single spaces, case kept.
  - `dog_name_key`: upper case, letters and digits only.
- **Rule:** never use a name as a dog key. To match another source by name (e.g. Betfair), use the name *as raced on that day* (`model.run.dog_name_key`), not `model.dog.dog_name`, which is the latest name.

### D3. Race-day pedigree can be missing or wrong
- **What:** each result shows the dog's sire, dam, birth month, sex and colour as GBGB's records stood on the day. Those records get corrected, and sometimes get mixed up for a while.
- **Missing:** 168,612 entries have no race-day sire or dam. 165,536 of them are trials.
- **Different from the dog's settled pedigree:** 545 entries. They come from three patterns:
  - **Registration error corrected (10 dogs):** a wrong pedigree, usually with a wrong birth month, for the first runs, then a permanent fix.
    - For example, Punkrockrhapsody ran 31 times with breeders' names ("Mr.C.S.Bueno Neto" x "Mr.M.B.Christelow") as sire and dam.
    - Others include All Shook Up, Whatflowants, Miss Flaggy and Kilara Ice Cube.
  - **Two dogs' identities swapped, then corrected (1 pair):** Coralboy Willie and Campsie Dale exchanged pedigrees in spring 2020.
  - **Another litter's pedigree for a spell, then back (7 dogs):** often a litter that started racing around the same time.
    - Bluebelle: 6 races in 2019 showed the Hatfield/Pinewood litter.
    - No Let Up and Cullentra King: the Droopys Sydney x Coolavanny Tammy litter during 2024.
    - Hopes Hurricane: the reverse of that mix-up.
  - The rest are one-parent spelling fixes and corrections.
- **Handling:**
  - `core.dog` takes the most recent non-null value of each field. That is the corrected value for all known cases.
  - `model.run` takes sire, dam, sex, colour, birth month and origin from `core.dog`. The race-day values are kept as `sire_id_race_day`, `dam_id_race_day`, `sire_name_race_day`, `dam_name_race_day`, `dog_born_race_day`, `dog_sex_race_day` and `dog_colour_race_day`.
  - `pedigree_differs_race_day` marks the 545 entries.
  - `review/dog_pedigree_changes.csv` lists every dog whose sire or dam changed.
- **Rule:** sire, dam, litter and age features must use the dog-level values. Grouping `core.run` by its own `sire_id` gives wrong counts.
- **Known junk:** "Mr.C.S.Bueno Neto" and "Mr.M.B.Christelow" exist as sire/dam entities with one offspring each. No current dog uses them.

### D4. Sires and dams have no ID and many spellings
- **What:** sires and dams are free text, with case, spacing, concatenation and typing variants, e.g. `BallymacBest` and `Ballymac Best`. Most sires never raced in the UK.
- **Scale:**
  - 16,092 sire/dam entities.
  - 1,092 of them have more than one raw spelling.
  - 1,139 merges are approved and 161 pairs are marked different.
  - Only 2,857 are linked to the dog's own racing record (`linked_dog_id`), matched on name, sex and plausible age. Those links haven't been spot-checked.
- **Handling:**
  - Names that are identical after normalising merge automatically.
  - Similar names are scored on evidence (littermates, the same dog listed under both names, dam litter clashes) and decided by a person. Decisions are in `ref/alias_decisions.csv`.
  - Exception (since 2026-12-10): when the daily `update` (mode lite) finds a **new** spelling, a pair suggested "likely same" is merged and one suggested "likely different" is kept apart automatically (`decided_by = auto`). An automatic merge only folds the new spelling into an existing name, so no older ID changes. "Unclear" pairs always wait for a person. Automatic decisions stay listed in `review/candidates_new.csv` until a person confirms or reverses them, and QA warns while any are unverified. This applies to trainers (D5) and owners (D6) too.
  - The process is described in `docs/name_mapping_process.html`.
- **Rule:**
  - `sire_id` and `dam_id` are as clean as the reviews so far make them. About 800 similar pairs are still unclear.
  - For sire statistics, small sires may still be split across two spellings.
  - `raw_spellings` shows what was merged.

### D5. Trainers have no ID
- **What:** trainers are free text.
  - Similar names are usually different people. A kennel handed on within a family looks like dogs moving from one name to another, e.g. K Blackbird → D Blackbird.
  - A licence holder's name can also change, e.g. K Billingham / K Billingham-hine, which was reviewed and recorded as different.
- **Scale:** 1,389 trainers. 4 merges are approved, 232 pairs are marked different, and about 90 are unclear.
- **Handling:** the same review process as D4, using back-and-forth moves of dogs, home tracks and overlapping activity.
- **Rule:**
  - A trainer ID is a licence name, not necessarily a person or kennel.
  - Expect handovers: a trainer's form can continue under a relative's name.

### D6. Owners are comma-separated groups of people
- **What:** an owner is a string listing one or more people, such as syndicates and couples. The source has title-case artefacts (`Mr A,mr B`) and typos.
- **Scale:**
  - 20,018 owner groups and 17,208 individual people.
  - 184 group merges are approved and 9 are marked different. About 880 pairs are unclear.
- **Handling:**
  - `core.owner_group` is one row per full string, after merges.
  - `core.owner_group_member` and `core.owner_person` split each group into people.
  - Merges are decided at group level, comparing the names person by person. Mr ↔ Mrs, or a person added or removed, is treated as a possible change of owner, not a typo.
- **Rule:**
  - Individual people have **not** been de-duplicated, so a typo in one member's name creates a separate person.
  - Treat owner-person features as approximate.

### D7. Tracks were renamed and relocated
- **What:** 34 track spellings in the source map to 29 tracks. They include renames, relocations and closures.
- **Handling:**
  - `ref/track.csv` and `ref/track_alias.csv` hold the mapping, built from `gbgb_track_mapping.sql`, which documents first and last appearances and sources.
  - An unmapped name fails the load.
- **Rule:** use `track_id`. Check `ref.track` for the dates when a "track" changed venue before pooling its times across years.

---

## Race structure

### R1. Trials
- **What:** trials (classes T1–T3) are qualifying and schooling runs, not betting races. They have no SP, no prizes and no off time, and their pedigree fields are often blank.
- **Scale:** 561,674 of 1,253,938 races (45%).
- **Handling:** `race_kind = 'trial'` on `race` and `run`. `model.run_race` excludes them.
- **Rule:** decide on purpose whether trial times count as form.

### R2. Entry status
- **What:** a withdrawn dog keeps its entry, without result fields.
- **Scale:**
  - `ran` 4,769,137
  - `non_runner` 78,264
  - `no_race` 62,197
  - `disqualified` 49,363
  - `dnf` 8,768
  - `duplicate_entry` 2,749 (excluded from `model.run`)
- **Rule:** use `status = 'ran'` for finishing positions and times. A race's field is the dogs that took part (`ran`,
  `disqualified`, `dnf`); a declaration means nothing (6 declared, 5 ran = a 5-runner race; RacingLab rule
  2026-12-23). `n_declared` counts declarations only and is never a field size.

### R3. The same dog listed twice in one race
- **What:** the source sometimes lists a dog twice in one race.
- **Scale:** 2,749 extra entries.
- **Handling:** the entry with a result is kept. The other is marked `duplicate_entry` and is left out of counts, prizes and `model.run`.
- **Also:** 32 races list two dogs in the same trap. They are left as published and flagged by QA.

### R4. Race status, void races and missing winners
- **What:** a race is `resulted`, `void` or `no_result`.
  - `void` means every finisher was DNF, or the race was declared no race.
  - `no_result` means there was no usable result.
- **Scale:**
  - Races: resulted 685,579, void 2,905, no_result 3,780.
  - Trials: resulted 508,337, void 44,176, no_result 9,161.
  - Two resulted races list no winner.
- **Rule:** filter `model.race.status = 'resulted'` for anything that uses positions.

### R5. Dead heats and shared positions
- **What:** a dead heat is shown by the `DH` code.
- **Scale:**
  - 18,412 entries have `dead_heat = true`.
  - 12 race positions and 112 trial positions are shared without a `DH` flag. They are left as published.
- **Rule:** with a dead heat for first, two dogs have `position = 1`. Prizes for the shared places are split.

---

## Result fields

### F1. Beaten distances
- **What:** `btn_raw` is the distance **behind the dog in front**, not behind the winner.
  - Fractions such as `1 1/4` are converted to decimals.
  - Codes are converted to lengths: SH = 0.05, HD = 0.1, NK = 0.2, DH = 0.
  - `DIS` and `DNF` are statuses, not distances.
- **Handling:**
  - `btn_lengths` holds the incremental value and `btn_code` holds the code.
  - `cum_btn_lengths` is the running total, i.e. the distance behind the winner.
  - The winner's margin over second is on the race, as `win_margin_lengths`.

### F2. Starting prices
- **What:** formats include `4/5F`, `1/1F`, `EvensF` and a `/` placeholder. `F` marks the favourite.
- **Handling:** the fields are `sp_num`, `sp_den`, `sp_decimal`, `sp_flag` and `is_fav`.
- **Scale:**
  - 346 resulted races have no SP for any finisher.
  - 1,838 runners in races have no SP.
  - Trials never have an SP.

### F3. Times, weights and going
- **Fields:** `run_time` (seconds), `adj_time` (the source's adjusted time, as published), `sectional` (as published), `weight_kg`, and on the race `going_raw` (e.g. `-20`) and `going_hundredths` (the same value as a number, in hundredths of a second, with the source's sign kept).
- **Rule:** compare times only within a track and distance. See D7 for track changes.
- **Values are as published, not screened** (DECISIONS 2026-12-23): DBLab does not check whether a time, weight or distance is plausible. Screening is the reader's job (VarLab). Known source values, all as GBGB publishes them in every copy held (checked 2026-12-23):
  - `weight_kg` = 0 on 5,894 runs (`resultDogWeight` `0` or `00.0`), meaning not given; mostly 2015 to 2020. 5,566 of the 5,600 dogs that ran have a real weight at their previous or next run. 28 more are outside 18-45 kg: keying errors such as `2666.0` for 26.66 or `249.0` for 24.9, and values like `00.5` or `7.4`.
  - `run_time`: 155 runs faster than 20 m/s over `distance_m` (one race on 14 Feb 2014 at track 20 has times of 0.26 to 1.42 s for 480 m), 278 slower than 10 m/s.
  - `sectional` = 0 on 1,136 runs, and at or above `run_time` on 1,207.
- **Sectionals missing (checked 2026-12-23):** a NULL `sectional` is GBGB's own: the source sends `resultSectionalTime` as JSON `null`, no stored copy has a value, and nothing fails to parse. About 20% of race runs have none (772,092 of 3,934,171 ran in resulted races); the share with one falls from 88% in 2014 to 66% in 2026. A race has a sectional for every runner or for none (under 0.5% mixed).
  - Races under 300 m never have one (25 track x distance combinations, 220-305 m). Sprints grew from 5% of runs in 2014 to 30% in 2026, which explains most of the fall.
  - From 300 m, 92-95% a year have one. Gaps cluster in long trips (640-660 m) and at some tracks and distances, e.g. track 20 at 480 m before Mar 2020 (6% have one).
  - Treat `sectional` = 0 as missing too. Answer to VarLabLegacy: `docs/SECTIONAL_COVERAGE_ANSWER.md`.
  - `distance_m` = 0 on 17,352 races; 60, 100 or 150 m on 17,231 (possibly real hand-slip trials); 5,000 m on 2. Among races (not trials) with runners, 7 have 0, 9 or 37 m, as GBGB and thedogs.co.uk publish them, with no other source (58410, 69783, 171924, 220692, 758123, 1038613, 1094082; `docs/RACE_DISTANCE_ANSWER.md`). They are not corrected or imputed.
  - `btn_lengths` above 50 on 60 runs (up to 2,500).
  - Before Jun 2019 the thedogs.co.uk race-day detail line also carries a weight (`raw.td_run.detail_raw`); it is not used.

### F4. Race comments
- **What:** comments carry running-style information as comma-separated abbreviations.
- **Handling:** `comment_raw` is kept **exactly** as published, with commas, case, `&` and brackets. It is never cleaned. Any later parsing must write new columns.

### F5. Seasons (bitches)
- **What:** `dogSeason` has many formats: `02.Sp.24`, `Unknown`, `Suppressed`, `Spayed Ap.24`, `FalseHt …`, `WhelpdLttr …`, and in older years `Retired <date>`. Month codes are not standard (JA, FB, MR, Ap, Sp, …).
- **Scale:**
  - Season 781,815
  - Unknown 634,447
  - Suppressed 561,917
  - Spayed 16,265
  - FalseHeat 10,518
  - WhelpedLitter 3,513
  - Retired 225
  - 31 values such as `02.Ap.` have no year and are listed in `core.parse_issue`.
- **Handling:** the fields are `season_status`, `season_date` and `season_month_only`.

### F6. Dog origin (new field)
- **What:** `dogOrigin` (Ir / Br / O) has been published only since July 2026.
- **Handling:** it is stored as `dog_origin`. Older runs have none.
- **Rule:** don't treat a missing origin as unknown before July 2026.

---

## Prizes and bets

### P1. Prize money
- **What:** the prize string lists 1st, 2nd, and sometimes 3rd–6th places, then "Others", trainers' prizes, BGRF added money and a race total. "Others" is paid to every runner without a listed place, when the stated total supports it.
- **Source problems:**
  - The `£` sign is stored as U+FFFD in some years and as a real `£` in others.
  - Strings are cut off at about 100 characters.
  - One value is plain text: "Others £MIDWAY NICK".
- **Handling:**
  - Each race gets `prize_total_calc`, computed on dogs declared and on dogs that ran, and compared with `prize_total_stated`.
  - Each dog gets `prize_won`: its listed place amount, otherwise the "Others" amount if it ran, otherwise 0.
  - A withdrawn dog's share goes to `prize_unallocated`.
  - Dead heats split the prizes for the shared places.
- **`prize_check` in races:**

  | Value | Races | Meaning |
  |---|---|---|
  | `ok_declared` | 599,602 | Total matches, counting declared dogs |
  | `ok_ran` | 18,179 | Total matches, counting dogs that ran |
  | `no_prizes` | 37,921 | No prize string |
  | `no_total` | 25,269 | No total stated |
  | `mismatch` | 7,065 | Total matches neither count |
  | `truncated` | 4,228 | Prize string cut off |

- **Rule:** QA checks the sums for `ok_*` races. Use prize values only for those races.

### P2. Forecast and tricast
- **What:** the source gives each bet as text: a combination of traps in finishing order, then the dividend in pounds. For example, `(2-1) £4.57` is a forecast (trap 2 won, trap 1 second), and `(1-2-3) £35.54` is a tricast.
  - **Several combinations:** a race can declare more than one, usually after a dead heat, e.g. `(6-4-3) £35.54, (6-4-5) £41.31`.
  - **Exact repeats:** some combinations are repeated in the source, e.g. `(6-4) £27.44, (6-4) £27.44`.
- **Scale:** races only; trials have no bets.

  | | Races with the bet | More than 1 combination | Dividend £0.00 | Empty text |
  |---|---|---|---|---|
  | Forecast | 685,155 | 5,118 (another 2,628 only repeat the same combination) | 9 (all 2-runner races) | 207 |
  | Tricast | 656,067 | 7,528 | 115,511 | 29,295 |

  - **£0.00 means no dividend was declared,** usually because the field was too small. 89% of £0.00 tricasts come from races with 5 or fewer runners, and only 49 from 6-runner races. Their share has grown, from 5–13% of tricasts a year in 2014–22 to 27% in 2023 and 47% in 2026.
- **Handling:**
  - **Storage:** `core.race` keeps the text (`forecast_raw`, `tricast_raw`) and the parsed lists (`forecast_combos` / `forecast_dividends`, `tricast_combos` / `tricast_dividends`).
  - **`model.race`** splits the **first** declared combination into separate fields:
    - `forecast_p1` and `forecast_p2`: the traps placed 1st and 2nd;
    - `forecast_dividend`;
    - `tricast_p1`, `tricast_p2` and `tricast_p3`;
    - `tricast_dividend`;
    - `forecast_n_combos` and `tricast_n_combos`: how many distinct combinations were declared.
  - **Dividends** are in pounds, and are NULL when the source shows £0.00.
  - **`model.race_bet`** has one row per declared combination, with exact repeats removed: `bet_type`, `combo_no`, `p1`, `p2`, `p3`, `dividend` (NULL for £0.00), `dividend_published` (as in the source) and `no_dividend_declared`.
- **Checked:**
  - In 677,395 of 677,409 single-combination forecasts, `forecast_p1` / `forecast_p2` are exactly the traps placed 1st and 2nd.
  - The one clean mismatch is race 204173 (24 Mar 2016), whose forecast reads (4-5) when the result shows 5 then 4. QA reports it on every run. The other differences are dead heats.
- **Rule:**
  - When `*_n_combos` > 1, use `model.race_bet` rather than the single fields on `model.race`.
  - Treat a NULL dividend as "no dividend declared", not as zero return.

---

## Time and joins

### T1. Off time and the Betfair join
- **What:** `racetime_number` is the off time in minutes after midnight (10:15 = 615). It joins races to Betfair markets, which have no race numbers. `race_no` is the actual race order.
- **Scale:**
  - Trials have no off time.
  - 1,719 races have no off time.
  - 100 meetings have two races sharing an off time.
- **Time zone:** GBGB publishes **UK local time**, which is GMT in winter and BST in summer.
  - Checked 8 Dec 2026: each track's typical first-race time stays the same all year (e.g. Hove 14:23 and Sheffield 14:31 in every month of 2023–25). With UTC times, summer starts would show an hour earlier.
  - Betfair Exchange times, such as `marketStartTime`, are **UTC**. Its time-zone field gives the local zone, Europe/London for UK greyhounds.
- **Handling:** `model.race` adds:
  - `off_datetime_local`: the race date plus the published off time.
  - `off_datetime_utc`: converted with the Europe/London rules, which handle both clock-change days.
  - `racetime_number_utc`: minutes after midnight in UTC, 60 less than `racetime_number` during BST.
  - `is_bst`: whether the race falls in summer time.
  - `racetime_number` stays as published.
- **Rule:** join Betfair on `track_id` + `off_datetime_utc`, or on the UTC date + `racetime_number_utc`, matching dogs by `dog_name_key`.
- **Tested 9 Dec 2026** against the tracker's Betfair logs: the scheduled off is the published GBGB off time in winter, summer and on clock-change days. **Confirmed 10 Dec 2026** with LiveData ([B6](#b6-linking-livedata-races-to-gbgb-races)), whose scheduled start carries its UTC offset: 408,963 of 408,966 linked races start at exactly the GBGB off time.
- **Known bad value:** one race has an off time of 00:00 (22 Sep 2022, track 21, race 13). It is a placeholder, and in UTC it falls on the previous day. Every other off time is between 08:00 and 22:59.

---

## Exchange prices (Betfair, Betdaq)

**B1–B4 (retired 10 Dec 2026).** These entries described Betfair prices taken from the MATLAB tracker's CSV logs (`E:\LOGGER\Matlab\UK_GR` and `UK_GH`). Those logs had no dog names, no clock time after mid-2018, and only the best price. They have been replaced by the tracker's LiveData logs (B5–B8), which are now the only exchange price source. The old loader is kept, unused, in `data/retired/matlab_betfair/`. Its tables (`raw.bf_file`, `raw.bf_race`, `raw.bf_snap`, `ref.bf_track_map`) have been dropped. The IDs B1–B4 are not reused.

### B5. Source: the tracker's LiveData logs
- **What:** exchange prices logged by the user's own tracker in `E:\LOGGER\TRACKER\UKGH\LiveData` (read only). There is one JSON file per race per loop, a loop every few seconds from about 240 s before the scheduled off until the market suspends. 21 Mar 2017 – today.
  - `0. Archive\<yyyymmdd>.rar`: real RAR files up to Apr 2019, then ZIP files with a `.rar` name.
  - A few days have an alternate copy, `<yyyymmdd> (<yyyymmdd>).rar`, or a copy in `1. Unusual`. The copy with the most races is used.
  - Recent days are unarchived `<yyyymmdd>` folders. The current day is skipped until it is complete.
- **Fields read (a strict allowlist):**
  - exchange prices and volumes;
  - market status and total matched;
  - the race and runner fields needed for mapping: track name, date, scheduled start, race number, distance, trap and dog name.

  Every other field in these files (trainer, form, breeding …) is unreliable and is **never read or stored**. The race-card files (`InitialLoads`) are not read.
- **Exchanges** (`exchange` column):
  - **`BF`, Betfair:** win, place and exacta (forecast) markets. Best and second-best back and lay price, with the money available at each. Each market has a suspended flag, an in-play flag and its total matched.
  - **`BD`, Betdaq:** win and place. Best three back and lay prices. There is no suspended flag. Only 22 Jun 2018 – 29 Jun 2023, and not on every day in that period.
- **Not in the logs:** last traded price, BSP, traded volume per runner or price, and Betfair market or selection ids.
- **Loaded (10 Dec 2026):**
  - 3,421 day files, 36.4 million loop files, 410,040 races.
  - 7 loop files were unreadable (corrupt JSON), and 662 races have no usable prices.
  - `model.bf_price` has 68.8 million rows, `model.bf_exacta` 109 million and `model.bf_market` 15.9 million.
- **Format quirks:**
  - `-32767` and `_ERROR_` mean missing. Prices ≤ 1 and negative volumes are treated as missing.
  - Betdaq writes market names in mixed case (`Win`); they are upper-cased.
  - Loop `-32767` is the initial card load and is skipped.
  - When a loop number appears twice, the later request time is kept.
  - The 2017 files name the dog field differently; both names are read.
- **Code:** `gbgb/load_livedata.py` (`load-livedata`). RAR days are streamed through `UnRAR p`, and nothing is written to disk. Only the snapshot points (B7) are stored, in `raw.ld_race`, `ld_runner`, `ld_market`, `ld_price` and `ld_exacta`. The daily `update` (mode lite) loads only days from the last 7 that are not yet loaded; a day that is archived, re-copied or missing for longer is picked up by `update --mode all`, which re-checks the last 60 days. So exchange data for a past day is only as complete as the last `--mode all` run (see `docs/DECISIONS.md`, 2026-12-10).

### B6. Linking LiveData races to GBGB races
- **What:** LiveData uses its own race and runner ids. Each race has a track name and a scheduled start in UK local time, with its UTC offset.
- **Handling:**
  - **Track map:** `ref/ld_track_map.csv` maps the 28 LiveData track names to GBGB tracks (`ld-track-map --write`). It is derived from races with the same date, the same start minute and an equal distance. All 28 were checked:
    - BRIGHTON & HOVE → Hove, MONMORE GREEN → Monmore and PELAW GRANGE → Star Pelaw.
    - Wimbledon's last night (25 Mar 2017) ran at the same minutes as Newcastle; the distance check separates them.
  - **Link:** same mapped track, LiveData scheduled start within 120 s of the GBGB `off_datetime_local`, races only (no trials), nearest race. When two LiveData races claim one GBGB race, the nearer one keeps it. Every trap with prices must be a declared trap in the GBGB race.
  - Runners are matched by trap. Prices are kept only for runners that ran (`ran`, `disqualified`, `dnf`).
  - `model.bf_price.dog_id` is the main dogId, as in `model.run` ([D1](#d1-a-dog-can-have-more-than-one-dogid)). Before 11 Dec 2026 it was the dogId as published, so 1,357 runners of 58 re-issued dogs did not join to `model.run`.
  - **Dog-name check:** the LiveData dog name is compared with the name as raced (`dog_name_key`). `model.bf_price.name_ok` is false where they differ, and `model.race_bf.bf_n_name_mismatch` counts those traps per race. A mismatch is almost always a reserve that ran in place of the dog on the card, so the price may be for the declared dog. 2,952 linked races (0.7%) have one or more. They are concentrated in 2017 (1,412 runners) and 2018 (987); from 2020 there are under 80 a year.
- **Result (10 Dec 2026):** 408,966 of 410,040 LiveData races are linked (99.7%). Details per race are in `core.bf_race_link`. Not linked:
  - 662 with no prices;
  - 358 with no GBGB race in the window, mostly abandoned meetings or meetings GBGB does not have (e.g. Towcester's evening card on 17 Mar 2018);
  - 41 with priced traps not declared in GBGB;
  - 13 that lost a race claimed by a nearer one.
  - Linked races start at the same time on both sides: 408,963 with a difference of 0 s, and 3 with 1–60 s.
- **Validation:** the shortest-priced dog on the Betfair win market at the off is the GBGB SP favourite in 91.9% of linked races (374,571 of 407,630). On sample months, the Betfair win back prices matched the retired tracker CSV prices in over 99.7% of rows.

### B7. Snapshot points and coverage flags
- **Points** (`model.bf_price.point`):
  - `m120`, `m105` … `m015`, `sched`: 120 … 15 and 0 s before the **scheduled** off (`offset_s` −120 … 0).
    - Each point uses the latest loop at or before it (`loop_secs` ≥ the point).
    - The point is empty when that loop is more than 15 s older than the point, or when the Betfair win market was suspended or in play on it.
  - `off`: the last loop with a valid Betfair win market (B8).
- **Flags** (`model.race_bf`, one row per GBGB race), `<bf|bd>_<market>_<point>`:
  - **`bf_win`, `bf_place`, `bd_win`, `bd_place`:** true when **every runner that ran** has a back price at that point. For Betfair the market must also be valid.
  - **`bf_exacta`:** the market is valid and at least one trap pair is priced.
  - **`*_off`:** also needs `bf_off_basis = 'suspended'`.
  - `has_bf` marks any linked race. `bf_win_off_n_priced`, `bf_place_off_n_priced` and `bf_n_ran` show partial coverage.
- **Coverage of GBGB races** (race_kind = race; 2017 from 1 Mar; 2026 to 8 Dec):

  | Year | Races | has_bf | % | win off | win sched | win m060 | win m120 | place off | place m060 | exacta off | Betdaq win off |
  |---|---|---|---|---|---|---|---|---|---|---|---|
  | 2017 | 48,200 | 29,009 | 60.2 | 20,148 | 28,446 | 28,456 | 28,349 | 20,029 | 24,343 | 18,428 | 0 |
  | 2018 | 60,236 | 42,192 | 70.0 | 37,764 | 41,585 | 41,830 | 41,867 | 37,652 | 40,985 | 35,526 | 20,463 |
  | 2019 | 60,709 | 42,972 | 70.8 | 38,880 | 41,825 | 42,380 | 42,408 | 38,804 | 42,292 | 36,119 | 38,729 |
  | 2020 | 42,119 | 33,390 | 79.3 | 29,910 | 32,141 | 32,917 | 32,967 | 29,858 | 32,902 | 29,230 | 29,112 |
  | 2021 | 50,167 | 44,303 | 88.3 | 38,713 | 43,646 | 44,010 | 43,937 | 38,625 | 44,000 | 37,702 | 29,532 |
  | 2022 | 49,572 | 42,404 | 85.5 | 37,352 | 42,023 | 42,263 | 42,264 | 37,188 | 42,252 | 35,982 | 37,282 |
  | 2023 | 52,666 | 40,782 | 77.4 | 33,459 | 40,401 | 40,625 | 40,607 | 33,358 | 40,623 | 31,841 | 15,812 |
  | 2024 | 53,734 | 44,209 | 82.3 | 35,972 | 43,324 | 43,605 | 42,995 | 35,706 | 43,602 | 33,426 | 0 |
  | 2025 | 50,429 | 46,321 | 91.9 | 38,185 | 45,787 | 46,109 | 46,074 | 37,551 | 46,095 | 35,321 | 0 |
  | 2026 | 44,104 | 41,624 | 94.4 | 34,829 | 41,235 | 41,520 | 41,524 | 34,419 | 41,514 | 32,447 | 0 |

  - The `off` flags are lower than the other points because they need `suspended` (B8).
  - The tracker did not follow every meeting. The races it missed have no prices.
- **Rule:** select races with the flags you need, e.g. `WHERE bf_win_m060 AND bf_place_off`. Do not treat a missing price as a drifting or unbacked dog. For strict work, also require `bf_n_name_mismatch = 0`, or drop rows where `name_ok` is false.

### B8. The "off" point is a proxy
- **What:** the logs give seconds to the **scheduled** off, not the actual off.
- **Handling:** `off` is the last loop on which the Betfair win market was valid (not suspended, not in play). `bf_off_basis` says how the log ended:
  - `suspended` (346,220 races): a later loop shows the market suspended, i.e. the off. The median off point is 19 s after the scheduled off (5–95%: 81 s after to 1 s after).
  - `log_end` (63,158 races): the log stopped while the market was still valid. The median stop is 24 s after the scheduled off; some stop at about 180 s after it (the tracker's time-out, e.g. for a delayed race). The off price may come from before the real off.
  - NULL (662 races): no valid loop.
- **Rule:** `*_off` flags are true only for `suspended`. The `off` rows in `model.bf_price` are kept for every basis; use `model.race_bf.bf_off_basis` to choose.
- **`loop_secs` / `bf_off_secs`:** seconds before (+) or after (−) the scheduled off of the loop used. `bf_off_utc` is the clock time (UTC) at which those prices were requested.
- **Outliers in `loop_secs` of the `off` point (checked 26 Dec 2026):** every `suspended` race lies between 240 s before and 179 s after the scheduled off. The full range (80,846 s before to 35,390 s after) comes from 34 `log_end` races (469 `off` rows), which the `*_off` flags already exclude:
  - 15 races (13 on 15 Sep 2017 at track 4, 2 on 14 Oct 2017 at track 26) were logged only the evening before, at about 23:02, so their "off" price is up to 22 hours early.
  - 2 races (1 Jul 2019, track 16): the log ended 16 to 19 minutes before the off.
  - 17 races (2017 to 2024): the tracker's seconds-to-off counter disagrees with the loop's clock time (`bf_off_utc`), by 6 minutes to about 10 hours.
  - If you use `off` rows from `log_end` races, drop those more than 300 s from the scheduled off.

---

## Track geometry

### G1. Track shape (`model.track_geometry`)
- **What:** GBGB publishes no geometry. Lap length, surface, bend description and a run to the first bend come from published pages (track pages on bettingodds.com, Wikipedia), curated by hand into `ref/track_geometry.csv` (DECISIONS 2026-12-12). Each row has `source_url`, `retrieved_on` and `confidence`; no page copies are kept.
- **Scale (2026-12-12):** 19 of 29 tracks have a row; 77% of races since 2017 fall in a period with a lap length. No figures were found for Valley, Belle Vue, Hall Green, Peterborough, Poole, Suffolk Downs, Wimbledon or Oxford (2022-26). Dunstall Park has a surface only. Crayford's source repeats Harlow's figures and is left out.
- **Handling:**
  - One row per track and validity period. `valid_from`/`valid_to` are inclusive; NULL `valid_to` = current. Without a known re-laying, a period spans the track's dates in the data.
  - A change in a track's standard distances is taken as a possible re-measure. Where the source lists the old distances, the row ends there: Central Park to 2023-07-01 (265/480 -> 277/491 m), Swindon to 2019-08-13 (480 -> 476 m), Towcester to 2020-05-28. Hove's source mixes old and new trips, so it is `confidence = low`.
  - `run_to_first_bend_m` here is a figure published **without** a race distance (usually the standard trip). Per-distance figures are in G2.
  - `confidence`: high = the track or GBGB; medium = a guide or secondary source (almost every row so far); low = sources disagree or the layout may have changed; derived = computed.
  - The build fails on a bad row (unknown track, value out of range, overlapping periods).
- **Rule:** published figures, not survey data. Join on `race_date BETWEEN valid_from AND coalesce(valid_to, DATE '9999-12-31')`. Treat NULL as unknown, never as zero, and filter or weight on `confidence`.

### G2. Track x distance (`model.track_distance`)
- **What:** bends, run to the first bend and the start-to-first-finish-line-crossing distance (what the away time, `sectional`, covers), from `ref/track_distance.csv` with the same provenance columns.
- **Scale (2026-12-12):** 12 rows (Hove, Newcastle, Nottingham, Sunderland, Perry Barr, Shawfield); 22% of races since 2017. `start_to_first_crossing_m` is not published by any source found, so it is NULL everywhere for now.
- **Handling:** a figure is attached to a distance only where the source names that distance or its bend count ("4-bend races"). `n_bends` from a bend count is matched to distances by distance / lap length (noted per row). QA checks that `start_to_first_crossing_m` = distance minus whole laps (within 3 m) and prints coverage.
- **Rule:** as G1. VarLab infers missing geometry from race times; this table is the sourced reference.

### G3. Hare (`model.track_hare`)
- **What:** hare side (`outside`/`inside`) and make per track, from the track-history pages on greyhoundracingtimes.co.uk (one page per track, its "inside or outside hare type" field), checked against bettingodds.com and Wikipedia. Same provenance columns as G1. Kept apart from G1 because the source differs and every track has a row.
- **Scale (2026-12-12):** all 29 tracks. 28 are outside; only Valley is inside (Sumner), from a 2019 page written before it joined GBGB, so `confidence = low`. Makes: swaffham 19, bramich 1, mcgee 1, sumner 1, NULL 7.
- **Handling:**
  - No page dates a hare change after 2010, so each row spans the track's dates in the data.
  - `hare_make`: `swaffham` includes "Swaffham McGee/McKee"; `mcgee` is McGee/McKee without Swaffham. Where sources disagree on the make (Doncaster, Nottingham, Oxford, Poole, Shawfield, Star Pelaw), `hare_make` is NULL and `notes` gives both readings. Dunstall Park's make is not published.
  - Suffolk Downs is `low`: its page predates the 2022 reopening.
- **Rule:** join as G1. With almost no inside hares, `hare_side` carries little signal; treat `hare_make` as a weak, partly unknown label.

---

## Source and loading

### S1. Results are revised
- **What:** GBGB corrects results after publishing them.
- **Handling:**
  - Every version of a meeting file is kept in `raw.source_file` (`revision_no`, `is_current`), and changed fields are logged in `raw.revision_log`.
  - `core` and `model` always show the latest version.
  - `update --fetch-days N` re-fetches the last N days from the GBGB API and saves only files that changed. They go to the fetch folder, never the source archive.
  - What changes: in the first 7-day re-fetch (8 Dec 2026), 16 of 144 meetings had changed. The changes were runners' pedigree (sire, dam, birth month, colour, sex), trainer, owner and season details being filled in or corrected. Date pages from months earlier (e.g. 14 Jun 2025) also differ from the archived copies, so corrections can arrive long after the race.
  - GBGB now names the Pelaw track "Star Pelaw". The archive's file names say PELAW GRANGE, and the fetcher keeps that name. Its JSON is already mapped to track 22 (see D7).
- **Rule:** recent results can change. Rebuild features after an update, and don't treat them as fixed.

### S6. GBGB rewrites past results with current trainer, owner and dog name
- **What:** GBGB's results pages show each dog's **current** trainer, owner, name and season status, not the values on race day. When a dog changes trainer or owner, or is renamed, its past results change too.
- **Scale:** measured with a 60-day re-fetch on 8 Dec 2026, covering 9 Oct to 7 Dec. The archive copies had been scraped about 7 days after each race.
  - 893 of 1,264 meetings had changed. For races 2–8 weeks old, 65–90% of meetings had changed.
  - 3,452 entries changed:
    - **Filled in later:** 1,651 entries, nearly all trials (1,650), had blank sire, dam, birth month, colour, sex, trainer and owner that were filled in afterwards.
    - **Replaced with current values:** 1,111 trainer names, 359 owner strings and 56 dog names on past runs. In every case the new value is the dog's current one (e.g. Slippy Coleman → Gettobedbill on an October run). 307 season statuses were also replaced.
    - **Rare real corrections:** 6 race comments in one race were rewritten, 1 trial gained a class and going, and runners were swapped in 2 trials.
  - Finishing positions, times, SP, distances and prizes did not change.
- **Before June 2019 the archive holds values as at 30 May 2019, not race-day values.** Results up to 31 Mar 2019 were bulk-scraped on 30 May 2019. Results from April 2019 onwards were scraped about 7 days after each race.
  - Changes between consecutive runs of the same dog, per 1,000 runs:

    | Period | Trainer | Owner | Dog name |
    |---|---|---|---|
    | 2014–2018 | 0.00 (4 changes in 2.04M runs) | 0.00 | 0.00 |
    | Jan–Apr 2019 | 0.06 | 0.04 | 0.00 |
    | Jun 2019 onwards | about 7–9 | about 3 | about 0.35 |

  - In other words, every run before about May 2019 shows the trainer, owner and name the dog had on 30 May 2019, or at its last run if it had retired. Transfers, ownership changes and renames before then are invisible and cannot be recovered from GBGB.
  - From June 2019 the values are those 7 days after the race, so transfers within that week are still lost.
  - **For modellers:** before June 2019, trainer and owner features use look-ahead (a dog's later trainer is applied to its earlier runs), and trainer form from that period is biased. Old-name matching (e.g. to Betfair) fails for dogs renamed before May 2019. Restrict trainer and owner studies to June 2019 onwards, or treat earlier values as "connections as at mid-2019".
- **Handling (from 8 Dec 2026):** `core.run` takes dog name, trainer, owner and season from the **first published** version of each run: the earliest stored copy (by scrape time) with a non-blank value. Blanks filled in later are therefore still picked up.
  - The latest copy's values are kept in `dog_name_latest`, `trainer_name_latest`, `owner_name_latest` and `season_raw_latest`.
  - `model.run.connections_rewritten_later` is true where a later copy differs. At the first rebuild this covered 1,661 runs (9 Oct–7 Dec 2026): 1,130 trainers, 370 owners, 80 names and 321 seasons restored.
  - `model.run.connections_lag_days` is the number of days from the race to the first scrape of its meeting. It is about 7 from April 2019 and up to about 1,950 for 2014. **Filter `connections_lag_days <= 8` for race-day connections.**
  - Pedigree is unaffected: it comes from `core.dog` (latest values, D3).
  - All versions are kept in `raw`. The fetcher also keeps each replaced JSON file under `<fetch dir>/Revisions/`, which the loader does not read.
  - Trade-off: a genuine correction of a trainer or owner would be ignored. In the 60-day measurement every replacement was the dog's current value, so none were seen.
- **Race-day trainers from thedogs.co.uk (from 9 Dec 2026):** the thedogs.co.uk HTML pages (`F:\UK GH FILES\thedogs.co.uk Files`, saved the day after each race, read only) are loaded into `raw.td_file` / `raw.td_run` for 2014 to 21 May 2019 with `gbgb load-thedogs`. That is 2.43M runner rows, including the race-day detail line (season, weight) and comments.
  - **Matching:** each row is matched to `core.run` on track + date + dog name key (trap breaks ties), giving `core.run_thedogs`: 2.16M runs. Do not join on off time: thedogs times are an hour late from 25 Mar to about 14 Apr 2018. Copies of the same page under two file names (HOVE / BRIGHTON & HOVE) are counted once. 'Unknown' trainers (about a third of trials) are left empty.
  - **In `model.run`:** `trainer_id` / `trainer_name_raw` are the **race-day trainer**. Where GBGB's copy was scraped more than 8 days after the race and thedogs has the run, the thedogs trainer is used. `trainer_source` = `thedogs` / `gbgb` / `gbgb_late`. GBGB's value is in `trainer_id_gbgb` / `trainer_name_gbgb`.
  - **Coverage:** before 2019, 97–98% of race runs and 59–69% of trial runs have source `thedogs`. 11–17% of those differ from GBGB's as-at-2019 trainer, mostly transfers that GBGB lost.
  - **What `gbgb_late` covers:** about 52k race runs before June 2019 that thedogs lacks, plus late GBGB scrapes after that: 442 meetings in 2020 (median 75 days late) and 316 in 2024 (median 19 days).
  - **Trainer names:** thedogs names go through the same name registry, so an identical name key is the same trainer. thedogs sometimes shortens initials (N Mcellistrim / N E M Mcellistrim). Names seen only on thedogs are paired with similar GBGB names in `review/candidates_thedogs_trainer.csv` for review. Most of them are trainers who retired before May 2019 and are genuinely separate people.
- **Owners (from 16 Dec 2026):** no source of race-day owners before Apr 2019 exists in what DBLab holds. The thedogs.co.uk pages have no owner field, the tracker LiveData has none, and no GBGB copy of a pre-Apr-2019 meeting was scraped before 30 May 2019. Owners for 2014 to Mar 2019 therefore stay as at 30 May 2019.
  - **Size:** owner changes between consecutive runs are 0.00 per 1,000 in 2014–2018, against about 3.4 per 1,000 from 2020. For dogs whose whole careers fall in Jun 2019 – May 2026, 7.4% of race runs had a different owner from the dog's owner at its last run (trainers: 15.5%). Expect about that share of pre-Apr-2019 owners to be wrong.
  - **In `model.run`:** `owner_source` = `gbgb` (first copy scraped within 8 days of the race) or `gbgb_late` (owner as at a later scrape), using the same 8-day rule as `trainer_source`. The update rule is already the same as for trainers: the first-published owner is kept (above).
  - **Rule:** for owner features, use `owner_source = 'gbgb'`, or treat `gbgb_late` owners as "owner as at the scrape" (look-ahead).

### S2. The same meeting saved twice
- **Scale:** 10 meetings appear in two files. 6 of them differ, e.g. a corrected date or updated trainer and owner details.
- **Handling:** the most recently scraped copy is used. The pairs are listed in `core.meeting_source_conflict`.

### S3. Fields that failed to parse
- **Scale:** 36 values, listed in `core.parse_issue`: 31 seasons without a year, 2 traps of `*`, 2 distances of `.`, and 1 prize.
- **Handling:** the raw value is kept and the parsed field is left empty. Nothing is silently dropped.

### S4. Schema drift
- **What:** new JSON keys are kept in `extra_json` in the raw layer, and QA reports them. The only one so far is `dogOrigin` (F6).

### S5. DatePages
- **What:** DatePages files list winners only. They are used as a cross-check: the winners match core exactly in both directions. They are not a data source.

---

## Interface for downstream projects

Projects that compute variables or models from this data (e.g. VarLab, `E:\Claude\RacingLab\VarLab`) follow these rules:
- **Values are as published.** DBLab restores race-day values GBGB later overwrote (S6: first-published trainer, owner, dog name and season; thedogs.co.uk trainers before Jun 2019) and links identities, but it does not screen values for plausibility (F3). Screen them in your own project.
- **Read `model.*` only.** Never read `core.*`, `raw.*`, `res.*` or `ref.*`; those can change shape without notice. Every rule in this register that matters to a modeller is already applied in `model.*`, or is visible there as a column (e.g. `trainer_source`, `connections_lag_days`, `pedigree_differs_race_day`).
- **Attach read-only:** `ATTACH 'E:/Claude/RacingLab/DBLab/data/gbgb.duckdb' AS src (READ_ONLY)`. DuckDB allows one writer, so run after the daily update (06:00 scheduled task). While an update is running the file is locked; retry later.
- **Check `model.contract` first.** It has one row:
  - `contract_version`: **minor** changes when a `model.*` column is added; **major** changes when one is renamed, removed or changes meaning. A downstream project should refuse an unknown major version.
  - `build_id`: increases with every core build. Store it with anything computed, so you can tell when the source was rebuilt.
  - `built_at`, `data_to` (latest race date) and `data_notes_updated` (latest change-log date below).
- **Refer to entries by ID** (D3, S6 …) in downstream code and notes, so a change here can be traced to the variables it affects.
- **Changing the interface:**
  - Change `gbgb/sql/model_views.sql`.
  - Bump `MODEL_CONTRACT_VERSION` in `gbgb/config.py`.
  - Refresh `tests/model_contract_columns.csv` (`python tests/test_model_contract.py --update`).
  - Add a change-log row below.

---

## Keeping this register up to date

- **Who updates it:** whoever finds a new quirk or changes how one is handled updates this file in the same change.
- **Adding an entry:**
  - Give it the next ID in its section (D, R, F, P, T, G, S, B).
  - Use the same layout: **What / Scale / Handling / Rule**.
  - Don't renumber existing entries; other notes refer to them.
- **Refreshing figures:**
  - `qa` prints the current values (status counts, `prize_check`, entities, pending reviews, race-day pedigree differences). They are stored in `core.qa_result`.
  - Update the figures after a big change, and put the date at the top.
- **Changing a rule:**
  - If a rule is enforced by a `model.*` view, change `gbgb/sql/model_views.sql` and its column comments in the same change.
  - The views are rebuilt at the end of every `build-core`.

| Date | Change |
|---|---|
| 2026-12-08 | Register created. Added model views (dog_uid as dog_id, dog-level pedigree, duplicate entries removed) and D1–S5. |
| 2026-12-08 | T1: time zone checked (GBGB = UK local, Betfair = UTC). Added UTC off-time columns to model.race. |
| 2026-12-08 | P2: forecast/tricast split into P1/P2/P3 and dividend (model.race, model.race_bet); £0.00 = no dividend declared. |
| 2026-12-08 | S1: fetcher added (update --fetch-days N); notes on what revisions change. |
| 2026-12-08 | S6: GBGB rewrites past runs with current trainer/owner/name (60-day re-fetch measured). |
| 2026-12-09 | Interface for downstream projects: model.contract (version 1.0), read model.* only, attach read-only. |
| 2026-12-09 | S6: thedogs.co.uk loaded as race-day trainer source before Jun 2019; model.run.trainer_source. |
| 2026-12-08 | S6: core.run uses first-published name/trainer/owner/season; *_latest columns, connections_lag_days; thedogs.co.uk assessed. |
| 2026-12-08 | S6: pre-June 2019 values are as at the 30 May 2019 bulk scrape (zero trainer/owner/name changes 2014–2018). |
| 2026-12-09 | B1–B4: Betfair pre-off prices from the UK_GR tracker archives (Aug 2017 – May 2024): model.bf_price, model.race_bf coverage flags; contract 1.1. T1 join tested. |
| 2026-12-09 | B1–B4: UK_GH tracker added (Jul 2024 – today; BetGrid period linked by race order, off_basis no_flag); daily update loads new UK_GH days. |
| 2026-12-10 | B1–B4 retired: Matlab tracker CSV prices replaced by the tracker's LiveData logs, the only exchange price source. raw.bf_* and ref.bf_track_map dropped. |
| 2026-12-10 | B5–B8: LiveData prices (Mar 2017 – today): Betfair win/place/exacta at two price levels, Betdaq win/place (Jun 2018 – Jun 2023); model.bf_market, model.bf_exacta, name_ok and bf_n_name_mismatch; link by track name + scheduled start; contract 2.0 (columns renamed and removed). |
| 2026-12-10 | T1: UTC join confirmed with LiveData start times (offset included). |
| 2026-12-11 | B6: model.bf_price.dog_id is now the main dogId (was the published dogId for 1,357 runners of 58 re-issued dogs). Same columns, contract unchanged. Found by VarLab's contract check. |
| 2026-12-16 | S6: model.run.owner_source (gbgb / gbgb_late), no race-day owner source before Apr 2019; contract 2.2. |
| 2026-12-23 | What DBLab checks and does not check: new section, and rule 10 (screen values yourself). |
| 2026-12-23 | F3: missing sectionals are the source's (JSON null; none under 300 m), not the parser's. Requested by VarLabLegacy. |
| 2026-12-23 | F3: values are as published, not screened; known implausible weights, times, sectionals, distances and beaten lengths listed. Contract 2.3 (weights outside 18-45 kg as NULL, weight_raw) was live 08:56 to about 10:00 on 23 Dec and is withdrawn; back to 2.2. Screening is VarLab's (its own weight screen; other values noted in docs/requests/VARLAB_data_screening.md). |
| 2026-12-23 | R2 and rule 5: a race's field is the dogs that took part; `n_declared` is never a field size (RacingLab rule, root CLAUDE.md). |
| 2026-12-26 | B8: the outliers in the `off` point's `loop_secs` explained (34 `log_end` races, already outside the `*_off` flags). |
| 2026-12-28 | F3: seven races with a distance of 0, 9 or 37 m are the source's; no correction (VarLab request). |
| 2026-12-12 | G1-G3: model.track_geometry, model.track_distance and model.track_hare (curated from published sources, validity periods, provenance per row); contract 2.1. Requested by VarLab. |
