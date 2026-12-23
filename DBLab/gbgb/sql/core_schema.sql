-- REF layer: hand-curated mappings, reloaded from ref/*.csv on every build.
CREATE SCHEMA IF NOT EXISTS ref;

-- RES layer: persistent ID registry for names without a GBGB id (trainers, owners, sires/dams).
-- Never dropped by a rebuild, so IDs stay stable. New names get the next id.
CREATE SCHEMA IF NOT EXISTS res;

CREATE TABLE IF NOT EXISTS res.entity (
    entity_type  VARCHAR NOT NULL,   -- trainer / owner_group / owner_person / parent
    name_key     VARCHAR NOT NULL,   -- normalize.name_key of the name
    entity_id    INTEGER NOT NULL,
    first_seen   DATE,
    created_at   TIMESTAMP NOT NULL,
    PRIMARY KEY (entity_type, name_key)
);

-- CORE layer: the cleaned, typed truth. Rebuilt from raw (current revisions) + ref + res.
CREATE SCHEMA IF NOT EXISTS core;

CREATE TABLE IF NOT EXISTS core.meeting (
    meeting_id      BIGINT,          -- unique: checked by QA
    meeting_date    DATE,
    track_id        INTEGER,
    track_name_raw  VARCHAR,
    file_id         BIGINT,
    rel_path        VARCHAR,
    revision_no     INTEGER
);

CREATE TABLE IF NOT EXISTS core.race (
    race_id            BIGINT,          -- unique: checked by QA
    meeting_id         BIGINT,
    race_date          DATE,
    track_id           INTEGER,
    race_kind          VARCHAR,      -- race / trial
    status             VARCHAR,      -- resulted / void / no_result
    race_no            INTEGER,      -- GBGB race number 1, 2, 3 ...
    off_time           TIME,
    racetime_number    INTEGER,      -- off time in minutes after midnight (10:15 -> 615), for Betfair joins
    class_raw          VARCHAR,
    distance_m         DOUBLE,
    race_type          VARCHAR,
    handicap           BOOLEAN,
    title              VARCHAR,
    going_raw          VARCHAR,
    going_hundredths   INTEGER,      -- adjusted time = run time + going_hundredths / 100
    prize_raw          VARCHAR,
    prize_1st          DOUBLE,
    prize_2nd          DOUBLE,
    prize_3rd          DOUBLE,
    prize_4th          DOUBLE,
    prize_5th          DOUBLE,
    prize_6th          DOUBLE,
    prize_others       DOUBLE,
    prize_trainers     DOUBLE,
    prize_bgrf_added   DOUBLE,
    prize_total_stated DOUBLE,
    prize_total_calc   DOUBLE,       -- sum of prize_won over dogs that ran
    prize_unallocated  DOUBLE,       -- stated total not paid to any runner (withdrawn dogs)
    prize_check        VARCHAR,      -- ok_declared / ok_ran / truncated / no_total / mismatch / no_prizes
    forecast_raw       VARCHAR,
    forecast_combos    VARCHAR[],    -- usually one; more after a dead heat
    forecast_dividends DOUBLE[],
    tricast_raw        VARCHAR,
    tricast_combos     VARCHAR[],
    tricast_dividends  DOUBLE[],
    n_declared         INTEGER,      -- traps with a dog
    n_ran              INTEGER,      -- dogs with a finishing position >= 1
    win_margin_lengths DOUBLE,       -- beaten distance of the 2nd-placed dog
    win_margin_raw     VARCHAR,
    file_id            BIGINT,
    revision_no        INTEGER
);

CREATE TABLE IF NOT EXISTS core.run (
    race_id           BIGINT NOT NULL,
    meeting_id        BIGINT,
    race_date         DATE,
    track_id          INTEGER,
    race_kind         VARCHAR,
    trap              INTEGER,
    trap_handicap     VARCHAR,
    dog_id            BIGINT NOT NULL,
    dog_uid           BIGINT,        -- main dogId: dog_id unless ref/dog_alias.csv says this dogId is a duplicate of another
    dog_name_raw      VARCHAR,       -- exactly as in the JSON
    dog_name_clean    VARCHAR,       -- trimmed, single spaces, case kept
    dog_name_key      VARCHAR,       -- upper case letters/digits only, for matching other sources
    trainer_id        INTEGER,
    trainer_name_raw  VARCHAR,
    owner_group_id    INTEGER,
    owner_name_raw    VARCHAR,
    sire_id           INTEGER,
    sire_name_raw     VARCHAR,
    dam_id            INTEGER,
    dam_name_raw      VARCHAR,
    dog_born_raw      VARCHAR,
    dog_sex           VARCHAR,
    dog_colour        VARCHAR,
    dog_origin        VARCHAR,       -- Ir / Br / O (only supplied by the source from Jul 2026)
    status            VARCHAR,       -- ran / non_runner / no_race / disqualified / dnf / duplicate_entry
    position          INTEGER,
    dead_heat         BOOLEAN,
    sp_raw            VARCHAR,
    sp_num            INTEGER,
    sp_den            INTEGER,
    sp_decimal        DOUBLE,
    sp_flag           VARCHAR,       -- F / JF / CF / ''
    is_fav            BOOLEAN,
    market_pos        INTEGER,
    market_cnt        INTEGER,
    btn_raw           VARCHAR,
    btn_lengths       DOUBLE,        -- lengths behind the dog in front
    btn_code          VARCHAR,       -- SH / HD / NK / DH / DIS / DNF ...
    cum_btn_lengths   DOUBLE,        -- lengths behind the winner
    run_time          DOUBLE,
    adj_time          DOUBLE,
    sectional         DOUBLE,
    weight_raw        VARCHAR,       -- as published (0 = not given)
    weight_kg         DOUBLE,        -- NULL when not given or outside 18-45 kg (DATA_NOTES F3)
    comment_raw       VARCHAR,       -- never altered
    season_raw        VARCHAR,
    season_status     VARCHAR,
    season_date       DATE,
    season_month_only BOOLEAN,
    prize_won         DOUBLE,
    file_id           BIGINT,
    -- GBGB re-serves old results with the dog's current name/trainer/owner/season (DATA_NOTES S6).
    -- dog_name_*, trainer_*, owner_*, season_* above come from the FIRST published version of the
    -- run (earliest stored copy with a non-blank value); the *_latest columns hold the latest copy.
    dog_name_latest          VARCHAR,
    trainer_name_latest      VARCHAR,
    owner_name_latest        VARCHAR,
    season_raw_latest        VARCHAR,
    connections_from_file_id BIGINT   -- set when a first-published value differs from the latest copy
    -- (race_id, dog_id) should be unique: checked by QA rather than a constraint, so a bad
    -- source file is reported instead of stopping the whole build.
);

CREATE TABLE IF NOT EXISTS core.parse_issue (
    level     VARCHAR,     -- race / run
    row_key   VARCHAR,
    field     VARCHAR,
    raw_value VARCHAR,
    error     VARCHAR,
    file_id   BIGINT
);

CREATE TABLE IF NOT EXISTS core.build_log (
    built_at      TIMESTAMP,
    mode          VARCHAR,
    meetings      INTEGER,
    races         INTEGER,
    runs          INTEGER,
    parse_issues  INTEGER,
    max_file_id   BIGINT       -- highest raw file_id included; incremental builds start after it
);
