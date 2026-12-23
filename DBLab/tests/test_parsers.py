import datetime as dt

import pytest

from gbgb import parsers as P
from gbgb.normalize import clean_name, name_key

POUND = "�"  # the source stores the pound sign as U+FFFD


# ---------------------------------------------------------------- names
def test_clean_and_key():
    assert clean_name("  Westforth  Trixie ") == "Westforth Trixie"
    assert name_key("Ballymac Best") == name_key("BallymacBest") == name_key("BALLYMAC BEST") == "BALLYMACBEST"
    assert name_key("B D O'sullivan") == "BDOSULLIVAN"
    assert clean_name("   ") is None and name_key(None) is None


# ---------------------------------------------------------------- weights (DATA_NOTES F3)
def test_weight():
    assert P.to_weight("29.8") == 29.8
    assert P.to_weight("18") == 18.0 and P.to_weight("45.0") == 45.0
    for s in ("0", "00.0", "", None, "17.9", "45.1", "2666.0", "00.5", "358332"):
        assert P.to_weight(s) is None, s
    with pytest.raises(P.ParseError):
        P.to_weight("abc")

# ---------------------------------------------------------------- basics
def test_dates_times():
    assert P.parse_date_dmy("14/06/2025") == dt.date(2025, 6, 14)
    t = P.parse_time("10:15:00")
    assert P.racetime_number(t) == 615
    assert P.racetime_number(P.parse_time("22:22:00")) == 1342
    assert P.parse_time(None) is None and P.racetime_number(None) is None
    with pytest.raises(P.ParseError):
        P.parse_time("25:00:00")


def test_born():
    assert P.parse_born("Jul-2023") == dt.date(2023, 7, 1)
    with pytest.raises(P.ParseError):
        P.parse_born("2023-07")


def test_numbers():
    assert P.to_float("483.0") == 483.0
    assert P.to_int("6") == 6 and P.to_int("1.0") == 1
    assert P.to_bool("false") is False


# ---------------------------------------------------------------- SP
@pytest.mark.parametrize("s,exp", [
    ("4/5F", (4, 5, 1.8, "F")),
    ("1/1F", (1, 1, 2.0, "F")),
    ("7/2", (7, 2, 4.5, "")),
    ("EvensF", (1, 1, 2.0, "F")),
    ("2/1JF", (2, 1, 3.0, "JF")),
])
def test_sp(s, exp):
    assert P.parse_sp(s) == exp


def test_sp_blank_and_placeholder():
    assert P.parse_sp("") is None and P.parse_sp("/") is None and P.parse_sp(None) is None


# ---------------------------------------------------------------- beaten distance
@pytest.mark.parametrize("s,exp", [
    ("2 1/4", (2.25, None)), ("1/2", (0.5, None)), ("12", (12.0, None)),
    ("SH", (0.05, "SH")), ("HD", (0.1, "HD")), ("NK", (0.2, "NK")), ("DH", (0.0, "DH")),
    ("DIS", (None, "DIS")), ("DNF", (None, "DNF")),
])
def test_btn(s, exp):
    assert P.parse_btn(s) == exp


def test_going_and_bets():
    assert P.parse_going("-20") == (-20, -0.2)
    assert P.parse_bet(f"(3-5) {POUND}10.07") == [("3-5", 10.07)]
    assert P.parse_bet(f"(3-5-4) {POUND}0.00") == [("3-5-4", 0.0)]
    assert P.parse_bet(f"(2-1) {POUND}4.57, (2-4) {POUND}21.46") == [("2-1", 4.57), ("2-4", 21.46)]


# ---------------------------------------------------------------- prizes
def pz(s):
    return P.parse_prizes(s.replace("£", POUND))


def test_prize_formats():
    a = pz("1st £120 | Others £40 Race Total £280")
    assert a["places"] == {1: 120.0} and a["others"] == 40 and a["total_stated"] == 280 and not a["truncated"]
    b = pz("1st £115 | 2nd £34 | Others £31 | Race Total £273")
    assert b["places"] == {1: 115.0, 2: 34.0} and b["total_stated"] == 273
    c = pz("1st £56 | Others £20 (BGRF added £30)")
    assert c["bgrf_added"] == 30 and c["total_stated"] is None
    d = pz("1st £500 | 2nd £100 | Others £75 | Trainers = | £100 | Race Total")
    assert d["trainers"] == 100 and d["truncated"]
    e = pz("1st £115 | 2nd £40 | 3rd £35 | 4th £35 | 5th £35 | 6th £35 | Other")
    assert len(e["places"]) == 6 and e["truncated"]


def test_prize_allocation_declared():
    # Doncaster 2025-06-01 R2: 6 declared, 6 ran
    pr = pz("1st £95 | Others £40 Race Total £295")
    amounts, calc, unalloc, check = P.allocate_prizes(pr, [1, 2, 3, 4, 5, 6], 6)
    assert check == "ok_declared" and calc == 295 and unalloc == 0
    assert amounts == [95, 40, 40, 40, 40, 40]


def test_prize_allocation_ran():
    # Doncaster 2025-06-01 R1: 6 declared, 5 ran
    pr = pz("1st £90 | Others £40 Race Total £250")
    amounts, calc, unalloc, check = P.allocate_prizes(pr, [1, 2, 3, 4, 5], 6)
    assert check == "ok_ran" and calc == 250 and unalloc == 0


def test_prize_allocation_withdrawn_dog_in_total():
    pr = pz("1st £95 | Others £40 Race Total £295")
    amounts, calc, unalloc, check = P.allocate_prizes(pr, [1, 2, 3, 4, 5], 6)
    assert check == "ok_declared" and calc == 255 and unalloc == 40


def test_prize_allocation_mismatch_and_truncated():
    pr = pz("1st £85 | Others £35 | Race Total £85")  # Sheffield 2018-03-03 R1
    assert P.allocate_prizes(pr, [1, 2, 3, 4, 5, 6], 6)[3] == "mismatch"
    derby = pz("1st £175000 | 2nd £25000 | 3rd £12500 | 4th £10000 | 5th £7500 | 6th £5000 | Others £0 Race Total £235")
    amounts, calc, unalloc, check = P.allocate_prizes(derby, [1, 2, 3, 4, 5, 6], 6)
    assert check == "truncated" and calc == 235000


def test_prize_dead_heat_split():
    pr = pz("1st £100 | 2nd £40 | Others £20 | Race Total £220")
    amounts, calc, _, check = P.allocate_prizes(pr, [1, 1, 3, 4, 5, 6], 6)
    assert amounts[:2] == [70, 70] and calc == 220 and check == "ok_declared"


# ---------------------------------------------------------------- season
@pytest.mark.parametrize("s,exp", [
    ("02.Sp.24", ("Season", dt.date(2024, 9, 2), False)),
    ("20.Ja.25", ("Season", dt.date(2025, 1, 20), False)),
    ("Unknown", ("Unknown", None, False)),
    ("Suppressed", ("Suppressed", None, False)),
    ("Spayed Ap.24", ("Spayed", dt.date(2024, 4, 1), True)),
    ("FalseHt 20.Sp.24", ("FalseHeat", dt.date(2024, 9, 20), False)),
    ("WhelpdLttr Ja.25", ("WhelpedLitter", dt.date(2025, 1, 1), True)),
    ("WhelpdLttrAp.23", ("WhelpedLitter", dt.date(2023, 4, 1), True)),
    ("Inoc B 28.Fb.25", ("Inoculated", dt.date(2025, 2, 28), False)),
    ("Spayed Jy.24", ("Spayed", dt.date(2024, 7, 1), True)),
])
def test_season(s, exp):
    assert P.parse_season(s) == exp


def test_season_bad():
    with pytest.raises(P.ParseError):
        P.parse_season("08.Jn.")


# ---------------------------------------------------------------- owners
def test_owners():
    assert P.split_owners("Mr A Loraso,mr N Savva") == ["Mr A Loraso", "Mr N Savva"]
    assert P.split_owners("Miss E J Jinks,mrs D R Jinks,mr M S Smith") == ["Miss E J Jinks", "Mrs D R Jinks", "Mr M S Smith"]
    assert P.split_owners("The Four Amigos Uk Syndicate") == ["The Four Amigos Uk Syndicate"]
    assert P.split_owners("Mr M G  ( Adamson") == ["Mr M G ( Adamson"]


def test_prize_formats_older_years():
    t = pz("1st £35 | 2nd £15 | 3rd £15 | 4th £15 | 5th £15 | 6th £15 | Race T")
    assert t["truncated"] and len(t["places"]) == 6
    assert pz("1st £17500 & Trophy | 2nd £2500 | 3rd £1000")["places"] == {1: 17500.0, 2: 2500.0, 3: 1000.0}
    assert pz("1st £80 | 2nd £35 | Others £30 Total £235")["total_stated"] == 235
    assert pz("1st £86 | Others £29+ | Race Total £231")["others"] == 29
    assert pz("1st £250 Race Total £250")["total_stated"] == 250
    assert pz("1st £102 | 2nd £77 | 3rd £62 | 4th £52 | 5th £52 | 6th £52 | 7th £")["truncated"]
    assert pz("1st £584 | 2nd £223 | 3rd £123 | 4th £123 | 5th £73 | 6th £73 | Ot")["truncated"]
    with pytest.raises(P.ParseError):
        pz("1st £175 | Others £MIDWAY NICK | Race Total £175")


def test_season_older_years():
    assert P.parse_season("Retired 11.Ap.16") == ("Retired", dt.date(2016, 4, 11), False)
    assert P.parse_season("Unknown 08.Jy.25") == ("Unknown", dt.date(2025, 7, 8), False)
