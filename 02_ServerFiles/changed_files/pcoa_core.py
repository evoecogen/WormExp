import os
import math
from collections import Counter
from itertools import combinations

import numpy as np
import pandas as pd
import networkx as nx
import plotly.express as px
import plotly.graph_objects as go
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics import silhouette_score

from scipy.cluster.hierarchy import linkage, leaves_list, dendrogram
from scipy.spatial.distance import pdist
import matplotlib.pyplot as plt
from matplotlib import gridspec
from matplotlib.colors import Normalize


# -----------------------------
# Helpers
# -----------------------------
def after_colon(s: str) -> str:
    s = "" if s is None else str(s)
    return s.split(":", 1)[1] if ":" in s else s


def _find_column(df, candidates, default=None):
    cols_normalized = {c.strip().lower(): c for c in df.columns}
    for cand in candidates:
        if cand is None:
            continue
        key = cand.strip().lower()
        if key in cols_normalized:
            return cols_normalized[key]
    return default


def _ensure_column(df, col_name, candidates, fill_value=""):
    found = _find_column(df, candidates, default=None)
    if found is not None:
        return found
    df[col_name] = fill_value
    return col_name


def _parse_set_cell(cell):
    if not isinstance(cell, str):
        cell = str(cell) if pd.notna(cell) else ""
    parts = [p.strip() for p in cell.split(";") if p and p.strip()]
    return set(parts)


def build_gene_weights(term_sets, scheme="tfidf"):
    """
    Build per-gene weights from a collection of sets.

    NOTE:
    - For input-vs-term distances, include the input gene set in term_sets so
      genes unique to the query input are not assigned zero weight.
    """
    freq = Counter()
    for s in term_sets:
        for g in s:
            freq[g] += 1

    n_terms = max(len(term_sets), 1)

    if scheme == "invfreq":
        return {g: 1.0 / f for g, f in freq.items() if f > 0}

    return {g: math.log(n_terms / f) for g, f in freq.items() if f > 0}


def weighted_jaccard(a, b, w):
    a = set(a)
    b = set(b)
    union = a | b
    if not union:
        return 1.0

    inter = a & b
    num = sum(w.get(g, 0.0) for g in inter)
    den = sum(w.get(g, 0.0) for g in union)

    # If all weights are zero in the union, fall back to unweighted similarity.
    if den <= 0:
        return len(inter) / len(union)

    return num / den


def jaccard_distance(a, b):
    a = set(a)
    b = set(b)
    union = a | b
    if not union:
        return 0.0
    inter = a & b
    return 1.0 - (len(inter) / len(union))


def tversky_distance(a, b, alpha=0.7, beta=0.3):
    a = set(a)
    b = set(b)
    inter = len(a & b)
    only_a = len(a - b)
    only_b = len(b - a)
    denom = inter + alpha * only_a + beta * only_b
    if denom == 0:
        return 0.0
    return 1.0 - (inter / denom)


def set_distance(a, b, mode="jaccard", w=None, alpha=0.7, beta=0.3):
    """
    Keep distance options intentionally small:
    - jaccard
    - weighted / weighted_jaccard / jaccard_weighted
    - tversky
    """
    mode = str(mode).strip().lower()

    if mode == "jaccard":
        return jaccard_distance(a, b)

    if mode in {"weighted", "weighted_jaccard", "jaccard_weighted"}:
        if w is None:
            raise ValueError("Weights are required for weighted Jaccard mode")
        return 1.0 - weighted_jaccard(a, b, w)

    if mode == "tversky":
        return tversky_distance(a, b, alpha=alpha, beta=beta)

    raise ValueError(f"Unknown distance mode: {mode}")


def _compute_input_distance_dict(
    terms,
    term_sets,
    input_geneset,
    mode="tversky",
    weighting="tfidf",
    alpha=0.7,
    beta=0.3,
):
    """
    Compute term distances to the input geneset.
    """
    mode = str(mode).strip().lower()
    gene_w = None

    if mode in {"weighted", "weighted_jaccard", "jaccard_weighted"}:
        gene_w = build_gene_weights(
            list(term_sets) + [set(input_geneset)],
            scheme=weighting,
        )

    out = {}
    for term, geneset in zip(terms, term_sets):
        out[term] = set_distance(
            input_geneset,
            geneset,
            mode=mode,
            w=gene_w,
            alpha=alpha,
            beta=beta,
        )
    return out


def _cluster_summary(labels, dist_matrix, method, param):
    """
    Summarize a clustering run.

    Silhouette is computed only on non-unassigned points for HDBSCAN-style
    labelings. Unassigned (-1) should not be treated as a normal cluster.
    """
    labels = np.asarray(labels)
    non_noise_mask = labels != -1
    non_noise = labels[non_noise_mask]
    n_clusters = len(set(non_noise)) if len(non_noise) > 0 else 0
    unassigned_fraction = float(np.mean(labels == -1)) if len(labels) > 0 else 1.0

    if len(non_noise) > 0:
        counts = pd.Series(non_noise).value_counts()
        largest_cluster_fraction = float(counts.max() / len(labels))
    else:
        largest_cluster_fraction = 0.0

    sil = np.nan
    if n_clusters >= 2 and np.sum(non_noise_mask) >= 3:
        try:
            sil = silhouette_score(
                dist_matrix[np.ix_(non_noise_mask, non_noise_mask)],
                non_noise,
                metric="precomputed",
            )
        except Exception:
            sil = np.nan

    return {
        "method": method,
        "param": param,
        "n_clusters": n_clusters,
        "unassigned_fraction": unassigned_fraction,
        "largest_cluster_fraction": largest_cluster_fraction,
        "silhouette": sil,
    }


def _choose_best_clustering(
    results_df,
    giant_cluster_penalty=0.35,
    force_cluster_method=None,
):
    if results_df.empty:
        return None

    df = results_df.copy()
    df = df[df["n_clusters"] >= 1].copy()
    if df.empty:
        return None

    if force_cluster_method is not None:
        forced = df[df["method"] == force_cluster_method].copy()
        if not forced.empty:
            df = forced

    df2 = df[df["n_clusters"] >= 2].copy()
    if not df2.empty:
        df = df2

    df["silhouette_filled"] = df["silhouette"].fillna(-1.0)
    df["adjusted_score"] = (
        df["silhouette_filled"]
        - giant_cluster_penalty * df["largest_cluster_fraction"]
        - 0.10 * df["unassigned_fraction"]
    )

    df = df.sort_values(
        ["adjusted_score", "silhouette_filled", "n_clusters"],
        ascending=[False, False, False],
    )

    return df.iloc[0].to_dict()


def _run_pcoa_layout(dist_matrix, n_components=2):
    """
    Classical PCoA from a precomputed distance matrix.
    """
    D = np.asarray(dist_matrix, dtype=float).copy()

    if D.ndim != 2 or D.shape[0] != D.shape[1]:
        raise ValueError("dist_matrix must be a square distance matrix")

    n = D.shape[0]
    if n == 0:
        raise ValueError("dist_matrix is empty")

    D[D < 0] = 0.0
    np.fill_diagonal(D, 0.0)

    D2 = D ** 2
    J = np.eye(n) - np.ones((n, n)) / n
    B = -0.5 * J @ D2 @ J

    eigvals, eigvecs = np.linalg.eigh(B)
    order = np.argsort(eigvals)[::-1]
    eigvals = eigvals[order]
    eigvecs = eigvecs[:, order]

    tol = 1e-12
    pos_mask = eigvals > tol
    n_positive = int(np.sum(pos_mask))
    n_negative = int(np.sum(eigvals < -tol))

    if n_positive == 0:
        raise ValueError("PCoA failed: no positive eigenvalues found")

    pos_eigvals = eigvals[pos_mask]
    pos_eigvecs = eigvecs[:, pos_mask]

    k = min(int(n_components), n_positive)
    coords = pos_eigvecs[:, :k] * np.sqrt(pos_eigvals[:k])

    if k < n_components:
        coords = np.hstack([coords, np.zeros((n, n_components - k))])

    total_pos = float(np.sum(pos_eigvals))
    variance_explained = []
    for i in range(n_components):
        if i < len(pos_eigvals) and total_pos > 0:
            variance_explained.append(float(pos_eigvals[i] / total_pos))
        else:
            variance_explained.append(np.nan)

    info = {
        "eigenvalues": eigvals,
        "variance_explained": variance_explained,
        "n_positive": n_positive,
        "n_negative": n_negative,
    }

    return coords[:, :n_components], info


def shorten_label(s, max_chars=34):
    s = "" if s is None else str(s)
    if len(s) <= max_chars:
        return s
    return s[: max_chars - 1] + "…"


def _safe_rank(series, ascending=True):
    x = pd.to_numeric(series, errors="coerce")
    if x.notna().any():
        fill_value = x.max() + 1 if ascending else x.min() - 1
        x = x.fillna(fill_value)
        return x.rank(method="dense", ascending=ascending)
    return pd.Series(np.arange(1, len(series) + 1), index=series.index, dtype=float)


def pick_label_terms_for_plot(
    df,
    n=12,
    force_terms=None,
    include_cluster_representatives=True,
):
    if df is None or df.empty:
        return []

    work = df.copy()
    work["rank_dist"] = _safe_rank(work["InputDistance"], ascending=True)
    work["rank_overlap"] = _safe_rank(work["Overlap"], ascending=False)
    work["rank_fdr"] = _safe_rank(work["FDR"], ascending=True)

    work["label_score"] = (
        0.55 * work["rank_dist"]
        + 0.30 * work["rank_overlap"]
        + 0.15 * work["rank_fdr"]
    )

    chosen = work.sort_values("label_score").head(int(n))["Term"].tolist()

    reps = []
    if include_cluster_representatives and "Cluster" in work.columns:
        reps = (
            work[work["Cluster"] != -1]
            .sort_values(["Cluster", "label_score"], ascending=[True, True])
            .groupby("Cluster", sort=False)
            .head(1)["Term"]
            .tolist()
        )

    forced = force_terms or []
    keep = list(dict.fromkeys(reps + chosen + list(forced)))
    return keep


def annotation_offset_from_center(
    x,
    y,
    x_center=0.0,
    y_center=0.0,
    dx=22,
    dy=18,
):
    ax = -dx if x >= x_center else dx
    ay = -dy if y >= y_center else dy
    return ax, ay


def build_cluster_display_map(cluster_labels):
    """
    Convert raw numeric cluster labels into neutral display labels.
    """
    palette = [
        "#4E79A7", "#F28E2B", "#59A14F", "#E15759", "#B07AA1",
        "#76B7B2", "#EDC948", "#9C755F", "#FF9DA7", "#9C9EDE",
        "#86BCB6", "#D37295", "#B6992D", "#499894", "#A0CBE8",
    ]

    raw = sorted({int(x) for x in cluster_labels if int(x) != -1})

    label_map = {-1: "Unassigned"}
    color_map = {"Unassigned": "#BDBDBD"}
    ordered_labels = []

    for i, cl in enumerate(raw):
        if i < 26:
            lab = f"Cluster {chr(65 + i)}"
        else:
            lab = f"Cluster {i + 1}"
        label_map[cl] = lab
        color_map[lab] = palette[i % len(palette)]
        ordered_labels.append(lab)

    ordered_labels.append("Unassigned")
    return label_map, color_map, ordered_labels


def reconstruct_input_geneset_with_validation(
    df,
    term_col_actual="Term",
    max_examples=5,
):
    """
    Reconstruct the input geneset from row-level data and validate consistency.
    """
    row_meta = []

    for idx, row in df.iterrows():
        input_genes = row["InputGenes"] if isinstance(row["InputGenes"], set) else set()
        unique_genes = row["UniqueGenes"] if isinstance(row["UniqueGenes"], set) else set()
        full_input = set(input_genes) | set(unique_genes)

        row_meta.append(
            {
                "row_idx": idx,
                "term": row.get(term_col_actual, f"row_{idx}"),
                "size": len(full_input),
                "signature": tuple(sorted(full_input)),
            }
        )

    nonempty = [x for x in row_meta if x["size"] > 0]
    if not nonempty:
        print("Warning: reconstructed input geneset is empty.")
        return set(), {
            "n_rows": len(df),
            "n_nonempty_rows": 0,
            "n_unique_reconstructed_inputs": 0,
            "modal_count": 0,
        }

    sig_counts = Counter(x["signature"] for x in nonempty)
    modal_signature, modal_count = sig_counts.most_common(1)[0]
    input_geneset = set(modal_signature)

    diag = {
        "n_rows": len(df),
        "n_nonempty_rows": len(nonempty),
        "n_unique_reconstructed_inputs": len(sig_counts),
        "modal_count": modal_count,
        "modal_size": len(input_geneset),
    }

    if len(sig_counts) > 1:
        print("WARNING: inconsistent reconstructed input genesets detected across rows.")
        print(
            f"Using modal reconstructed input set of size {len(input_geneset)} "
            f"seen in {modal_count}/{len(nonempty)} non-empty rows."
        )

        examples = [x for x in nonempty if x["signature"] != modal_signature][:max_examples]
        for ex in examples:
            print(
                f"  Example inconsistent row -> idx={ex['row_idx']} "
                f"term={ex['term']} size={ex['size']}"
            )

    return input_geneset, diag


def safe_neglog10_fdr(values, floor=None):
    """
    Safe -log10(FDR) transform.
    """
    arr = pd.to_numeric(pd.Series(values), errors="coerce").astype(float)
    arr = arr.fillna(1.0)

    positive = arr[arr > 0]
    if floor is None:
        if len(positive) > 0:
            floor = max(float(positive.min()) / 10.0, np.finfo(float).tiny)
        else:
            floor = 1e-300

    floor = max(float(floor), np.finfo(float).tiny)
    arr = arr.clip(lower=floor, upper=1.0)

    return -np.log10(arr), floor


def _rescale(values, out_min, out_max):
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return arr
    vmin = np.min(arr)
    vmax = np.max(arr)
    if vmax <= vmin:
        return np.full_like(arr, (out_min + out_max) / 2.0, dtype=float)
    return out_min + (arr - vmin) * (out_max - out_min) / (vmax - vmin)


def select_network_terms_from_clusters(
    leading_df,
    nearest_terms,
    special_terms,
    frac_per_cluster=0.20,
    min_per_cluster=2,
    max_per_cluster=10,
):
    """
    Select a richer but still readable set of terms for the network:
    - top fraction per assigned cluster
    - nearest terms to input
    - manually forced important terms
    """
    chosen = []

    if leading_df is not None and not leading_df.empty:
        for cluster_label, part in leading_df.groupby("Cluster", sort=False):
            if int(cluster_label) == -1:
                continue

            part = part.sort_values(
                ["Overlap", "FDR", "InputDistance"],
                ascending=[False, True, True],
            )

            k = int(math.ceil(len(part) * float(frac_per_cluster)))
            k = max(int(min_per_cluster), k)
            if max_per_cluster is not None:
                k = min(k, int(max_per_cluster))

            chosen.extend(part.head(k)["Term"].tolist())

    chosen.extend(nearest_terms or [])
    chosen.extend(special_terms or [])

    return list(dict.fromkeys(chosen))

def save_selected_cluster_overlap_heatmap(
    cluster_df,
    term_col_actual,
    fdr_col_actual,
    cluster_col="Cluster",
    cluster_heatmap_mode="largest",   # "largest" or "first"
    gene_set_col="TermGenes",         # "TermGenes" or "InputGenes"
    top_n=None,
    out_prefix="cluster_overlap_heatmap",
    width=2400,
    height=2000,
    label_max_chars=70,
    title_text=None,
    use_after_colon_labels=True,
    fdr_display_cap_quantile=0.98,
    fdr_display_cap_max=None,
):
    """
    Heatmap for one selected assigned cluster.
    """
    if cluster_df is None or cluster_df.empty:
        print("No cluster_df available; skipping cluster heatmap.")
        return []

    work = cluster_df.copy()
    if cluster_col not in work.columns:
        print(f"Column '{cluster_col}' not found; skipping cluster heatmap.")
        return []

    work = work[work[cluster_col] != -1].copy()
    if work.empty:
        print("No assigned clusters found; skipping cluster heatmap.")
        return []

    cluster_labels = sorted(work[cluster_col].dropna().unique())
    if not cluster_labels:
        print("No valid assigned cluster labels found; skipping cluster heatmap.")
        return []

    if str(cluster_heatmap_mode).strip().lower() == "first":
        target_cluster = cluster_labels[0]
    else:
        target_cluster = work[cluster_col].value_counts().sort_values(ascending=False).index[0]

    work = work[work[cluster_col] == target_cluster].copy()
    if work.empty:
        print("Selected cluster is empty; skipping cluster heatmap.")
        return []

    if gene_set_col not in work.columns:
        print(f"Column '{gene_set_col}' not found; skipping cluster heatmap.")
        return []

    work["_set_size"] = work[gene_set_col].apply(
        lambda s: len(s) if isinstance(s, set) else 0
    )

    sort_cols = [fdr_col_actual, "_set_size", term_col_actual]
    ascending = [True, False, True]
    if "InputDistance" in work.columns:
        sort_cols = [fdr_col_actual, "InputDistance", "_set_size", term_col_actual]
        ascending = [True, True, False, True]

    work = work.sort_values(sort_cols, ascending=ascending)

    if top_n is not None:
        work = work.head(int(top_n)).copy()

    selected_terms = work[term_col_actual].tolist()
    if len(selected_terms) < 2:
        print("Selected cluster has fewer than 2 terms; skipping cluster heatmap.")
        return []

    rows = []
    for _, r in work.iterrows():
        term = r[term_col_actual]
        genes = r[gene_set_col]
        if not isinstance(genes, set):
            continue
        for g in genes:
            rows.append((term, g))

    if not rows:
        print("No genes found for selected cluster heatmap.")
        return []

    long_df = pd.DataFrame(rows, columns=["Term", "Gene"]).drop_duplicates()
    binary_df = pd.crosstab(long_df["Term"], long_df["Gene"]).astype(int)

    term_names = [t for t in selected_terms if t in binary_df.index]
    binary_df = binary_df.reindex(term_names)

    if binary_df.shape[0] < 2:
        print("Not enough terms after crosstab for cluster heatmap.")
        return []

    cross_prod = binary_df.values @ binary_df.values.T
    diag_vals = np.diag(cross_prod).astype(float)

    pct_mat = np.floor(
        np.divide(
            cross_prod * 100.0,
            diag_vals[:, None],
            out=np.zeros_like(cross_prod, dtype=float),
            where=diag_vals[:, None] > 0,
        )
    )


    try:
        col_dist = pdist(pct_mat.T, metric="euclidean")
        Z = linkage(col_dist, method="complete")
        col_order = leaves_list(Z)
    except Exception as e:
        print(f"Warning: clustering failed for selected cluster heatmap: {e}")
        Z = None
        col_order = np.arange(len(term_names))

    row_order = col_order.copy()

    ordered_mat = pct_mat[np.ix_(row_order, col_order)]
    ordered_terms = [term_names[i] for i in row_order]

    # -----------------------------
    # Prepare overlap matrices
    # -----------------------------
    
    ordered_overlap_counts = cross_prod[np.ix_(row_order, col_order)]
    
    overlap_pct_df = pd.DataFrame(
        ordered_mat,
        index=ordered_terms,
        columns=ordered_terms,
    )
    
    overlap_count_df = pd.DataFrame(
        ordered_overlap_counts,
        index=ordered_terms,
        columns=ordered_terms,
    )

    root, ext = os.path.splitext(out_prefix)
  

    # -----------------------------
    # Save overlap matrices
    # -----------------------------
    
    overlap_pct_export = overlap_pct_df.copy()
    overlap_count_export = overlap_count_df.copy()
    
    if use_after_colon_labels:
        overlap_pct_export.index = [after_colon(x) for x in overlap_pct_export.index]
        overlap_pct_export.columns = [after_colon(x) for x in overlap_pct_export.columns]
    
        overlap_count_export.index = [after_colon(x) for x in overlap_count_export.index]
        overlap_count_export.columns = [after_colon(x) for x in overlap_count_export.columns]
    
    overlap_pct_path = root + "_overlap_percent.tsv"
    overlap_count_path = root + "_overlap_counts.tsv"
    
    overlap_pct_export.to_csv(
        overlap_pct_path,
        sep="\t",
        float_format="%.1f"
    )
    
    overlap_count_export.to_csv(
        overlap_count_path,
        sep="\t"
    )
    
    print(f"Saved overlap percentage matrix: {overlap_pct_path}")
    print(f"Saved overlap count matrix: {overlap_count_path}")

    if use_after_colon_labels:
        ordered_labels = [after_colon(t) for t in ordered_terms]
    else:
        ordered_labels = ordered_terms

    ordered_labels = [shorten_label(x, max_chars=label_max_chars) for x in ordered_labels]

    fdr_lookup = (
        work.drop_duplicates(subset=[term_col_actual])
        .set_index(term_col_actual)[fdr_col_actual]
        .to_dict()
    )
    ordered_fdr = [fdr_lookup.get(t, np.nan) for t in ordered_terms]
    ordered_neglog10_fdr_raw, fdr_floor = safe_neglog10_fdr(ordered_fdr)

    finite_vals = np.asarray(ordered_neglog10_fdr_raw, dtype=float)
    finite_vals = finite_vals[np.isfinite(finite_vals)]

    if finite_vals.size == 0:
        fdr_vmax = 1.0
    else:
        if fdr_display_cap_max is not None:
            fdr_vmax = float(fdr_display_cap_max)
        else:
            fdr_vmax = float(np.quantile(finite_vals, fdr_display_cap_quantile))
            fdr_vmax = max(fdr_vmax, 1.0)

    ordered_neglog10_fdr_plot = np.clip(ordered_neglog10_fdr_raw, 0.0, fdr_vmax)

    n = len(ordered_terms)
    x_font = 14 if n <= 30 else 12
    y_font = 14 if n <= 30 else 12

    if title_text is None:
        cluster_display_lookup = (
            cluster_df[[cluster_col, "ClusterDisplay"]]
            .drop_duplicates()
            .set_index(cluster_col)["ClusterDisplay"]
            .to_dict()
        )
    
        target_cluster_display = cluster_display_lookup.get(
            target_cluster,
            f"Cluster {target_cluster}"
        )
    
        title_text = f"Gene Overlap Heatmap: {target_cluster_display}"
    
    fig = plt.figure(figsize=(width / 100.0, height / 100.0), facecolor="white")

    gs = gridspec.GridSpec(
        2,
        4,
        width_ratios=[0.32, 1.00, 0.045, 1.00],
        height_ratios=[0.14, 1.00],
        left=0.06,
        right=0.98,
        bottom=0.22,
        top=0.88,
        wspace=0.03,
        hspace=0.03,
    )

    ax_blank = fig.add_subplot(gs[0, 0])
    ax_blank.axis("off")

    ax_dend = fig.add_subplot(gs[0, 1])
    ax_dend_fdr = fig.add_subplot(gs[0, 2])
    ax_dend_fdr.axis("off")

    ax_leg = fig.add_subplot(gs[1, 0])
    ax_heat = fig.add_subplot(gs[1, 1])
    ax_fdr = fig.add_subplot(gs[1, 2], sharey=ax_heat)
    ax_labels = fig.add_subplot(gs[1, 3], sharey=ax_heat)

    ax_leg.axis("off")
    fig.suptitle(title_text, fontsize=16, y=0.94, fontweight="bold")

    if Z is not None:
        dendrogram(
            Z,
            ax=ax_dend,
            no_labels=True,
            color_threshold=0,
            above_threshold_color="black",
        )

    ax_dend.margins(x=0)
    ax_dend.set_xticks([])
    ax_dend.set_yticks([])
    for spine in ax_dend.spines.values():
        spine.set_visible(False)

    x_edges = np.arange(n + 1)
    y_edges = np.arange(n + 1)

    mesh_heat = ax_heat.pcolormesh(
        x_edges,
        y_edges,
        ordered_mat,
        cmap="Reds",
        vmin=0,
        vmax=100,
        shading="flat",
        edgecolors=(1, 1, 1, 0.35),
        linewidth=0.7,
    )

    ax_heat.set_xlim(0, n)
    ax_heat.set_ylim(n, 0)
    ax_heat.set_aspect("equal")
    ax_heat.set_xticks(np.arange(n) + 0.5)
    ax_heat.set_yticks(np.arange(n) + 0.5)
    ax_heat.set_xticklabels(
        ordered_labels,
        rotation=90,
        fontsize=x_font,
        ha="center",
        va="top",
    )
    ax_heat.set_yticklabels([])
    ax_heat.tick_params(axis="both", length=0)

    for spine in ax_heat.spines.values():
        spine.set_linewidth(0.8)
        spine.set_color("#CFCFCF")

    fdr_mat = np.asarray(ordered_neglog10_fdr_plot, dtype=float).reshape(n, 1)

    mesh_fdr = ax_fdr.pcolormesh(
        np.arange(2),
        y_edges,
        fdr_mat,
        cmap="Blues",
        norm=Normalize(vmin=0, vmax=fdr_vmax),
        shading="flat",
        edgecolors=(1, 1, 1, 0.35),
        linewidth=0.7,
    )

    ax_fdr.set_xlim(0, 1)
    ax_fdr.set_ylim(n, 0)
    ax_fdr.set_xticks([])
    ax_fdr.set_yticks([])
    for spine in ax_fdr.spines.values():
        spine.set_linewidth(0.8)
        spine.set_color("#CFCFCF")

    ax_fdr.text(
        0.5,
        1.02,
        "-log10(FDR)",
        transform=ax_fdr.transAxes,
        rotation=45,
        ha="left",
        va="bottom",
        fontsize=14,
        color="black",
    )

    ax_labels.set_xlim(0, 1)
    ax_labels.set_ylim(n, 0)
    ax_labels.axis("off")

    for i, lab in enumerate(ordered_labels):
        ax_labels.text(
            0.0,
            i + 0.5,
            lab,
            va="center",
            ha="left",
            fontsize=y_font,
            color="black",
        )

    # Match FDR strip and labels to the true heatmap body
    fig.canvas.draw()

    heat_pos = ax_heat.get_position()
    fdr_pos = ax_fdr.get_position()
    lab_pos = ax_labels.get_position()
    dend_pos = ax_dend.get_position()

    dend_gap = 0.008
    ax_dend.set_position([
        heat_pos.x0,
        heat_pos.y1 + dend_gap,
        heat_pos.width,
        dend_pos.height,
    ])

    ax_fdr.set_position([fdr_pos.x0, heat_pos.y0, fdr_pos.width, heat_pos.height])
    ax_labels.set_position([lab_pos.x0, heat_pos.y0, lab_pos.width, heat_pos.height])

    cax_overlap = ax_leg.inset_axes([0.08, 0.57, 0.16, 0.25])
    cbar_overlap = plt.colorbar(mesh_heat, cax=cax_overlap)
    cbar_overlap.set_ticks([0, 20, 40, 60, 80, 100])
    cbar_overlap.ax.tick_params(labelsize=12, length=0)
    cbar_overlap.outline.set_linewidth(0.8)
    cbar_overlap.outline.set_edgecolor("#CFCFCF")
    cbar_overlap.ax.set_title("Gene Overlap in [%]", fontsize=13, pad=8, loc="left")

    cax_fdr = ax_leg.inset_axes([0.08, 0.18, 0.16, 0.25])
    cbar_fdr = plt.colorbar(mesh_fdr, cax=cax_fdr)
    cbar_fdr.ax.tick_params(labelsize=12, length=0)
    cbar_fdr.outline.set_linewidth(0.8)
    cbar_fdr.outline.set_edgecolor("#CFCFCF")
    cbar_fdr.ax.set_title("-log10(FDR)", fontsize=13, pad=8, loc="left")

    print(f"Selected cluster heatmap floor used: {fdr_floor:.3e}")
    print(f"Selected cluster heatmap -log10(FDR) vmax used: {fdr_vmax:.3f}")
    print(f"Selected cluster: {target_cluster} ({len(ordered_terms)} terms)")

    root, ext = os.path.splitext(out_prefix)
    if ext.lower() in {".png", ".svg"}:
        save_paths = [out_prefix]
    else:
        save_paths = [out_prefix + ".png", out_prefix + ".svg"]

    for path in save_paths:
        fig.savefig(path, dpi=600, bbox_inches="tight", facecolor="white")

    plt.close(fig)
    print("Saved selected-cluster overlap heatmap:", ", ".join(save_paths))

    return ordered_terms


# -----------------------------
# Main function
# -----------------------------
def run_term_gene_pcoa_network(
    excel_file,
    sheet_name=0,
    overlapped_col="OverlappedID",
    unique_input_col="uniqueIDofInput",
    unique_term_col="uniqueIDofCuratedset",
    term_col="Term",
    fdr_col="FDR",
    max_fdr=0.05,
    max_input_distance=0.99,
    use_input_distance=False,
    min_k=2,  # kept for backward compatibility
    max_k=3,  # kept for backward compatibility
    min_silhouette=0.05,  # kept for backward compatibility
    label_truncate=20,
    save_html_scatter=None,
    save_html_network=None,
    save_html_input_distance=None,
    save_svg_network=None,
    max_genes_cap=30000,
    overlap_percentile=1.0,
    min_overlap_percentage=5.0,
    max_fdr_combined=0.05,
    use_dynamic_filter=True,
    use_combined_filter=True,
    use_post_clustering_filter=True,
    use_overlap_count_filter=True,
    label_terms_full={
        "WBPaper00066050:dbl-1(nk3)_upregulated_OP50",
        "WBPaper00057347:nhr-14(tm1473)_upreglated",
        "WBPaper00049920:hyl-2(tm2031)_upregulated",
        "WBPaper00046497:B.thuringiensis_0.5mix_upregulated_6h",
        "WBPaper00046497:B.thuringiensis_0.1mix_upregulated_6h",
        "WBPaper00038231:Cry5B_1.5-fold_upregulated",
        "WBPaper00066858:PA14_upregulated_N2",
        "WBPaper00065734:unc-25(e156)_upregulated",
    },
    distance_mode="jaccard",
    term_distance_mode=None,
    input_distance_mode="tversky",
    weighting="tfidf",
    tversky_alpha=0.7,
    tversky_beta=0.3,
    cluster_methods=("hdbscan", "agglo"),
    agglo_k_values=(2, 3),
    hdbscan_min_cluster_size=5,
    hdbscan_min_samples=3,
    force_cluster_method=None,
    save_clustering_debug_tsv="clustering_debug.tsv",
    save_nearest_input_tsv="nearest_terms_to_input.tsv",
    save_leading_terms_tsv=None,
    save_cluster_overlap_heatmap=None,
    cluster_heatmap_mode="largest",
    cluster_heatmap_gene_set_col="TermGenes",
    cluster_heatmap_top_n=None,
    cluster_heatmap_width=1400,
    cluster_heatmap_height=1000,
    label_top_n_nearest=25,
    giant_cluster_penalty=0.35,
        # Network tuning
    network_frac_per_cluster=0.50,
    network_min_per_cluster=2,
    network_max_per_cluster=50,
    network_edge_distance_threshold=0.90,
):
    print("Starting run_term_gene_pcoa_network...")
    print(f"Loading file: {excel_file}")

    distance_mode = str(distance_mode).strip().lower() if distance_mode is not None else "jaccard"
    term_distance_mode = distance_mode if term_distance_mode is None else str(term_distance_mode).strip().lower()
    input_distance_mode = term_distance_mode if input_distance_mode is None else str(input_distance_mode).strip().lower()
    weighting = str(weighting).strip().lower()

    print(f"term_distance_mode={term_distance_mode}")
    print(f"input_distance_mode={input_distance_mode}")

    if term_distance_mode != input_distance_mode:
        print(
            "NOTE: clustering/ordination metric and input-ranking metric "
            "are different by design."
        )

    if force_cluster_method is None:
        print("Cluster selection mode: compare all requested methods fairly")
    else:
        print(f"Cluster selection mode: restricted to method={force_cluster_method}")

    fname = excel_file
    file_ext = fname.lower()

    # -----------------------------
    # Load input
    # -----------------------------
    try:
        if file_ext.endswith(".gz"):
            print("Detected gzipped text file -> using read_csv(sep='\\t', compression='gzip')")
            df = pd.read_csv(fname, sep="\t", compression="gzip", dtype=str)

        elif file_ext.endswith(".tsv") or file_ext.endswith(".txt"):
            print("Detected TSV/TXT -> using read_csv(sep='\\t')")
            df = pd.read_csv(fname, sep="\t", dtype=str)

        elif file_ext.endswith(".csv"):
            print("Detected CSV -> using read_csv")
            df = pd.read_csv(fname, dtype=str)

        elif file_ext.endswith(".xls"):
            print("Detected .xls -> trying Excel first, otherwise TSV fallback")
            try:
                df = pd.read_excel(fname, sheet_name=sheet_name, engine="xlrd")
                print("Loaded as real Excel (.xls)")
            except Exception:
                print("Not a real Excel .xls -> falling back to TSV read")
                df = pd.read_csv(fname, sep="\t", dtype=str)

        elif file_ext.endswith(".xlsx"):
            print("Detected .xlsx -> using read_excel(openpyxl)")
            df = pd.read_excel(
                fname,
                sheet_name=sheet_name,
                engine="openpyxl",
                dtype=str,
            )

        else:
            print("Unknown extension -> trying TSV then CSV fallback")
            try:
                df = pd.read_csv(fname, sep="\t", dtype=str)
                print("Loaded as TSV")
            except Exception:
                df = pd.read_csv(fname, dtype=str)
                print("Loaded as CSV fallback")

    except Exception as e:
        return None, None, None, None, None, f"Error loading input file: {str(e)}"

    print(f"Loaded DataFrame with shape {df.shape}")

    # -----------------------------
    # Columns
    # -----------------------------
    overlapped_candidates = [
        overlapped_col,
        "OverlappedID",
        "overlappedid",
        "Overlapped Id",
        "OverlapIDs",
        "OverlapID",
        "Overlapped",
    ]
    unique_input_candidates = [
        unique_input_col,
        "uniqueIDofInput",
        "unique_id_of_input",
        "UIDofInput",
        "UID1",
        "uniqueinput",
        "uniqueinputid",
    ]
    unique_term_candidates = [
        unique_term_col,
        "uniqueIDofCuratedset",
        "unique_id_of_curatedset",
        "UIDofCuratedSet",
        "UID2",
        "uniqueterm",
    ]
    term_candidates = [
        term_col,
        "Term",
        "term",
        "SetName",
        "setname",
        "Set Name",
    ]
    fdr_candidates = [fdr_col, "FDR", "fdr", "BH", "Fdr"]

    overlapped_col_actual = _ensure_column(df, overlapped_col, overlapped_candidates, fill_value="")
    unique_input_col_actual = _ensure_column(df, unique_input_col, unique_input_candidates, fill_value="")
    unique_term_col_actual = _ensure_column(df, unique_term_col, unique_term_candidates, fill_value="")
    term_col_actual = _ensure_column(df, term_col, term_candidates, fill_value="UnnamedTerm")
    fdr_col_actual = _ensure_column(df, fdr_col, fdr_candidates, fill_value=np.nan)

    df[term_col_actual] = df[term_col_actual].fillna("").astype(str).str.strip()

    print(
        f"Using columns -> overlapped: '{overlapped_col_actual}', "
        f"unique_input: '{unique_input_col_actual}', "
        f"unique_term: '{unique_term_col_actual}', "
        f"term: '{term_col_actual}', "
        f"fdr: '{fdr_col_actual}'"
    )

    try:
        df[overlapped_col_actual] = df[overlapped_col_actual].fillna("").astype(str)
    except Exception:
        df[overlapped_col_actual] = ""

    try:
        df[unique_input_col_actual] = df[unique_input_col_actual].fillna("").astype(str)
    except Exception:
        df[unique_input_col_actual] = ""

    try:
        df[unique_term_col_actual] = df[unique_term_col_actual].fillna("").astype(str)
    except Exception:
        df[unique_term_col_actual] = ""

    try:
        df[fdr_col_actual] = pd.to_numeric(df[fdr_col_actual], errors="coerce")
    except Exception as e:
        print(f"Warning converting FDR to numeric: {e}")

    original_term_count = len(df)
    df = df[df[fdr_col_actual].notna() & (df[fdr_col_actual] <= 1)].reset_index(drop=True)
    print(f"Filtered out {original_term_count - len(df)} rows with invalid/missing FDR (>1 or NaN)")

    original_term_count = len(df)
    df = df[df[fdr_col_actual] <= max_fdr].reset_index(drop=True)
    print(f"Filtered out {original_term_count - len(df)} rows with FDR > {max_fdr}")

    # -----------------------------
    # Parse gene sets
    # -----------------------------
    df["InputGenes"] = df[overlapped_col_actual].apply(_parse_set_cell)
    df["UniqueGenes"] = df[unique_input_col_actual].apply(_parse_set_cell)
    df["UniqueTermGenes"] = df[unique_term_col_actual].apply(_parse_set_cell)
    df["TermGenes"] = df.apply(
        lambda r: (r["InputGenes"] | r["UniqueTermGenes"])
        if ("InputGenes" in r and "UniqueTermGenes" in r)
        else set(),
        axis=1,
    )

    # -----------------------------
    # Reconstruct and validate input geneset
    # -----------------------------
    input_geneset, input_validation_info = reconstruct_input_geneset_with_validation(
        df,
        term_col_actual=term_col_actual,
    )

    input_size = len(input_geneset)
    print(f"Input geneset size = {input_size}")

    if input_validation_info.get("n_unique_reconstructed_inputs", 0) > 1:
        print("Input reconstruction summary:", input_validation_info)

    min_gene_count = max(2, int(0.05 * input_size)) if input_size > 0 else 2
    max_gene_count = max_genes_cap
    print(f"Dynamic thresholds: min_gene_count={min_gene_count}, max_gene_count={max_gene_count}")

    min_overlap_count = max(3, math.ceil(0.01 * input_size)) if input_size > 0 else 3
    print(f"Absolute overlap threshold: min_overlap_count={min_overlap_count}")

    # -----------------------------
    # Input-equivalent terms
    # -----------------------------
    df["IsInputEquivalent"] = df["TermGenes"].apply(
        lambda s: isinstance(s, set) and s == input_geneset
    )
    input_equiv_terms = df[df["IsInputEquivalent"]].copy()
    df = df[~df["IsInputEquivalent"]].reset_index(drop=True)
    print(f"Kept {len(df)} terms for clustering; {len(input_equiv_terms)} input-equivalent terms saved")

    if not input_equiv_terms.empty:
        try:
            input_equiv_terms[[term_col_actual, fdr_col_actual, "TermGenes"]].to_csv(
                "input_equivalent_terms.tsv", sep="\t", index=False
            )
            print("Saved input_equivalent_terms.tsv")
        except Exception as e:
            print(f"Warning: could not save input_equivalent_terms.tsv: {e}")

    # -----------------------------
    # Gene-count filter
    # -----------------------------
    initial_count = len(df)
    df = df[df["TermGenes"].apply(lambda s: min_gene_count <= len(s) <= max_gene_count)].reset_index(drop=True)
    print(f"Filtered {initial_count - len(df)} terms outside gene count range")

    # -----------------------------
    # Input distance filter
    # -----------------------------
    cluster_df = df.copy()
    cluster_terms = cluster_df[term_col_actual].tolist() if term_col_actual in cluster_df else []
    cluster_term_sets = cluster_df["TermGenes"].tolist() if "TermGenes" in cluster_df else []
    cluster_fdr_values = cluster_df[fdr_col_actual].tolist() if fdr_col_actual in cluster_df else []

    input_dist_dict = _compute_input_distance_dict(
        cluster_terms,
        cluster_term_sets,
        input_geneset,
        mode=input_distance_mode,
        weighting=weighting,
        alpha=tversky_alpha,
        beta=tversky_beta,
    )

    if use_input_distance and len(cluster_terms) > 0:
        cutoff = max_input_distance
        original_term_count = len(cluster_df)
        cluster_df = cluster_df[
            cluster_df[term_col_actual].apply(lambda x: input_dist_dict.get(x, 1.0) <= cutoff)
        ].reset_index(drop=True)
        cluster_terms = cluster_df[term_col_actual].tolist()
        cluster_term_sets = cluster_df["TermGenes"].tolist()
        cluster_fdr_values = cluster_df[fdr_col_actual].tolist()
        print(
            "InputDistance filter: removed "
            f"{original_term_count - len(cluster_df)} terms; remaining {len(cluster_terms)}"
        )

    # -----------------------------
    # Absolute overlap count filter
    # -----------------------------
    if use_overlap_count_filter and len(cluster_terms) > 0:
        orig = len(cluster_df)
        cluster_df = cluster_df[cluster_df["InputGenes"].apply(len) >= min_overlap_count].reset_index(drop=True)
        cluster_terms = cluster_df[term_col_actual].tolist()
        cluster_term_sets = cluster_df["TermGenes"].tolist()
        cluster_fdr_values = cluster_df[fdr_col_actual].tolist()
        print(f"Absolute overlap filter: removed {orig - len(cluster_df)} terms; remaining {len(cluster_terms)}")

    label_terms_full_clean = {str(x).strip() for x in label_terms_full}

    # -----------------------------
    # Merge identical term-gene sets
    # -----------------------------
    print("Merging terms that share identical gene sets (if any)...")

    term_groups = {}
    for _, row in cluster_df.iterrows():
        term = row[term_col_actual]
        genes = row["TermGenes"]
        genes_tuple = tuple(sorted(genes))
        term_groups.setdefault(genes_tuple, []).append(row)

    merged_terms = []
    merged_fdr = []
    merged_term_sets = []
    merged_input_genes = []
    merged_terms_all = []
    merged_group_sizes = []

    for genes_tuple, rows in term_groups.items():
        sub = pd.DataFrame(rows).copy()
        if sub.empty:
            continue

        sub["__is_forced_label"] = sub[term_col_actual].astype(str).isin(label_terms_full_clean)
        sub["__overlap_count"] = sub["InputGenes"].apply(lambda s: len(s) if isinstance(s, set) else 0)

        best_fdr = pd.to_numeric(sub[fdr_col_actual], errors="coerce").min()

        rep = sub[pd.to_numeric(sub[fdr_col_actual], errors="coerce") == best_fdr].copy()
        rep = rep.sort_values(
            ["__is_forced_label", "__overlap_count", term_col_actual],
            ascending=[False, False, True],
        )
        chosen = rep.iloc[0]

        merged_terms.append(chosen[term_col_actual])
        merged_fdr.append(best_fdr)
        merged_term_sets.append(set(genes_tuple))
        merged_input_genes.append(chosen["InputGenes"] if isinstance(chosen["InputGenes"], set) else set())
        merged_terms_all.append("; ".join(sorted(sub[term_col_actual].astype(str).tolist())))
        merged_group_sizes.append(len(sub))

    if merged_terms:
        cluster_df = pd.DataFrame(
            {
                term_col_actual: merged_terms,
                fdr_col_actual: merged_fdr,
                "TermGenes": merged_term_sets,
                "InputGenes": merged_input_genes,
                "MergedTerms": merged_terms_all,
                "MergedGroupSize": merged_group_sizes,
            }
        )
    else:
        cluster_df = pd.DataFrame(
            columns=[
                term_col_actual,
                fdr_col_actual,
                "TermGenes",
                "InputGenes",
                "MergedTerms",
                "MergedGroupSize",
            ]
        )

    print(f"Terms after merging: {len(cluster_df)}")

    # -----------------------------
    # Overlap percentage filters
    # -----------------------------
    if not cluster_df.empty:
        cluster_df["OverlapPercentage"] = cluster_df.apply(
            lambda r: (len(r["InputGenes"]) / len(r["TermGenes"]) * 100) if len(r["TermGenes"]) > 0 else 0.0,
            axis=1,
        )
    else:
        cluster_df["OverlapPercentage"] = pd.Series(dtype=float)

    if use_dynamic_filter and not cluster_df.empty:
        try:
            overlap_threshold = np.percentile(cluster_df["OverlapPercentage"], overlap_percentile)
        except Exception:
            overlap_threshold = 0.0

        orig = len(cluster_df)
        cluster_df = cluster_df[cluster_df["OverlapPercentage"] >= overlap_threshold].reset_index(drop=True)
        cluster_terms = cluster_df[term_col_actual].tolist()
        cluster_term_sets = cluster_df["TermGenes"].tolist()
        cluster_fdr_values = cluster_df[fdr_col_actual].tolist()
        print(f"Dynamic overlap filter: removed {orig - len(cluster_df)}; remaining {len(cluster_terms)}")

    if use_combined_filter and not cluster_df.empty:
        orig = len(cluster_df)
        cluster_df = cluster_df[
            (cluster_df["OverlapPercentage"] >= min_overlap_percentage)
            & (cluster_df[fdr_col_actual] <= max_fdr_combined)
        ].reset_index(drop=True)
        cluster_terms = cluster_df[term_col_actual].tolist()
        cluster_term_sets = cluster_df["TermGenes"].tolist()
        cluster_fdr_values = cluster_df[fdr_col_actual].tolist()
        print(f"Combined filter: removed {orig - len(cluster_df)}; remaining {len(cluster_terms)}")

    if len(cluster_terms) == 0:
        return None, None, None, None, input_equiv_terms, "No terms remain after filters."

    input_dist_dict = _compute_input_distance_dict(
        cluster_terms,
        cluster_term_sets,
        input_geneset,
        mode=input_distance_mode,
        weighting=weighting,
        alpha=tversky_alpha,
        beta=tversky_beta,
    )

    # -----------------------------
    # Build items for plotting
    # -----------------------------
    all_items = cluster_terms + ["Input Geneset"]
    item_types = ["Term"] * len(cluster_terms) + ["Input Geneset"]
    all_genes = sorted(set().union(*cluster_term_sets, input_geneset))
    print(f"Number of terms for distance matrix: {len(cluster_terms)}, unique genes: {len(all_genes)}")

    # binary_matrix is only retained for sanity-printing/debugging
    gene_to_idx = {g: i for i, g in enumerate(all_genes)}
    binary_matrix = np.zeros((len(all_items), len(all_genes)), dtype=int)

    for i, geneset in enumerate(cluster_term_sets):
        for g in geneset:
            j = gene_to_idx.get(g)
            if j is not None:
                binary_matrix[i, j] = 1

    for g in input_geneset:
        j = gene_to_idx.get(g)
        if j is not None:
            binary_matrix[len(cluster_terms), j] = 1

    print(f"Binary matrix shape: {binary_matrix.shape}")

    # -----------------------------
    # Distance matrix (term metric)
    # -----------------------------
    n_items = len(all_items)
    dist_matrix = np.zeros((n_items, n_items))

    dist_term_sets = [set(s) for s in cluster_term_sets] + [set(input_geneset)]

    term_gene_w = None
    if term_distance_mode in {"weighted", "weighted_jaccard", "jaccard_weighted"}:
        term_gene_w = build_gene_weights(
            list(cluster_term_sets) + [set(input_geneset)],
            scheme=weighting,
        )

    pairwise_vals = []
    for i, j in combinations(range(n_items), 2):
        d = set_distance(
            dist_term_sets[i],
            dist_term_sets[j],
            mode=term_distance_mode,
            w=term_gene_w,
            alpha=tversky_alpha,
            beta=tversky_beta,
        )
        dist_matrix[i, j] = d
        dist_matrix[j, i] = d
        pairwise_vals.append(d)

    np.fill_diagonal(dist_matrix, 0)

    if pairwise_vals:
        print(
            f"[{term_distance_mode}] dist min/max/mean = "
            f"{min(pairwise_vals):.4f}/{max(pairwise_vals):.4f}/{np.mean(pairwise_vals):.4f}"
        )
    else:
        print("Distance matrix built but has no pairwise distances (single item?)")

    # -----------------------------
    # Global PCoA ordination
    # -----------------------------
    try:
        coords, global_pcoa_info = _run_pcoa_layout(dist_matrix, n_components=2)
        print(
            "Global PCoA variance explained:",
            f"PCoA1={global_pcoa_info['variance_explained'][0]:.4f}, "
            f"PCoA2={global_pcoa_info['variance_explained'][1]:.4f}"
        )
        print(
            f"Global PCoA eigenvalue summary: "
            f"{global_pcoa_info['n_positive']} positive, "
            f"{global_pcoa_info['n_negative']} negative"
        )
    except Exception as e:
        return None, None, None, input_equiv_terms, f"Global PCoA failed: {e}"

    input_idx = len(cluster_terms)
    plot_metric_input_dist = dist_matrix[:-1, input_idx]
    plot_input_dist_2d = np.sqrt(
        (coords[:-1, 0] - coords[input_idx, 0]) ** 2
        + (coords[:-1, 1] - coords[input_idx, 1]) ** 2
    )

    plot_metric_input_dist_dict = {
        term: d for term, d in zip(cluster_terms, plot_metric_input_dist)
    }

    diag_df = pd.DataFrame(
        {
            "Term": cluster_terms,
            "PlotMetricInputDistance": plot_metric_input_dist,
            "Plot2DDistanceToInput": plot_input_dist_2d,
        }
    )

    print("\nDistance preservation check (global PCoA metric vs 2D plot):")
    print(diag_df[["PlotMetricInputDistance", "Plot2DDistanceToInput"]].corr(method="spearman"))

    if term_distance_mode != input_distance_mode:
        query_diag_df = pd.DataFrame(
            {
                "Term": cluster_terms,
                "QueryInputDistance": [input_dist_dict.get(t, np.nan) for t in cluster_terms],
                "Plot2DDistanceToInput": plot_input_dist_2d,
            }
        )
        print("\nQuery-metric vs global PCoA plotted distance check:")
        print(query_diag_df[["QueryInputDistance", "Plot2DDistanceToInput"]].corr(method="spearman"))

    # -----------------------------
    # Clustering comparison
    # -----------------------------
    term_dist = dist_matrix[: len(cluster_terms), : len(cluster_terms)].copy()
    np.fill_diagonal(term_dist, 0)
    n_terms = term_dist.shape[0]
    print(f"Term distance matrix shape: {term_dist.shape}")

    term_clusters = None
    clustering_runs = []
    chosen_cluster_note = "No clustering selected"

    if n_terms == 0:
        term_clusters = np.array([], dtype=int)

    elif n_terms == 1:
        term_clusters = np.array([-1], dtype=int)

    else:
        if "hdbscan" in cluster_methods:
            print("Evaluating HDBSCAN...")
            try:
                import hdbscan as hdbscan_lib

                labels = hdbscan_lib.HDBSCAN(
                    metric="precomputed",
                    min_cluster_size=hdbscan_min_cluster_size,
                    min_samples=hdbscan_min_samples,
                ).fit_predict(term_dist)

                summary = _cluster_summary(
                    labels,
                    term_dist,
                    method="hdbscan",
                    param=(
                        f"min_cluster_size={hdbscan_min_cluster_size};"
                        f"min_samples={hdbscan_min_samples}"
                    ),
                )
                summary["labels"] = labels.copy()
                clustering_runs.append(summary)

                print(
                    f"HDBSCAN clusters={summary['n_clusters']} "
                    f"unassigned={summary['unassigned_fraction']:.2f} "
                    f"largest={summary['largest_cluster_fraction']:.2f} "
                    f"sil={summary['silhouette']}"
                )
            except Exception as e:
                print(f"HDBSCAN unavailable or failed: {e}")

        if "agglo" in cluster_methods:
            print("Evaluating Agglomerative clustering...")
            for k in agglo_k_values:
                if k < 2 or k > n_terms:
                    continue
                try:
                    try:
                        clustering = AgglomerativeClustering(
                            n_clusters=int(k),
                            metric="precomputed",
                            linkage="average",
                        )
                    except TypeError:
                        clustering = AgglomerativeClustering(
                            n_clusters=int(k),
                            affinity="precomputed",
                            linkage="average",
                        )

                    labels = clustering.fit_predict(term_dist)

                    summary = _cluster_summary(
                        labels,
                        term_dist,
                        method="agglo",
                        param=f"k={k};linkage=average",
                    )
                    summary["labels"] = labels.copy()
                    clustering_runs.append(summary)

                    print(
                        f"Agglo k={k} linkage=average "
                        f"clusters={summary['n_clusters']} "
                        f"unassigned={summary['unassigned_fraction']:.2f} "
                        f"largest={summary['largest_cluster_fraction']:.2f} "
                        f"sil={summary['silhouette']}"
                    )
                except Exception as e:
                    print(f"Agglomerative k={k} failed: {e}")

        if clustering_runs:
            clustering_debug_df = pd.DataFrame(clustering_runs).drop(columns=["labels"], errors="ignore")
            clustering_debug_df["silhouette_filled"] = clustering_debug_df["silhouette"].fillna(-1.0)
            clustering_debug_df["adjusted_score"] = (
                clustering_debug_df["silhouette_filled"]
                - giant_cluster_penalty * clustering_debug_df["largest_cluster_fraction"]
                - 0.10 * clustering_debug_df["unassigned_fraction"]
            )

            clustering_debug_df = clustering_debug_df.sort_values(
                ["adjusted_score", "silhouette_filled", "n_clusters"],
                ascending=[False, False, False],
            ).reset_index(drop=True)

            print("\n=== Clustering comparison ===")
            print(clustering_debug_df.to_string(index=False))

            if save_clustering_debug_tsv:
                try:
                    clustering_debug_df.to_csv(save_clustering_debug_tsv, sep="\t", index=False)
                    print(f"Saved clustering comparison to {save_clustering_debug_tsv}")
                except Exception as e:
                    print(f"Could not save clustering debug TSV: {e}")

            best = _choose_best_clustering(
                clustering_debug_df,
                giant_cluster_penalty=giant_cluster_penalty,
                force_cluster_method=force_cluster_method,
            )

            if best is not None:
                chosen_method = best["method"]
                chosen_param = best["param"]
                chosen_cluster_note = f"Chosen clustering: {chosen_method} ({chosen_param})"
                print(f"\n{chosen_cluster_note}")

                matched = None
                for run in clustering_runs:
                    if run["method"] == chosen_method and run["param"] == chosen_param:
                        matched = run
                        break

                if matched is not None:
                    term_clusters = np.asarray(matched["labels"], dtype=int)
                else:
                    term_clusters = np.array([-1] * n_terms, dtype=int)
            else:
                term_clusters = np.array([-1] * n_terms, dtype=int)
        else:
            term_clusters = np.array([-1] * n_terms, dtype=int)

    if len(term_clusters) > 0:
        print("Cluster distribution:", pd.Series(term_clusters).value_counts().to_dict())
    else:
        print("Cluster distribution: {}")

    cluster_label_map, cluster_display_color_map, cluster_display_order = (
        build_cluster_display_map(term_clusters if len(term_clusters) > 0 else [-1])
    )

    cluster_df = cluster_df.copy()

    if len(term_clusters) == len(cluster_df):
        cluster_df["Cluster"] = term_clusters
    else:
        cluster_df["Cluster"] = -1

    cluster_df["ClusterDisplay"] = cluster_df["Cluster"].apply(
        lambda x: cluster_label_map.get(int(x), "Unassigned")
    )
    cluster_df["InputDistance"] = cluster_df[term_col_actual].map(input_dist_dict)

    # -----------------------------
    # Cluster labels for plotting
    # -----------------------------
    full_clusters = np.full(len(cluster_terms) + 1, -1, dtype=int)
    if term_clusters is not None and len(term_clusters) == len(cluster_terms):
        full_clusters[: len(cluster_terms)] = term_clusters

    # -----------------------------
    # Leading terms
    # -----------------------------
    leading_terms = []
    if len(cluster_terms) > 0:
        unique_clusters = [c for c in set(term_clusters) if c != -1]
        for cluster_label in unique_clusters:
            idxs = [i for i, c in enumerate(term_clusters) if c == cluster_label]
            valid_idxs = [i for i in idxs if i < len(cluster_df)]
            if not valid_idxs:
                continue

            idx_fdr_ok = [i for i in valid_idxs if cluster_fdr_values[i] <= max_fdr]
            chosen = idx_fdr_ok if idx_fdr_ok else valid_idxs
            sorted_idx = sorted(
                chosen,
                key=lambda i: (-len(cluster_df["InputGenes"].iloc[i]), cluster_fdr_values[i]),
            )

            for i in sorted_idx:
                leading_terms.append(
                    {
                        "Cluster": cluster_label,
                        "ClusterDisplay": cluster_label_map.get(cluster_label, str(cluster_label)),
                        "Term": cluster_terms[i],
                        "FDR": cluster_fdr_values[i] if i < len(cluster_fdr_values) else np.nan,
                        "GeneCount": len(cluster_term_sets[i]) if i < len(cluster_term_sets) else 0,
                        "Overlap": len(cluster_df["InputGenes"].iloc[i]) if i < len(cluster_df) else 0,
                        "OverlapPercentage": (
                            cluster_df["OverlapPercentage"].iloc[i]
                            if i < len(cluster_df) and "OverlapPercentage" in cluster_df
                            else 0.0
                        ),
                        "InputDistance": input_dist_dict.get(cluster_terms[i], np.nan),
                    }
                )

    leading_df = (
        pd.DataFrame(leading_terms).sort_values(
            ["Cluster", "Overlap", "FDR"],
            ascending=[True, False, True],
        )
        if leading_terms
        else pd.DataFrame(
            columns=[
                "Cluster",
                "ClusterDisplay",
                "Term",
                "FDR",
                "GeneCount",
                "Overlap",
                "OverlapPercentage",
                "InputDistance",
            ]
        )
    )

    if use_post_clustering_filter and not leading_df.empty:
        filtered_parts = []
        for cluster_label in leading_df["Cluster"].unique():
            part = leading_df[leading_df["Cluster"] == cluster_label]
            if not part.empty:
                try:
                    thr = np.percentile(part["OverlapPercentage"], overlap_percentile)
                except Exception:
                    thr = 0.0
                kept = part[part["OverlapPercentage"] >= thr]
                filtered_parts.append(kept)

        if filtered_parts:
            leading_df = pd.concat(filtered_parts).sort_values(
                ["Cluster", "Overlap", "FDR"],
                ascending=[True, False, True],
            )
        else:
            leading_df = pd.DataFrame(columns=leading_df.columns)

        if not leading_df.empty and save_leading_terms_tsv:
            try:
                leading_df.to_csv(save_leading_terms_tsv, sep="\t", index=False)
                print(f"Saved leading terms to {save_leading_terms_tsv}")
            except Exception as e:
                print(f"Warning: can't save leading terms TSV: {e}")
    representative_terms = (
        leading_df.groupby("Cluster", sort=False).head(1)["Term"].tolist()
        if not leading_df.empty
        else []
    )

    # -----------------------------
    # Nearest-to-input table
    # -----------------------------
    nearest_input_df = pd.DataFrame(
        {
            "Term": cluster_terms,
            "DisplayLabel": [after_colon(t) for t in cluster_terms],
            "Cluster": (
                term_clusters if len(term_clusters) == len(cluster_terms) else [-1] * len(cluster_terms)
            ),
            "InputDistance": [input_dist_dict.get(t, np.nan) for t in cluster_terms],
            "PlotMetricInputDistance": [
                plot_metric_input_dist_dict.get(t, np.nan) for t in cluster_terms
            ],
            "Overlap": [len(s & input_geneset) for s in cluster_term_sets],
            "GeneCount": [len(s) for s in cluster_term_sets],
            "OverlapCoefficient": [
                (len(input_geneset & s) / min(len(input_geneset), len(s)))
                if min(len(input_geneset), len(s)) > 0 else 0.0
                for s in cluster_term_sets
            ],
            "FDR": cluster_fdr_values,
            "OverlapPercentage": (
                cluster_df["OverlapPercentage"].tolist()
                if "OverlapPercentage" in cluster_df.columns
                else [np.nan] * len(cluster_terms)
            ),
        }
    ).sort_values(
        ["InputDistance", "Overlap", "FDR"],
        ascending=[True, False, True],
    ).reset_index(drop=True)

    nearest_input_df["ClusterDisplay"] = nearest_input_df["Cluster"].apply(
        lambda x: cluster_label_map.get(int(x), "Unassigned")
    )

    if save_nearest_input_tsv:
        try:
            nearest_input_df.to_csv(save_nearest_input_tsv, sep="\t", index=False)
            print(f"Saved nearest input table to {save_nearest_input_tsv}")
        except Exception as e:
            print(f"Warning: could not save nearest input TSV: {e}")

    nearest_terms = nearest_input_df.head(label_top_n_nearest)["Term"].tolist()

    forced_plot_terms = [t for t in cluster_terms if str(t).strip() in label_terms_full_clean]
    special_terms_in_data = [t for t in cluster_terms if str(t).strip() in label_terms_full_clean]

    input_distance_label_terms = pick_label_terms_for_plot(
        nearest_input_df,
        n=min(label_top_n_nearest, 12),
        force_terms=forced_plot_terms,
        include_cluster_representatives=True,
    )

    nearest_input_df["InputSimilarity"] = 1.0 - nearest_input_df["InputDistance"]
    nearest_input_df["PlotMetricInputSimilarity"] = 1.0 - nearest_input_df["PlotMetricInputDistance"]

    # -----------------------------
    # Selected assigned cluster overlap heatmap
    # -----------------------------
    cluster_heatmap_terms = []
    if save_cluster_overlap_heatmap:
        try:
            cluster_heatmap_terms = save_selected_cluster_overlap_heatmap(
                cluster_df=cluster_df,
                term_col_actual=term_col_actual,
                fdr_col_actual=fdr_col_actual,
                cluster_col="Cluster",
                cluster_heatmap_mode=cluster_heatmap_mode,
                gene_set_col=cluster_heatmap_gene_set_col,
                top_n=cluster_heatmap_top_n,
                out_prefix=save_cluster_overlap_heatmap,
                width=cluster_heatmap_width,
                height=cluster_heatmap_height,
                label_max_chars=70,
                title_text=None,
            )
        except Exception as e:
            print(f"Warning: could not build selected cluster heatmap: {e}")

    # -----------------------------
    # Input-equivalent term prep
    # -----------------------------
    input_equiv_term_names = []
    input_equiv_fdr_dict = {}

    if input_equiv_terms is not None and not input_equiv_terms.empty:
        input_equiv_term_names = (
            input_equiv_terms[term_col_actual]
            .fillna("")
            .astype(str)
            .str.strip()
            .tolist()
        )
        input_equiv_fdr_dict = dict(
            zip(
                input_equiv_terms[term_col_actual].astype(str).str.strip(),
                pd.to_numeric(input_equiv_terms[fdr_col_actual], errors="coerce"),
            )
        )

        if "Input-equivalent" not in cluster_display_order:
            cluster_display_order = ["Input-equivalent"] + [
                x for x in cluster_display_order if x != "Input-equivalent"
            ]

        if "Input-equivalent" not in cluster_display_color_map:
            cluster_display_color_map["Input-equivalent"] = "#000000"

    # -----------------------------
    # Build plotting DataFrame
    # -----------------------------
    full_plot_term_sets = cluster_term_sets + [input_geneset]

    try:
        plot_df = pd.DataFrame(
            {
                "PCoA1": coords[:, 0],
                "PCoA2": coords[:, 1],
                "Label": all_items,
                "Type": item_types,
                "Cluster": full_clusters,
                "ClusterDisplay": [
                    cluster_label_map.get(int(x), "Unassigned")
                    for x in full_clusters
                ],
                "GeneCount": [len(s) for s in full_plot_term_sets],
                "InputDistance": [
                    input_dist_dict.get(item, 0.0) if item != "Input Geneset" else 0.0
                    for item in all_items
                ],
                "PlotMetricInputDistance": [
                    plot_metric_input_dist_dict.get(item, 0.0) if item != "Input Geneset" else 0.0
                    for item in all_items
                ],
            }
        )
    except Exception as e:
        return None, None, None, None, leading_df, f"Failed building plotting dataframe: {e}"

    # Add input-equivalent terms to global PCoA with slight deterministic offsets
    if input_equiv_term_names:
        input_x = float(coords[input_idx, 0])
        input_y = float(coords[input_idx, 1])

        equiv_rows = []
        n_equiv = max(len(input_equiv_term_names), 1)
        radius = 0.015

        for j, t in enumerate(input_equiv_term_names):
            angle = 2.0 * math.pi * (j + 1) / n_equiv
            equiv_rows.append(
                {
                    "PCoA1": input_x + radius * math.cos(angle),
                    "PCoA2": input_y + radius * math.sin(angle),
                    "Label": t,
                    "Type": "Input-equivalent",
                    "Cluster": -999,
                    "ClusterDisplay": "Input-equivalent",
                    "GeneCount": len(input_geneset),
                    "InputDistance": 0.0,
                    "PlotMetricInputDistance": 0.0,
                }
            )

        plot_df = pd.concat([plot_df, pd.DataFrame(equiv_rows)], ignore_index=True)

    if plot_df.empty:
        return None, None, None, plot_df, leading_df, "No terms to plot after filtering."

    term_df = plot_df.copy()
    term_df["DisplayLabel"] = term_df["Label"].apply(after_colon)
    term_df.loc[term_df["Type"] == "Input Geneset", "DisplayLabel"] = "Query Geneset"

    term_df["ClusterRaw"] = term_df["Cluster"]
    term_df["Symbol"] = [
        "circle" if t == "Term"
        else ("diamond" if t == "Input Geneset" else "square")
        for t in term_df["Type"]
    ]

    overlap_dict = {t: len(s) for t, s in zip(cluster_terms, cluster_df["InputGenes"].tolist())}
    fdr_dict = {t: f for t, f in zip(cluster_terms, cluster_fdr_values)}
    overlap_pct_dict = {
        t: op
        for t, op in zip(
            cluster_terms,
            (
                cluster_df["OverlapPercentage"].tolist()
                if "OverlapPercentage" in cluster_df.columns
                else [np.nan] * len(cluster_terms)
            ),
        )
    }

    for t in input_equiv_term_names:
        overlap_dict[t] = len(input_geneset)
        fdr_dict[t] = input_equiv_fdr_dict.get(t, np.nan)
        overlap_pct_dict[t] = 100.0

    term_df["Overlap"] = term_df["Label"].map(overlap_dict).fillna(0)
    term_df["FDR"] = term_df["Label"].map(fdr_dict).fillna(np.nan)
    term_df["OverlapPercentage"] = term_df["Label"].map(overlap_pct_dict).fillna(np.nan)

    # -----------------------------
    # Scatter plots
    # -----------------------------
    terms_df = term_df[term_df["Type"].isin(["Term", "Input-equivalent"])].copy()
    input_df = term_df[term_df["Type"] == "Input Geneset"].copy()

    def apply_pub_style(fig, xlab="PCoA1", ylab="PCoA2"):
        fig.update_layout(
            template="simple_white",
            title=None,
            width=980,
            height=560,
            margin=dict(l=70, r=20, t=20, b=70),
            font=dict(family="Arial", size=15, color="black"),
            legend=dict(
                title=dict(text="Clusters"),
                orientation="h",
                yanchor="top",
                y=-0.20,
                xanchor="left",
                font=dict(size=12),
                itemsizing="constant",
                x=0,
            ),
        )

        fig.update_xaxes(
            title=xlab,
            showline=True,
            linewidth=1,
            linecolor="black",
            ticks="outside",
            ticklen=6,
            tickwidth=1,
            showgrid=True,
            gridcolor="rgba(0,0,0,0.08)",
            zeroline=False,
        )
        fig.update_yaxes(
            title=ylab,
            showline=True,
            linewidth=1,
            linecolor="black",
            ticks="outside",
            ticklen=6,
            tickwidth=1,
            showgrid=True,
            gridcolor="rgba(0,0,0,0.08)",
            zeroline=False,
        )
        fig.update_traces(
            marker=dict(opacity=0.90, line=dict(width=0.7, color="black")),
            selector=dict(mode="markers"),
        )
        return fig

    if terms_df.empty:
        fig_scatter = go.Figure()
    else:
        fig_scatter = px.scatter(
            terms_df,
            x="PCoA1",
            y="PCoA2",
            color="ClusterDisplay",
            symbol="Type",
            symbol_map={
                "Term": "circle",
                "Input-equivalent": "square",
            },
            category_orders={"ClusterDisplay": cluster_display_order},
            labels={"ClusterDisplay": "Term groups"},
            hover_name="DisplayLabel",
            hover_data={
                "Label": True,
                "ClusterDisplay": True,
                "Cluster": False,
                "ClusterRaw": False,
                "Overlap": True,
                "GeneCount": True,
                "FDR": True,
                "InputDistance": True,
                "PlotMetricInputDistance": False,
                "OverlapPercentage": True,
                "Type": True,
            },
            size="Overlap",
            size_max=30,                                       # change size of points here
            color_discrete_map=cluster_display_color_map,
            title=None,
        )

        max_overlap = max(terms_df["Overlap"].max(), 1)
        desired_max_px = 30                                     # change size of points here
        sizeref = 2.0 * max_overlap / (desired_max_px ** 2)

        fig_scatter.update_traces(
            marker=dict(
                sizemode="area",
                sizeref=sizeref,
                opacity=0.90,
                line=dict(width=0.7, color="black"),
            ),
            selector=dict(mode="markers"),
        )

    if not input_df.empty:
        fig_scatter.add_trace(
            go.Scatter(
                x=input_df["PCoA1"],
                y=input_df["PCoA2"],
                mode="markers",
                name="Query Geneset",
                marker=dict(
                    symbol="diamond",
                    size=20,
                    color="black",
                    line=dict(width=1, color="black"),
                ),
                customdata=np.column_stack([input_df["GeneCount"]]),
                hovertemplate=(
                    "Query Geneset<br>"
                    "PCoA1: %{x:.3f}<br>"
                    "PCoA2: %{y:.3f}<br>"
                    "GeneCount: %{customdata[0]}"
                    "<extra></extra>"
                ),
            )
        )

    fig_scatter = apply_pub_style(fig_scatter, xlab="PCoA1", ylab="PCoA2")

    # Clean legend labels like "Cluster A, Term" -> "Cluster A"
    seen_legend = set()
    for tr in fig_scatter.data:
        if tr.name == "Query Geneset":
            continue
    
        clean_name = tr.name.split(",")[0].strip()
        tr.name = clean_name
        tr.legendgroup = clean_name
    
        if clean_name in seen_legend:
            tr.showlegend = False
        else:
            seen_legend.add(clean_name)
    # -----------------------------
    # Direct input-similarity plot
    # -----------------------------
    fig_input_distance = None

    if input_equiv_term_names:
        equiv_nearest_df = pd.DataFrame(
            {
                "Term": input_equiv_term_names,
                "DisplayLabel": [after_colon(t) for t in input_equiv_term_names],
                "Cluster": [-999] * len(input_equiv_term_names),
                "InputDistance": [0.0] * len(input_equiv_term_names),
                "PlotMetricInputDistance": [0.0] * len(input_equiv_term_names),
                "Overlap": [len(input_geneset)] * len(input_equiv_term_names),
                "GeneCount": [len(input_geneset)] * len(input_equiv_term_names),
                "OverlapCoefficient": [1.0] * len(input_equiv_term_names),
                "FDR": [input_equiv_fdr_dict.get(t, np.nan) for t in input_equiv_term_names],
                "OverlapPercentage": [100.0] * len(input_equiv_term_names),
                "ClusterDisplay": ["Input-equivalent"] * len(input_equiv_term_names),
            }
        )
        nearest_input_df = pd.concat([equiv_nearest_df, nearest_input_df], ignore_index=True)

    nearest_input_df["InputSimilarity"] = 1.0 - nearest_input_df["InputDistance"]
    nearest_input_df["PlotMetricInputSimilarity"] = 1.0 - nearest_input_df["PlotMetricInputDistance"]

    if not nearest_input_df.empty:
        input_plot_df = nearest_input_df.copy()
        input_plot_df["DisplayLabelShort"] = input_plot_df["DisplayLabel"].apply(
            lambda s: shorten_label(s, 34)
        )

        fig_input_distance = px.scatter(
            input_plot_df,
            x="InputSimilarity",
            y="OverlapPercentage",
            color="ClusterDisplay",
            category_orders={"ClusterDisplay": cluster_display_order},
            labels={"ClusterDisplay": "Term groups"},
            size="Overlap",
            size_max=30,                       # change size of points here
            hover_name="DisplayLabel",
            hover_data={
                "Term": True,
                "ClusterDisplay": True,
                "Cluster": False,
                "Overlap": True,
                "GeneCount": True,
                "FDR": True,
                "PlotMetricInputDistance": True,
                "InputDistance": True,
                "InputSimilarity": True,
            },
            color_discrete_map=cluster_display_color_map,
            title=None,
        )

        max_overlap_input = max(input_plot_df["Overlap"].max(), 1)
        desired_max_px_input = 30                                             # change size of points here
        sizeref_input = 2.0 * max_overlap_input / (desired_max_px_input ** 2)

        fig_input_distance.update_traces(
            marker=dict(
                sizemode="area",
                sizeref=sizeref_input,
                opacity=0.75,
                line=dict(width=0.5, color="black"),
            ),
            selector=dict(mode="markers"),
        )

        for tr in fig_input_distance.data:
            if tr.name == "Unassigned":
                tr.marker.opacity = 0.30
                tr.marker.size = 6

        fig_input_distance = apply_pub_style(
            fig_input_distance,
            xlab=f"Input similarity (1 - {input_distance_mode} distance)",
            ylab="Overlap percentage",
        )

        input_annot_df = input_plot_df[input_plot_df["Term"].isin(input_distance_label_terms)].copy()

        similarity_cut = input_plot_df["InputSimilarity"].quantile(0.90)
        fig_input_distance.add_vline(
            x=similarity_cut,
            line_width=1,
            line_dash="dash",
            line_color="rgba(0,0,0,0.35)",
        )

        x_center = input_plot_df["InputSimilarity"].median()
        y_center = input_plot_df["OverlapPercentage"].median()

        for _, row in input_annot_df.iterrows():
            ax, ay = annotation_offset_from_center(
                row["InputSimilarity"],
                row["OverlapPercentage"],
                x_center=x_center,
                y_center=y_center,
                dx=22,
                dy=18,
            )
            fig_input_distance.add_annotation(
                x=row["InputSimilarity"],
                y=row["OverlapPercentage"],
                text=row["DisplayLabelShort"],
                showarrow=True,
                arrowhead=1,
                ax=ax,
                ay=ay,
                font=dict(size=10, color="black"),
                bgcolor="rgba(255,255,255,0.82)",
                bordercolor="rgba(0,0,0,0.15)",
                borderpad=2,
            )

    # -----------------------------
    # Global scatter annotations
    # -----------------------------
    annotate_terms = list(dict.fromkeys(representative_terms + nearest_terms + special_terms_in_data + input_equiv_term_names))

    try:
        annot_df = term_df[
            (term_df["Type"].isin(["Term", "Input-equivalent"]))
            & (term_df["Label"].isin(annotate_terms))
        ].copy()

        for _, row in annot_df.iterrows():
            fig_scatter.add_annotation(
                x=row["PCoA1"],
                y=row["PCoA2"],
                text=row["DisplayLabel"],
                showarrow=True,
                arrowhead=1,
                ax=18,
                ay=-22,
                font=dict(size=10, color="black"),
            )
    except Exception as e:
        print(f"Failed adding global scatter annotations: {e}")
    
    # -----------------------------
    # Network plot (publication-refined)
    # -----------------------------
    NETWORK_USE_DISPLAY_LABEL = True
    
    # Selection / density
    network_frac_per_cluster = float(network_frac_per_cluster)
    network_min_per_cluster = int(network_min_per_cluster)
    network_max_per_cluster = int(network_max_per_cluster)
    network_edge_distance_threshold = float(network_edge_distance_threshold)
    network_use_pcoa_positions = False       # spring layout works better for publication-style networks
    network_max_edges = None                 # keep None to avoid artificial disconnection
    
    # Layout tuning
    network_layout_seed = 42
    network_layout_k = 0.62
    network_layout_iterations = 500
    
    # Post-layout tuning
    green_cluster_label = "Cluster C"
    green_expand_x = 1.65    # spread green cluster more horizontally
    green_expand_y = 1.08    # mild vertical spread
    left_shift = -0.18       # move whole network left to make room for legend/annotation
    
    # Pull clusters closer to the main network while keeping separation
    cluster_pull_default = 0.82
    cluster_pull_map = {
        "Cluster A": 0.66,
        "Cluster B": 0.68,
        "Cluster C": 0.88,   # keep green a bit more open
        "Cluster D": 0.70,
        "Unassigned": 0.50,
        "Input-equivalent": 0.55,
    }
    
    # Extra handling for unassigned
    unassigned_pull_to_main = 0.55
    unassigned_dx = 0.00
    unassigned_dy = 0.00
    
    # Annotation placement
    network_legend_x = 1.02
    network_annotation_x = 1.02
    network_annotation_y = 0.72
    
    term_idx = {str(t).strip(): i for i, t in enumerate(cluster_terms)}
    input_global_idx = len(cluster_terms)
    input_equiv_term_set = set(input_equiv_term_names)
    
    network_terms = select_network_terms_from_clusters(
        leading_df=leading_df,
        nearest_terms=nearest_terms,
        special_terms=special_terms_in_data,
        frac_per_cluster=network_frac_per_cluster,
        min_per_cluster=network_min_per_cluster,
        max_per_cluster=network_max_per_cluster,
    )
    
    network_terms = list(dict.fromkeys(network_terms + input_equiv_term_names))
    
    # -----------------------------
    # Build graph
    # -----------------------------
    G = nx.Graph()
    
    for t in network_terms:
        t = str(t).strip()
    
        if t in input_equiv_term_set:
            cl = -999
            cl_display = "Input-equivalent"
            overlap_val = len(input_geneset)
            fdr_val = input_equiv_fdr_dict.get(t, np.nan)
            input_dist_val = 0.0
        else:
            i = term_idx.get(t)
            cl = int(term_clusters[i]) if (i is not None and i < len(term_clusters)) else -1
            cl_display = cluster_label_map.get(cl, "Unassigned")
            overlap_val = overlap_dict.get(t, 0)
            fdr_val = fdr_dict.get(t, np.nan)
            input_dist_val = input_dist_dict.get(t, np.nan)
    
        G.add_node(
            t,
            cluster=cl,
            cluster_display=cl_display,
            raw_label=t,
            display_label=after_colon(t),
            overlap=overlap_val,
            fdr=fdr_val,
            input_distance=input_dist_val,
        )
    
    # collect candidate edges
    candidate_edges = []
    for u, v in combinations(network_terms, 2):
        u_is_input_equiv = u in input_equiv_term_set
        v_is_input_equiv = v in input_equiv_term_set
    
        if u_is_input_equiv and v_is_input_equiv:
            d = 0.0
        elif u_is_input_equiv and (v in term_idx):
            d = float(dist_matrix[term_idx[v], input_global_idx])
        elif v_is_input_equiv and (u in term_idx):
            d = float(dist_matrix[term_idx[u], input_global_idx])
        else:
            iu, iv = term_idx.get(u), term_idx.get(v)
            if iu is None or iv is None:
                continue
            d = float(dist_matrix[iu, iv])
    
        sim = 1.0 - d
    
        if d <= network_edge_distance_threshold:
            candidate_edges.append(
                (u, v, {
                    "distance": d,
                    "weight": sim,
                    "similarity_pct": 100.0 * sim,
                })
            )
    
    # optional hard cap if ever needed
    if network_max_edges is not None and len(candidate_edges) > network_max_edges:
        candidate_edges = sorted(
            candidate_edges,
            key=lambda x: x[2]["weight"],
            reverse=True
        )[:network_max_edges]
    
    for u, v, edata in candidate_edges:
        if edata["weight"] > 0:
            G.add_edge(u, v, **edata)
    
    # -----------------------------
    # Layout
    # -----------------------------
    try:
        pos = nx.spring_layout(
            G,
            seed=network_layout_seed,
            k=network_layout_k,
            weight="weight",
            iterations=network_layout_iterations,
        )
    except Exception:
        pos = {n: (0.0, 0.0) for n in G.nodes()}
    
    # global center
    if len(pos) > 0:
        global_x = np.mean([xy[0] for xy in pos.values()])
        global_y = np.mean([xy[1] for xy in pos.values()])
    else:
        global_x, global_y = 0.0, 0.0
    
    # Pull cluster centroids toward the global center
    for cl_label in cluster_display_order:
        nodes_here = [n for n in G.nodes() if G.nodes[n].get("cluster_display") == cl_label]
        if not nodes_here:
            continue
    
        cx = np.mean([pos[n][0] for n in nodes_here])
        cy = np.mean([pos[n][1] for n in nodes_here])
    
        pull = cluster_pull_map.get(cl_label, cluster_pull_default)
        target_cx = global_x + pull * (cx - global_x)
        target_cy = global_y + pull * (cy - global_y)
    
        shift_x = target_cx - cx
        shift_y = target_cy - cy
    
        for n in nodes_here:
            x, y = pos[n]
            pos[n] = (x + shift_x, y + shift_y)
    
    # spread the green cluster a bit more so labels are less cramped
    green_nodes = [n for n in G.nodes() if G.nodes[n].get("cluster_display") == green_cluster_label]
    if len(green_nodes) >= 2:
        gx = np.mean([pos[n][0] for n in green_nodes])
        gy = np.mean([pos[n][1] for n in green_nodes])
        for n in green_nodes:
            x, y = pos[n]
            pos[n] = (
                gx + (x - gx) * green_expand_x,
                gy + (y - gy) * green_expand_y,
            )
    
    # bring unassigned a little closer to the main network
    unassigned_nodes = [n for n in G.nodes() if G.nodes[n].get("cluster_display") == "Unassigned"]
    main_nodes = [n for n in G.nodes() if G.nodes[n].get("cluster_display") != "Unassigned"]
    
    if unassigned_nodes and main_nodes:
        mx = np.mean([pos[n][0] for n in main_nodes])
        my = np.mean([pos[n][1] for n in main_nodes])
    
        for n in unassigned_nodes:
            x, y = pos[n]
            x = x + unassigned_pull_to_main * (mx - x) + unassigned_dx
            y = y + unassigned_pull_to_main * (my - y) + unassigned_dy
            pos[n] = (x, y)
    
    # shift everything slightly left so the right-side legend/box feels integrated
    for n in G.nodes():
        x, y = pos[n]
        pos[n] = (x + left_shift, y)
    
    # -----------------------------
    # Node summaries
    # -----------------------------
    for n in G.nodes():
        deg = G.degree(n)
        wdeg = sum(G[n][nbr]["weight"] for nbr in G.neighbors(n))
        G.nodes[n]["degree"] = int(deg)
        G.nodes[n]["weighted_degree"] = float(wdeg)
    
    top_hub_nodes = sorted(
        G.nodes(),
        key=lambda n: G.nodes[n]["weighted_degree"],
        reverse=True,
    )[:3]
    
    # -----------------------------
    # Edge traces
    # -----------------------------
    edge_list = list(G.edges(data=True))
    edge_sims = [edata["weight"] for _, _, edata in edge_list]
    edge_widths = _rescale(edge_sims, out_min=0.6, out_max=3.0) if edge_sims else []
    
    edge_traces = []
    edge_hover_traces = []
    
    for (u, v, edata), w in zip(edge_list, edge_widths):
        x0, y0 = pos[u]
        x1, y1 = pos[v]
    
        edge_traces.append(
            go.Scatter(
                x=[x0, x1, None],
                y=[y0, y1, None],
                mode="lines",
                line=dict(width=float(w), color="rgba(80,80,80,0.18)"),
                hoverinfo="skip",
                showlegend=False,
            )
        )
    
        edge_hover_traces.append(
            go.Scatter(
                x=[(x0 + x1) / 2.0],
                y=[(y0 + y1) / 2.0],
                mode="markers",
                marker=dict(
                    size=max(float(w) * 3.0, 8.0),
                    color="rgba(0,0,0,0)",
                ),
                hovertemplate=(
                    f"{after_colon(u)}"
                    f"<br>↔ {after_colon(v)}"
                    f"<br>Similarity score: {edata['similarity_pct']:.1f}%"
                    f"<br>Distance: {edata['distance']:.3f}"
                    "<extra></extra>"
                ),
                showlegend=False,
            )
        )
    
    # -----------------------------
    # Node traces
    # -----------------------------
    node_names = list(G.nodes())
    node_weighted_degree = np.array(
        [G.nodes[n]["weighted_degree"] for n in node_names],
        dtype=float
    )
    node_sizes = _rescale(node_weighted_degree, out_min=10, out_max=26) if len(node_names) else np.array([])
    node_size_map = {n: float(s) for n, s in zip(node_names, node_sizes)}
    
    node_traces = []
    for cl_label in cluster_display_order:
        nodes_here = [n for n in G.nodes() if G.nodes[n].get("cluster_display") == cl_label]
        if not nodes_here:
            continue
    
        node_x = [pos[n][0] for n in nodes_here]
        node_y = [pos[n][1] for n in nodes_here]
        node_sizes_here = [node_size_map.get(n, 12.0) for n in nodes_here]
    
        customdata = np.array([
            [
                G.nodes[n]["display_label"],
                G.nodes[n]["cluster_display"],
                G.nodes[n]["overlap"],
                G.nodes[n]["fdr"] if pd.notna(G.nodes[n]["fdr"]) else np.nan,
                G.nodes[n]["input_distance"] if pd.notna(G.nodes[n]["input_distance"]) else np.nan,
                G.nodes[n]["degree"],
                G.nodes[n]["weighted_degree"],
            ]
            for n in nodes_here
        ], dtype=object)
    
        node_traces.append(
            go.Scatter(
                x=node_x,
                y=node_y,
                mode="markers",
                name=cl_label,
                marker=dict(
                    size=node_sizes_here,
                    color=cluster_display_color_map.get(cl_label, "#BDBDBD"),
                    line=dict(width=1.0, color="rgba(0,0,0,0.70)"),
                    opacity=0.95,
                ),
                customdata=customdata,
                hovertemplate=(
                    "Term: %{customdata[0]}"
                    "<br>Cluster: %{customdata[1]}"
                    "<br>Overlap: %{customdata[2]}"
                    "<br>FDR: %{customdata[3]}"
                    "<br>Input distance: %{customdata[4]}"
                    "<br>Connections: %{customdata[5]}"
                    "<br>Total similarity score: %{customdata[6]:.2f}"
                    "<extra></extra>"
                ),
            )
        )
    
    # -----------------------------
    # Figure
    # -----------------------------
    fig_network = go.Figure(
        data=edge_traces + edge_hover_traces + node_traces,
        layout=go.Layout(
            title=None,
            showlegend=True,
            hovermode="closest",
            template="simple_white",
            width=1250,
            height=850,
            margin=dict(l=40, r=260, t=30, b=30),
            legend=dict(
                title=dict(text="Clusters"),
                orientation="v",
                x=network_legend_x,
                y=1.00,
                xanchor="left",
                yanchor="top",
                font=dict(size=12),
            ),
            plot_bgcolor="white",
            paper_bgcolor="white",
            font=dict(family="Arial", size=12, color="black"),
        ),
    )
    
    fig_network.update_xaxes(visible=False)
    fig_network.update_yaxes(visible=False)
    
    # -----------------------------
    # Labels (only selected ones, with annotations)
    # -----------------------------
    label_nodes = set()
    label_nodes.update([n for n in G.nodes() if str(n).strip() in label_terms_full_clean])
    label_nodes.update([n for n in G.nodes() if n in input_equiv_term_set])
    
    # add one representative hub per cluster
    for cl_label in cluster_display_order:
        nodes_here = [n for n in G.nodes() if G.nodes[n].get("cluster_display") == cl_label]
        if not nodes_here:
            continue
        best = max(nodes_here, key=lambda n: G.nodes[n]["weighted_degree"])
        label_nodes.add(best)
    
    # also keep top overall hubs
    label_nodes.update(top_hub_nodes)
    
    if len(pos) > 0:
        x_center = np.mean([xy[0] for xy in pos.values()])
        y_center = np.mean([xy[1] for xy in pos.values()])
    else:
        x_center, y_center = 0.0, 0.0
    
    for n in label_nodes:
        x, y = pos[n]
    
        text_label = (
            G.nodes[n].get("display_label", after_colon(n))
            if NETWORK_USE_DISPLAY_LABEL else G.nodes[n].get("raw_label", n)
        )
        text_label = shorten_label(text_label, max_chars=34)
    
        ax = 22 if x < x_center else -22
        ay = -18 if y < y_center else 18
    
        fig_network.add_annotation(
            x=x,
            y=y,
            text=text_label,
            showarrow=True,
            arrowhead=0,
            arrowsize=1,
            arrowwidth=0.8,
            arrowcolor="rgba(0,0,0,0.30)",
            ax=ax,
            ay=ay,
            font=dict(size=10, color="black"),
            bgcolor="rgba(255,255,255,0.45)",
            bordercolor="rgba(0,0,0,0.05)",
            borderpad=1,
        )
    
    # -----------------------------
    # Annotation box below legend
    # -----------------------------
    n_nodes_total = G.number_of_nodes()
    n_edges_total = G.number_of_edges()
    n_intercluster_edges = sum(
        1 for u, v in G.edges()
        if G.nodes[u].get("cluster_display") != G.nodes[v].get("cluster_display")
    )
    
    hub_lines = [
        f"{i}. {shorten_label(after_colon(n), max_chars=30)} (n={G.nodes[n]['degree']})"
        for i, n in enumerate(top_hub_nodes, start=1)
    ]
    
    network_box_text = (
        "<b>Network overview</b><br>"
        f"Nodes: {n_nodes_total}<br>"
        f"Edges: {n_edges_total}<br>"
        f"Between-cluster edges: {n_intercluster_edges}<br><br>"
        "<b>Top connected terms</b><br>"
        + "<br>".join(hub_lines)
    )
    
    fig_network.add_annotation(
        xref="paper",
        yref="paper",
        x=network_annotation_x,
        y=network_annotation_y,
        xanchor="left",
        yanchor="top",
        text=network_box_text,
        showarrow=False,
        align="left",
        font=dict(size=9, color="black"),
        bgcolor="rgba(255,255,255,0.55)",
        bordercolor="rgba(0,0,0,0.05)",
        borderpad=4,
    )
    # -----------------------------
    # Notes
    # -----------------------------
    note_lines = []
    note_lines.append(f"term metric: {term_distance_mode}")
    note_lines.append(f"input ranking: {input_distance_mode}")

    note_text = "<br>".join(note_lines)

    if note_text:
        for fig in (fig_scatter, fig_network, fig_input_distance):
            if fig is None:
                continue
            try:
                fig.add_annotation(
                    xref="paper",
                    yref="paper",
                    x=0.5,
                    y=1.08,
                    text=note_text,
                    showarrow=False,
                    font=dict(size=11, color="gray"),
                    align="center",
                )
            except Exception:
                pass

    # -----------------------------
    # Save HTML
    # -----------------------------
    if save_html_scatter:
        try:
            fig_scatter.write_html(save_html_scatter)
            print(f"Saved global scatter HTML to {save_html_scatter}")
        except Exception as e:
            print(f"Warning: could not write global scatter HTML: {e}")

    if save_html_network:
        try:
            fig_network.write_html(save_html_network)
            print(f"Saved network HTML to {save_html_network}")
        except Exception as e:
            print(f"Warning: could not write network HTML: {e}")

    if save_svg_network:
        try:
            fig_network.write_image(
                save_svg_network,
                format="svg",
                width=1450,
                height=980
            )
            print(f"Saved network SVG to {save_svg_network}")
        except Exception as e:
            print(f"Warning: could not write network SVG: {e}")

    if save_html_input_distance and fig_input_distance is not None:
        try:
            fig_input_distance.write_html(save_html_input_distance)
            print(f"Saved input-distance plot to {save_html_input_distance}")
        except Exception as e:
            print(f"Warning: could not write input-distance HTML: {e}")

    # -----------------------------
    # Final return
    # -----------------------------
    return fig_scatter, fig_network, fig_input_distance, plot_df, leading_df, None


