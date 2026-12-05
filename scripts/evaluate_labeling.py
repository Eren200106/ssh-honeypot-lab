"""Қолмен белгілеу мен авторазметканы салыстырады: precision, recall, F1, Cohen's kappa.
Екінші белгілеуші болса, `manual_techniques_2` бағанын қосыңыз -> annotator kappa да есептеледі."""
import json
import re
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import cohen_kappa_score

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import config  # noqa: E402


def sets(col):
    return col.fillna("").apply(lambda s: {x.strip().upper() for x in re.split(r"[;,\s]+", str(s)) if x.strip()})


xl = config.OUT / "labeling_sheet.xlsx"
sheet = pd.read_excel(xl) if xl.exists() else pd.read_csv(config.OUT / "labeling_sheet.csv", sep=None, engine="python", encoding="utf-8-sig")
auto = pd.read_csv(config.OUT / "techniques.csv")
m = sheet.merge(auto, on="session_id", how="left")
m = m[m["manual_techniques"].notna()]
if m.empty:
    raise SystemExit("manual_techniques бағаны бос. Алдымен қолмен толтырыңыз.")
man, aut = sets(m["manual_techniques"]), sets(m["techniques"])
tp = sum(len(x & y) for x, y in zip(man, aut))
fp = sum(len(y - x) for x, y in zip(man, aut))
fn = sum(len(x - y) for x, y in zip(man, aut))
prec = tp / (tp + fp) if tp + fp else 0.0
rec = tp / (tp + fn) if tp + fn else 0.0
f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
universe = sorted(set().union(*man, *aut))
flat = lambda S: [int(t in s) for s in S for t in universe]  # noqa: E731
res = {"n_sessions": int(len(m)), "precision": prec, "recall": rec, "f1": f1,
       "kappa_manual_vs_auto": float(cohen_kappa_score(flat(man), flat(aut)))}
if "manual_techniques_2" in m.columns and m["manual_techniques_2"].notna().any():
    man2 = sets(m["manual_techniques_2"])
    uni2 = sorted(set().union(*man, *man2))
    f2 = lambda S: [int(t in s) for s in S for t in uni2]  # noqa: E731
    res["kappa_annotator1_vs_annotator2"] = float(cohen_kappa_score(f2(man), f2(man2)))
(config.OUT / "labeling_eval.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
print(json.dumps(res, indent=2))
