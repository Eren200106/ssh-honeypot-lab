"""ФТ-2: Cowrie JSON-логтарды сессияларға жинап, SQLite-қа жазу (инкрементті)."""
import glob
import hashlib
import json
import sqlite3
from collections import defaultdict
from datetime import datetime

import pandas as pd

from . import config
from .normalize import normalize_command


def anon_ip(ip: str) -> str:
    h = hashlib.sha256((config.ANON_SALT + ip).encode()).hexdigest()[:8]
    return f"ip_{h}"


def parse_ts(s):
    return datetime.strptime(s.replace("Z", ""), "%Y-%m-%dT%H:%M:%S.%f")


def read_events(paths):
    for p in paths:
        with open(p, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line), p
                except json.JSONDecodeError:
                    continue  # жартылай жазылған жол


def build_sessions(paths):
    S = defaultdict(lambda: {"cmds": [], "users": [], "pwds": [], "n_failed": 0, "n_success": 0,
                             "downloads": [], "start": None, "end": None, "duration": None,
                             "ab_group": None, "archetype": None, "src": None, "synthetic": False})
    for e, path in read_events(paths):
        sid = e.get("session")
        if not sid:
            continue
        s = S[sid]
        eid = e.get("eventid", "")
        try:
            t = parse_ts(e["timestamp"])
        except Exception:
            t = None
        if t:
            s["start"] = min(s["start"], t) if s["start"] else t
            s["end"] = max(s["end"], t) if s["end"] else t
        if eid == "cowrie.session.connect":
            s["src"] = e.get("src_ip")
            s["ab_group"] = e.get("ab_group")
            s["archetype"] = e.get("archetype")
            s["synthetic"] = bool(e.get("synthetic", False))
        elif eid == "cowrie.login.failed":
            s["n_failed"] += 1
            s["users"].append(e.get("username", "")); s["pwds"].append(e.get("password", ""))
        elif eid == "cowrie.login.success":
            s["n_success"] += 1
            s["users"].append(e.get("username", "")); s["pwds"].append(e.get("password", ""))
        elif eid == "cowrie.command.input":
            s["cmds"].append(e.get("input", ""))
        elif eid == "cowrie.session.file_download":
            s["downloads"].append(e.get("shasum") or e.get("url", ""))
        elif eid == "cowrie.session.closed":
            s["duration"] = e.get("duration")
    rows = []
    for sid, s in S.items():
        if s["start"] is None:
            continue
        dur = s["duration"] if s["duration"] is not None else (s["end"] - s["start"]).total_seconds()
        norm = [normalize_command(c) for c in s["cmds"]]
        rows.append({
            "session_id": sid,
            "start_time": s["start"].isoformat(),
            "ab_group": s["ab_group"],
            "src_ip_anon": anon_ip(s["src"] or ""),
            "n_failed": s["n_failed"], "n_success": s["n_success"],
            "login_success": int(s["n_success"] > 0),
            "usernames": json.dumps(s["users"]), "passwords": json.dumps(s["pwds"]),
            "n_commands": len(s["cmds"]),
            "commands_raw": json.dumps(s["cmds"], ensure_ascii=False),
            "commands_norm": "\n".join(norm),
            "n_downloads": len(s["downloads"]),
            "duration": float(dur),
            "data_source": "synthetic" if s["synthetic"] else "cowrie",
            "archetype": s["archetype"],
        })
    return pd.DataFrame(rows)


def load_db(df):
    config.ensure_dirs()
    con = sqlite3.connect(config.DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS sessions (
        session_id TEXT PRIMARY KEY, start_time TEXT, ab_group TEXT, src_ip_anon TEXT,
        n_failed INT, n_success INT, login_success INT, usernames TEXT, passwords TEXT,
        n_commands INT, commands_raw TEXT, commands_norm TEXT, n_downloads INT,
        duration REAL, data_source TEXT, archetype TEXT)""")
    have = {r[0] for r in con.execute("SELECT session_id FROM sessions")}
    new = df[~df["session_id"].isin(have)]
    if len(new):
        new.to_sql("sessions", con, if_exists="append", index=False)
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    ok = con.execute("SELECT COUNT(*) FROM sessions WHERE login_success=1").fetchone()[0]
    con.close()
    return len(new), total, ok


def read_sessions():
    con = sqlite3.connect(config.DB_PATH)
    df = pd.read_sql("SELECT * FROM sessions", con)
    con.close()
    return df


def main():
    paths = sorted(glob.glob(str(config.DATA_RAW / "*.json")))
    if not paths:
        raise SystemExit("data/raw/ ішінде *.json жоқ. Алдымен генератор немесе Cowrie логын қойыңыз.")
    df = build_sessions(paths)
    added, total, ok = load_db(df)
    print(f"[parse] файл: {len(paths)}, жаңа сессия: {added}, барлығы: {total}, кіру сәтті: {ok}")


if __name__ == "__main__":
    main()
