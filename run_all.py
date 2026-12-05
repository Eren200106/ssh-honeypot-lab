"""Бар конвейерді бір командамен іске қосады.
  python run_all.py --synthetic 700     # синтетикалық лог жасап, барлығын орындау
  python run_all.py                     # data/raw/*.json (нақты Cowrie логы) бойынша
"""
import argparse

from src import ab_test, attack_mapping, config, features_cluster, generate_synthetic, parse_logs
import json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", type=int, default=0, help="синтетикалық сессия саны")
    ap.add_argument("--llm-effect", type=float, default=0.0)
    ap.add_argument("--embeddings", action="store_true")
    a = ap.parse_args()
    config.ensure_dirs()
    if a.synthetic:
        out = config.DATA_RAW / "SYNTHETIC_cowrie.json"
        with open(out, "w", encoding="utf-8") as f:
            for e in generate_synthetic.generate(a.synthetic, 14, a.llm_effect):
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        print(f"[synthetic] -> {out}")
    parse_logs.main()
    df = parse_logs.read_sessions()
    ok = df[df.login_success == 1]
    clusters, _, _ = features_cluster.run(df, a.embeddings)
    attack_mapping.run(ok, clusters)
    ab_test.run(df)
    print("\nДайын. Дашборд:  streamlit run dashboard/app.py")


if __name__ == "__main__":
    main()
