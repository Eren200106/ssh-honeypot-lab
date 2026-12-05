"""Қолмен белгілеу үшін кездейсоқ сессиялар таңдайды (авторазметка жасырылған, blind).
Нәтиже: outputs/labeling_sheet.xlsx  (Excel-де тікелей ашылады, бағандарға бөлудің қажеті жоқ).
`manual_techniques` бағанына ID-лерді жазыңыз (мысалы: T1082, T1105)."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import config  # noqa: E402
from src.attack_mapping import NAMES  # noqa: E402
from src.parse_logs import read_sessions  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=50)
a = ap.parse_args()
df = read_sessions()
df = df[df.login_success == 1]
df = df.sample(n=min(a.n, len(df)), random_state=config.SEED)
sheet = df[["session_id"]].copy()
sheet["n_failed_logins"] = df["n_failed"].values
# ';' белгісін көрсету үшін ауыстырамыз, Excel-де ыңғайсыздық тудырмауы үшін
sheet["commands"] = [" || ".join(json.loads(c)).replace(";", " § ") for c in df["commands_raw"]]
sheet["manual_techniques"] = ""
config.ensure_dirs()
try:
    sheet.to_excel(config.OUT / "labeling_sheet.xlsx", index=False)
    from openpyxl import load_workbook
    wb = load_workbook(config.OUT / "labeling_sheet.xlsx"); ws = wb.active
    for col, w in zip("ABCD", (14, 10, 110, 24)):
        ws.column_dimensions[col].width = w
    wb.save(config.OUT / "labeling_sheet.xlsx")
    print(f"{len(sheet)} сессия -> outputs/labeling_sheet.xlsx")
except ImportError:
    sheet.to_csv(config.OUT / "labeling_sheet.csv", index=False, encoding="utf-8-sig")
    print("openpyxl жоқ: pip install openpyxl жасаңыз. Әзірге CSV жасалды.")
(config.OUT / "technique_reference.json").write_text(json.dumps(NAMES, indent=2), encoding="utf-8")
print("техника тізімі: outputs/technique_reference.json  (§ белгісі = командадағы ';')")
