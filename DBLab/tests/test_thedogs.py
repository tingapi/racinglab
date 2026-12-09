from gbgb import load_thedogs as L

PAGE = """<html><body>
<div class="resultsBlockHeader clearfix mediumRoundedCorners">
    <div class="track">Romford&nbsp;|&nbsp;</div>
    <div class="date">15/03/18</div>
    <div class="datetime">14:08&nbsp;|&nbsp;</div>
    <div class="grade">A2&nbsp;|&nbsp;</div>
    <div class="distance">400m&nbsp;|&nbsp;</div>
</div>
<div class="resultsBlock">
  <ul class="contents line1">
    <li class="first essential fin">1</li>
    <li class="essential greyhound"><a href="/RaceCard.aspx?dogName=Powerful Boys">Powerful Boys</a></li>
    <li class="trap">2</li><li class="sp">4/1</li>
  </ul>
  <ul class="contents line2">
    <li class="first essential">bk d Tullymurry Act - Royal Power Oct-2014 ( Weight: 37.2 )</li>
    <li class="essential trainer">(<span>Trainer: </span>M E Wiley)</li>
  </ul>
  <ul class="contents line3"><li class="first essential comment"><span>Comment:</span> Rails,ChlFr3-Led 3/4</li></ul>
  <ul class="contents line1">
    <li class="first essential fin">2</li>
    <li class="essential greyhound"><a href="#">Julies Girl</a></li>
    <li class="trap">6</li>
  </ul>
  <ul class="contents line2">
    <li class="first essential">(Season: Suppressed) bkw b Tullymurry Act - Tinas Mist Apr-2015</li>
    <li class="essential trainer">(<span>Trainer: </span>O&#39;Donnell &amp; Co)</li>
  </ul>
</div>
<div class="resultsBlockHeader clearfix">
    <div class="track">Romford&nbsp;|&nbsp;</div><div class="date">15/03/18</div>
    <div class="datetime">14:24&nbsp;|&nbsp;</div>
</div>
<ul class="contents line1"><li class="first essential fin">1</li>
  <li class="essential greyhound"><a>Trial Dog</a></li><li class="trap">1</li></ul>
<ul class="contents line2"><li class="first essential">bk d</li>
  <li class="essential trainer">(<span>Trainer: </span>Unknown)</li></ul>
</body></html>"""


def test_parse_page():
    rows = L.parse_page(PAGE, "20180315/20180315_ROMFORD.html")
    assert len(rows) == 3
    r = rows[0]
    assert (r["track"], r["date_raw"], r["time_raw"], r["grade"], r["distance"]) == ("Romford", "15/03/18", "14:08", "A2", "400m")
    assert (r["fin"], r["dog"], r["trap"], r["trainer"]) == ("1", "Powerful Boys", "2", "M E Wiley")
    assert r["comment_raw"] == "Rails,ChlFr3-Led 3/4"
    assert rows[1]["trainer"] == "O'Donnell & Co" and rows[1]["comment_raw"] is None
    assert rows[1]["detail_raw"].startswith("(Season: Suppressed)")
    assert (rows[2]["block_no"], rows[2]["time_raw"], rows[2]["trainer"]) == (2, "14:24", "Unknown")


def test_empty_page():
    assert L.parse_page("<html>no meeting</html>", "x") == []


def test_thedogs_dir_is_read_only():
    from gbgb import config
    assert config.THEDOGS_DIR in config.READ_ONLY_DIRS
