"""Named constants used by the ported calculations.

Every constant notes its legacy origin (``legacy/Python Projects/<path>:<symbol>``). Add constants here as variables
are ported. Do not hard-code literals in calculation modules.
"""

from __future__ import annotations

from datetime import date

# --- Default parity tolerances (CLAUDE.md rule 8) -----------------------------------------------------------------
# Not a legacy value: the project default for comparing new values with legacy goldens. Any looser tolerance must be
# justified in the variable's spec card.
DEFAULT_REL_TOL: float = 1e-9
DEFAULT_ABS_TOL: float = 1e-12

# --- V173: index fields protected from the empty-column drop -----------------------------------------------------
# legacy/Python Projects/PyUtils/Utils.py:GetIndexFields -> GetAllElements() (no exclusions; CompetitorElement +
# RaceElement + RunElement, sorted by enum value) mapped through GetElementKey. Independent of country/sport config.
ELEMENT_KEYS: tuple[str, ...] = (
    "br_csr_breederid",        # CompetitorElement.Breeder
    "dm_csr_damid",            # CompetitorElement.Dam
    "me_local_meetingdateid",  # RaceElement.Day
    "ra_distance",             # RaceElement.Distance
    "ra_distancegroup",        # RaceElement.DistanceGroup
    "ra_grade",                # RaceElement.Grade
    "jk_csr_jockeyid",         # CompetitorElement.Jockey
    "ow_csr_ownerid",          # CompetitorElement.Owner
    "ra_csr_raceid",           # RaceElement.Race
    "ru_csr_runid",            # RunElement.Run
    "rn_csr_runnerid",         # CompetitorElement.Runner
    "si_csr_sireid",           # CompetitorElement.Sire
    "tr_csr_trackid",          # RaceElement.Track
    "tn_csr_trainerid",        # CompetitorElement.Trainer
    "ru_startingtrap",         # RunElement.Trap
)

# --- V022: race grouping key and centring offset ----------------------------------------------------------------
# legacy/Python Projects/PyVarCalculator/PyVarCalculatorFunctions.py:AddNormalisedPosition (lines 26-33): ranks are
# grouped by 'ra_csr_raceid', and the normalised value is 0.5 minus the rank fraction.
RACE_ID: str = "ra_csr_raceid"
V022_CENTRE: float = 0.5

# --- V023: higher-level aggregate codes and labels -----------------------------------------------------------------
# legacy/Python Projects/PyVarCalculator/PyVarCalculatorFunctions.py:GetHigherLevelAggregates (line 49): request codes
# are mapped to pandas functions by *substring* replacement, applied in this order.
V023_CODE_REPLACEMENTS: tuple[tuple[str, str], ...] = (("cou", "count"), ("mea", "mean"), ("med", "median"))
# Same function, lines 59-62: pandas function names are shortened back in output names
# ("<label>_count_" -> "<label>_cou_").
V023_NAME_REPLACEMENTS: tuple[tuple[str, str], ...] = (("count", "cou"), ("mean", "mea"), ("median", "med"))
# AddRaceAggregatesAndScreen (line 42): race aggregates use label "ra". ScreenVariablesForStarters (line 71) always
# reads the starter count from "ra_cou_<starter>", whatever label it is given.
RACE_LABEL: str = "ra"
V023_STARTER_COUNT_PREFIX: str = "ra_cou_"

# V173 uint8 thresholds: legacy/Python Projects/PyUtils/Utils.py:OptimiseDataFrame (boolean <= 1, tiny int <= 255).
V173_BOOLEAN_MAX: int = 1
V173_TINY_INT_MAX: int = 255

# --- Date ids (shared) ----------------------------------------------------------------------------------------------
# legacy/Python Projects/PyUtils/Utils.py:ChangeSingleDateToId (line 51): date id = days since 1899-12-30
# (Excel serial), returned as a float.
EXCEL_DATE_EPOCH: date = date(1899, 12, 30)

# --- V034: state look-backs and the date columns they cull on --------------------------------------------------------
# legacy/Python Projects/PyUtils/Utils.py:GetConfigClass (lines 873-874), identical for every country/sport. The base
# config class default (Utils.py:935-936) is np.inf for both (no culling).
MAX_DAYS_IN_AGGREGATE_HISTORY: int = 365 * 3
MAX_DAYS_IN_ALL_TIME_DATA: int = 365 * 4
# legacy/Python Projects/PyVarCalculator/PyVarCalculatorService.py:_CalcSinglePeriodVariables (lines 245-247): the
# all-time frame is culled on its meeting-date id, the (competitor) aggregate frames on their latest meeting-date id.
ALL_TIME_DATE_COLUMN: str = "me_local_meetingdateid"
AGGREGATE_DATE_COLUMN: str = "rw0_max_me_local_meetingdateid"

# --- V035: all-time metrics (config AllTimeMetrics) -------------------------------------------------------------------
# legacy/Python Projects/PyUtils/Utils.py:GetConfigClass (line 848). Common part for every country/sport, then a
# country-specific price block, then 'ru_com_brs' for harness racing. The base config class default is [] (line 911).
# The all-time column set is ELEMENT_KEYS + these (varlablegacy.legacy.context.all_time_columns).
ALL_TIME_METRICS_COMMON: tuple[str, ...] = (
    "ru_count", "ru_runnerweight", "ru_nfp", "ru_com_tbl", "ru_com_tvn", "ru_com_lam", "ru_logcapmetresbehind",
    "ru_ctrlogcapmetresbehind", "ru_floorspeed", "ru_clearspeed", "hr_rw0_max_ru_normcapmetresbehind",
    "hr_rw0_min_ru_normcapmetresbehind", "hr_rw0_max_ra_mea_hr_rw30_mea_ru_nfp", "hr_rw0_min_ra_mea_hr_rw30_mea_ru_nfp",
    "hr_rw30_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed_plus_ky_mea_hr_rw30_mea_ru_floorspeed_divby_"
    "hdk_rw120_mea_ra_max_ru_floorspeed_minus_ky_mea_ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed",
)
ALL_TIME_METRICS_UK: tuple[str, ...] = (
    "ru_exc_one_inc_liv_win_mid_pri_0_npp", "ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log",
    "ru_exc_one_inc_liv_win_mid_pri_0_prob_norm_log_ctr",
)
ALL_TIME_METRICS_US: tuple[str, ...] = (
    "ru_tot_one_inc_fin_win_div_npp", "ru_tot_one_inc_fin_win_div_prob_norm_log",
    "ru_tot_one_inc_fin_win_div_prob_norm_log_ctr", "ru_tot_one_exc_fin_win_div_npp",
    "ru_tot_one_exc_fin_win_div_prob_norm_log", "ru_tot_one_exc_fin_win_div_prob_norm_log_ctr",
)
ALL_TIME_METRICS_OZ: tuple[str, ...] = (
    "ru_tot_all_inc_fin_win_div_npp", "ru_tot_all_inc_fin_win_div_prob_norm_log",
    "ru_tot_all_inc_fin_win_div_prob_norm_log_ctr", "ru_tot_all_exc_fin_win_div_npp",
    "ru_tot_all_exc_fin_win_div_prob_norm_log", "ru_tot_all_exc_fin_win_div_prob_norm_log_ctr",
    "ru_exc_one_inc_ltd_win_pri_prob_norm_log",
)
ALL_TIME_METRICS_HARNESS: tuple[str, ...] = ("ru_com_brs",)

# --- V036: update-cell column mapping (config UpdateCellColumnDictionary) ----------------------------------------
# legacy/Python Projects/PyUtils/Utils.py:GetUpdateCellMappingDictionary (lines 516-830), via GetConfigClass (line 895).
# Pairs are (source column, target column), in legacy order. '{phase}' in a target is 'fin' when isPostRace, else 'liv'.
# Block order = legacy order: common, then the country block, then (OZ only) the sport block. Generated from, and
# tested against, the legacy dump tests/fixtures/golden/synthetic/V036/update_cell_mapping.json (all 18 combinations).
# Fields common to all countries and sports (Utils.py:519-538).
UPDATE_CELL_MAPPING_COMMON: tuple[tuple[str, str], ...] = (
    ('me_local_meetingdate', 'me_local_meetingdate'),
    ('me_local_meetingdateid', 'me_local_meetingdateid'),
    ('tr_trackname', 'tr_trackname'),
    ('tr_csr_trackid', 'tr_csr_trackid'),
    ('me_timeofdayflag', 'me_timeofdayflag'),
    ('ra_csr_raceid', 'ra_csr_raceid'),
    ('tn_csr_trainerid', 'tn_csr_trainerid'),
    ('ow_csr_ownerid', 'ow_csr_ownerid'),
    ('ru_csr_runid', 'ru_csr_runid'),
    ('rn_csr_runnerid', 'rn_csr_runnerid'),
    ('ra_racenumber', 'ra_racenumber'),
    ('ra_distance', 'ra_distance'),
    ('ru_runnernumber', 'ru_runnernumber'),
    ('ru_rn_weight', 'ru_runnerweight'),
    ('rn_dob', 'ru_runnerdob'),
    ('ru_finishingposition', 'ru_finishingposition'),
    ('ra_rawloopcount', 'ra_rawloopcount'),
    ('ra_secondstoofficialoff', 'ra_secondstoofficialoff'),
)
# UK, every sport (Utils.py:540-602).
UPDATE_CELL_MAPPING_UK: tuple[tuple[str, str], ...] = (
    ('ru_startingtrap', 'ru_startingtrap'),
    ('ra_gradegroup', 'ra_grade'),
    ('ra_total_prizemoney', 'ra_total_prizemoney'),
    ('rn_sexbinary', 'ru_runnersex'),
    ('rn_csr_sireid', 'si_csr_sireid'),
    ('rn_csr_damid', 'dm_csr_damid'),
    ('ru_awaytime', 'ru_awaytime'),
    ('ru_secondstofinish', 'ru_secondstofinish'),
    ('ru_middleflag', 'ru_com_mid'),
    ('ru_railsflag', 'ru_com_rai'),
    ('ru_lameflag', 'ru_com_lam'),
    ('ru_wideflag', 'ru_com_wid'),
    ('ru_clear_runflag', 'ru_com_clr'),
    ('ru_trouble_negativeflag', 'ru_com_tbl'),
    ('ru_trouble_very_negativeflag', 'ru_com_tvn'),
    ('ru_start_positiveflag', 'ru_com_stp'),
    ('ru_start_negativeflag', 'ru_com_stn'),
    ('ru_attributes_positiveflag', 'ru_com_atp'),
    ('ru_attributes_negativeflag', 'ru_com_atn'),
    ('ru_finish_positiveflag', 'ru_com_fip'),
    ('ra_exchbf_win_matched', 'ra_exc_one_inc_liv_win_pool'),
    ('ra_exchbf_place_matched', 'ra_exc_one_inc_liv_pla_pool'),
    ('ra_exchbf_exacta_matched', 'ra_exc_one_inc_liv_exa_pool'),
    ('ru_exchbf_win_back_0_price', 'ru_exc_one_inc_liv_win_bac_pri_0'),
    ('ru_exchbf_win_lay_0_price', 'ru_exc_one_inc_liv_win_lay_pri_0'),
    ('ru_exchbf_win_back_0_volume', 'ru_exc_one_inc_liv_win_bac_vol_0'),
    ('ru_exchbf_win_lay_0_volume', 'ru_exc_one_inc_liv_win_lay_vol_0'),
    ('ru_exchbf_win_back_1_price', 'ru_exc_one_inc_liv_win_bac_pri_1'),
    ('ru_exchbf_win_lay_1_price', 'ru_exc_one_inc_liv_win_lay_pri_1'),
    ('ru_exchbf_win_back_1_volume', 'ru_exc_one_inc_liv_win_bac_vol_1'),
    ('ru_exchbf_win_lay_1_volume', 'ru_exc_one_inc_liv_win_lay_vol_1'),
    ('ru_exchbf_place_back_0_price', 'ru_exc_one_inc_liv_pla_bac_pri_0'),
    ('ru_exchbf_place_lay_0_price', 'ru_exc_one_inc_liv_pla_lay_pri_0'),
    ('ru_exchbf_place_back_0_volume', 'ru_exc_one_inc_liv_pla_bac_vol_0'),
    ('ru_exchbf_place_lay_0_volume', 'ru_exc_one_inc_liv_pla_lay_vol_0'),
    ('ru_exchbf_place_back_1_price', 'ru_exc_one_inc_liv_pla_bac_pri_1'),
    ('ru_exchbf_place_lay_1_price', 'ru_exc_one_inc_liv_pla_lay_pri_1'),
    ('ru_exchbf_place_back_1_volume', 'ru_exc_one_inc_liv_pla_bac_vol_1'),
    ('ru_exchbf_place_lay_1_volume', 'ru_exc_one_inc_liv_pla_lay_vol_1'),
    ('ru_exchbf_exacta_back_0_price', 'ru_exc_one_inc_liv_exa_bac_pri_0'),
    ('ru_exchbf_exacta_lay_0_price', 'ru_exc_one_inc_liv_exa_lay_pri_0'),
    ('ru_exchbf_exacta_back_0_volume', 'ru_exc_one_inc_liv_exa_bac_vol_0'),
    ('ru_exchbf_exacta_lay_0_volume', 'ru_exc_one_inc_liv_exa_lay_vol_0'),
    ('ru_exchbf_exacta_back_1_price', 'ru_exc_one_inc_liv_exa_bac_pri_1'),
    ('ru_exchbf_exacta_lay_1_price', 'ru_exc_one_inc_liv_exa_lay_pri_1'),
    ('ru_exchbf_exacta_back_1_volume', 'ru_exc_one_inc_liv_exa_bac_vol_1'),
    ('ru_exchbf_exacta_lay_1_volume', 'ru_exc_one_inc_liv_exa_lay_vol_1'),
    ('ra_exchbf_pricesvalid', 'ra_exc_one_inc_liv_win_pri_0_valid'),
    ('ra_exchbd_win_matched', 'ra_exc_two_inc_liv_win_pool'),
    ('ra_exchbd_place_matched', 'ra_exc_two_inc_liv_pla_pool'),
    ('ra_exchbd_exacta_matched', 'ra_exc_two_inc_liv_exa_pool'),
    ('ru_exchbd_win_back_0_price', 'ru_exc_two_inc_liv_win_bac_pri_0'),
    ('ru_exchbd_win_lay_0_price', 'ru_exc_two_inc_liv_win_lay_pri_0'),
    ('ru_exchbd_win_back_0_volume', 'ru_exc_two_inc_liv_win_bac_vol_0'),
    ('ru_exchbd_win_lay_0_volume', 'ru_exc_two_inc_liv_win_lay_vol_0'),
    ('ru_exchbd_win_back_1_price', 'ru_exc_two_inc_liv_win_bac_pri_1'),
    ('ru_exchbd_win_lay_1_price', 'ru_exc_two_inc_liv_win_lay_pri_1'),
    ('ru_exchbd_win_back_1_volume', 'ru_exc_two_inc_liv_win_bac_vol_1'),
    ('ru_exchbd_win_lay_1_volume', 'ru_exc_two_inc_liv_win_lay_vol_1'),
    ('ra_exchbd_pricesvalid', 'ra_exc_two_inc_liv_win_pri_0_valid'),
)
# US, every sport (Utils.py:604-656). NB: attrneg -> ru_com_atp and attrpos -> ru_com_atn as in legacy (V036 card S5, DISC-005).
UPDATE_CELL_MAPPING_US: tuple[tuple[str, str], ...] = (
    ('ru_startingtrap', 'ru_startingtrap'),
    ('me_meetingclass', 'ra_grade'),
    ('ra_thirdpartyrating', 'ra_thirdpartyrating'),
    ('rn_csr_sireid', 'si_csr_sireid'),
    ('rn_csr_damid', 'dm_csr_damid'),
    ('ru_awayposition', 'ru_awayposition'),
    ('ru_secondpostposition', 'ru_secondpostposition'),
    ('ru_thirdpostposition', 'ru_thirdpostposition'),
    ('ru_secondstofinish', 'ru_secondstofinish'),
    ('ru_comment_midflag', 'ru_com_mid'),
    ('ru_comment_railflag', 'ru_com_rai'),
    ('ru_comment_tblflag', 'ru_com_tbl'),
    ('ru_comment_tblvnegflag', 'ru_com_tvn'),
    ('ru_comment_wideflag', 'ru_com_wid'),
    ('ru_comment_attrnegflag', 'ru_com_atp'),
    ('ru_comment_attrposflag', 'ru_com_atn'),
    ('ru_comment_clearflag', 'ru_com_clr'),
    ('ru_comment_startnegflag', 'ru_com_stn'),
    ('ru_comment_startposflag', 'ru_com_stp'),
    ('ru_morningdiv', 'ru_tot_one_inc_ope_win_pri'),
    ('ru_tote_usa_excl_windiv', 'ru_tot_one_exc_{phase}_win_div'),
    ('ru_tote_usa_excl_placediv', 'ru_tot_one_exc_{phase}_pla_div'),
    ('ru_tote_usa_excl_showdiv', 'ru_tot_one_exc_{phase}_sho_div'),
    ('ru_tote_usa_incl_windiv', 'ru_tot_one_inc_{phase}_win_div'),
    ('ru_tote_usa_incl_placediv', 'ru_tot_one_inc_{phase}_pla_div'),
    ('ru_tote_usa_incl_showdiv', 'ru_tot_one_inc_{phase}_sho_div'),
    ('ru_tote_usa_incl_winstake', 'ru_tot_one_inc_{phase}_win_stake'),
    ('ru_tote_usa_incl_placestake', 'ru_tot_one_inc_{phase}_pla_stake'),
    ('ru_tote_usa_incl_showstake', 'ru_tot_one_inc_{phase}_sho_stake'),
    ('ra_tote_usa_excl_winpool', 'ra_tot_one_exc_{phase}_win_pool'),
    ('ra_tote_usa_excl_placepool', 'ra_tot_one_exc_{phase}_pla_pool'),
    ('ra_tote_usa_excl_showpool', 'ra_tot_one_exc_{phase}_sho_pool'),
    ('ra_tote_usa_excl_exactapool', 'ra_tot_one_exc_{phase}_exa_pool'),
    ('ra_tote_usa_excl_quinellapool', 'ra_tot_one_exc_{phase}_qui_pool'),
    ('ra_tote_usa_excl_trifectapool', 'ra_tot_one_exc_{phase}_tri_pool'),
    ('ra_tote_usa_excl_firstfourpool', 'ra_tot_one_exc_{phase}_sup_pool'),
    ('ra_tote_usa_incl_winpool', 'ra_tot_one_inc_{phase}_win_pool'),
    ('ra_tote_usa_incl_placepool', 'ra_tot_one_inc_{phase}_pla_pool'),
    ('ra_tote_usa_incl_showpool', 'ra_tot_one_inc_{phase}_sho_pool'),
    ('ra_tote_usa_incl_exactapool', 'ra_tot_one_inc_{phase}_exa_pool'),
    ('ra_tote_usa_incl_quinellapool', 'ra_tot_one_inc_{phase}_qui_pool'),
    ('ra_tote_usa_incl_trifectapool', 'ra_tot_one_inc_{phase}_tri_pool'),
    ('ra_tote_usa_incl_firstfourpool', 'ra_tot_one_inc_{phase}_sup_pool'),
    ('ra_tote_usa_incl_winjackpot', 'ra_tot_one_inc_{phase}_win_jackpot'),
    ('ra_tote_usa_incl_placejackpot', 'ra_tot_one_inc_{phase}_pla_jackpot'),
    ('ra_tote_usa_incl_showjackpot', 'ra_tot_one_inc_{phase}_sho_jackpot'),
    ('ra_tote_usa_incl_exactajackpot', 'ra_tot_one_inc_{phase}_exa_jackpot'),
    ('ra_tote_usa_incl_quinellajackpot', 'ra_tot_one_inc_{phase}_qui_jackpot'),
    ('ra_tote_usa_incl_trifectajackpot', 'ra_tot_one_inc_{phase}_tri_jackpot'),
    ('ra_tote_usa_incl_firstfourjackpot', 'ra_tot_one_inc_{phase}_sup_jackpot'),
)
# OZ, every sport (Utils.py:658-793).
UPDATE_CELL_MAPPING_OZ: tuple[tuple[str, str], ...] = (
    ('ra_gradegroup', 'ra_grade'),
    ('ra_first_prizemoney', 'ra_first_prizemoney'),
    ('ra_second_prizemoney', 'ra_second_prizemoney'),
    ('ra_third_prizemoney', 'ra_third_prizemoney'),
    ('ra_fourth_prizemoney', 'ra_fourth_prizemoney'),
    ('ra_total_prizemoney', 'ra_total_prizemoney'),
    ('br_csr_breederid', 'br_csr_breederid'),
    ('dm_csr_damid', 'dm_csr_damid'),
    ('si_csr_sireid', 'si_csr_sireid'),
    ('rn_sexbinary', 'ru_runnersex'),
    ('ru_awayposition', 'ru_awayposition'),
    ('ru_secondpostposition', 'ru_secondpostposition'),
    ('ru_thirdpostposition', 'ru_thirdpostposition'),
    ('ru_raw_timetofinish', 'ru_secondstofinish'),
    ('st_csr_stateid', 'st_csr_stateid'),
    ('ru_totetab_nsw_morningdiv', 'ru_tot_one_inc_ope_win_pri'),
    ('ru_totetab_vic_morningdiv', 'ru_tot_two_inc_ope_win_pri'),
    ('ru_totetab_qld_morningdiv', 'ru_tot_thr_inc_ope_win_pri'),
    ('ra_totetab_nsw_incl_winjackpot', 'ra_tot_one_inc_{phase}_win_jackpot'),
    ('ra_totetab_nsw_incl_placejackpot', 'ra_tot_one_inc_{phase}_pla_jackpot'),
    ('ra_totetab_nsw_incl_exactajackpot', 'ra_tot_one_inc_{phase}_exa_jackpot'),
    ('ra_totetab_nsw_incl_quinellajackpot', 'ra_tot_one_inc_{phase}_qui_jackpot'),
    ('ra_totetab_nsw_incl_trifectajackpot', 'ra_tot_one_inc_{phase}_tri_jackpot'),
    ('ra_totetab_nsw_incl_firstfourjackpot', 'ra_tot_one_inc_{phase}_sup_jackpot'),
    ('ra_totetab_vic_incl_winjackpot', 'ra_tot_two_inc_{phase}_win_jackpot'),
    ('ra_totetab_vic_incl_placejackpot', 'ra_tot_two_inc_{phase}_pla_jackpot'),
    ('ra_totetab_vic_incl_exactajackpot', 'ra_tot_two_inc_{phase}_exa_jackpot'),
    ('ra_totetab_vic_incl_quinellajackpot', 'ra_tot_two_inc_{phase}_qui_jackpot'),
    ('ra_totetab_vic_incl_trifectajackpot', 'ra_tot_two_inc_{phase}_tri_jackpot'),
    ('ra_totetab_vic_incl_firstfourjackpot', 'ra_tot_two_inc_{phase}_sup_jackpot'),
    ('ra_totetab_qld_incl_winjackpot', 'ra_tot_thr_inc_{phase}_win_jackpot'),
    ('ra_totetab_qld_incl_placejackpot', 'ra_tot_thr_inc_{phase}_pla_jackpot'),
    ('ra_totetab_qld_incl_exactajackpot', 'ra_tot_thr_inc_{phase}_exa_jackpot'),
    ('ra_totetab_qld_incl_quinellajackpot', 'ra_tot_thr_inc_{phase}_qui_jackpot'),
    ('ra_totetab_qld_incl_trifectajackpot', 'ra_tot_thr_inc_{phase}_tri_jackpot'),
    ('ra_totetab_qld_incl_firstfourjackpot', 'ra_tot_thr_inc_{phase}_sup_jackpot'),
    ('ra_totetab_nsw_excl_winpool', 'ra_tot_one_exc_{phase}_win_pool'),
    ('ra_totetab_nsw_excl_placepool', 'ra_tot_one_exc_{phase}_pla_pool'),
    ('ra_totetab_nsw_excl_exactapool', 'ra_tot_one_exc_{phase}_exa_pool'),
    ('ra_totetab_nsw_excl_quinellapool', 'ra_tot_one_exc_{phase}_qui_pool'),
    ('ra_totetab_nsw_excl_trifectapool', 'ra_tot_one_exc_{phase}_tri_pool'),
    ('ra_totetab_nsw_excl_firstfourpool', 'ra_tot_one_exc_{phase}_sup_pool'),
    ('ra_totetab_nsw_incl_winpool', 'ra_tot_one_inc_{phase}_win_pool'),
    ('ra_totetab_nsw_incl_placepool', 'ra_tot_one_inc_{phase}_pla_pool'),
    ('ra_totetab_nsw_incl_exactapool', 'ra_tot_one_inc_{phase}_exa_pool'),
    ('ra_totetab_nsw_incl_quinellapool', 'ra_tot_one_inc_{phase}_qui_pool'),
    ('ra_totetab_nsw_incl_trifectapool', 'ra_tot_one_inc_{phase}_tri_pool'),
    ('ra_totetab_nsw_incl_firstfourpool', 'ra_tot_one_inc_{phase}_sup_pool'),
    ('ra_totetab_vic_excl_winpool', 'ra_tot_two_exc_{phase}_win_pool'),
    ('ra_totetab_vic_excl_placepool', 'ra_tot_two_exc_{phase}_pla_pool'),
    ('ra_totetab_vic_excl_exactapool', 'ra_tot_two_exc_{phase}_exa_pool'),
    ('ra_totetab_vic_excl_quinellapool', 'ra_tot_two_exc_{phase}_qui_pool'),
    ('ra_totetab_vic_excl_trifectapool', 'ra_tot_two_exc_{phase}_tri_pool'),
    ('ra_totetab_vic_excl_firstfourpool', 'ra_tot_two_exc_{phase}_sup_pool'),
    ('ra_totetab_vic_incl_winpool', 'ra_tot_two_inc_{phase}_win_pool'),
    ('ra_totetab_vic_incl_placepool', 'ra_tot_two_inc_{phase}_pla_pool'),
    ('ra_totetab_vic_incl_exactapool', 'ra_tot_two_inc_{phase}_exa_pool'),
    ('ra_totetab_vic_incl_quinellapool', 'ra_tot_two_inc_{phase}_qui_pool'),
    ('ra_totetab_vic_incl_trifectapool', 'ra_tot_two_inc_{phase}_tri_pool'),
    ('ra_totetab_vic_incl_firstfourpool', 'ra_tot_two_inc_{phase}_sup_pool'),
    ('ra_totetab_qld_excl_winpool', 'ra_tot_thr_exc_{phase}_win_pool'),
    ('ra_totetab_qld_excl_placepool', 'ra_tot_thr_exc_{phase}_pla_pool'),
    ('ra_totetab_qld_excl_exactapool', 'ra_tot_thr_exc_{phase}_exa_pool'),
    ('ra_totetab_qld_excl_quinellapool', 'ra_tot_thr_exc_{phase}_qui_pool'),
    ('ra_totetab_qld_excl_trifectapool', 'ra_tot_thr_exc_{phase}_tri_pool'),
    ('ra_totetab_qld_excl_firstfourpool', 'ra_tot_thr_exc_{phase}_sup_pool'),
    ('ra_totetab_qld_incl_winpool', 'ra_tot_thr_inc_{phase}_win_pool'),
    ('ra_totetab_qld_incl_placepool', 'ra_tot_thr_inc_{phase}_pla_pool'),
    ('ra_totetab_qld_incl_exactapool', 'ra_tot_thr_inc_{phase}_exa_pool'),
    ('ra_totetab_qld_incl_quinellapool', 'ra_tot_thr_inc_{phase}_qui_pool'),
    ('ra_totetab_qld_incl_trifectapool', 'ra_tot_thr_inc_{phase}_tri_pool'),
    ('ra_totetab_qld_incl_firstfourpool', 'ra_tot_thr_inc_{phase}_sup_pool'),
    ('ru_totetab_nsw_excl_windiv', 'ru_tot_one_exc_{phase}_win_div'),
    ('ru_totetab_nsw_incl_windiv', 'ru_tot_one_inc_{phase}_win_div'),
    ('ru_totetab_nsw_excl_placediv', 'ru_tot_one_exc_{phase}_pla_div'),
    ('ru_totetab_nsw_incl_placediv', 'ru_tot_one_inc_{phase}_pla_div'),
    ('ru_totetab_vic_excl_windiv', 'ru_tot_two_exc_{phase}_win_div'),
    ('ru_totetab_vic_incl_windiv', 'ru_tot_two_inc_{phase}_win_div'),
    ('ru_totetab_vic_excl_placediv', 'ru_tot_two_exc_{phase}_pla_div'),
    ('ru_totetab_vic_incl_placediv', 'ru_tot_two_inc_{phase}_pla_div'),
    ('ru_totetab_qld_excl_windiv', 'ru_tot_thr_exc_{phase}_win_div'),
    ('ru_totetab_qld_incl_windiv', 'ru_tot_thr_inc_{phase}_win_div'),
    ('ru_totetab_qld_excl_placediv', 'ru_tot_thr_exc_{phase}_pla_div'),
    ('ru_totetab_qld_incl_placediv', 'ru_tot_thr_inc_{phase}_pla_div'),
    ('ru_totetab_nsw_incl_winstake', 'ru_tot_one_inc_{phase}_win_stake'),
    ('ru_totetab_nsw_incl_placestake', 'ru_tot_one_inc_{phase}_pla_stake'),
    ('ru_totetab_vic_incl_winstake', 'ru_tot_two_inc_{phase}_win_stake'),
    ('ru_totetab_vic_incl_placestake', 'ru_tot_two_inc_{phase}_pla_stake'),
    ('ru_totetab_qld_incl_winstake', 'ru_tot_thr_inc_{phase}_win_stake'),
    ('ru_totetab_qld_incl_placestake', 'ru_tot_thr_inc_{phase}_pla_stake'),
    ('ru_totetab_nsw_incl_trifectaforecast_pos1', 'ru_tot_one_inc_{phase}_tri_pos1'),
    ('ru_totetab_nsw_incl_trifectaforecast_pos2', 'ru_tot_one_inc_{phase}_tri_pos2'),
    ('ru_totetab_nsw_incl_trifectaforecast_pos3', 'ru_tot_one_inc_{phase}_tri_pos3'),
    ('ru_totetab_nsw_incl_firstfourforecast_pos1', 'ru_tot_one_inc_{phase}_sup_pos1'),
    ('ru_totetab_nsw_incl_firstfourforecast_pos2', 'ru_tot_one_inc_{phase}_sup_pos2'),
    ('ru_totetab_nsw_incl_firstfourforecast_pos3', 'ru_tot_one_inc_{phase}_sup_pos3'),
    ('ru_totetab_nsw_incl_firstfourforecast_pos4', 'ru_tot_one_inc_{phase}_sup_pos4'),
    ('ru_totetab_nsw_excl_trifectaforecast_pos1', 'ru_tot_one_exc_{phase}_tri_pos1'),
    ('ru_totetab_nsw_excl_trifectaforecast_pos2', 'ru_tot_one_exc_{phase}_tri_pos2'),
    ('ru_totetab_nsw_excl_trifectaforecast_pos3', 'ru_tot_one_exc_{phase}_tri_pos3'),
    ('ru_totetab_nsw_excl_firstfourforecast_pos1', 'ru_tot_one_exc_{phase}_sup_pos1'),
    ('ru_totetab_nsw_excl_firstfourforecast_pos2', 'ru_tot_one_exc_{phase}_sup_pos2'),
    ('ru_totetab_nsw_excl_firstfourforecast_pos3', 'ru_tot_one_exc_{phase}_sup_pos3'),
    ('ru_totetab_nsw_excl_firstfourforecast_pos4', 'ru_tot_one_exc_{phase}_sup_pos4'),
    ('ru_totetab_vic_incl_trifectaforecast_pos1', 'ru_tot_two_inc_{phase}_tri_pos1'),
    ('ru_totetab_vic_incl_trifectaforecast_pos2', 'ru_tot_two_inc_{phase}_tri_pos2'),
    ('ru_totetab_vic_incl_trifectaforecast_pos3', 'ru_tot_two_inc_{phase}_tri_pos3'),
    ('ru_totetab_vic_incl_firstfourforecast_pos1', 'ru_tot_two_inc_{phase}_sup_pos1'),
    ('ru_totetab_vic_incl_firstfourforecast_pos2', 'ru_tot_two_inc_{phase}_sup_pos2'),
    ('ru_totetab_vic_incl_firstfourforecast_pos3', 'ru_tot_two_inc_{phase}_sup_pos3'),
    ('ru_totetab_vic_incl_firstfourforecast_pos4', 'ru_tot_two_inc_{phase}_sup_pos4'),
    ('ru_totetab_vic_excl_trifectaforecast_pos1', 'ru_tot_two_exc_{phase}_tri_pos1'),
    ('ru_totetab_vic_excl_trifectaforecast_pos2', 'ru_tot_two_exc_{phase}_tri_pos2'),
    ('ru_totetab_vic_excl_trifectaforecast_pos3', 'ru_tot_two_exc_{phase}_tri_pos3'),
    ('ru_totetab_vic_excl_firstfourforecast_pos1', 'ru_tot_two_exc_{phase}_sup_pos1'),
    ('ru_totetab_vic_excl_firstfourforecast_pos2', 'ru_tot_two_exc_{phase}_sup_pos2'),
    ('ru_totetab_vic_excl_firstfourforecast_pos3', 'ru_tot_two_exc_{phase}_sup_pos3'),
    ('ru_totetab_vic_excl_firstfourforecast_pos4', 'ru_tot_two_exc_{phase}_sup_pos4'),
    ('ru_totetab_qld_incl_trifectaforecast_pos1', 'ru_tot_thr_inc_{phase}_tri_pos1'),
    ('ru_totetab_qld_incl_trifectaforecast_pos2', 'ru_tot_thr_inc_{phase}_tri_pos2'),
    ('ru_totetab_qld_incl_trifectaforecast_pos3', 'ru_tot_thr_inc_{phase}_tri_pos3'),
    ('ru_totetab_qld_incl_firstfourforecast_pos1', 'ru_tot_thr_inc_{phase}_sup_pos1'),
    ('ru_totetab_qld_incl_firstfourforecast_pos2', 'ru_tot_thr_inc_{phase}_sup_pos2'),
    ('ru_totetab_qld_incl_firstfourforecast_pos3', 'ru_tot_thr_inc_{phase}_sup_pos3'),
    ('ru_totetab_qld_incl_firstfourforecast_pos4', 'ru_tot_thr_inc_{phase}_sup_pos4'),
    ('ru_totetab_qld_excl_trifectaforecast_pos1', 'ru_tot_thr_exc_{phase}_tri_pos1'),
    ('ru_totetab_qld_excl_trifectaforecast_pos2', 'ru_tot_thr_exc_{phase}_tri_pos2'),
    ('ru_totetab_qld_excl_trifectaforecast_pos3', 'ru_tot_thr_exc_{phase}_tri_pos3'),
    ('ru_totetab_qld_excl_firstfourforecast_pos1', 'ru_tot_thr_exc_{phase}_sup_pos1'),
    ('ru_totetab_qld_excl_firstfourforecast_pos2', 'ru_tot_thr_exc_{phase}_sup_pos2'),
    ('ru_totetab_qld_excl_firstfourforecast_pos3', 'ru_tot_thr_exc_{phase}_sup_pos3'),
    ('ru_totetab_qld_excl_firstfourforecast_pos4', 'ru_tot_thr_exc_{phase}_sup_pos4'),
)
# OZ greyhound racing extra (Utils.py:795-804).
UPDATE_CELL_MAPPING_OZ_GREYHOUND: tuple[tuple[str, str], ...] = (
    ('ru_startingtrap', 'ru_startingtrap'),
    ('me_meetingclass', 'me_meetingclass'),
    ('ru_raw_awaytime', 'ru_awaytime'),
    ('ru_secondposttime', 'ru_secondposttime'),
    ('ru_fourthpostposition', 'ru_fourthpostposition'),
    ('ru_exchbf_win_bsp', 'ru_exc_one_inc_sta_win_pri'),
    ('ru_exchbf_win_bltp', 'ru_exc_one_inc_ltd_win_pri'),
)
# OZ harness racing extra (Utils.py:805-828).
UPDATE_CELL_MAPPING_OZ_HARNESS: tuple[tuple[str, str], ...] = (
    ('ra_racetimeinseconds', 'ra_racetimeinseconds'),
    ('jk_csr_jockeyid', 'jk_csr_jockeyid'),
    ('ru_startingrow', 'ru_startingrow'),
    ('ru_rowposition', 'ru_rowposition'),
    ('ru_startposition', 'ru_startingtrap'),
    ('ru_secondposttime', 'ru_awaytime'),
    ('ru_thirdposttime', 'ru_thirdposttime'),
    ('ru_margintofirst', 'ru_margintofirst'),
    ('ru_comment_startposflag', 'ru_com_stp'),
    ('ru_comment_startnegflag', 'ru_com_stn'),
    ('ru_comment_attrposflag', 'ru_com_atp'),
    ('ru_comment_attrnegflag', 'ru_com_atn'),
    ('ru_comment_finposflag', 'ru_com_fip'),
    ('ru_comment_finnegflag', 'ru_com_fin'),
    ('ru_comment_tblflag', 'ru_com_tbl'),
    ('ru_comment_tblvnegflag', 'ru_com_tvn'),
    ('ru_comment_railflag', 'ru_com_rai'),
    ('ru_comment_wideflag', 'ru_com_wid'),
    ('ru_comment_leadflag', 'ru_com_lea'),
    ('ru_comment_brokestrideflag', 'ru_com_brs'),
    ('ru_comment_heldbackflag', 'ru_com_hbk'),
)
UPDATE_CELL_PHASE_POST_RACE: str = 'fin'  # isPostRace=True targets ('_fin_')
UPDATE_CELL_PHASE_PRE_RACE: str = 'liv'  # isPostRace=False targets ('_liv_')

# --- V036: raw input assembly column names ---------------------------------------------------------------------------
# legacy/Python Projects/PyDatabaseConnector/PyDatabaseConnectorMySql.py:GetUpdateCellData (lines 35, 51, 56): the SQL
# selects 'a.me_local_meetingdate as meetingDate'; after the query 'me_local_meetingdate' (from t_updatecell) is renamed
# to the date-id column and the alias to 'me_local_meetingdate', which is then converted to datetime.date objects.
# wcfInterface.py:convertUpdateCell (lines 589-590) renames 'me_local_meetingdate' to the id column when the id is
# absent.
UPDATE_CELL_SQL_DATE_ALIAS: str = "meetingDate"
MEETING_DATE: str = "me_local_meetingdate"
MEETING_DATE_ID: str = "me_local_meetingdateid"
# legacy/Python Projects/PyDatabaseConnector/PyDatabaseConnectorService.py:GetUpdateCellData (line 44): dropped after
# the date filter (V001 merges places paid from config instead).
UPDATE_CELL_DROPPED_COLUMNS: tuple[str, ...] = ("ra_numplacespaid",)
# wcfInterface.py:convertUpdateCell (line 592) and PyDatabaseConnectorService.py:40 (empty result): cast dtype.
UPDATE_CELL_DTYPE: str = "float32"

# --- C02 (V012-V014): aggregation engine --------------------------------------------------------------------------
# Elements are identified by their legacy enum *value* (legacy/Python Projects/PyUtils/Enums.py: CompetitorElement,
# RaceElement, RunElement; value == name for every element).
# Key column per element: legacy/Python Projects/PyUtils/Utils.py:GetElementKey (lines 161-181); unknown -> "x".
ELEMENT_KEY_BY_NAME: dict[str, str] = {
    "Breeder": "br_csr_breederid", "Dam": "dm_csr_damid", "Jockey": "jk_csr_jockeyid", "Owner": "ow_csr_ownerid",
    "Runner": "rn_csr_runnerid", "Sire": "si_csr_sireid", "Trainer": "tn_csr_trainerid",
    "Day": "me_local_meetingdateid", "Distance": "ra_distance", "DistanceGroup": "ra_distancegroup",
    "Grade": "ra_grade", "Race": "ra_csr_raceid", "Track": "tr_csr_trackid",
    "Run": "ru_csr_runid", "Trap": "ru_startingtrap",
}
# Tag per element: Utils.py:GetTagDictionary (lines 104-120); Race and Run have none -> "x" (GetElementTag default).
ELEMENT_TAG_BY_NAME: dict[str, str] = {
    "Breeder": "b", "Dam": "m", "Jockey": "j", "Owner": "o", "Runner": "r", "Sire": "s", "Trainer": "t",
    "Day": "y", "Distance": "d", "DistanceGroup": "i", "Grade": "g", "Track": "k", "Trap": "p",
}
UNKNOWN_ELEMENT_STRING: str = "x"
# Utils.py:GetVariableLabel (line 100): historic labels start with 'h'.
HISTORIC_LABEL_PREFIX: str = "h"
# Utils.py:GetAllElements (lines 121-125): all elements sorted by enum value.
ALL_ELEMENT_NAMES: tuple[str, ...] = tuple(sorted(ELEMENT_KEY_BY_NAME))
# PyVarCalculatorStatic.py:CalcHistoricVariables (line 330): elements excluded from the end-of-period roll-up.
END_OF_PERIOD_EXCLUDED_ELEMENTS: tuple[str, ...] = ("Day", "Run")
# Meeting-date id column (GetElementKey(RaceElement.Day)); also the group-by date of every aggregate.
DATE_ID_COLUMN: str = "me_local_meetingdateid"
# PyVarCalculatorStatic.py:_AddEndOfPeriodAggregateMetricColumns (line 1154): always rolled up (V034 culls on it).
END_OF_PERIOD_FORCED_MAX_METRIC: str = "rw0_max_me_local_meetingdateid"
# PyVarCalculatorStatic.py:_CalcPriorTotals (line 1310) and _CalcEndOfPeriodHistoricVariables (lines 1120-1134):
# right-hand columns of the self-join get this suffix; the roll-up decays to runTo + 1 (offset 1), prior totals use 0.
JOIN_RIGHT_SUFFIX: str = "_right"
PRIOR_TOTALS_DATE_OFFSET: int = 0
END_OF_PERIOD_DATE_OFFSET: int = 1
# Calc types (legacy Enums.py:CalculationType values).
CALC_DELTA: str = "Delta"
CALC_HEAD_TO_HEAD: str = "HeadToHead"
CALC_COMPETITOR: str = "Competitor"
CALC_STRAIGHT: str = "Straight"
# Competitor / head-to-head: second-runner key suffix (Static:1207, 1220) and the metric suffixes matched by
# _GetFieldListFromTuples with useCompetitorSuffixes (Static:1508).
COMPETITOR_KEY_SUFFIX: str = "_comp"
COMPETITOR_METRIC_SUFFIXES: tuple[str, ...] = ("_comp", "_beat", "_lost", "_diff")
# V017 competitor pairs (legacy/Python Projects/PyVarCalculator/PyVarCalculatorStatic.py): GetCompetitorData selects
# the pair metrics with the Runner element's COMPETITOR tuples (line 860) and joins on the race id (line 876);
# _CalcFirstOrderCompetitorVariableDerivatives adds X_beat_minus_X_lost for result columns with this prefix (line 932).
COMPETITOR_PAIR_ELEMENT: str = "Runner"
COMPETITOR_BEAT_MINUS_LOST_PREFIX: str = "hr_rw30_mea_"
# Delta metric tuples (Static:_GetMetricTupleList, line 1494).
DELTA_METRIC_SUFFIX: str = "_delta"
ALL_AGGREGATIONS: str = "SUM/COUNT/MAX/MIN"
# MetricList.csv 'Contains' placeholder meaning "some historic perm label" (Static:_GetFieldListFromTuples, line 1510)
# and the perm depth searched for it (_FindVariableLabel, line 1517).
HISTORIC_LABEL_PLACEHOLDER: str = "h{x}"
FIND_LABEL_MAX_PERM_DEPTH: int = 5
# Aggregate name parts (Static:_AddAggregateMetricColumns lines 1455-1479, _CalcPriorMetrics lines 1341, 1368-1371).
AGG_SUM: str = "sum"
AGG_COUNT: str = "cou"
AGG_MAX: str = "max"
AGG_MIN: str = "min"
AGG_MEAN: str = "mea"
NO_DECAY_HALF_LIFE: str = "0"            # HalfLife.Zero: max/min metrics and the ru_count totals
RUN_COUNT_METRIC: str = "ru_count"
# levels 2-4: same-day values removed for metrics built from race/run-level sources (Static:1341).
SAME_DAY_EXCLUDED_SOURCE_PREFIXES: tuple[str, ...] = ("me", "ra", "ru")
# Shipped copy of legacy PyVarCalculator/MetricList.csv (read by Static.__init__, line 38). sha256 of the legacy file:
METRIC_LIST_SHA256: str = "33223fdd1ca89a2f557ae86dbb4f581b36927d793f1b52aba42f2fcbbca6b3ba"

# --- B1 skeleton (build step B1, approved 2026-11-27; docs/migration/build/B1.md) -----------------------------------
# Shipped copies of legacy PyUtils/MasterVariableLists/<COUNTRY><SPORT>.csv (read by Utils.GetConfigClass, line 901).
MASTER_VARIABLE_LIST_SHA256: dict[str, str] = {
    "UKGreyhoundRacing": "abb07d5734a3090b3c99e94390d862349d8f5fc0ecb2a7b48cc901d86e426076",
    "USGreyhoundRacing": "45a0cb0e271d3efcc20874ae6c4ae492e17e47ba0126cad6c35e237cec9fe98e",
    "OZGreyhoundRacing": "e3e3b203fe851708c71450bce30365e4c004d43ecf13bc4db59a5ebadbbd858d",
    "OZHarnessRacing": "b18353c9ba9ccce2aef0b2b3e59f6b295133ac3e28a2d03cba7557837465a828",
}
MASTER_VARIABLE_LIST_COLUMN: str = "VariableName"
# Utils.py:901: "_xxx_" -> "_fin_" if isPostRace else "_liv_".
MASTER_LIST_PLACEHOLDER: str = "_xxx_"
MASTER_LIST_POST_RACE: str = "_fin_"
MASTER_LIST_PRE_RACE: str = "_liv_"
# Update-cell column groups, derived from UpdateCellColumnDictionary targets (Utils.py:896-898).
UPDATE_CELL_PRICE_PREFIXES: tuple[str, ...] = ("ra_exc_", "ru_exc_", "ra_tot_", "ru_tot_")
UPDATE_CELL_STRING_COLUMNS: tuple[str, ...] = ("me_timeofdayflag", "tr_trackname")
UPDATE_CELL_TIMING_COLUMNS: tuple[str, ...] = ("ra_secondstoofficialoff", "ra_rawloopcount")
# wcfInterface.py:236 (performStaticUpdate on an empty cell).
EMPTY_UPDATE_CELL_MESSAGE: str = "Empty Updatecell passed - nothing to do"
# performLiveUpdate line 117 (legacy also requires bank and strategy cells: betting, out of tranche 1).
EMPTY_LIVE_CELL_MESSAGE: str = "Empty Updatecell or strats or banks passed - cannot proceed"
# Config InfoColumns (Utils.py:861): fixed names (plus the starter column, its race count and the price-derived names).
INFO_COLUMNS_BASE: tuple[str, ...] = ("ra_rawloopcount", "ra_secondstoofficialoff", "ra_numplacespaid", "ru_count",
                                      "ru_first_runnerrun")
INFO_COLUMNS_POST_RACE: tuple[str, ...] = ("ru_finishingposition", "ru_nap", "ru_nfp", "ru_floorspeed")
# CalcVariablesPrice line 104: requested names that are price variables start with these.
PRICE_VARIABLE_PREFIXES: tuple[str, ...] = ("ru_exc_", "ru_tot_")
# performLiveUpdate line 148: loopToUse = LoopType.Liv -> 'liv' (LoopType.<member>.name.lower()).
LIVE_UPDATE_LOOP: str = "liv"
# wcfInterface.py:43: columns of a fresh instance's globalData (float32).
GLOBAL_DATA_DEFAULT_COLUMNS: tuple[str, ...] = ("ra_csr_raceid", "ru_csr_runid")
RUN_ID: str = "ru_csr_runid"
# Legacy state binaries (PyVarCalculatorService: binaryFilePrefix, binaryFileExtensions; STATE_STORE.md §1).
STATE_FILE_PREFIX: str = "Data.{country}.{sport}.AllVars"
STATE_ALLTIME: str = "alltime"
STATE_AGGREGATES: str = "endperiodaggs"
STATE_COMPETITOR_AGGREGATES: str = "endperiodcompetitoraggs"
# Paths LegacyBinaryStore refuses (CLAUDE.md, PRODUCTION_BINARIES_ACCESS = READ-ONLY; the Storage share is E:\ here).
# Compared against os.path.normcase(os.path.abspath(path)) + "\\"; UNC paths are refused as a whole.
PRODUCTION_PATH_MARKERS: tuple[str, ...] = (r"\\banachten" + "\\", r"e:\woofwoof" + "\\")
# All legacy monthly binary extensions; a month counts as done when every one exists as .df or .rar
# (PyVarCalculatorService.py:30, CalcVariablesStatic lines 114-116).
STATE_MONTHLY_EXTENSIONS: tuple[str, ...] = ("alltime", "base", "deltavars", "endperiodaggs", "endperiodcompetitoraggs",
                                             "headtoheadvars", "competitorvars", "ratings", "vars")
# New Parquet state store (D2 option B, STATE_STORE.md §3.8; build step S1). Root from the env var, else the default.
STATE_STORE_ROOT_ENV: str = "NEWCALC_STATE_ROOT"
STATE_STORE_ROOT_DEFAULT: str = r"J:\woofwoof\Racing Model Files\NewCalcState"
# Path components the new store refuses as a root or write target (lower-case): Binaries\ holds the irreplaceable
# ukghdb_* DB caches, VariablesLegacy\ is the editable legacy copy (CLAUDE.md, Locations).
STATE_STORE_FORBIDDEN_COMPONENTS: tuple[str, ...] = ("binaries", "variableslegacy")
# Key columns the store keeps as nullable Int64 when integral (cast back to the recorded legacy dtype on load).
STATE_KEY_COLUMNS: tuple[str, ...] = ELEMENT_KEYS + (RACE_ID, RUN_ID)
# Per-period output archive (build step S3; D2 decision 3 option (ii); replaces legacy's Monthly\..._{base,vars,
# competitorvars,headtoheadvars,deltavars,ratings}.df reuse, PyVarCalculatorService.py:160-178, 250-257; DISC-016).
OUTPUT_ARCHIVE_DIR: str = "outputs"                 # <state root>\{C}.{S}\outputs\<start>.<end>\<request tag>\
OUTPUT_REQUEST_ALL: str = "all"                     # request tag of a calculate-all period (legacy writes only these)
OUTPUT_ARCHIVE_COLUMNS_PER_FILE: int = 2000         # column groups: bounds the copy made per write and the file width

# --- V033a: output assembly (PyVarCalculatorService.py:PrepareDataFrameToReturn) ------------------------------------
# Lines 415-419: columns kept beside the index fields (ELEMENT_KEYS present), each only when its condition key is an
# index field present and the column is in the frame; None = no condition (me_timeofdayflag, line 416).
OUTPUT_INDEX_COMPANIONS: tuple[tuple[str, str | None], ...] = (
    ("me_local_meetingdate", "me_local_meetingdateid"),
    ("me_timeofdayflag", None),
    ("tr_trackname", "tr_csr_trackid"),
    ("ra_racenumber", "ra_csr_raceid"),
    ("ru_runnernumber", "rn_csr_runnerid"),
)
# Line 440: requested columns nothing delivered are added as float32 NaN (after an error log, lines 437-438).
OUTPUT_MISSING_DTYPE: str = "float32"
OUTPUT_MISSING_LOG: str = "{n} Missing cols requested in PrepareDataFrameToReturn - check debug log for details"
# V033b: PyVarCalculatorFunctions.py:IsInfoColumn (lines 107-135), the info / modelling classification of a column
# name (legacy writes it to c:\dellariables.csv on the last historic month; api.historic returns it instead, S4).
INFO_COU_TAG: str = "_cou_"
INFO_UPDATE_CELL_EXCEPTION: str = "ru_runnersex"                 # an update-cell target that is NOT info
INFO_PREFIXES: tuple[str, ...] = ("me_", "ra_")
INFO_PREFIX_EXCEPTION: str = "me_local_meetingdateid_minus_hr_rw0_max_ru_runnerdob"
INFO_EXC_PREFIX: str = "ru_exc_"
INFO_EXC_SUFFIXES: tuple[str, ...] = ("_pri", "_pri_0", "_pri_1", "_pri_prob", "_pri_0_prob", "_pri_1_prob",
                                      "_pri_prob_norm", "_pri_0_prob_norm", "_pri_1_prob_norm")
INFO_TOT_PREFIX: str = "ru_tot_"
INFO_TOT_SUFFIXES: tuple[str, ...] = ("_div", "_div_prob", "_div_prob_norm")
INFO_TOT_FINAL_TAG: str = "_fin_"
INFO_RUN_PREFIXES: tuple[str, ...] = (
    "ru_awayposition", "ru_awaytime", "ru_capawaytime", "ru_ctrcapawaytime", "ru_homeposition", "ru_hometime",
    "ru_caphometime", "ru_ctrcaphometime", "ru_finishingposition", "ru_logfinishingposition", "ru_secondstofinish",
    "ru_capsecondstofinish", "ru_ctrcapsecondstofinish", "ru_metresbehind", "ru_capmetresbehind",
    "ru_logcapmetresbehind", "ru_normcapmetresbehind", "ru_ctrlogcapmetresbehind", "ru_adjcapmetresbehind",
    "ru_clearspeed", "ru_floorspeed", "ru_troublespeed", "ru_ctradjfloorspeed", "ru_prizemoneywon",
    "ru_nap", "ru_nfp", "ru_nglrp", "ru_nhp", "ru_nspp", "ru_ntpp", "ru_winner", "ru_toptwo", "ru_topthree",
    "ru_count", "ru_gainlossrating", "ru_rankgainlossrating", "ru_countpositionchange", "ru_normrunnerweight",
    "ru_act_runnerage", "ru_high_ru_nap", "ru_highest_ru_nap", "ru_low_ru_nap", "ru_lowest_ru_nap",
    "ru_high_ru_nhp", "ru_highest_ru_nhp", "ru_low_ru_nhp", "ru_lowest_ru_nhp")
INFO_DISTANCE_SUFFIXES: tuple[str, ...] = ("ra_distance", "ra_logdistance")
# historic names ('h...') derived from a competitor element (Enums.CompetitorElement) or Trap are modelling variables
INFO_MODEL_ELEMENTS: tuple[str, ...] = ("Breeder", "Dam", "Jockey", "Owner", "Runner", "Sire", "Trainer", "Trap")
# V033b: Utils.py:GetConfigClass line 891 (every country): first-run screening of historic output
# (PrepareDataFrameToReturn line 400: these elements' keys are set to NanToUse on rows with ru_first_runnerrun == 1).
SCREEN_FIRST_RUN_ELEMENTS: tuple[str, ...] = ("Dam", "Owner", "Sire")
FIRST_RUN_COLUMN: str = "ru_first_runnerrun"
# Families whose legacy result tables are indexed by their group keys (Service 403-406 joins on index names); a column
# is blanked by the screening when its group keys hold a screened element key. Ratings tables are keyed by runner.
SCREEN_RESULT_FAMILIES: tuple[str, ...] = ("historic", "competitor", "head_to_head", "delta")
# V033b: families whose outputs legacy keeps in result-table lists (thisPeriod{Historic,Competitor,HeadToHead,Delta,
# Ratings}Results). In a month whose results are pickled (useGlobalBinaries, Service 250-257) OptimiseDataFrames (V173)
# replaces those lists' frames in place, so the joined output carries the V173 casts. Historic run-level derivatives
# live in the period frame, except the order-4 'minus' pairs, which legacy writes into the order's result frames
# (PyVarCalculatorStatic.py:_CalcFourthOrderHistoricVariableDerivatives 748-751).
RESULT_TABLE_FAMILIES: tuple[str, ...] = ("historic", "competitor", "head_to_head", "delta", "run_ratings",
                                          "matchup_ratings", "gpr_ratings")
HISTORIC_RUN_LEVEL_TABLE_KINDS: tuple[str, ...] = ("minus",)
# V033b: t_varrecords merges (PrepareDataFrameToReturn 425-432, DatabaseConnectorService.AppendVarRecords 340-358,
# DatabaseConnectorMySql.GetVarRecordsData 444-484).
VAR_RECORDS_PREFIX: str = "t_varrecords"
VAR_RECORDS_HISTORIC_TABLE: str = "t_varrecords_historic"
VAR_RECORDS_MODEL_SETS_TABLE: str = "t_model_sets"
VAR_RECORDS_KEY: str = "ru_csr_runid"
VAR_RECORDS_MODEL_SETS_EXCLUDED: str = "ID"                      # compared case-sensitively, as legacy
VAR_RECORDS_MODEL_SETS_PREFIX: str = "ms_"
VAR_RECORDS_TRACKER_SUFFIX: str = "_tracker"                      # master + '_tracker' joins on ra_rawloopcount too
VAR_RECORDS_LOOP_JOIN: str = "b.ra_rawloopcount = e.ra_rawloopcount"
# UK tracker t_varrecords ids before this date are not reliable: only 't_varrecords' is merged before it.
VAR_RECORDS_UK_TRACKER_FROM: tuple[int, int, int] = (2019, 7, 1)
# Utils.py:857: GlobalDataStartDate is 2011-01-01 for OZ, else 2012-01-01 (resulter month walk starts there).
GLOBAL_DATA_START_YEAR_OZ: int = 2011
GLOBAL_DATA_START_YEAR: int = 2012

# --- V001: batch-row step (CalcBaseVariables) and base variables level 1 ------------------------------------------
# Utils.py:838 StarterColumnToUse: ru_startingtrap for US and UK, else ru_runnernumber.
STARTER_COLUMN_UK_US: str = "ru_startingtrap"
STARTER_COLUMN_OTHER: str = "ru_runnernumber"
# Utils.py:886 PlacesPaid: (ra_cou_<starter>, ra_numplacespaid) pairs, joined inner in CalcBaseVariables (Static:47).
PLACES_PAID_COLUMN: str = "ra_numplacespaid"
PLACES_PAID_UK_US: tuple[tuple[int, int], ...] = ((3, 2), (4, 2), (5, 2), (6, 2), (7, 2), (8, 2))
PLACES_PAID_OTHER: tuple[tuple[int, int], ...] = ((2, 1), (3, 1), (4, 1), (5, 2), (6, 2), (7, 2), (8, 3), (9, 3),
                                                  (10, 3), (11, 3), (12, 3), (13, 3), (14, 3))
# Enums.py:91 DistanceGroup member names (dummy names use .lower(), cut labels and comparisons use .upper()).
DISTANCE_GROUPS: tuple[str, ...] = ("Short", "Middle", "Long")
# Utils.py:854 DistanceGroupingsToUse: (upper bin edge, DistanceGroup name), right-closed bins after -inf.
# The US edges are kept as legacy's expressions (yards -> metres factor) so the floats are identical.
DISTANCE_GROUPINGS_HARNESS: tuple[tuple[float, str], ...] = ((1800, "Short"), (2250, "Middle"), (float("inf"), "Long"))
DISTANCE_GROUPINGS_US: tuple[tuple[float, str], ...] = ((375 * 1.09361, "Short"), (505 * 1.09361, "Middle"),
                                                        (float("inf") * 1.09361, "Long"))
DISTANCE_GROUPINGS_OTHER: tuple[tuple[float, str], ...] = ((375, "Short"), (505, "Middle"), (float("inf"), "Long"))
# Static:51-72 column names (fixed in legacy code).
RUN_COUNT: str = "ru_count"
DISTANCE: str = "ra_distance"
LOG_DISTANCE: str = "ra_logdistance"
DISTANCE_GROUP: str = "ra_distancegroup"
RUNNER_DOB: str = "ru_runnerdob"
RUNNER_AGE: str = "ru_act_runnerage"
# Static:57 `/ 365`: day ids -> years.
DAYS_PER_YEAR: int = 365
# Static:69 (and 231, 285, 296, 849): '<value>_by_ra_distancegroup_eq_<group.lower()>'.
DISTANCE_GROUP_SPLIT_INFIX: str = "_by_ra_distancegroup_eq_"
# Call key of nodes materialised before planning (stage-1 source and the batch-row step); the runner skips them.
SOURCE_CALL_KEY: str = "source"

# --- V002: trap position flags and front/back row (Static:74-102) -------------------------------------------------
# np.where(cond, 1, 0) gives the platform default int: int32 under legacy's Windows numpy 1.19 (checked in srmVS).
LEGACY_WHERE_INT_DTYPE: str = "int32"
STARTING_TRAP: str = "ru_startingtrap"
TRAP_NTP: str = "ru_ntp"
# (output, comparison, threshold) on ru_ntp, Static:83-86, in legacy order.
NTP_FLAG_RULES: tuple[tuple[str, str, float], ...] = (
    ("ru_highest_ru_ntp", "eq", 0.5), ("ru_high_ru_ntp", "gt", 0.25),
    ("ru_low_ru_ntp", "lt", -0.25), ("ru_lowest_ru_ntp", "eq", -0.5))
STARTING_ROW: str = "ru_startingrow"
# (row flag, ru_startingrow value), Static:90 / 97; each followed by '<x>_by_<row flag>' for x in ROW_PRODUCT_INPUTS.
ROW_FLAGS: tuple[tuple[str, int], ...] = (("ru_frontrow", 1), ("ru_backrow", 2))
ROW_PRODUCT_INPUTS: tuple[str, ...] = ("ru_ntp", "ru_highest_ru_ntp", "ru_high_ru_ntp", "ru_low_ru_ntp",
                                       "ru_lowest_ru_ntp")

# --- V003: first run of a runner (Static:104-116) -----------------------------------------------------------------
RUNNER_ID: str = "rn_csr_runnerid"
FIRST_RUN: str = "ru_first_runnerrun"

# --- C03 (V024-V028): price variables (PyVarCalculatorPrice.py; config Utils.py:840-845, 878-885) ------------------
# Price column lists, per country (Utils.py:840-845). '{phase}' is not used: live and final lists are literal.
PRICE_WIN_LIVE_UK: tuple[str, ...] = ("ru_exc_one_inc_liv_win_bac_pri_0", "ru_exc_one_inc_liv_win_lay_pri_0")
PRICE_WIN_LIVE_US: tuple[str, ...] = ("ru_tot_one_inc_liv_win_div", "ru_tot_one_exc_liv_win_div")
PRICE_WIN_LIVE_OZ: tuple[str, ...] = ("ru_tot_one_inc_liv_win_div", "ru_tot_two_inc_liv_win_div",
                                      "ru_tot_thr_inc_liv_win_div", "ru_tot_one_exc_liv_win_div",
                                      "ru_tot_two_exc_liv_win_div", "ru_tot_thr_exc_liv_win_div")
PRICE_WIN_FINAL_UK: tuple[str, ...] = PRICE_WIN_LIVE_UK
PRICE_WIN_FINAL_US: tuple[str, ...] = ("ru_tot_one_inc_fin_win_div", "ru_tot_one_exc_fin_win_div")
PRICE_WIN_FINAL_OZ: tuple[str, ...] = ("ru_tot_one_inc_fin_win_div", "ru_tot_two_inc_fin_win_div",
                                       "ru_tot_thr_inc_fin_win_div", "ru_tot_one_exc_fin_win_div",
                                       "ru_tot_two_exc_fin_win_div", "ru_tot_thr_exc_fin_win_div")
# OZ win final adds these unless harness (Utils.py:841).
PRICE_WIN_FINAL_OZ_NOT_HARNESS: tuple[str, ...] = ("ru_exc_one_inc_sta_win_pri", "ru_exc_one_inc_ltd_win_pri")
PRICE_PLA_LIVE_UK: tuple[str, ...] = ("ru_exc_one_inc_liv_pla_bac_pri_0", "ru_exc_one_inc_liv_pla_lay_pri_0")
PRICE_PLA_LIVE_US: tuple[str, ...] = ("ru_tot_one_inc_liv_pla_div", "ru_tot_one_exc_liv_pla_div")
PRICE_PLA_LIVE_OZ: tuple[str, ...] = ("ru_tot_one_inc_liv_pla_div", "ru_tot_two_inc_liv_pla_div",
                                      "ru_tot_thr_inc_liv_pla_div", "ru_tot_one_exc_liv_pla_div",
                                      "ru_tot_two_exc_liv_pla_div", "ru_tot_thr_exc_liv_pla_div")
PRICE_PLA_FINAL_UK: tuple[str, ...] = PRICE_PLA_LIVE_UK
PRICE_PLA_FINAL_US: tuple[str, ...] = ("ru_tot_one_inc_fin_pla_div", "ru_tot_one_exc_fin_pla_div")
PRICE_PLA_FINAL_OZ: tuple[str, ...] = ("ru_tot_one_inc_fin_pla_div", "ru_tot_two_inc_fin_pla_div",
                                       "ru_tot_thr_inc_fin_pla_div", "ru_tot_one_exc_fin_pla_div",
                                       "ru_tot_two_exc_fin_pla_div", "ru_tot_thr_exc_fin_pla_div")
PRICE_SHO_LIVE_UK: tuple[str, ...] = ()
PRICE_SHO_LIVE_US: tuple[str, ...] = ("ru_tot_one_inc_liv_sho_div", "ru_tot_one_exc_liv_sho_div")
PRICE_SHO_LIVE_OZ: tuple[str, ...] = ("ru_tot_one_inc_liv_sho_div", "ru_tot_two_inc_liv_sho_div",
                                      "ru_tot_thr_inc_liv_sho_div", "ru_tot_one_exc_liv_sho_div",
                                      "ru_tot_two_exc_liv_sho_div", "ru_tot_thr_exc_liv_sho_div")
PRICE_SHO_FINAL_UK: tuple[str, ...] = ()
PRICE_SHO_FINAL_US: tuple[str, ...] = ("ru_tot_one_inc_fin_sho_div", "ru_tot_one_exc_fin_sho_div")
PRICE_SHO_FINAL_OZ: tuple[str, ...] = ("ru_tot_one_inc_fin_sho_div", "ru_tot_two_inc_fin_sho_div",
                                       "ru_tot_thr_inc_fin_sho_div", "ru_tot_one_exc_fin_sho_div",
                                       "ru_tot_two_exc_fin_sho_div", "ru_tot_thr_exc_fin_sho_div")
# MinViable{Win,Place,Show}Pool (Utils.py:878-880; same for every country), by pool type token.
MIN_VIABLE_POOL: dict[str, int] = {"win": 300, "pla": 200, "sho": 200}
# Price types with no minimum pool (Price:108,129).
NO_MIN_POOL_PRICE_TYPES: tuple[str, ...] = ("ltd", "sta")
# Tokens legacy searches the name for with next(...) (Price:104-105); no match raises StopIteration in legacy.
POOL_TYPE_TOKENS: tuple[str, ...] = ("win", "pla", "sho")
PRICE_TYPE_TOKENS: tuple[str, ...] = ("fin", "liv", "ltd", "sta", "pre0")
OVER_ROUND_PER_RUNNER_LIMIT_EXCHANGE: float = 0.02                          # Utils.py:884
OVER_ROUND_PER_RUNNER_RANGE_TOTE: tuple[tuple[float, float], ...] = ((1.1, 1.6), (2.1, 2.6), (3.1, 3.9))  # :885
# Places paid used for non-win pools outside UK/OZ (Price:110): place 2, show 3.
PLACES_PAID_US_POOL: dict[str, int] = {"pla": 2, "sho": 3}
PRICE_ZERO_REPLACEMENT: float = 1000.0        # Price:89 `.replace(0, 1000)` before 1/p
PRICE_MINUS_FLOOR: float = 0.001              # Price:191,196 `max(d, 0.001)`
PRICE_COMBINED_DIVIDEND_WEIGHT: float = 200.0  # Price:86 opening price weight
PRICE_HIGH_THRESHOLD: float = 0.5             # Price:235 `ra_max >= 0.5`
PRICE_LOW_THRESHOLD: float = 0.3              # Price:237 `ra_max < 0.3`
PRICE_NPP_TOP: float = 0.5                    # Price:245 `npp == 0.5`
PRICE_GRADES: tuple[int, ...] = (1, 2, 3)     # Price:253-255, produced together
RACE_GRADE: str = "ra_grade"
RACE_NUMBER: str = "ra_racenumber"

# --- G2: outcome levels 1-3 (V004-V006, PyVarCalculatorStatic.py:126-299) ------------------------------------------
FINISHING_POSITION: str = "ru_finishingposition"
# Static:141-147: (flag name, comparison, value) on ru_finishingposition, in legacy order. second/third/fourth are
# intermediates (dropped at the end of L2, Static:199): never batch columns.
OUTCOME_FLAG_RULES: tuple[tuple[str, str, int], ...] = (
    ("ru_winner", "eq", 1), ("ru_second", "eq", 2), ("ru_third", "eq", 3), ("ru_fourth", "eq", 4),
    ("ru_toptwo", "le", 2), ("ru_topthree", "le", 3))
OUTCOME_INTERMEDIATE_FLAGS: tuple[str, ...] = ("ru_second", "ru_third", "ru_fourth")
WINNER: str = "ru_winner"
# Static:149, 250: trouble comment columns (the available subset is summed).
TROUBLE_COLUMNS: tuple[str, ...] = ("ru_com_lam", "ru_com_tbl", "ru_com_tvn", "ru_com_brs", "ru_com_hbk")
TROUBLE_PRODUCT_FLAGS: tuple[str, ...] = ("ru_winner", "ru_toptwo", "ru_topthree")   # Static:151-153
TROUBLE_SUFFIX: str = "_by_ru_com_tbl"
# Static:163-172: price probabilities the winner share is compared with (fixed names, in legacy order).
OUTCOME_PROB_COLUMNS: tuple[str, ...] = (
    "ru_tot_one_exc_fin_win_div_prob_norm", "ru_tot_two_exc_fin_win_div_prob_norm",
    "ru_tot_thr_exc_fin_win_div_prob_norm", "ru_tot_all_exc_fin_win_div_prob_norm",
    "ru_exc_one_inc_liv_win_mid_pri_0_prob_norm")
# Static:175-181: (input, output) normalised positions after the finishing-position block.
POST_POSITION_NORMALISED: tuple[tuple[str, str], ...] = (
    ("ru_secondpostposition", "ru_nspp"), ("ru_thirdpostposition", "ru_ntpp"), ("ru_fourthpostposition", "ru_nfpp"))
# Static:191-198: the prize-money chain, (flag, prize column), nested in this order.
PRIZE_CHAIN: tuple[tuple[str, str], ...] = (
    ("ru_winner", "ra_first_prizemoney"), ("ru_second", "ra_second_prizemoney"),
    ("ru_third", "ra_third_prizemoney"), ("ru_fourth", "ra_fourth_prizemoney"))
PRIZE_MONEY_WON: str = "ru_prizemoneywon"
TOTAL_PRIZE_MONEY: str = "ra_total_prizemoney"
WIN_POOL_SUFFIXES: tuple[str, ...] = ("_fin_win_pool", "_liv_win_pool")              # Static:205
# Static:218, 255: cap(a, m) = m*hi if a is NaN else min(max(a, m*CAP_LOW), m*hi).
CAP_LOW: float = 0.9
CAP_HIGH_AWAY: float = 1.05
CAP_HIGH_FINISH: float = 1.015
ADJ_CAP_METRES_FACTOR: float = -5.0                                                 # Static:265
# Static:35 (fixed in code, not config): max positional changes by starter count = floor(n^2 / 2).
MAX_POSITIONAL_CHANGES: tuple[tuple[int, int], ...] = (
    (14, 98), (13, 84), (12, 72), (11, 60), (10, 50), (9, 40), (8, 32), (7, 24), (6, 18), (5, 12), (4, 8))
# Utils.py:856 GainLossRatingsToUse: (away position, finishing position, rating); [] for harness.
GAIN_LOSS_RATINGS_UK: tuple[tuple[int, int, float], ...] = (
    (1, 1, 0), (1, 2, -0.2), (1, 3, -0.45), (1, 4, -0.78), (1, 5, -1.28), (1, 6, -2.28),
    (2, 1, 1), (2, 2, 0), (2, 3, -0.25), (2, 4, -0.58), (2, 5, -1.08), (2, 6, -2.08),
    (3, 1, 1.5), (3, 2, 0.5), (3, 3, 0), (3, 4, -0.33), (3, 5, -0.83), (3, 6, -1.83),
    (4, 1, 1.83), (4, 2, 0.83), (4, 3, 0.33), (4, 4, 0), (4, 5, -0.5), (4, 6, -1.5),
    (5, 1, 2.08), (5, 2, 1.08), (5, 3, 0.58), (5, 4, 0.25), (5, 5, 0), (5, 6, -1),
    (6, 1, 2.28), (6, 2, 1.28), (6, 3, 0.78), (6, 4, 0.45), (6, 5, 0.2), (6, 6, 0))
GAIN_LOSS_RATINGS_OTHER: tuple[tuple[int, int, float], ...] = (
    (1, 1, 0), (1, 2, -0.14), (1, 3, -0.31), (1, 4, -0.51), (1, 5, -0.76), (1, 6, -1.09), (1, 7, -1.59), (1, 8, -2.59),
    (2, 1, 1), (2, 2, 0), (2, 3, -0.17), (2, 4, -0.37), (2, 5, -0.62), (2, 6, -0.95), (2, 7, -1.45), (2, 8, -2.45),
    (3, 1, 1.5), (3, 2, 0.5), (3, 3, 0), (3, 4, -0.2), (3, 5, -0.45), (3, 6, -0.78), (3, 7, -1.28), (3, 8, -2.28),
    (4, 1, 1.83), (4, 2, 0.83), (4, 3, 0.33), (4, 4, 0), (4, 5, -0.25), (4, 6, -0.58), (4, 7, -1.08), (4, 8, -2.08),
    (5, 1, 2.08), (5, 2, 1.08), (5, 3, 0.58), (5, 4, 0.25), (5, 5, 0), (5, 6, -0.33), (5, 7, -0.83), (5, 8, -1.83),
    (6, 1, 2.28), (6, 2, 1.28), (6, 3, 0.78), (6, 4, 0.45), (6, 5, 0.2), (6, 6, 0), (6, 7, -0.5), (6, 8, -1.5),
    (7, 1, 2.45), (7, 2, 1.45), (7, 3, 0.95), (7, 4, 0.62), (7, 5, 0.37), (7, 6, 0.17), (7, 7, 0), (7, 8, -1),
    (8, 1, 2.59), (8, 2, 1.59), (8, 3, 1.09), (8, 4, 0.76), (8, 5, 0.51), (8, 6, 0.31), (8, 7, 0.14), (8, 8, 0))
# Utils.py:876 MedianRaceSpeedBoundsToUse (m/s; US in yards via 1.09361, harness its own).
MEDIAN_RACE_SPEED_BOUNDS_HARNESS: tuple[float, float] = (11.5, 15.5)
MEDIAN_RACE_SPEED_BOUNDS_US: tuple[float, float] = (15.0 * 1.09361, 19.0 * 1.09361)
MEDIAN_RACE_SPEED_BOUNDS_OTHER: tuple[float, float] = (15.0, 19.0)
# Utils.py:850 AverageFloorSpeedToUse.
AVERAGE_FLOOR_SPEED_HARNESS: float = 13.5
AVERAGE_FLOOR_SPEED_US: float = 16.0 * 1.09361
AVERAGE_FLOOR_SPEED_OTHER: float = 16.0
# Raw / computed column names of L3 (Static:216-297).
AWAY_TIME: str = "ru_awaytime"
AWAY_POSITION: str = "ru_awayposition"
HOME_POSITION: str = "ru_homeposition"
SECONDS_TO_FINISH: str = "ru_secondstofinish"
RACE_TIME_SECONDS: str = "ra_racetimeinseconds"
MARGIN_TO_FIRST: str = "ru_margintofirst"
RUNNER_WEIGHT: str = "ru_runnerweight"

# --- G3 (V015 days since, V016 last run): stage 5, legacy Service:203-206 -----------------------------------------
# Fixed in legacy code (Service._GetDaysSinceData 337-352, Static.CalcDaysSinceVariables 760-802,
# Static.CalcLastRunVariables 804-854). The pair frame joins every period run to every earlier run of the same runner.
HIST_SUFFIX: str = "_hist"                                       # Service:340 merge suffixes ['', '_hist']
DAYS_SINCE_KEYS: tuple[str, ...] = ("rn_csr_runnerid",)         # Service:204 elementIdList
TRACK_ID: str = "tr_csr_trackid"
TRAINER_ID: str = "tn_csr_trainerid"
NFP: str = "ru_nfp"
FLOOR_SPEED: str = "ru_floorspeed"
NRWP: str = "ru_nrwp"
# Days since (Static:768-796): (name, kind, column, value). Kinds: 'eq_value' = column_hist == value; 'eq_current' /
# 'ne_current' = column (current run) ==/!= column_hist; 'personal_best' = column_hist equals the runner's best
# column_hist among earlier runs at the CURRENT run's (track, distance) (Static:793-795). Produced when column_hist exists.
DAYS_SINCE_EVENTS: tuple[tuple[str, str, str, float | None], ...] = (
    ("ru_logdayssince_ru_winner", "eq_value", "ru_nfp", 0.5),
    ("ru_logdayssince_com_tvn", "eq_value", "ru_com_tvn", 1),
    ("ru_logdayssince_com_lam", "eq_value", "ru_com_lam", 1),
    ("ru_logdayssince_trainerchange", "ne_current", "tn_csr_trainerid", None),
    ("ru_logdayssince_tr_csr_trackid", "eq_current", "tr_csr_trackid", None),
    ("ru_logdayssince_ra_distance", "eq_current", "ra_distance", None),
    ("ru_logdayssince_ru_startingtrap", "eq_current", "ru_startingtrap", None),
    ("ru_logdayssince_ru_floorspeed_best", "personal_best", "ru_floorspeed", None),
)
# Last run (Static:816-830), legacy order: (name, kind, column, value). Kinds: 'days' / 'logdays' = date - date_hist
# (log); 'ne' / 'gt' / 'lt' = column (current) !=/>/< column_hist as uint32; 'ratio_le' / 'ratio_ge' = column /
# column_hist <=/>= value as uint32; 'ratio_minus_one' = column / column_hist - 1; 'hist' = column_hist. Each is NaN
# where an operand is NaN (np.where(..., NanToUse = np.nan, ...)). Produced when column_hist exists.
LAST_RUN_RULES: tuple[tuple[str, str, str, float | None], ...] = (
    ("ru_lastrun_daysago", "days", "me_local_meetingdateid", None),
    ("ru_lastrun_logdaysago", "logdays", "me_local_meetingdateid", None),
    ("ru_lastrun_distancechange", "ne", "ra_distance", None),
    ("ru_lastrun_dn_distancechange", "ratio_le", "ra_distance", 0.9),
    ("ru_lastrun_up_distancechange", "ratio_ge", "ra_distance", 1.1),
    ("ru_lastrun_pct_distancechange", "ratio_minus_one", "ra_distance", None),
    ("ru_lastrun_gradechange", "ne", "ra_grade", None),
    ("ru_lastrun_dn_gradechange", "gt", "ra_grade", None),
    ("ru_lastrun_up_gradechange", "lt", "ra_grade", None),
    ("ru_lastrun_trackchange", "ne", "tr_csr_trackid", None),
    ("ru_lastrun_trainerchange", "ne", "tn_csr_trainerid", None),
    ("ru_lastrun_com_tbl", "hist", "ru_com_tbl", None),
    ("ru_lastrun_com_tvn", "hist", "ru_com_tvn", None),
    ("ru_lastrun_com_lam", "hist", "ru_com_lam", None),
    ("ru_lastrun_com_brs", "hist", "ru_com_brs", None),
    ("ru_lastrun_runnerweight", "hist", "ru_runnerweight", None),
)
LAST_RUN_WEIGHT: str = "ru_lastrun_runnerweight"
LAST_RUN_NRWP: str = "ru_lastrun_nrwp"                          # Static:834, intermediate (dropped at :850)
# Static:836-840: for each all-time column '<P>_npp' (in the frame's column order).
NPP_SUFFIX: str = "_npp"
NPP_EQ_VALUE: float = 0.5
PROB_NORM_LOG_SUFFIX: str = "_prob_norm_log"
DAYS_SINCE_PREFIX: str = "ru_logdayssince_"                     # Service:203
LAST_RUN_PREFIX: str = "ru_lastrun_"                             # Service:203, Static:813

# --- C01 (V008-V011, V020, V021): historic order derivatives, fixed in legacy code -----------------------------------
# legacy/Python Projects/PyVarCalculator/PyVarCalculatorStatic.py, lines given per constant.
DISTANCE_TAG: str = "d"                                          # Utils.py:VariableDerivedFromElement(x, Distance)
TOP_THREE: str = "ru_topthree"
C01_RUN_COUNT_SUFFIX: str = "rw0_sum_ru_count"                   # Static:396
C01_SUM_RUN_COUNT: str = "sum_ru_count"                          # Static:418
C01_WINS_VS_EXPECTED: tuple[str, ...] = (                        # Static:414, 418 (replace order)
    "sum_ru_winner_minus_ru_tot_one_exc_fin_win_div_prob_norm",
    "sum_ru_winner_minus_ru_tot_two_exc_fin_win_div_prob_norm",
    "sum_ru_winner_minus_ru_tot_thr_exc_fin_win_div_prob_norm",
    "sum_ru_winner_minus_ru_tot_all_exc_fin_win_div_prob_norm",
    "sum_ru_winner_minus_ru_exc_one_inc_liv_win_mid_pri_0_prob_norm",
)
C01_LOG_SUFFIXES: tuple[str, ...] = (                            # Static:422-435
    "sum_ra_tot_one_inc_fin_win_pool", "sum_ra_tot_two_inc_fin_win_pool", "sum_ra_tot_thr_inc_fin_win_pool",
    "sum_ra_tot_all_inc_fin_win_pool", "sum_ru_winner_by_ra_tot_one_inc_fin_win_pool",
    "sum_ru_winner_by_ra_tot_two_inc_fin_win_pool", "sum_ru_winner_by_ra_tot_thr_inc_fin_win_pool",
    "sum_ru_winner_by_ra_tot_all_inc_fin_win_pool", "sum_ra_exc_one_inc_liv_win_pool",
    "sum_ru_winner_by_ra_exc_one_inc_liv_win_pool", "sum_ra_total_prizemoney", "sum_ru_winner_by_ra_total_prizemoney",
    "sum_ru_prizemoneywon", "sum_ru_count",
)
C01_COMMENT_AGGREGATES: tuple[str, str] = ("hr_rw30_mea_ru_com_rai", "hr_rw30_mea_ru_com_wid")   # Static:440
C01_RACE_NORMALISED: tuple[str, ...] = ("ru_nap", "ru_nhp", "ru_nrap", "ru_nrwp")                  # Static:444, 474
# Static:475 loops over 'hdk' and 'hdkp'; Static:444 joins 'hdk' and 'hkdkp' (typo). DISC-010 (approved): 'hdkp'.
C01_WINNER_POSITION_PREFIXES: tuple[str, ...] = ("hdk", "hdkp")
C01_WINNER_POSITION_AGGREGATES: tuple[str, ...] = tuple(
    f"{p}_rw120_mea_ru_winner_by_{m}" for p in C01_WINNER_POSITION_PREFIXES for m in C01_RACE_NORMALISED)
C01_FRAME_AGGREGATES: tuple[str, ...] = (                        # Static:381-382, 448, 452 (joined as they are)
    "hr_rw30_mea_ru_runnerweight", "hr_rw0_max_ru_runnerdob", "hdk_rw120_mea_ra_min_ru_capawaytime",
    "hdk_rw120_mea_ra_min_ru_caphometime")
C01_SPEED_METRICS: tuple[str, ...] = ("ru_floorspeed", "ru_clearspeed", "ru_troublespeed")        # Static:379
C01_SPEED_AGGREGATES: tuple[str, ...] = tuple("mea_ra_max_" + s for s in C01_SPEED_METRICS)       # Static:380
C01_RACE_AGGREGATES: tuple[tuple[str, tuple[str, ...]], ...] = (                                  # Static:383-390
    ("mea_ru_nap", ("mea",)), ("mea_ru_nfp", ("mea",)), ("sum_ru_count", ("mea",)),
    ("sum_ru_winner_by_ra_tot_one_inc_fin_win_pool", ("max", "min")),
    ("sum_ru_winner_by_ra_tot_two_inc_fin_win_pool", ("max", "min")),
    ("sum_ru_winner_by_ra_tot_thr_inc_fin_win_pool", ("max", "min")),
    ("sum_ru_winner_by_ra_tot_all_inc_fin_win_pool", ("max", "min")),
    ("sum_ru_winner_by_ra_exc_one_inc_liv_win_pool", ("max", "min")),
)
C01_POSITION_BANDS: tuple[tuple[str, str, float], ...] = (       # Static:477-480, 668-671
    ("highest", "eq", 0.5), ("high", "gt", 0.1), ("low", "lt", -0.1), ("lowest", "eq", -0.5))
C01_INTERFERENCE_KEYS: dict = {"sort": ("ra_csr_raceid", "ru_startingtrap"), "sum": ("ra_csr_raceid",)}   # :1384-1386
C01_INTERFERENCE_KEYS_HARNESS: dict = {"sort": ("ra_csr_raceid", "ru_startingrow", "ru_rowposition"),
                                       "sum": ("ra_csr_raceid", "ru_startingrow")}
C01_INTERFERENCE_NAME: str = \
    "hr_rw30_mea_ru_com_rai_ru_startingtrap_higher_plus_hr_rw30_mea_ru_com_wid_ru_startingtrap_lower"   # Static:1396
C01_NFP_EQ_05_INPUTS: tuple[str, str] = ("hr_rw30_mea_ru_nfp", "hr_rw0_sum_ru_count")                 # Static:490
C01_NEIGHBOUR_VARIABLE: str = "hr_rw30_mea_ru_runnerweight"                                          # Static:494
C01_NEIGHBOUR_KEYS: tuple[str, ...] = ("ra_csr_raceid", "rn_csr_runnerid", "ru_startingtrap")       # Static:1408
C01_DOB_AGGREGATE: str = "hr_rw0_max_ru_runnerdob"                                                   # Static:497
C01_TIME_AGGREGATES: tuple[tuple[str, str], ...] = (                                                 # Static:500-512
    ("hdk_rw120_mea_ra_min_ru_capawaytime", "ru_capawaytime"), ("hdk_rw120_mea_ra_min_ru_caphometime", "ru_caphometime"))
_KY = "_plus_ky_mea_hr_rw30_mea_{s}_minus_ky_mea_{s}"
C01_DAILY_SEEDS: tuple[tuple[str, tuple[str, ...]], ...] = tuple((s, ("cou", "mea")) for s in (   # Static:563-567
    "ru_floorspeed_divby_hdk_rw120_mea_ra_max_ru_floorspeed", "ru_clearspeed_divby_hdk_rw120_mea_ra_max_ru_clearspeed",
    "ru_troublespeed_divby_hdk_rw120_mea_ra_max_ru_troublespeed",
    "ru_capawaytime_divby_hdk_rw120_mea_ra_min_ru_capawaytime",
    "ru_caphometime_divby_hdk_rw120_mea_ra_min_ru_caphometime"))
C01_RACE_SEEDS_2: tuple[tuple[str, tuple[str, ...]], ...] = (("mea_ra_mea_hr_rw30_mea_ru_nfp", ("max", "mea", "min")),)
C01_TRACK_DAY_LABEL: str = "ky"                                  # Static:591 GetVariableLabel([Day, Track], False)
C01_TRACK_DAY_MIN_COUNT: int = 20                                # Static:597-598
C01_KY_COLUMNS: tuple[str, ...] = tuple(s + _KY.format(s=s) for s, _ in C01_DAILY_SEEDS)
C01_RACE_AGGREGATES_3: tuple[tuple[str, tuple[str, ...]], ...] = (                                # Static:641-646
    ("mea_ra_mea_hr_rw30_mea_ra_mea_hr_rw30_mea_ru_nfp", ("mea",)),
    *(("mea_" + c, ("mea",)) for c in C01_KY_COLUMNS))
C01_RANK_NORM_SOURCES: tuple[str, ...] = tuple("hr_rw30_mea_" + c for c in C01_KY_COLUMNS)        # Static:659-663
C01_RANK_NORM_CROSSINGS: tuple[tuple[str, str], ...] = (                                           # Static:666-681
    ("hdk_rw120_mea_ru_winner_by_ru_nap", C01_RANK_NORM_SOURCES[3]),
    ("hdk_rw120_mea_ru_winner_by_ru_nhp", C01_RANK_NORM_SOURCES[4]))
C01_FOURTH_ORDER_PAIRS: tuple[tuple[str, str], ...] = (                                            # Static:721-733
    *((f"hr_rw30_mea_{c}", f"hr_rw30_mea_ra_mea_hr_rw30_mea_{c}") for c in C01_KY_COLUMNS),
    (f"ht_rw120_mea_{C01_KY_COLUMNS[0]}", f"ht_rw120_mea_ra_mea_ht_rw120_mea_{C01_KY_COLUMNS[0]}"))
