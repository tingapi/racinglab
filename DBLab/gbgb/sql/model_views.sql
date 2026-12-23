-- Model layer: the views modellers should query. Rebuilt at the end of every core build.
-- Rules (see docs/DATA_NOTES.md for the reasons and the full list of data quirks):
--   * dog_id is the MAIN dogId (core.run.dog_uid). GBGB sometimes re-issues a dog a new
--     dogId; the id GBGB used on the day is kept as source_dog_id.
--   * sire_id / dam_id / sex / colour / born come from the dog (core.dog: latest pedigree),
--     not from the race-day record, which can be wrong or missing. Race-day values are
--     kept with a _race_day suffix for audit only.
--   * entries marked duplicate_entry (the same dog listed twice in a race) are removed.
--   * trials are included and flagged (race_kind = 'trial'); model.run_race has races only.
--   * dog name, trainer, owner and season are as FIRST published (GBGB later overwrites them
--     with current values, DATA_NOTES S6). connections_lag_days = days from the race to the
--     first scrape: before Jun 2019 it is large (values as at 30 May 2019, not race day).
--   * trainer_id / trainer_name_raw are the RACE-DAY trainer: where GBGB's copy was scraped
--     more than 8 days after the race, the trainer from thedogs.co.uk (saved the day after
--     the race) is used when available. trainer_source says which; GBGB's value is kept
--     in trainer_id_gbgb / trainer_name_gbgb.
--   * weight_kg is NULL when GBGB gives no weight (blank or 0) or one outside 18-45 kg
--     (keying errors); the published text is in weight_raw (DATA_NOTES F3).
--   * owners have no race-day source before Apr 2019: owner_source = gbgb_late marks owners as
--     at a late scrape (30 May 2019 for 2014 to Mar 2019), which carry look-ahead.
CREATE SCHEMA IF NOT EXISTS model;

CREATE OR REPLACE VIEW model.run AS
SELECT r.race_id, r.meeting_id, r.race_date, r.track_id, r.race_kind, r.trap, r.trap_handicap,
       r.dog_uid AS dog_id,
       r.dog_id AS source_dog_id,
       r.dog_name_raw, r.dog_name_clean, r.dog_name_key,
       CASE WHEN use_td THEN td.td_trainer_id ELSE r.trainer_id END AS trainer_id,
       CASE WHEN use_td THEN td.td_trainer_raw ELSE r.trainer_name_raw END AS trainer_name_raw,
       CASE WHEN use_td THEN 'thedogs'
            WHEN late THEN 'gbgb_late' ELSE 'gbgb' END AS trainer_source,
       r.trainer_id AS trainer_id_gbgb, r.trainer_name_raw AS trainer_name_gbgb,
       td.td_trainer_raw AS trainer_name_thedogs,
       r.owner_group_id, r.owner_name_raw,
       CASE WHEN late THEN 'gbgb_late' ELSE 'gbgb' END AS owner_source,
       d.sire_id, d.dam_id,
       d.sex AS dog_sex, d.colour AS dog_colour, d.born_month AS dog_born_month, d.origin AS dog_origin,
       r.status, r.position, r.dead_heat,
       r.sp_raw, r.sp_num, r.sp_den, r.sp_decimal, r.sp_flag, r.is_fav, r.market_pos, r.market_cnt,
       r.btn_raw, r.btn_lengths, r.btn_code, r.cum_btn_lengths,
       r.run_time, r.adj_time, r.sectional, r.weight_kg, r.weight_raw,
       r.comment_raw,
       r.season_raw, r.season_status, r.season_date, r.season_month_only,
       r.prize_won,
       r.sire_id AS sire_id_race_day, r.dam_id AS dam_id_race_day,
       r.sire_name_raw AS sire_name_race_day, r.dam_name_raw AS dam_name_race_day,
       r.dog_born_raw AS dog_born_race_day, r.dog_sex AS dog_sex_race_day, r.dog_colour AS dog_colour_race_day,
       (r.sire_id IS NOT NULL AND r.sire_id IS DISTINCT FROM d.sire_id)
         OR (r.dam_id IS NOT NULL AND r.dam_id IS DISTINCT FROM d.dam_id) AS pedigree_differs_race_day,
       r.dog_name_latest, r.trainer_name_latest, r.owner_name_latest, r.season_raw_latest,
       r.connections_from_file_id IS NOT NULL AS connections_rewritten_later,
       lag_days AS connections_lag_days,
       r.file_id
FROM (
    SELECT r.*, date_diff('day', r.race_date, fs.first_scraped::DATE) AS lag_days,
           coalesce(date_diff('day', r.race_date, fs.first_scraped::DATE) > 8, false) AS late
    FROM core.run r
    LEFT JOIN (SELECT TRY_CAST(m.meetingId AS BIGINT) AS meeting_id, min(f.mtime) AS first_scraped
               FROM raw.meeting m JOIN raw.source_file f USING (file_id)
               WHERE f.parse_error IS NULL GROUP BY 1) fs ON fs.meeting_id = r.meeting_id
    WHERE r.status <> 'duplicate_entry') r
JOIN core.dog d ON d.dog_id = r.dog_uid
LEFT JOIN core.run_thedogs td ON td.race_id = r.race_id AND td.dog_id = r.dog_id
CROSS JOIN LATERAL (SELECT r.late AND td.td_trainer_id IS NOT NULL AS use_td) u;

CREATE OR REPLACE VIEW model.run_race AS
SELECT * FROM model.run WHERE race_kind = 'race';

-- Off times: GBGB publishes UK local time (GMT in winter, BST in summer). Betfair uses UTC.
-- off_datetime_utc / racetime_number_utc convert with the Europe/London rules (clock-change days included).
CREATE OR REPLACE VIEW model.race AS
WITH t AS (
    SELECT r.*, (r.race_date + r.off_time)::TIMESTAMP AS off_datetime_local,
           timezone('UTC', timezone('Europe/London', (r.race_date + r.off_time)::TIMESTAMP)) AS off_datetime_utc
    FROM core.race r)
SELECT *,
       hour(off_datetime_utc) * 60 + minute(off_datetime_utc) AS racetime_number_utc,
       date_diff('minute', off_datetime_utc, off_datetime_local) = 60 AS is_bst,
       -- Forecast / tricast split into finishing traps (P1 = trap of the winner, P2 = second, P3 = third)
       -- and the dividend in pounds. Taken from the FIRST declared combination; dead heats can declare
       -- more (see *_n_combos and model.race_bet). A published 0.00 means no dividend was declared
       -- (usually too few runners), so *_dividend is NULL for it.
       try_cast(string_split(forecast_combos[1], '-')[1] AS INTEGER) AS forecast_p1,
       try_cast(string_split(forecast_combos[1], '-')[2] AS INTEGER) AS forecast_p2,
       nullif(forecast_dividends[1], 0) AS forecast_dividend,
       len(list_distinct(forecast_combos)) AS forecast_n_combos,
       try_cast(string_split(tricast_combos[1], '-')[1] AS INTEGER) AS tricast_p1,
       try_cast(string_split(tricast_combos[1], '-')[2] AS INTEGER) AS tricast_p2,
       try_cast(string_split(tricast_combos[1], '-')[3] AS INTEGER) AS tricast_p3,
       nullif(tricast_dividends[1], 0) AS tricast_dividend,
       len(list_distinct(tricast_combos)) AS tricast_n_combos
FROM t;

-- One row per declared forecast / tricast combination (exact repeats in the source removed).
CREATE OR REPLACE VIEW model.race_bet AS
WITH u AS (
    SELECT race_id, meeting_id, race_date, track_id, 'forecast' AS bet_type,
           unnest(forecast_combos) AS combo, unnest(forecast_dividends) AS dividend_published,
           unnest(generate_series(1, len(forecast_combos))) AS pos
    FROM core.race WHERE len(forecast_combos) > 0
    UNION ALL
    SELECT race_id, meeting_id, race_date, track_id, 'tricast',
           unnest(tricast_combos), unnest(tricast_dividends), unnest(generate_series(1, len(tricast_combos)))
    FROM core.race WHERE len(tricast_combos) > 0),
d AS (
    SELECT race_id, meeting_id, race_date, track_id, bet_type, combo, dividend_published, min(pos) AS pos
    FROM u GROUP BY ALL)
SELECT race_id, meeting_id, race_date, track_id, bet_type,
       row_number() OVER (PARTITION BY race_id, bet_type ORDER BY pos) AS combo_no,
       try_cast(string_split(combo, '-')[1] AS INTEGER) AS p1,
       try_cast(string_split(combo, '-')[2] AS INTEGER) AS p2,
       try_cast(string_split(combo, '-')[3] AS INTEGER) AS p3,
       nullif(dividend_published, 0) AS dividend,
       dividend_published,
       dividend_published = 0 AS no_dividend_declared
FROM d;
CREATE OR REPLACE VIEW model.meeting AS SELECT * FROM core.meeting;
CREATE OR REPLACE VIEW model.dog     AS SELECT * FROM core.dog;
CREATE OR REPLACE VIEW model.trainer AS SELECT * FROM core.trainer;
CREATE OR REPLACE VIEW model.owner_group AS SELECT * FROM core.owner_group;
CREATE OR REPLACE VIEW model.parent_dog  AS SELECT * FROM core.parent_dog;
CREATE OR REPLACE VIEW model.track   AS SELECT * FROM ref.track;

-- Track geometry (DATA_NOTES G1-G3): curated from published sources, one row per validity period.
-- Join on race_date BETWEEN valid_from AND coalesce(valid_to, DATE '9999-12-31') (both ends inclusive).
CREATE OR REPLACE VIEW model.track_geometry AS
SELECT track_id, valid_from, valid_to, circumference_m, home_straight_m, back_straight_m, bend_radius_m,
       bend_severity, banking, surface, run_to_first_bend_m, source_url, retrieved_on, confidence, notes
FROM ref.track_geometry;
CREATE OR REPLACE VIEW model.track_distance AS
SELECT track_id, distance_m, valid_from, valid_to, n_bends, run_to_first_bend_m, start_to_first_crossing_m,
       source_url, retrieved_on, confidence, notes
FROM ref.track_distance;
CREATE OR REPLACE VIEW model.track_hare AS
SELECT track_id, valid_from, valid_to, hare_side, hare_make, source_url, retrieved_on, confidence, notes
FROM ref.track_hare;
COMMENT ON VIEW model.track_geometry IS 'Track shape per validity period (published figures, not survey data). NULL = unknown. See DATA_NOTES G1.';
COMMENT ON VIEW model.track_distance IS 'Per track x race distance per validity period: bends, run to first bend, start to first finish-line crossing. NULL = unknown. See DATA_NOTES G2.';
COMMENT ON VIEW model.track_hare IS 'Hare side and make per track and validity period (published track histories). NULL hare_make = not known or sources disagree. See DATA_NOTES G3.';
COMMENT ON COLUMN model.track_hare.hare_make IS 'swaffham (incl. Swaffham McGee/McKee), mcgee (McGee/McKee), bramich, sumner, other; NULL = unknown.';
COMMENT ON COLUMN model.track_geometry.run_to_first_bend_m IS 'Run to the first bend as published without a race distance (usually the standard trip). Per-distance figures are in model.track_distance.';
COMMENT ON COLUMN model.track_geometry.confidence IS 'high = track or GBGB figure; medium = published guide or secondary source; low = sources disagree or layout may have changed; derived = computed.';
COMMENT ON COLUMN model.track_distance.start_to_first_crossing_m IS 'Distance covered by the away time (sectional): start to the first crossing of the finish line.';

COMMENT ON VIEW model.run IS 'One row per dog entry (duplicate entries removed). dog_id = main dogId; sire/dam/sex/colour/born from the dog, not race day. Trials included (race_kind). See docs/DATA_NOTES.md.';
COMMENT ON VIEW model.run_race IS 'model.run without trials.';
COMMENT ON VIEW model.dog IS 'One row per dog (main dogId). Pedigree = latest non-null values; source_dog_ids lists every GBGB dogId merged into it. See docs/DATA_NOTES.md.';
COMMENT ON VIEW model.race IS 'One row per race or trial. Check status (resulted/void/no_result) and prize_check before using prizes. See docs/DATA_NOTES.md.';
COMMENT ON COLUMN model.run.dog_id IS 'Main dogId (core.run.dog_uid). Use this for all dog form; GBGB occasionally re-issues a dogId.';
COMMENT ON COLUMN model.run.source_dog_id IS 'dogId exactly as GBGB published it for this run. For joining back to source only.';
COMMENT ON COLUMN model.run.dog_name_key IS 'Name the dog raced under on the day (upper case, letters/digits). Dogs get renamed and names are reused: never use as a dog key.';
COMMENT ON COLUMN model.run.sire_id IS 'Sire from the dog record (latest pedigree). Use for all sire statistics.';
COMMENT ON COLUMN model.run.dam_id IS 'Dam from the dog record (latest pedigree). Use for all dam statistics.';
COMMENT ON COLUMN model.run.sire_id_race_day IS 'Sire as shown on the race-day result. Can be missing (often trials) or wrong (later corrected). Audit only.';
COMMENT ON COLUMN model.run.dam_id_race_day IS 'Dam as shown on the race-day result. Can be missing or wrong. Audit only.';
COMMENT ON COLUMN model.run.pedigree_differs_race_day IS 'True when the race-day sire or dam differs from the dog record (corrections, mix-ups, typos).';
COMMENT ON COLUMN model.run.race_kind IS 'race or trial. Trials have no SP, prizes or off time.';
COMMENT ON COLUMN model.run.status IS 'ran / non_runner / no_race / disqualified / dnf. Only ran (and disqualified, dnf) took part.';
COMMENT ON COLUMN model.run.btn_lengths IS 'Lengths behind the dog immediately in front (incremental, as published).';
COMMENT ON COLUMN model.run.cum_btn_lengths IS 'Lengths behind the winner (sum of btn_lengths).';
COMMENT ON COLUMN model.run.comment_raw IS 'Race comment exactly as published (commas, case and symbols kept).';
COMMENT ON COLUMN model.run.prize_won IS 'Prize allocated to this dog. Only trustworthy when the race prize_check is ok_declared or ok_ran.';
COMMENT ON COLUMN model.race.racetime_number IS 'Off time in minutes after midnight, UK local time as published by GBGB (10:15 = 615).';
COMMENT ON COLUMN model.race.off_datetime_local IS 'Race date + off time, UK local time (GMT/BST) as published.';
COMMENT ON COLUMN model.race.off_datetime_utc IS 'Off time converted to UTC with Europe/London rules. Use this to join Betfair (Betfair times are UTC).';
COMMENT ON COLUMN model.race.racetime_number_utc IS 'Off time in minutes after midnight UTC (BST races are 60 less than racetime_number).';
COMMENT ON COLUMN model.race.is_bst IS 'True when the off time falls in British Summer Time.';
COMMENT ON VIEW model.race_bet IS 'One row per declared forecast/tricast combination. p1/p2/p3 = traps finishing 1st/2nd/3rd; dividend in pounds (NULL when 0.00 was published = no dividend declared). Dead heats give more than one row. See docs/DATA_NOTES.md P2.';
COMMENT ON COLUMN model.race.forecast_p1 IS 'Forecast: trap of the winner (first declared combination).';
COMMENT ON COLUMN model.race.forecast_p2 IS 'Forecast: trap finishing second (first declared combination).';
COMMENT ON COLUMN model.race.forecast_dividend IS 'Forecast dividend in pounds for the first combination; NULL if 0.00 (no dividend declared).';
COMMENT ON COLUMN model.race.forecast_n_combos IS 'Number of distinct forecast combinations declared (more than 1 after dead heats): see model.race_bet.';
COMMENT ON COLUMN model.race.tricast_p1 IS 'Tricast: trap of the winner (first declared combination).';
COMMENT ON COLUMN model.race.tricast_p2 IS 'Tricast: trap finishing second.';
COMMENT ON COLUMN model.race.tricast_p3 IS 'Tricast: trap finishing third.';
COMMENT ON COLUMN model.race.tricast_dividend IS 'Tricast dividend in pounds for the first combination; NULL if 0.00 (no dividend declared, usually fewer than 6 runners).';
COMMENT ON COLUMN model.race.tricast_n_combos IS 'Number of distinct tricast combinations declared: see model.race_bet.';

COMMENT ON COLUMN model.run.trainer_name_raw IS 'Race-day trainer: from thedogs.co.uk where GBGB''s copy was scraped more than 8 days after the race (before Apr 2019), else as first published by GBGB. See trainer_source and DATA_NOTES S6.';
COMMENT ON COLUMN model.run.owner_name_raw IS 'Owner as first published by GBGB. Before Apr 2019 this is the owner as at 30 May 2019, not race day (no race-day source exists). See owner_source and DATA_NOTES S6.';
COMMENT ON COLUMN model.run.owner_group_id IS 'Owner group of owner_name_raw. See owner_source and DATA_NOTES S6.';
COMMENT ON COLUMN model.run.weight_kg IS 'Race-day weight in kg, 18-45. NULL = not given (GBGB publishes blank or 0) or not plausible (keying errors, e.g. 2666 for 26.66); never zero. DATA_NOTES F3.';
COMMENT ON COLUMN model.run.weight_raw IS 'Weight text exactly as GBGB published it (0 / 00.0 = not given). For audit; use weight_kg.';
COMMENT ON COLUMN model.run.owner_source IS 'gbgb = GBGB copy scraped within 8 days of the race (race-day owner, give or take a week); gbgb_late = only a late copy (owner as at that scrape: 30 May 2019 for 2014 to Mar 2019, plus late scrapes in 2020 and 2024), has look-ahead, use with care.';
COMMENT ON COLUMN model.run.trainer_source IS 'gbgb = GBGB copy scraped within 8 days of the race; thedogs = race-day trainer from thedogs.co.uk; gbgb_late = only GBGB''s late copy (trainer as at that scrape, e.g. 30 May 2019), use with care.';
COMMENT ON COLUMN model.run.trainer_id_gbgb IS 'Trainer shown by GBGB (first published copy). Before Apr 2019 this is the trainer as at 30 May 2019.';
COMMENT ON COLUMN model.run.connections_rewritten_later IS 'True when a later copy of this result shows a different name, trainer, owner or season (GBGB rewrote it with current values).';
COMMENT ON COLUMN model.run.connections_lag_days IS 'Days between the race and the first scrape of its meeting. Name/trainer/owner/season are as at that scrape: about 7 from Apr 2019, up to ~1,950 for 2014 (values as at 30 May 2019). Filter <= 8 for race-day connections.';

-- Exchange (Betfair and Betdaq) pre-off prices from the tracker's LiveData logs (DATA_NOTES B5-B8).
-- model.race_bf: one row per race or trial; the <exchange>_<market>_<point> flags say which data exists.
-- Filter on these flags, e.g. WHERE bf_win_m060 AND bf_place_off.
CREATE OR REPLACE VIEW model.race_bf AS
SELECT r.race_id, r.race_date, r.track_id, r.race_kind,
       c.race_id IS NOT NULL AS has_bf,
       c.bf_link_diff_s, c.bf_off_basis, c.bf_off_secs, c.bf_off_utc, coalesce(c.bf_has_betdaq, false) AS bf_has_betdaq,
       c.bf_n_name_mismatch, c.bf_n_ran,
       coalesce(c.bf_win_off_n_priced, 0) AS bf_win_off_n_priced,
       coalesce(c.bf_place_off_n_priced, 0) AS bf_place_off_n_priced,
       coalesce(COLUMNS(c.* EXCLUDE (race_id, bf_link_diff_s, bf_off_basis, bf_off_secs, bf_off_utc, bf_has_betdaq,
                                     bf_n_name_mismatch, bf_n_ran, bf_win_off_n_priced, bf_place_off_n_priced)), false)
FROM core.race r LEFT JOIN core.bf_race_cov c USING (race_id);

-- model.bf_price: one row per runner, exchange, market (WIN/PLACE) and point (off, sched, m015 .. m120).
-- dog_id is the MAIN dogId (core.run.dog_uid), as in model.run; core.bf_price holds the dogId as published (D1).
CREATE OR REPLACE VIEW model.bf_price AS
SELECT p.race_id, r.race_date, r.track_id, coalesce(u.dog_uid, p.dog_id) AS dog_id, p.trap, p.exchange, p.market, p.point, p.offset_s, p.loop_secs,
       p.back0, p.back0_vol, p.back1, p.back1_vol, p.back2, p.back2_vol,
       p.lay0, p.lay0_vol, p.lay1, p.lay1_vol, p.lay2, p.lay2_vol,
       m.matched AS market_matched, m.valid AS market_valid, p.name_ok
FROM core.bf_price p JOIN core.race r USING (race_id)
LEFT JOIN (SELECT DISTINCT race_id, dog_id, dog_uid FROM core.run) u ON u.race_id = p.race_id AND u.dog_id = p.dog_id
LEFT JOIN core.bf_market m ON m.race_id = p.race_id AND m.exchange = p.exchange AND m.market = p.market AND m.point = p.point;

-- model.bf_market: one row per race, exchange, market (WIN/PLACE/EXACTA) and point.
CREATE OR REPLACE VIEW model.bf_market AS
SELECT m.race_id, r.race_date, r.track_id, m.exchange, m.market, m.point, m.offset_s, m.loop_secs, m.loop_utc,
       m.valid, m.in_play, m.matched
FROM core.bf_market m JOIN core.race r USING (race_id);

-- model.bf_exacta: Betfair exacta (forecast) prices, one row per race, point and ordered trap pair.
CREATE OR REPLACE VIEW model.bf_exacta AS
SELECT e.race_id, r.race_date, r.track_id, e.exchange, e.point, e.offset_s, e.loop_secs, e.trap1, e.trap2,
       e.back0, e.back0_vol, e.back1, e.back1_vol, e.lay0, e.lay0_vol, e.lay1, e.lay1_vol
FROM core.bf_exacta e JOIN core.race r USING (race_id);

COMMENT ON VIEW model.race_bf IS 'Exchange price coverage per race (DATA_NOTES B5-B8). Flags <bf|bd>_<market>_<point>: bf = Betfair (win, place, exacta), bd = Betdaq (win, place; Jun 2018 - Jun 2023). WIN/PLACE: every runner that ran has a back price at that point (Betfair: market not suspended). EXACTA: market valid and at least one pair priced. *_off also needs the Betfair win market to have been seen suspended. Filter on these flags.';
COMMENT ON COLUMN model.race_bf.has_bf IS 'True when the race is linked to a LiveData race with exchange prices.';
COMMENT ON COLUMN model.race_bf.bf_link_diff_s IS 'LiveData scheduled start minus GBGB off time, seconds (normally 0).';
COMMENT ON COLUMN model.race_bf.bf_off_basis IS 'suspended: the log shows the Betfair win market suspended after the last valid loop (the off). log_end: the log stopped while prices were valid, so the off point may be before the real off.';
COMMENT ON COLUMN model.race_bf.bf_off_secs IS 'Seconds before (+) / after (-) the scheduled off of the last loop with valid Betfair win prices (the off point).';
COMMENT ON COLUMN model.race_bf.bf_off_utc IS 'Clock time (UTC) the off-point prices were requested.';
COMMENT ON COLUMN model.race_bf.bf_n_name_mismatch IS 'Traps where the LiveData dog name differs from GBGB (usually a reserve). Prices are still matched by trap; model.bf_price.name_ok marks them.';
COMMENT ON VIEW model.bf_price IS 'Exchange back/lay prices and money available at the best (0), second (1) and, Betdaq only, third (2) price, per runner, exchange (BF Betfair / BD Betdaq), market and point. Points: off (last valid loop), sched (scheduled off), m015..m120 (seconds before the scheduled off). No LTP, BSP or traded volume per runner. DATA_NOTES B5-B8.';
COMMENT ON COLUMN model.bf_price.offset_s IS 'Point in seconds relative to the scheduled off (0, -15 .. -120). NULL for the off point.';
COMMENT ON COLUMN model.bf_price.loop_secs IS 'Seconds to the scheduled off of the logged loop used (latest loop at or before the point, at most 15 s earlier).';
COMMENT ON COLUMN model.bf_price.market_matched IS 'Total matched on the whole market at that loop (same for every runner).';
COMMENT ON COLUMN model.bf_price.market_valid IS 'Betfair: market not suspended at that loop. NULL for Betdaq (no flag logged).';
COMMENT ON COLUMN model.bf_price.name_ok IS 'False when the LiveData dog name for the trap differs from GBGB (usually a reserve): the price may be for the dog originally declared.';
COMMENT ON VIEW model.bf_exacta IS 'Betfair exacta prices (1st trap1, 2nd trap2), best and second back/lay with money available, per point. Check model.bf_market (market EXACTA) valid before use.';
