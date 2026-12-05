"""ФТ-3: белгілер (TF-IDF + сандық), кластерлеу (K-Means, HDBSCAN), метрикалар, 2D карта."""
import argparse
import json

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack
from sklearn.cluster import HDBSCAN, KMeans
from sklearn.decomposition import PCA, TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import adjusted_rand_score, davies_bouldin_score, silhouette_score
from sklearn.preprocessing import Normalizer, StandardScaler

from . import config
from .parse_logs import read_sessions


def numeric_features(df):
    cmds = df["commands_raw"].apply(json.loads)
    X = pd.DataFrame({
        "n_commands": df["n_commands"], "duration": df["duration"],
        "n_failed": df["n_failed"], "n_success": df["n_success"],
        "n_unique": cmds.apply(lambda c: len(set(c))), "n_downloads": df["n_downloads"],
    })
    return StandardScaler().fit_transform(np.log1p(X.values))


def build_features(df, use_embeddings=False):
    text = df["commands_norm"].str.replace("\n", " ; ")
    vec = TfidfVectorizer(lowercase=True, token_pattern=r"<[a-z]+>|[\w./\-]+", ngram_range=(1, 2),
                          min_df=2, sublinear_tf=True)
    tfidf = vec.fit_transform(text)
    parts = [tfidf, csr_matrix(numeric_features(df))]
    if use_embeddings:
        try:
            from sentence_transformers import SentenceTransformer
            emb = SentenceTransformer("all-MiniLM-L6-v2").encode(text.tolist(), show_progress_bar=False)
            parts.append(csr_matrix(emb))
        except Exception as e:
            print("[ml] эмбеддинг қолжетімсіз, TF-IDF ғана:", e)
    X = hstack(parts).tocsr()
    k = min(30, X.shape[1] - 1, X.shape[0] - 1)
    Z = Normalizer().fit_transform(TruncatedSVD(k, random_state=config.SEED).fit_transform(X))
    return Z, vec, tfidf


def eval_labels(Z, labels):
    mask = labels != -1
    out = {"n_clusters": int(len(set(labels[mask]))), "noise": float((~mask).mean())}
    if out["n_clusters"] >= 2 and mask.sum() > out["n_clusters"]:
        out["silhouette"] = float(silhouette_score(Z[mask], labels[mask]))
        out["davies_bouldin"] = float(davies_bouldin_score(Z[mask], labels[mask]))
    return out


def project_2d(Z):
    try:
        import umap
        return umap.UMAP(n_components=2, random_state=config.SEED).fit_transform(Z), "UMAP"
    except Exception:
        return PCA(2, random_state=config.SEED).fit_transform(Z), "PCA (umap-learn орнатылмаған)"


def cluster_names(tfidf, vec, labels, top=3):
    terms = np.array(vec.get_feature_names_out())
    names = {}
    for c in sorted(set(labels)):
        if c == -1:
            continue
        m = np.asarray(tfidf[labels == c].mean(axis=0)).ravel()
        names[int(c)] = ", ".join(terms[m.argsort()[::-1][:top]]) or "(командасыз)"
    return names


def run(df, use_embeddings=False):
    config.ensure_dirs()
    df = df[df["login_success"] == 1].reset_index(drop=True)
    Z, vec, tfidf = build_features(df, use_embeddings)
    best = None
    for k in range(2, 11):
        lab = KMeans(k, n_init=10, random_state=config.SEED).fit_predict(Z)
        s = silhouette_score(Z, lab)
        if best is None or s > best[0]:
            best = (s, k, lab)
    km = best[2]
    hd = HDBSCAN(min_cluster_size=max(8, len(df) // 40), copy=True).fit_predict(Z)
    metrics = {"n_sessions": int(len(df)), "kmeans": {"k": best[1], **eval_labels(Z, km)},
               "hdbscan": eval_labels(Z, hd)}
    if df["archetype"].notna().any():  # тек синтетикалық деректе ground truth бар
        a = df["archetype"].fillna("?")
        metrics["kmeans"]["ARI_vs_synthetic_truth"] = float(adjusted_rand_score(a, km))
        metrics["hdbscan"]["ARI_vs_synthetic_truth"] = float(adjusted_rand_score(a, hd))
    xy, method = project_2d(Z)
    metrics["projection"] = method
    names = cluster_names(tfidf, vec, km)
    res = pd.DataFrame({"session_id": df["session_id"], "kmeans": km, "hdbscan": hd,
                        "x": xy[:, 0], "y": xy[:, 1]})
    res.to_csv(config.OUT / "clusters.csv", index=False)
    (config.OUT / "cluster_names.json").write_text(json.dumps(names, ensure_ascii=False, indent=2), encoding="utf-8")
    (config.OUT / "ml_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axs = plt.subplots(1, 2, figsize=(11, 4.5))
        for ax, lab, t in ((axs[0], km, f"K-Means (k={best[1]})"), (axs[1], hd, "HDBSCAN (-1 = шу)")):
            ax.scatter(res.x, res.y, c=lab, cmap="tab10", s=10); ax.set_title(f"{t}, {method}")
        fig.tight_layout(); fig.savefig(config.OUT / "clusters.png", dpi=130); plt.close(fig)
    except Exception as e:
        print("[ml] png жасалмады:", e)
    print("[ml]", json.dumps(metrics, ensure_ascii=False))
    return res, names, metrics


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--embeddings", action="store_true")
    run(read_sessions(), ap.parse_args().embeddings)


if __name__ == "__main__":
    main()
