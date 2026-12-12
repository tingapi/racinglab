# Plan: track geometry and bend information (VarLab request of 2026-12-11)

Status: **G0 passed (2026-12-12)**; part A is next. Part B comes after A. The request is `VarLab/docs/requests/DBLAB_TRACK_GEOMETRY.md`. DBLab doesn't
write to VarLab's folder, so DBLab's answer goes in `docs/DATA_NOTES.md` and the contract.

## Facts from the data (2026-12-11)

- 28 tracks have raced since 2017 (29 since 2014), across 208 track × distance pairs. 102 pairs have at least 100
  races, and they cover 99.7% of races since 2017. The work is small enough to curate by hand.
- 72% of runs since 2017 have an away time (`sectional`).
- **Bend positions: GBGB has none.** The raw run record holds only the finishing position, sectional, run time
  and comment. The only unknown key in the raw JSON is `dogOrigin`. The comments name bends in shorthand (`Ld3To4`,
  `Crd1`, `Crowded3rdBend`), and 400,230 of 5.08M runs have an "Ld<n>" (led at bend n) pattern. See part B.

## Gate G0: before anything is fetched (passed 2026-12-12)

- Network sourcing is recorded in `docs/DECISIONS.md` (2026-12-12): public track, GBGB and guide pages, read only.
  No paid sources, no logins, and no automated crawling.
- Provenance is the URL and retrieval date only: no local copies of pages and no quotes.

## Part A: `model.track_geometry` and `model.track_distance` (contract 2.1)

**A1. Curated reference files, not a scraper.** With about 30 tracks and about 100 distances, hand curation with
sources is cheaper and easier to check than a scraper.

- `ref/track_geometry.csv`: `track_id, valid_from, valid_to, circumference_m, home_straight_m, back_straight_m,
  bend_radius_m, bend_severity, banking, hare, surface, source_url, retrieved_on, confidence, notes`.
- `ref/track_distance.csv`: `track_id, distance_m, valid_from, valid_to, n_bends, run_to_first_bend_m,
  start_to_first_crossing_m, source_url, retrieved_on, confidence, notes`.
- One row per value set and validity period. Leave a field empty where it's unknown. Each row records where it
  came from: `source_url` and `retrieved_on` only (no page copies or quotes). `notes` is for curation remarks.
- Validity dates start from `ref/track.csv`: relocations and renames (DATA_NOTES D7) start a new period, and so do
  re-layings and re-measurements found in the sources. Where nothing is known, `valid_from` is the track's first
  meeting in the data.
- `confidence`: high = the track or GBGB publishes the figure; medium = a published guide or a secondary source;
  low = two sources disagree, or the value was inferred from a plan; derived = computed (see A3).

**A2. Curation order:** the 102 common track × distance pairs (open tracks first), then the tracks that closed
since 2017, then rare distances. Stop at the gate below and review coverage.

**A3. Load, checks and views**

- `build_core.load_ref` loads both CSVs into `ref.*`, the same way as `ref/track.csv`. It validates them: the
  track_id exists, validity periods don't overlap for a key, the values are in range (circumference 300–600 m),
  and `confidence` is one of the allowed values. An invalid file fails the build, like an unmapped track.
- Consistency checks from DBLab's own data, used to find sourcing mistakes (VarLab does the full inference):
  - `start_to_first_crossing_m` should equal `distance_m − k × circumference_m` for some whole number k ≥ 0. A
    pair that breaks this is listed by QA. Where the circumference is known and the value isn't, it can be
    filled in with `confidence = derived`.
  - Within a track, the away time should get longer as `start_to_first_crossing_m` gets longer (median by
    distance). QA lists exceptions.
  - n_bends against the distance and circumference: a lap has 4 bends.
- QA coverage checks (WARN): the share of races since 2017 with a geometry row and with a distance row; races
  whose date isn't covered by any validity period.
- Views `model.track_geometry` and `model.track_distance`: typed columns, joined to races on
  `race_date BETWEEN valid_from AND coalesce(valid_to, DATE '9999-12-31')`. `MODEL_CONTRACT_VERSION` becomes 2.1
  (additions only), with `tests/model_contract_columns.csv` updated.
- DATA_NOTES gets a new section, "Track geometry" (G1 / G2). It covers sources and confidence, NULL meaning
  unknown, and how to join on validity dates. It says these are published figures, not survey data.

**Gate G1:** a coverage table (track × distance, filled or empty, confidence) for the human to review before
the views are published.

## Part B: bend information from race comments (optional, separate gate)

There's no per-bend position to publish. The comments do record some bend events:

- **B1. Profile first:** split `comment_raw` into tokens, count them, and list those that carry a bend number
  (`Ld3`, `Ld3To4`, `Crd1`, `Bmp2`, `Crowded3rdBend` …). This gives a coverage estimate (share of runs, by year).
- **B2. Token dictionary:** `ref/comment_tokens.csv` (token → event, e.g. led / crowded / bumped / checked; bend
  rule), reviewed by the human.
- **B3. New columns only** (DATA_NOTES F4: `comment_raw` stays exactly as published): e.g.
  `core.run.led_bends INTEGER[]` and `trouble_bends INTEGER[]`, published in `model.run` as contract 2.2.
- **Gate G2:** the human decides from B1's coverage whether B2 and B3 are worth doing.

## Answer to VarLab

When A or B is published, DATA_NOTES and the contract version are the answer, because VarLab reads only those.
Until then, the human passes on this: no per-bend positions exist in GBGB data; part B may give partial bend
events from comments; geometry is planned as contract 2.1.

## Answered by the human (2026-12-12)

1. The network approval applies to DBLab: yes (recorded in `docs/DECISIONS.md`).
2. Provenance: URL only (with the retrieval date the contract asks for), no page copies.
3. Part B: after part A.
