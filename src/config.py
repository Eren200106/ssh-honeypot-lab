"""Жалпы баптаулар. Барлық жолдар жоба түбіріне қатысты."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = ROOT / "data" / "raw"
DATA_PROC = ROOT / "data" / "processed"
OUT = ROOT / "outputs"
DB_PATH = DATA_PROC / "sessions.db"
SEED = 42  # барлық кездейсоқтық осыдан -> нәтиже қайталанады


def load_env():
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def ensure_dirs():
    for p in (DATA_RAW, DATA_PROC, OUT):
        p.mkdir(parents=True, exist_ok=True)


load_env()
ANON_SALT = os.environ.get("ANON_SALT", "change-me")
