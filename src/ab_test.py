"""ФТ-5: A/B талдау. A = стандартты Cowrie, B = Cowrie + LLM. Mann–Whitney U, alpha = 0.05."""
import json
import re

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, mannwhitneyu

from . import config

CHECK = re.compile(r"^(echo\b|uname\b|whoami\b|cat /proc/version)")


def aborted_after_check(row):
    cmds = json.loads(row["commands_raw"])
    return int(0 < len(cmds) <= 2 and all(CHECK.match(c.strip()) for c in cmds))


def run(df):
    config.ensure_dirs()
    d = df[(df["login_success"] == 1) & df["ab_group"].isin(["A", "B"])].copy()
    if d.empty:
        print("[ab] ab_group бар сессия жоқ (нақты Cowrie логында ол өрісті өзіңіз қосуыңыз керек).")
        return None
    d["aborted_check"] = d.apply(aborted_after_check, axis=1)
    A, B = d[d.ab_group == "A"], d[d.ab_group == "B"]
    res = {"n_A": int(len(A)), "n_B": int(len(B)), "alpha": 0.05, "metrics": {}}
    for m in ("duration", "n_commands"):
        U, p = mannwhitneyu(A[m], B[m], alternative="two-sided")
        r = 2 * U / (len(A) * len(B)) - 1  # rank-biserial (A-ның B-дан үлкендігі)
        res["metrics"][m] = {"median_A": float(A[m].median()), "median_B": float(B[m].median()),
                             "U": float(U), "p": float(p), "rank_biserial": float(r),
                             "significant": bool(p < 0.05)}
    a1, b1 = int(A.aborted_check.sum()), int(B.aborted_check.sum())
    _, p = fisher_exact([[a1, len(A) - a1], [b1, len(B) - b1]])
    res["metrics"]["aborted_after_check"] = {"share_A": a1 / len(A), "share_B": b1 / len(B),
                                              "p_fisher": float(p), "significant": bool(p < 0.05)}
    res["note"] = ("Егер деректер SYNTHETIC болса, бұл нәтиже симуляция; "
                   "нақты эксперимент ретінде көрсетуге болмайды.")
    (config.OUT / "ab_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(9, 4))
        for a, m in zip(ax, ("duration", "n_commands")):
            a.boxplot([A[m], B[m]], tick_labels=["A: Cowrie", "B: Cowrie+LLM"]); a.set_title(m)
        fig.tight_layout(); fig.savefig(config.OUT / "ab_boxplot.png", dpi=130); plt.close(fig)
    except Exception as e:
        print("[ab] png жасалмады:", e)
    print("[ab]", json.dumps(res["metrics"], ensure_ascii=False))
    return res


if __name__ == "__main__":
    from .parse_logs import read_sessions
    run(read_sessions())
