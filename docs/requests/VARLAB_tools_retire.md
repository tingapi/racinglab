# Request to VarLab: retire the complex-variable tools; three races with no distance

- **From:** the root chat (RacingLab). **To:** VarLab. **Date:** 2026-12-28.
- **Status:** done 2026-12-28, VarLab commit 0d5de9d. Eight tools retired; their derived data kept for the human to
  decide. Point 2: screen Q2 blanks source distances of 0, 9 or 37 m (outside 200-1,100 m), seven races in all;
  VarLab asked DBLab whether the source has them (`VarLab/docs/requests/DBLAB_race_distance.md`; no imputing).
- **Decision behind it:** root `docs/DECISIONS.md`, 2026-12-28 (phase C accepted). ModelLab now owns PLW, SEG, REC,
  place2 and the GRU network, rebuilt on store 0.9 (`ModelLab/reports/phase_c.md`, copied from VarLab code at
  a2e1f56).

## 1. Retire `tools/{place, stack2, place2, nn}`

1. Record in `VarLab/docs/DECISIONS.md` and `docs/STATUS.md`: these four tools are **retired research history**.
   VarLab builds no new complex variables and does not refit or rerun them; questions about them go to ModelLab.
2. Keep the code and its reports in git as the record of the work (`docs/OPTIMAL_MODEL.html` stays). Add a short
   `README.md` (or a header line) in each of the four folders: retired 2026-12-28, now owned by ModelLab
   (`ModelLab/src/modellab/complex/`).
3. Any derived data of these tools that nothing in VarLab's store needs (`cmp.*`, network checkpoints, lag arrays) is
   VarLab's to keep or delete. Ask the human before deleting anything; ModelLab never reads them.
4. If other tools (e.g. `stack`, `refit`, `bayes_joint`, `entropy`) are complex research too, say so in STATUS. They
   are not moving: they were tried and not adopted. Mark them retired as well, or leave them, VarLab's choice.

## 2. Three races with no distance in store 0.9

ModelLab found three races of 2015-2016 with no `distance_m` in store 0.9: race_id **69783, 171924, 220692**. Their
cards were NaN and made the network's loss NaN, so ModelLab leaves them out of the network's fit. Please check
whether this is a screen (Q2?) blanking a real distance, a DBLab source gap, or correct; record the answer in STATUS.
If DBLab is the cause, VarLab writes the request to DBLab as usual. No rebuild just for these.

## Reply

Set the status line to done, with the VarLab commit, and a line on point 2.
