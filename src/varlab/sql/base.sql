-- base.event: one row per runner (model.run joined to model.race). Every variable starts here.
-- Values are passed through from DBLab without interpretation; only the ordering is added.
--
-- Ordering (VARIABLE_NOTES "As-at rule"): event_ts is when the result became known.
--   * races with an off time: off_datetime_utc
--   * trials (no off time): 00:00 UK local on the day -> before that day's races
--   * races without an off time (whole meetings, DATA_NOTES T1): 23:00 UK local + race_no minutes,
--     i.e. after the day's timed races; event_ts_estimated = true
-- event_seq: dense rank of (event_ts, race_id) -> every runner in a race shares one value and
-- "earlier" always means a smaller event_seq.
-- {where} is replaced by an optional filter (the as-at harness uses it); {table} by the target name.
CREATE OR REPLACE TABLE {table} AS
WITH j AS (
    SELECT r.race_id, r.meeting_id, r.race_date, r.track_id, r.race_kind,
           x.race_no, x.off_time, x.off_datetime_local, x.off_datetime_utc, x.is_bst,
           CASE WHEN x.off_datetime_utc IS NOT NULL THEN x.off_datetime_utc
                WHEN r.race_kind = 'trial'
                     THEN timezone('UTC', timezone('Europe/London', r.race_date::TIMESTAMP))
                ELSE timezone('UTC', timezone('Europe/London',
                         r.race_date::TIMESTAMP + INTERVAL 23 HOUR + to_minutes(coalesce(x.race_no, 0))))
           END::TIMESTAMP AS event_ts,
           x.off_datetime_utc IS NULL AND r.race_kind = 'race' AS event_ts_estimated,
           x.status AS race_status, x.class_raw, x.distance_m, x.race_type, x.handicap,
           x.going_raw, x.going_hundredths, x.prize_1st, x.prize_total_calc,
           x.n_declared, x.n_ran, x.win_margin_lengths,
           r.dog_id, r.source_dog_id, r.dog_name_key, r.trap, r.trap_handicap,
           r.trainer_id, r.trainer_source, r.trainer_id_gbgb, r.owner_group_id, r.sire_id, r.dam_id,
           r.dog_sex, r.dog_colour, r.dog_born_month, r.dog_origin,
           r.status, r.position, r.dead_heat, r.sp_decimal, r.sp_flag, r.is_fav, r.market_pos, r.market_cnt,
           r.btn_lengths, r.btn_code, r.cum_btn_lengths, r.run_time, r.adj_time, r.sectional, r.weight_kg,
           r.comment_raw, r.season_status, r.season_date, r.prize_won,
           r.pedigree_differs_race_day, r.connections_rewritten_later, r.connections_lag_days
    FROM src.model.run r
    JOIN src.model.race x USING (race_id)
)
SELECT dense_rank() OVER (ORDER BY event_ts, race_id) AS event_seq, j.*,
       {build_id}::BIGINT AS src_build_id
FROM j
{where}
ORDER BY event_seq, trap;
