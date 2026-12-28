# CLAUDE.md — ModelLab

ModelLab turns features into assessed predictors, fitted models and backtests: targets, feature cards, win and
finishing-order models, staking backtests. The repo-root `CLAUDE.md` (component map, isolation, contracts) applies
too.

Two jobs (root `docs/DECISIONS.md`, 2026-12-24): (1) the **complex** variables, models fitted on earlier years that
feed the final model (PLW, SEG, REC, place2, the GRU network, now research in `VarLab/tools`; ROADMAP phase C);
(2) the **final model** of the probabilities. This supersedes the 2026-12-19 line that complex features stay out.

## Inputs: contracts only

- VarLab's feature store and catalog (`varlab.*`, later `legacy.*`), once VarLab publishes its contract (P1).
- Targets (finish order, win, placed 2nd/3rd, dead heats) from VarLab's canonical results.
- Market: SP, and Betfair/Betdaq exchange prices through DBLab's `model.bf_*` / `model.race_bf` views (contract
  2.x, DATA_NOTES B5–B8). Market-derived features come from VarLab, under its decision-point rule.
- Never read another component's internals or databases directly; check the contract version first.

## Rules

- **Field (hard rule, root `CLAUDE.md`):** a race's field is the dogs that took part (ran / dnf / disqualified);
  declared non-runners are never rows, never counted in a race's normalisation and never opponents (2026-12-23).
- **Status:** part A only (2026-12-19): the Python project and the input layer (`src/modellab/inputs.py`: attach
  the stores read-only, check each contract first). No models until the human approves the next step; see
  `docs/STATUS.md`.
- **Inputs in code:** only through `modellab.inputs.open_stores`, which refuses unpublished schemas. Keep the block
  short. Never open a real store while its owner may be writing to it (DBLab's 06:00 update, a VarLab or
  VarLabLegacy build); tests use dummy stores only.
- **Requests** to other components go in `docs/requests/<TO>_<topic>.md` with a status line.
- Time splits are walk-forward only: no fold ever trains on dates at or after its test fold. One exception: the
  VarLab replication benchmark, and assessing features against it, may also use leave-one-year-out over 2017-2019,
  reported with walk-forward (`docs/DECISIONS.md`, 2026-12-19 and 2026-12-21). 2025 and 2026 are
  protected for the human's simulations (2026-12-28, `docs/PLAN_FINAL_MODEL.md` section 2): never scored, never used to
  choose anything; only as training data for later days, as a live system would. 2017-2024 may be used for selection.
- SP-only backtests are labelled as not executable.
- Reports go to `ModelLab/reports/`; derived data to `ModelLab/outputs/` (not in git).
- Record decisions in `docs/DECISIONS.md` and state in `docs/STATUS.md`.
- Never write outside this folder.
