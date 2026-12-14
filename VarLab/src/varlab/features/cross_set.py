"""Crosses and half-lives chosen by varlab.features.lattice on 2026-12-14, selection years 2017-2019.
Stage 1 checks: support share >= 0.1, median count >= 1.0, variation ratio >= 0.005, added value >= 0.0003 nats / race net; ceiling depth 4.
"""
CONTEXT_ALL = True     # pure context crosses: all built (FEATURE_FRAMEWORK 2a point 3)
NODES = (
    "rnr",   # depth 1, added +0.04712
    "rnr_dst",   # depth 2, added +0.00220
    "rnr_grd",   # depth 2, added +0.00435
    "rnr_trk",   # depth 2, added +0.00146
    "rnr_trp",   # depth 2, added +0.00087
    "rnr_dst_grd",   # depth 3, added +0.00044
    "rnr_dst_trp",   # depth 3, added +0.00061
    "rnr_grd_trp",   # depth 3, added +0.00075
    "rnr_trk_dst",   # depth 3, added +0.00040
    "rnr_trk_grd",   # depth 3, added +0.00031
    "rnr_trk_trp",   # depth 3, added +0.00038
    "rnr_trk_dst_grd",   # depth 4, added +0.00077
    "rnr_trk_dst_trp",   # depth 4, added +0.00060
    "trn",   # depth 1, added +0.00354
    "trn_trk",   # depth 2, added +0.00048
    "own",   # depth 1, added +0.00150
    "sir",   # depth 1, added +0.00138
    "dam",   # depth 1, added +0.00151
)

# (node, measure) -> chosen decays
DECAYS = {
    ("dam", "early_rel"): ('hl60d',),
    ("dam", "speed_par"): ('hl120d',),
    ("dam", "nfp"): ('hl120d',),
    ("dam", "time_rel"): ('hl120d',),
    ("dam", "win"): ('hl365d',),
    ("own", "early_rel"): ('all',),
    ("own", "speed_par"): ('hl120d',),
    ("own", "nfp"): ('hl365d',),
    ("own", "time_rel"): ('hl365d',),
    ("own", "win"): ('hl365d',),
    ("rnr", "early_rel"): ('hl730d',),
    ("rnr", "speed_par"): ('hl2r', 'hl4r'),
    ("rnr", "nfp"): ('hl365d', 'hl8r'),
    ("rnr", "time_rel"): ('hl730d', 'hl8r'),
    ("rnr", "win"): ('hl120d', 'all'),
    ("rnr_dst", "early_rel"): ('all',),
    ("rnr_dst", "speed_par"): ('hl2r', 'hl8r'),
    ("rnr_dst", "nfp"): ('hl365d',),
    ("rnr_dst", "time_rel"): ('hl8r',),
    ("rnr_dst", "win"): ('hl120d', 'all'),
    ("rnr_dst_grd", "early_rel"): ('all',),
    ("rnr_dst_grd", "speed_par"): ('hl60d', 'hl2r'),
    ("rnr_dst_grd", "nfp"): ('hl4r',),
    ("rnr_dst_grd", "time_rel"): ('hl4r',),
    ("rnr_dst_grd", "win"): ('all', 'hl8r'),
    ("rnr_dst_trp", "early_rel"): ('all',),
    ("rnr_dst_trp", "speed_par"): ('hl60d', 'hl2r'),
    ("rnr_dst_trp", "nfp"): ('hl365d', 'hl2r'),
    ("rnr_dst_trp", "time_rel"): ('hl2r', 'hl8r'),
    ("rnr_dst_trp", "win"): ('all', 'hl8r'),
    ("rnr_grd", "early_rel"): ('hl8r',),
    ("rnr_grd", "speed_par"): ('hl60d', 'hl2r'),
    ("rnr_grd", "nfp"): ('hl120d', 'hl2r'),
    ("rnr_grd", "time_rel"): ('hl120d', 'hl2r'),
    ("rnr_grd", "win"): ('hl730d', 'hl8r'),
    ("rnr_grd_trp", "early_rel"): ('hl365d',),
    ("rnr_grd_trp", "speed_par"): ('hl60d', 'hl2r'),
    ("rnr_grd_trp", "nfp"): ('hl60d', 'hl2r'),
    ("rnr_grd_trp", "time_rel"): ('hl60d', 'hl2r'),
    ("rnr_grd_trp", "win"): ('hl730d', 'hl8r'),
    ("rnr_trk", "early_rel"): ('all',),
    ("rnr_trk", "speed_par"): ('hl2r', 'hl4r'),
    ("rnr_trk", "nfp"): ('hl365d',),
    ("rnr_trk", "time_rel"): ('hl730d', 'hl8r'),
    ("rnr_trk", "win"): ('hl120d', 'all'),
    ("rnr_trk_dst", "early_rel"): ('all',),
    ("rnr_trk_dst", "speed_par"): ('hl2r', 'hl8r'),
    ("rnr_trk_dst", "nfp"): ('hl2r', 'hl8r'),
    ("rnr_trk_dst", "time_rel"): ('hl4r',),
    ("rnr_trk_dst", "win"): ('hl120d', 'all'),
    ("rnr_trk_dst_grd", "early_rel"): ('hl730d',),
    ("rnr_trk_dst_grd", "speed_par"): ('hl60d', 'hl2r'),
    ("rnr_trk_dst_grd", "nfp"): ('hl4r',),
    ("rnr_trk_dst_grd", "time_rel"): ('hl4r',),
    ("rnr_trk_dst_grd", "win"): ('all', 'hl8r'),
    ("rnr_trk_dst_trp", "early_rel"): ('all',),
    ("rnr_trk_dst_trp", "speed_par"): ('hl60d', 'hl2r'),
    ("rnr_trk_dst_trp", "nfp"): ('hl2r', 'hl8r'),
    ("rnr_trk_dst_trp", "time_rel"): ('hl120d', 'hl2r'),
    ("rnr_trk_dst_trp", "win"): ('all', 'hl8r'),
    ("rnr_trk_grd", "early_rel"): ('hl730d',),
    ("rnr_trk_grd", "speed_par"): ('hl120d', 'hl2r'),
    ("rnr_trk_grd", "nfp"): ('hl4r',),
    ("rnr_trk_grd", "time_rel"): ('hl4r',),
    ("rnr_trk_grd", "win"): ('all', 'hl8r'),
    ("rnr_trk_trp", "early_rel"): ('all',),
    ("rnr_trk_trp", "speed_par"): ('hl120d', 'hl2r'),
    ("rnr_trk_trp", "nfp"): ('hl4r',),
    ("rnr_trk_trp", "time_rel"): ('hl2r', 'hl8r'),
    ("rnr_trk_trp", "win"): ('all', 'hl8r'),
    ("rnr_trp", "early_rel"): ('hl8r',),
    ("rnr_trp", "speed_par"): ('hl120d', 'hl2r'),
    ("rnr_trp", "nfp"): ('hl4r',),
    ("rnr_trp", "time_rel"): ('hl2r', 'hl8r'),
    ("rnr_trp", "win"): ('all', 'hl8r'),
    ("sir", "early_rel"): ('hl14d',),
    ("sir", "speed_par"): ('hl14d',),
    ("sir", "nfp"): ('hl120d',),
    ("sir", "time_rel"): ('hl120d',),
    ("sir", "win"): ('hl120d',),
    ("trn", "early_rel"): ('all',),
    ("trn", "speed_par"): ('hl120d',),
    ("trn", "nfp"): ('hl365d',),
    ("trn", "time_rel"): ('hl365d',),
    ("trn", "win"): ('hl365d',),
    ("trn_trk", "early_rel"): ('all',),
    ("trn_trk", "speed_par"): ('hl120d',),
    ("trn_trk", "nfp"): ('hl730d',),
    ("trn_trk", "time_rel"): ('hl730d',),
    ("trn_trk", "win"): ('hl730d',),
}
