"""ФТ-4: команда -> MITRE ATT&CK техникасы (ережелер сөздігі, 20 техника).
Ережеде жоқ командалар үшін LLM (Ollama) қосымша белгілеу — LLM_BACKEND=ollama болса ғана."""
import json
import os
import re
import urllib.request

import pandas as pd

from . import config

# (ID, атауы, ережелер)
RULES = [
    ("T1082", "System Information Discovery", r"\buname\b|/proc/cpuinfo|\blscpu\b|\bfree\b|/etc/os-release|/proc/version|\bnproc\b|\bhostname\b|lsb_release"),
    ("T1033", "System Owner/User Discovery", r"\bwhoami\b|^id\b|^w$|^who\b|^last\b"),
    ("T1083", "File and Directory Discovery", r"^ls\b|^find\b|^pwd\b|\bdf\b"),
    ("T1057", "Process Discovery", r"^ps\b|^top\b"),
    ("T1016", "System Network Configuration Discovery", r"\bifconfig\b|\bip a\b|\bip addr\b|/etc/resolv"),
    ("T1049", "System Network Connections Discovery", r"\bnetstat\b|^ss\b"),
    ("T1003.008", "OS Credential Dumping: /etc/passwd, /etc/shadow", r"/etc/passwd|/etc/shadow"),
    ("T1105", "Ingress Tool Transfer", r"\bwget\b|\bcurl\b|\btftp\b|\bscp\b|\bftpget\b"),
    ("T1059.004", "Unix Shell", r"^sh\b|^bash\b|^shell\b|busybox|^enable\b|^system\b"),
    ("T1222.002", "File and Directory Permissions Modification", r"\bchmod\b|\bchattr\b|\bchown\b"),
    ("T1053.003", "Scheduled Task: Cron", r"\bcrontab\b|/etc/cron"),
    ("T1098.004", "Account Manipulation: SSH Authorized Keys", r"authorized_keys|<KEY>|ssh-rsa"),
    ("T1496", "Resource Hijacking", r"xmrig|minerd|cpuminer|stratum\+tcp"),
    ("T1070.004", "Indicator Removal: File Deletion", r"\brm\s+-[a-z]*r|\brm\b.*\.sh"),
    ("T1070.003", "Indicator Removal: Clear Command History", r"history\s+-c|unset HISTFILE"),
    ("T1562.001", "Impair Defenses: Disable or Modify Tools", r"\bpkill\b|\bkillall\b|iptables\s+-F|ufw\s+disable|setenforce"),
    ("T1136.001", "Create Account: Local Account", r"\buseradd\b|\badduser\b|\bchpasswd\b|\bpasswd\b"),
    ("T1543.002", "Create or Modify System Process: Systemd Service", r"systemctl\s+(enable|start)|/etc/systemd"),
    ("T1027", "Obfuscated Files or Information", r"base64\s+-d|\\x[0-9a-fA-F]{2}"),
    ("T1057b", "Process Discovery (env/uptime)", r"\buptime\b|^env$"),
]
NAMES = {i: n for i, n, _ in RULES}
NAMES["T1110"] = "Brute Force"
NAMES["T1078"] = "Valid Accounts"
COMPILED = [(i, re.compile(p)) for i, _, p in RULES]


def map_command(cmd: str):
    """Бір команда үшін техника ID жиыны (қолдан ерекше сөздікті қолданады)."""
    found = set()
    for sub in re.split(r"\s*(?:;|&&|\|\|)\s*", cmd.strip()):
        for tid, rx in COMPILED:
            if rx.search(sub) or rx.search(cmd):
                found.add("T1057" if tid == "T1057b" else tid)
    return found


def llm_label(cmd: str):
    """Ережеде жоқ команда: Ollama арқылы техника ID сұрау. Болмаса None."""
    if os.environ.get("LLM_BACKEND", "mock") != "ollama":
        return None
    url = os.environ.get("OLLAMA_URL", "http://localhost:11434") + "/api/generate"
    body = json.dumps({"model": os.environ.get("OLLAMA_MODEL", "llama3.2:1b"), "stream": False,
                       "prompt": "Return ONLY one MITRE ATT&CK Enterprise technique ID (like T1082) "
                                 f"for this Linux shell command, or NONE:\n{cmd}"}).encode()
    try:
        req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            txt = json.loads(r.read())["response"]
        m = re.search(r"T\d{4}(?:\.\d{3})?", txt)
        return m.group(0) if m else None
    except Exception:
        return None


def map_session(row):
    techs = set()
    if row["n_failed"] >= 5:
        techs.add("T1110")
    if row["login_success"]:
        techs.add("T1078")
    uncovered = []
    for c in json.loads(row["commands_raw"]):
        t = map_command(c)
        if not t:
            lt = llm_label(c)
            if lt:
                t = {lt}
            else:
                uncovered.append(c)
        techs |= t
    return sorted(techs), uncovered


def run(df: pd.DataFrame, clusters: pd.DataFrame | None = None):
    config.ensure_dirs()
    rows, total_cmds, unc_cmds = [], 0, 0
    for _, r in df.iterrows():
        t, u = map_session(r)
        total_cmds += r["n_commands"]
        unc_cmds += len(u)
        rows.append({"session_id": r["session_id"], "techniques": ";".join(t)})
    tech = pd.DataFrame(rows)
    tech.to_csv(config.OUT / "techniques.csv", index=False)
    cov = 1 - unc_cmds / total_cmds if total_cmds else 1.0
    print(f"[attack] сессия: {len(tech)}, команда ережемен қамтылуы: {cov:.1%}")
    if clusters is not None:
        m = clusters.merge(tech, on="session_id")
        recs = [(r["kmeans"], t) for _, r in m.iterrows() for t in r["techniques"].split(";") if t]
        hm = pd.DataFrame(recs, columns=["cluster", "technique"]).value_counts().unstack(fill_value=0)
        hm.to_csv(config.OUT / "attack_heatmap.csv")
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(max(7, 0.5 * hm.shape[1]), 4))
            im = ax.imshow(hm.values, aspect="auto", cmap="Blues")
            ax.set_xticks(range(hm.shape[1])); ax.set_xticklabels(hm.columns, rotation=75, fontsize=8)
            ax.set_yticks(range(hm.shape[0])); ax.set_yticklabels([f"cluster {i}" for i in hm.index])
            fig.colorbar(im); ax.set_title("ATT&CK техникалары × кластерлер"); fig.tight_layout()
            fig.savefig(config.OUT / "attack_heatmap.png", dpi=130); plt.close(fig)
        except Exception as e:
            print("[attack] heatmap png жасалмады:", e)
    return tech, cov


if __name__ == "__main__":
    from .parse_logs import read_sessions
    run(read_sessions()[lambda d: d.login_success == 1])
