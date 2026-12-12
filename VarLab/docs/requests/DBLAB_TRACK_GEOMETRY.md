# Request to DBLab: track geometry (and bend positions)

From VarLab, 2026-12-11. For a DBLab chat to discuss and plan; nothing here is decided for DBLab.

## Why

VarLab wants track shape as a feature dimension and as a cross with trap and run style: how tight a track's bends
are changes how much the draw and early pace matter. GBGB's data has no geometry. Also, the away time (`sectional`)
is clocked at the first crossing of the finish line, whose distance from the start is fixed per track × distance and
not published, so away times can't be turned into speeds or compared across distances without it.

**Network source:** the human approved sourcing this table online (2026-12-11, in the VarLab chat). DBLab should
record that in its own `docs/DECISIONS.md` before fetching anything.

## What VarLab would like

Two views behind `model.contract` (a minor version bump, e.g. 2.1), one row per track and one per track × distance,
with validity dates because tracks get re-laid and re-measured.

**`model.track_geometry`**, one row per track and validity period:

| Column | Meaning |
|---|---|
| `track_id` | as in `model.race` |
| `valid_from`, `valid_to` | dates the geometry applies (NULL `valid_to` = current) |
| `circumference_m` | lap length |
| `home_straight_m`, `back_straight_m` | straight lengths, if published |
| `bend_radius_m` or `bend_severity` | radius if published, else a curated band (e.g. tight / medium / galloping) |
| `banking` | if known |
| `hare` | outside / inside / other: changes how runners break |
| `surface` | sand / other |
| `source_url`, `retrieved_on`, `confidence` | provenance per row; `confidence` high / medium / low |

**`model.track_distance`**, one row per track × race distance and validity period:

| Column | Meaning |
|---|---|
| `track_id`, `distance_m`, `valid_from`, `valid_to` | key |
| `n_bends` | bends run |
| `run_to_first_bend_m` | start to the first bend |
| `start_to_first_crossing_m` | start to the first finish-line crossing: the distance the away time covers |
| `source_url`, `retrieved_on`, `confidence` | provenance |

Partial is fine: NULL where unknown, every row with its source. Priority: tracks with races since 2017, then closed
tracks if the history needs them.

**Sources to try:** track websites, GBGB track pages, published track guides. No paid sources without asking the
human.

## Also: bend positions

Does GBGB's raw data hold a dog's position at each bend (or at any mid-race point)? If so, VarLab would like it in
`model.run` (e.g. `bend_positions` as text or one column per bend). VarLab reads only `model.*`, so it can't check.

## VarLab's side

VarLab will also infer geometry from the data (gaps between each track's standard distances, trap bias by track ×
distance, time per metre against other tracks), as a cross-check on the sourced table and a fallback where it is
missing.
