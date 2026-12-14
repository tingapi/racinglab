-- Forked from VarLab/src/varlab/sources/dblab_gbgb/adapter.sql at commit bc77045 (VarLabLegacy V1); maintained here independently.
-- dblab_gbgb adapter: DBLab model.run + model.race -> canonical schema v0.1 (docs/CANONICAL.md), one row per entry.
-- Values are passed through; only names, types, enums and the ordering columns are added. DATA_NOTES ids in [].
--
-- event_ts (ordering only; the as-at day rule uses race_date):
--   * races with an off time: off_datetime_utc
--   * trials (no off time) [R1]: 00:00 UK local on the day -> before that day's races
--   * races without an off time (whole meetings) [T1]: 23:00 UK local + race_no minutes, event_ts_estimated = true
-- entry_status [R2]: ran | dnf | disqualified | non_runner, and no_race -> void.
-- lengths [F1]: btn_lengths is behind the dog in front, cum_btn_lengths behind the winner.
-- early_time_s [F3]: GBGB 'sectional', clocked at the first crossing of the finish line (distance not published).
-- going_value [F3]: going_hundredths / 100, seconds, sign as published.
-- Pedigree and sex / colour / birth month come from the dog record [D3]; trainer is race-day [S6].
SELECT
    'dblab_gbgb' AS source,
    {build_id}::BIGINT AS src_build_id,
    CASE WHEN x.off_datetime_utc IS NOT NULL THEN x.off_datetime_utc
         WHEN r.race_kind = 'trial' THEN timezone('UTC', timezone('Europe/London', r.race_date::TIMESTAMP))
         ELSE timezone('UTC', timezone('Europe/London',
                  r.race_date::TIMESTAMP + INTERVAL 23 HOUR + to_minutes(coalesce(x.race_no, 0))))
    END::TIMESTAMP AS event_ts,
    (x.off_datetime_utc IS NULL AND r.race_kind = 'race') AS event_ts_estimated,
    r.meeting_id::BIGINT AS meeting_id,
    r.race_id::BIGINT AS race_id,
    r.race_date,
    x.race_no::INTEGER AS race_no,
    x.off_datetime_utc AS off_utc,
    x.off_datetime_local AS off_local,
    r.track_id::BIGINT AS venue_id,
    r.race_kind,
    x.status AS race_status,
    x.distance_m,
    x.class_raw AS grade_raw,
    CASE x.race_type WHEN 'Flat' THEN 'flat' WHEN 'Hurdles' THEN 'hurdle' END AS obstacle,
    x.handicap,
    x.going_raw,
    x.going_hundredths / 100.0 AS going_value,
    x.n_declared::INTEGER AS n_declared,
    x.n_ran::INTEGER AS n_ran,
    x.prize_1st,
    x.prize_total_calc AS prize_total,
    r.dog_id::BIGINT AS runner_id,
    CASE r.status WHEN 'no_race' THEN 'void' ELSE r.status END AS entry_status,
    r.position::INTEGER AS finish_pos,
    r.dead_heat,
    r.btn_lengths AS lengths_behind_prev,
    r.cum_btn_lengths AS lengths_behind_winner,
    x.win_margin_lengths,
    r.run_time AS finish_time_s,
    r.prize_won,
    r.trap::INTEGER AS start_pos,
    NULL::INTEGER AS start_row,
    r.trap_handicap AS start_handicap_raw,
    r.sectional AS early_time_s,
    r.comment_raw,
    r.weight_kg,
    r.dog_sex AS sex,
    r.dog_colour AS colour,
    r.dog_born_month AS born_month,
    r.dog_origin AS origin,
    r.season_status,
    r.season_date,
    r.trainer_id::BIGINT AS trainer_id,
    r.owner_group_id::BIGINT AS owner_id,
    NULL::BIGINT AS breeder_id,
    NULL::BIGINT AS jockey_id,
    NULL::BIGINT AS driver_id,
    r.sire_id::BIGINT AS sire_id,
    r.dam_id::BIGINT AS dam_id,
    r.sp_decimal,
    r.is_fav AS sp_fav,
    r.market_pos::INTEGER AS sp_rank,
    r.market_cnt::INTEGER AS sp_n,
    -- GBGB extras (never used by features)
    r.source_dog_id AS x_source_dog_id,
    r.dog_name_key AS x_dog_name_key,
    r.trainer_source AS x_trainer_source,
    r.trainer_id_gbgb AS x_trainer_id_gbgb,
    r.adj_time AS x_adj_time,
    r.sp_flag AS x_sp_flag,
    r.btn_code AS x_btn_code,
    r.pedigree_differs_race_day AS x_pedigree_differs_race_day,
    r.connections_rewritten_later AS x_connections_rewritten_later,
    r.connections_lag_days AS x_connections_lag_days
FROM src.model.run r
JOIN src.model.race x USING (race_id)
