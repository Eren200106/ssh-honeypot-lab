"""ФТ-6: Streamlit дашборд.  Іске қосу:  streamlit run dashboard/app.py"""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import config  # noqa: E402
from src.llm_terminal import LLMTerminal  # noqa: E402
from src.parse_logs import read_sessions  # noqa: E402

# СИНТЕТИКАЛЫҚ елдер: IP хэшінен жасалады, нақты геолокация ЕМЕС
COUNTRIES = {"Қазақстан": (48.0, 67.0), "Ресей": (61.5, 90.0), "Қытай": (35.0, 103.0),
             "АҚШ": (39.0, -98.0), "Германия": (51.0, 10.0), "Бразилия": (-10.0, -52.0),
             "Үндістан": (22.0, 79.0), "Нидерланды": (52.2, 5.3), "Вьетнам": (16.0, 107.0),
             "Түркия": (39.0, 35.0)}


def fake_country(ip_anon: str) -> str:
    h = int(hashlib.md5(ip_anon.encode()).hexdigest(), 16)
    return list(COUNTRIES)[h % len(COUNTRIES)]


st.set_page_config(page_title="SSH Honeypot Lab", layout="wide")
st.title("SSH Honeypot · талдау дашборды")

if not config.DB_PATH.exists():
    st.error("Дерек жоқ. Алдымен:  python run_all.py --synthetic 700")
    st.stop()

full = read_sessions()
full["day"] = pd.to_datetime(full.start_time).dt.date

st.sidebar.header("Сүзгілер")
lo, hi = full.day.min(), full.day.max()
rng = st.sidebar.date_input("Кезең", (lo, hi), min_value=lo, max_value=hi)
only_ok = st.sidebar.checkbox("Тек сәтті кіру сессиялары")
sources = sorted(full.data_source.unique())
pick = st.sidebar.multiselect("Дерек көзі", sources, default=sources)
st.sidebar.caption("Сүзгі KPI, күн графигі, логиндер және картаға әсер етеді. "
                   "Кластерлер, ATT&CK және A/B панельдері толық деректен алдын ала есептелген.")

df = full[full.data_source.isin(pick)]
if isinstance(rng, (tuple, list)) and len(rng) == 2:
    df = df[(df.day >= rng[0]) & (df.day <= rng[1])]
if only_ok:
    df = df[df.login_success == 1]

if "synthetic" in full.data_source.unique():
    st.warning("⚠ Деректің бір бөлігі СИНТЕТИКАЛЫҚ (лабораториялық тест). Нақты интернет шабуылы емес.")

ok = df[df.login_success == 1]
c = st.columns(4)
c[0].metric("Сессия барлығы", len(df)); c[1].metric("Кіру сәтті", len(ok))
c[2].metric("Бірегей IP (анонимді)", df.src_ip_anon.nunique()); c[3].metric("Жүктелген файл", int(df.n_downloads.sum()))

l, r = st.columns(2)
with l:
    st.subheader("Сессия саны күн бойынша")
    st.bar_chart(df.groupby("day").size())
with r:
    st.subheader("Топ логин / пароль")
    users = Counter(u for s in df.usernames for u in json.loads(s))
    pwds = Counter(p for s in df.passwords for p in json.loads(s))
    a, b = st.columns(2)
    a.dataframe(pd.DataFrame(users.most_common(8), columns=["логин", "саны"]), hide_index=True)
    b.dataframe(pd.DataFrame(pwds.most_common(8), columns=["пароль", "саны"]), hide_index=True)

st.subheader("Шабуыл көздерінің картасы (СИНТЕТИКАЛЫҚ)")
if len(df):
    cnt = df.src_ip_anon.apply(fake_country).value_counts()
    geo = pd.DataFrame({"country": cnt.index, "sessions": cnt.values})
    geo["lat"] = geo.country.map(lambda x: COUNTRIES[x][0])
    geo["lon"] = geo.country.map(lambda x: COUNTRIES[x][1])
    geo["size"] = geo.sessions * 15000
    st.map(geo, latitude="lat", longitude="lon", size="size")
    st.dataframe(geo[["country", "sessions"]], hide_index=True)
st.caption("⚠ Елдер IP хэшінен жасанды түрде тағайындалған. Лабораториялық IP-лердің нақты геолокациясы жоқ, "
           "сондықтан карта тек дашбордтың жұмысын көрсетеді, нақты шабуыл көздерін емес.")

cl = config.OUT / "clusters.csv"
if cl.exists():
    clusters = pd.read_csv(cl)
    names = json.loads((config.OUT / "cluster_names.json").read_text(encoding="utf-8"))
    st.subheader("Мінез-құлық кластерлері")
    algo = st.radio("Алгоритм", ["kmeans", "hdbscan"], horizontal=True)
    clusters["label"] = clusters[algo].astype(str)
    st.scatter_chart(clusters, x="x", y="y", color="label")
    if algo == "kmeans":
        st.write({f"кластер {k}": v for k, v in names.items()})
    mt = config.OUT / "ml_metrics.json"
    if mt.exists():
        st.json(json.loads(mt.read_text(encoding="utf-8")))
hm = config.OUT / "attack_heatmap.csv"
if hm.exists():
    st.subheader("MITRE ATT&CK × кластер")
    h = pd.read_csv(hm, index_col=0)
    st.dataframe(h.style.background_gradient(cmap="Blues"))
ab = config.OUT / "ab_results.json"
if ab.exists():
    st.subheader("A/B: стандартты Cowrie vs Cowrie+LLM")
    st.json(json.loads(ab.read_text(encoding="utf-8")))
    if (config.OUT / "ab_boxplot.png").exists():
        st.image(str(config.OUT / "ab_boxplot.png"))

st.subheader("LLM-терминал демосы")
if "term" not in st.session_state:
    st.session_state.term = LLMTerminal(); st.session_state.log = []
cmd = st.text_input("Команда (мысалы: psql --version, crontab -l, touch a; ls)")
if cmd:
    out = st.session_state.term.run(cmd)
    st.session_state.log.append(f"root@db-backup-02:~# {cmd}\n{out}")
st.code("\n".join(st.session_state.log[-12:]) or "—")
