"""V3: how the 12 legacy comment flags relate to the run comment, and how much of DBLab a comment lookup covers.

Input: outputs/mapping/comment_flags.parquet (mysql_probe.py: distinct ru_rn_comment x flags with run counts).
Writes outputs/mapping/comment_lut.parquet (majority flag pattern per upper-case comment) and prints:
  - how deterministic the flags are given the comment;
  - a token rule (comma pieces, digits and fractions removed; flags learned from one-token comments; OR over tokens);
  - the share of DBLab race-run comments (upper case) found in the lookup, by year.
"""
import re

import duckdb
import numpy as np
import pandas as pd

OUT = "outputs/mapping/"
cf = pd.read_parquet(OUT + "comment_flags.parquet").dropna(subset=["ru_rn_comment"])
flags = [c for c in cf.columns if c.endswith("flag")]
cf[flags] = cf[flags].fillna(0).astype("int8")
total = cf.groupby("ru_rn_comment").n.sum()
lut = cf.sort_values("n", ascending=False).drop_duplicates("ru_rn_comment").set_index("ru_rn_comment")
print(f"comments {len(lut):,}, runs {total.sum():,}; runs agreeing with their comment's majority pattern "
      f"{lut.n.sum() / total.sum():.5f}")
lut["n"] = total
lut[flags + ["n"]].to_parquet(OUT + "comment_lut.parquet")

# token rule
tok = (lut.index.to_series().str.split(",").explode().str.replace(r"\d+/\d+|\d+", "", regex=True).str.strip())
tok = tok[tok != ""]
pairs = pd.DataFrame({"comment": tok.index, "tok": tok.values}).drop_duplicates()
ntok = pairs.groupby("comment").size()
single = pairs[pairs.comment.isin(ntok[ntok == 1].index)].join(lut[flags + ["n"]], on="comment")
tt = single.groupby("tok").apply(lambda g: pd.Series(np.average(g[flags], axis=0, weights=g.n), index=flags),
                                 include_groups=False) >= 0.5
known = pairs.tok.isin(tt.index)
allknown = known.groupby(pairs.comment).all()
p = pairs[known].join(tt, on="tok").groupby("comment")[flags].any()
sub = lut.loc[allknown[allknown].index]
print(f"token rule: {len(tt):,} tokens learned; runs whose every token is known {sub.n.sum() / lut.n.sum():.4f}")
for f in flags:
    acc = np.average(p.loc[sub.index, f].to_numpy() == (sub[f] == 1).to_numpy(), weights=sub.n)
    print(f"  {f:30s} accuracy {acc:.5f}")

con = duckdb.connect(r"E:/Claude/RacingLab/DBLab/data/gbgb.duckdb", read_only=True)
d = con.execute("""SELECT upper(comment_raw) AS c, year(race_date) AS y, count(*) AS n FROM model.run
                   WHERE race_kind = 'race' AND status IN ('ran', 'dnf', 'disqualified') GROUP BY ALL""").df()
con.close()
d["hit"] = d.c.isin(lut.index)
w = d[d.c.notna()]
print(f"DBLab race runs with a comment {w.n.sum():,} (none: {d[d.c.isna()].n.sum():,}); in lookup "
      f"{w[w.hit].n.sum() / w.n.sum():.4f}")
print("by year:", {int(y): round(g[g.hit].n.sum() / g.n.sum(), 4) for y, g in w.groupby("y")})

# Gate V3a option 2(a): publish the lookup and the token table under the DBLab-style names (docs/MAPPING.md)
NAMES = {f: "cmt_" + f[len("ru_"):-len("flag")] for f in flags}
look = lut[flags].rename(columns=NAMES).astype("int8")
look.index.name = "comment"
look.reset_index().to_parquet("mapping/comment_flags.parquet", index=False, compression="zstd")
tokens = tt.rename(columns=NAMES).astype("int8")
tokens.index.name = "token"
with open("mapping/comment_tokens.csv", "w", encoding="utf-8", newline="") as fh:
    tokens.reset_index().to_csv(fh, index=False, lineterminator="\n")
print(f"mapping/comment_flags.parquet: {len(look):,} comments; mapping/comment_tokens.csv: {len(tokens):,} tokens")
