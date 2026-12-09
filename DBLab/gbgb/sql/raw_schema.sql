-- RAW layer: the JSON exactly as written. Every value is stored as text, verbatim
-- (strings unchanged, numbers/booleans as their JSON text, null as NULL).
-- Rows are never edited. A changed file is loaded as a new revision and the
-- previous revision's rows stay, with raw.source_file.is_current = false.

CREATE SCHEMA IF NOT EXISTS raw;

CREATE SEQUENCE IF NOT EXISTS raw.file_id_seq START 1;

CREATE TABLE IF NOT EXISTS raw.source_file (
    file_id          BIGINT PRIMARY KEY,
    rel_path         VARCHAR NOT NULL,      -- path under MeetingPages, e.g. 2025-06-14/2025-06-14.DONCASTER.431466.json
    folder_day       DATE,                  -- day folder name
    file_track       VARCHAR,               -- track part of the file name (not always = JSON trackName)
    file_meeting_id  BIGINT,                -- meetingId part of the file name
    sha256           VARCHAR NOT NULL,
    size_bytes       BIGINT,
    mtime            TIMESTAMP,
    revision_no      INTEGER NOT NULL,      -- 1 for first load, +1 each time the content changes
    is_current       BOOLEAN NOT NULL,
    loaded_at        TIMESTAMP NOT NULL,
    n_meetings       INTEGER,
    n_races          INTEGER,
    n_runs           INTEGER,
    parse_error      VARCHAR                -- set if the file could not be read as JSON
);

CREATE TABLE IF NOT EXISTS raw.meeting (
    file_id      BIGINT NOT NULL,
    meeting_idx  INTEGER NOT NULL,          -- position in the file's list
    meetingDate  VARCHAR,
    meetingId    VARCHAR,
    trackName    VARCHAR,
    extra_json   VARCHAR                    -- any keys not in the known list (schema drift)
);

CREATE TABLE IF NOT EXISTS raw.race (
    file_id      BIGINT NOT NULL,
    meeting_idx  INTEGER NOT NULL,
    race_idx     INTEGER NOT NULL,          -- position in the meeting's races list
    meetingId    VARCHAR,
    raceTime     VARCHAR,
    raceDate     VARCHAR,
    raceId       VARCHAR,
    raceTitle    VARCHAR,
    raceNumber   VARCHAR,
    raceType     VARCHAR,
    raceHandicap VARCHAR,
    raceClass    VARCHAR,
    raceDistance VARCHAR,
    racePrizes   VARCHAR,
    raceGoing    VARCHAR,
    raceForecast VARCHAR,
    raceTricast  VARCHAR,
    extra_json   VARCHAR
);

CREATE TABLE IF NOT EXISTS raw.run (
    file_id      BIGINT NOT NULL,
    meeting_idx  INTEGER NOT NULL,
    race_idx     INTEGER NOT NULL,
    trap_idx     INTEGER NOT NULL,          -- position in the race's traps list
    raceId       VARCHAR,
    trapNumber   VARCHAR,
    trapHandicap VARCHAR,
    dogId        VARCHAR,
    dogName      VARCHAR,
    dogSire      VARCHAR,
    dogDam       VARCHAR,
    dogBorn      VARCHAR,
    dogColour    VARCHAR,
    dogSex       VARCHAR,
    dogSeason    VARCHAR,
    trainerName  VARCHAR,
    ownerName    VARCHAR,
    SP           VARCHAR,
    resultPosition         VARCHAR,
    resultMarketPos        VARCHAR,
    resultMarketCnt        VARCHAR,
    resultPriceNumerator   VARCHAR,
    resultPriceDenominator VARCHAR,
    resultBtnDistance      VARCHAR,
    resultSectionalTime    VARCHAR,
    resultComment          VARCHAR,
    resultRunTime          VARCHAR,
    resultDogWeight        VARCHAR,
    resultAdjustedTime     VARCHAR,
    extra_json   VARCHAR
);

-- Field-level differences between a file's previous and new revision.
CREATE TABLE IF NOT EXISTS raw.revision_log (
    logged_at    TIMESTAMP NOT NULL,
    rel_path     VARCHAR NOT NULL,
    old_file_id  BIGINT,
    new_file_id  BIGINT NOT NULL,
    level        VARCHAR NOT NULL,          -- meeting / race / run
    row_key      VARCHAR NOT NULL,          -- meetingId, raceId, or raceId|trapNumber
    field        VARCHAR NOT NULL,          -- JSON key, or '(row added)' / '(row removed)'
    old_value    VARCHAR,
    new_value    VARCHAR
);

CREATE OR REPLACE VIEW raw.current_file AS
    SELECT * FROM raw.source_file WHERE is_current;
