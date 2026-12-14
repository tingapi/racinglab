# Race comments (E3, 2026-12-12)

How VarLab reads GBGB's `comment_raw` (DATA_NOTES F4: comma-separated abbreviations, kept exactly as published).
Code: `varlab.comments`. Tables: `cmt.token` (each distinct token, parsed), `meas.cmt` (per run), `meas.feat`
(speed_par + comment measures; what features are built from).

## Sources

- Published keys (fetched 2026-12-12, with the human's approval): Valley Greyhounds "What the abbreviations mean"
  (https://valleygreyhounds.org/index.php/what-the-abbreviations-mean/) and Towcester "Greyhound racecards
  explained" (https://towcester-racecourse.co.uk/?p=32612), which carry the same key; Timeform's racecard guide
  for a few remarks. GBGB Rule 108 requires each track to define its abbreviations, so small differences between
  tracks are possible.
- Everything else below is inferred from the data and marked so.

## Bend notation

| Form | Meaning | Source |
|---|---|---|
| `Crd1` | at the 1st bend (2 = 2nd …) | key |
| `Crd 1/2`, `Crd 1/4`, `3/4` | between the bends named (1/4: between the 1st and 4th) | key ("1/2: between the 1st and 2nd bends"); 1/4 by extension |
| `Ld1-2`, `Led1To3`, `Ld2/3-4` | from one bend to another | key ("1-2: from the 1st bend all the way to the 2nd") |
| `Crd1&2` | at both bends | data |
| `RnUp` / `RunUp`, `Stt` / `Start`, `RnIn` / `RunIn`, `NrLn`, `Early`, `ThrOut` | run-up (traps to first bend), start, run-in (closing stages), near the line, early, throughout | key (Early: data) |

Data check of "x/y" (rates per 1,000 runs): only 1/4, 1/2 and 3/4 occur; 1/4 and 3/4 almost vanish in 2-bend
sprints (1.0 and 0.06, against 62 and 36 in 4-bend races) while 1/2 stays common (67): they name bends, not
fractions of the race. Parsed as bend_min .. bend_max.

**Early / late trouble:** early = at the start, the run-up, or a span starting at bend 1 or 2; late = reaching bend
3 or later, the run-in or near the line. A span can be both.

## Vocabulary (variants merged; `comments.CORES`)

| Category | Labels (examples) |
|---|---|
| break | quick (QAw, QuickAw, JpWell), very quick (VQAw), slow (SAw, SlAw, SlowAw, UpWithTrap, TndInTrps), very slow (VSAw), missed (MsdBrk, MsdBk), moderate (ModAw), even (EvAw) |
| pace | early (EP, EPace, EarlyP), lacked (LckEP, LckdEP, LackedEPace) |
| line | rails (Rls, Rails), middle (Mid), wide (W, Wide, VW), and moves (RlsToMid, MidTW, Mid-W …): start and end line |
| lead | led (Led, Ld), always (ALd), soon (SnLd), challenged (Chl, Chll), disputed (Disp), second (2nd, A2nd), handy (AHandy), drew clear, left clear, held on |
| trouble | crowded (Crd), mildly crowded (SltCrd), bumped (Bmp), baulked (Blk), checked (FcdTCk, FcdToCk, Ck, CkSough), forced wide (FcdWd), impeded, knocked over (KO), fell, stumbled (Stmb, Stb), awkward, struck the rail (StkRl, HitRls), ran off, interfered (DInt), lame |
| finish | ran on, finished well, strong, came again, stayed, faded, outpaced, eased, stopped, waited, never showed |
| run | every chance (EvCh), clear run (ClrRun), missed trouble, moved off, green, not chasing (NotChasing) |
| marker | hand-timed ((HT), (HndTm), (HandTime)), hand-slipped ((Handslip)), re-qualifying ((ReQul)), no race, no trial, track record ((TkRec)), disqualified |

**Modifiers:** Bd / B / Badly / VB = badly (severe), V / Very = very, Slt / Slightly = mild (key: Bd, V; the
others are data variants). **Joined words** are split: on `&` between words (`Crd&Led1`: both at bend 1) and by
segmenting run-together words against the vocabulary (`SAwEP`, `QAwMid`, `MidCrd1`).

**Coverage (build 33):** 83,816 distinct tokens; 97.9% of 9.7M token uses parsed. Unparsed: a long tail (each form
under 1,400 uses), e.g. "(8)".

## Markers (inferred from the data; not in any published key)

- **(HT) = hand-timed.** Its variants "(HndTm)" and "(HandTime)" say so. It marks whole races (96% of the time
  every runner carries it); 93% of those runs have no away time (about 40% elsewhere): the electronic timing
  failed. 44k race runs, 11k trial runs. Hand-timed runs never count as clean speed_par.
- **(Handslip) = hand-slipped solo trial:** only in trials, always one runner, 99% without an away time, median
  speed_par 97.5 against 99.7 for other trials. Left out of trial speed_par (`speed_par_trl`, `speed_par_any`).

## Per-run measures (meas.cmt)

`break_quick`, `break_slow` (slow, very slow, missed), `break_missed`, `break_moderate`, `early_pace`, `lacked_ep`,
`led`, `led_early`, `always_led`, `challenged`, `prominent`, `line_rails` / `line_middle` / `line_wide`, `line_pos`
(0 rails, 1 middle, 2 wide: mean of start and end line), `tr_count`, `tr_any`, `tr_early`, `tr_late`, `tr_severe`
(badly, or fell / knocked over / checked / baulked / stumbled / ran off / lame), `tr_fell`, `fin_strong`,
`fin_weak`, `clear_run`, `every_chance`, `hand_timed`, `handslip`, `requalify`, `not_chasing`; race-level within
the race: `race_n_tr` (runners with trouble), `race_others_tr_early`, `race_clean` (no trouble noted for anyone).
A run without a comment has NULL measures (unknown, not clean).

## Comment-qualified speed_par (the human's principle, 2026-12-12)

A speed_par run with no trouble is a purer measure of speed; one run in trouble measures a different thing, the
ability to run a speed_par in traffic, which matters most when today's draw is likely to bring trouble.
- `speed_par_clean`: no trouble noted for the runner, not hand-timed. `speed_par_cleanrace`: no trouble noted for anyone in
  the race (10% of races). `speed_par_traffic`: trouble noted for the runner. Same for NFP.
- Race runs: median `speed_par_clean` 100.44, `speed_par_traffic` 99.64.
- Trouble *ahead* of a runner is not observable without positions at each bend; others' trouble in the same race
  (`race_n_tr`, `race_others_tr_early`) is the stand-in.
