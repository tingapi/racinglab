"""The two connection rules DBLab must keep (DATA_NOTES S6, DECISIONS 2026-12-23).

1. Trainers before Jun 2019 come from the thedogs.co.uk race-day pages where GBGB's copy is late.
2. A run's trainer, owner, dog name and season are the first value GBGB published; every other field comes from
   the latest scrape.

The live checks read the database read-only; they are skipped when it is missing or locked.
"""
import duckdb
import pytest

from gbgb import build_core, config


def _con():
    if not config.DB_PATH.exists():
        pytest.skip("no database")
    try:
        con = duckdb.connect(str(config.DB_PATH), read_only=True)
    except duckdb.Error as e:
        pytest.skip(f"database not readable: {e}")
    con.execute("SET enable_progress_bar = false")
    return con


def test_first_published_fields():
    # trainer and owner, plus dog name and season (confirmed by the human, 2026-12-23)
    assert set(build_core.FIRST_PUBLISHED_FIELDS) == {"trainerName", "ownerName", "dogName", "dogSeason"}


def test_thedogs_trainers_before_jun_2019():
    con = _con()
    try:
        n, td, late_gbgb = con.execute("""
            SELECT count(*), count(*) FILTER (WHERE trainer_source = 'thedogs'),
                   count(*) FILTER (WHERE trainer_source = 'gbgb_late')
            FROM model.run WHERE race_date < DATE '2019-06-01'""").fetchone()
        assert n > 0
        assert td / n > 0.85, f"thedogs trainers on {td:,} of {n:,} runs before Jun 2019"
        assert late_gbgb / n < 0.12
        # where thedogs is used, GBGB's late value is kept beside it, and it often differs
        diff = con.execute("""SELECT count(*) FROM model.run WHERE trainer_source = 'thedogs'
                              AND trainer_name_gbgb IS DISTINCT FROM trainer_name_raw""").fetchone()[0]
        assert diff > 100_000
    finally:
        con.close()


_COPIES = """
    WITH copies AS (
        SELECT TRY_CAST(ru.raceId AS BIGINT) AS race_id, TRY_CAST(ru.dogId AS BIGINT) AS dog_id,
               ru.trainerName, ru.ownerName, ru.resultComment, f.mtime, f.file_id
        FROM raw.run ru JOIN raw.meeting m USING (file_id, meeting_idx) JOIN raw.source_file f USING (file_id)
        WHERE f.parse_error IS NULL  -- every stored version, superseded files included, as the build reads them
          AND m.meetingId IN (SELECT m.meetingId FROM raw.meeting m JOIN raw.source_file f USING (file_id)
                              WHERE f.parse_error IS NULL GROUP BY 1 HAVING count(*) > 1))
    SELECT race_id, dog_id,
           arg_min(trainerName, (mtime, file_id)) FILTER (WHERE nullif(trim(trainerName), '') IS NOT NULL) AS t_first,
           arg_min(ownerName, (mtime, file_id)) FILTER (WHERE nullif(trim(ownerName), '') IS NOT NULL) AS o_first,
           arg_max(trainerName, (mtime, file_id)) AS t_last, arg_max(ownerName, (mtime, file_id)) AS o_last,
           arg_max(resultComment, (mtime, file_id)) AS c_last
    FROM copies GROUP BY 1, 2"""


def test_trainer_owner_first_published_other_fields_latest():
    con = _con()
    try:
        n, t_bad, o_bad, c_bad, t_rewritten = con.execute(f"""
            WITH c AS ({_COPIES})
            SELECT count(*),
                   -- blank in every copy: no first value (kept as published)
                   count(*) FILTER (WHERE nullif(trim(r.trainer_name_raw), '') IS DISTINCT FROM nullif(trim(c.t_first), '')),
                   count(*) FILTER (WHERE nullif(trim(r.owner_name_raw), '') IS DISTINCT FROM nullif(trim(c.o_first), '')),
                   count(*) FILTER (WHERE r.comment_raw IS DISTINCT FROM c.c_last),
                   count(*) FILTER (WHERE c.t_first IS DISTINCT FROM c.t_last)
            FROM core.run r JOIN c ON c.race_id = r.race_id AND c.dog_id = r.dog_id
            WHERE r.status <> 'duplicate_entry'""").fetchone()
        assert n > 10_000, "too few runs stored more than once to test"
        assert t_rewritten > 0, "no trainer rewritten in a later copy: the test proves nothing"
        assert (t_bad, o_bad) == (0, 0), f"trainer {t_bad:,}, owner {o_bad:,} runs not first-published"
        assert c_bad == 0, f"{c_bad:,} comments not from the latest copy"
        # each meeting is built from its most recently scraped copy
        stale = con.execute("""
            SELECT count(*) FROM core.meeting_source s
            WHERE s.chosen AND s.mtime < (SELECT max(mtime) FROM core.meeting_source x WHERE x.meeting_id = s.meeting_id)
            """).fetchone()[0]
        assert stale == 0
    finally:
        con.close()
