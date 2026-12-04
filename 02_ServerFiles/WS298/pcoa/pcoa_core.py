from __future__ import annotations

import io
import html
import logging
import math
import os
import re
from dataclasses import dataclass, field
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd
import networkx as nx
import plotly.express as px
import plotly.graph_objects as go
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics import adjusted_rand_score, silhouette_score

from scipy.cluster.hierarchy import linkage, leaves_list, dendrogram
from scipy import sparse
from scipy.spatial import cKDTree
from scipy.spatial.distance import pdist
import matplotlib.pyplot as plt
from matplotlib import gridspec
from matplotlib.colors import Normalize


LOGGER = logging.getLogger(__name__)

CACHE_REUSE_WARNING = (
    "Cached analytical state was reused; file loading, pairwise distances, PCoA, "
    "and clustering were not recomputed."
)


LEADING_TERM_COLUMNS = [
    "Cluster",
    "ClusterDisplay",
    "Term",
    "RepresentativeTerm",
    "FDR",
    "MinimumFDR",
    "GeneCount",
    "Overlap",
    "TermCoveragePercentage",
    "InputCoveragePercentage",
    "OverlapCoefficient",
    "OverlapPercentage",
    "InputDistance",
    "MergedGroupSize",
    "MergedTerms",
    "IndividualFDRValues",
    "RepresentativeSelectionRule",
]


@dataclass
class AnalysisState:
    """Reusable analytical state for figure-only reruns.

    The service may cache this object per uploaded run.  It deliberately contains
    analytical data only; generated files and request-specific paths do not belong
    in cached state.
    """

    input_file_identity: str | None = None
    parameter_signature: dict[str, Any] = field(default_factory=dict)
    validated_input: pd.DataFrame = field(default_factory=pd.DataFrame)
    resolved_columns: dict[str, str] = field(default_factory=dict)
    input_validation: dict[str, Any] = field(default_factory=dict)
    filter_stages: list[dict[str, Any]] = field(default_factory=list)
    analysis_warnings: list[str] = field(default_factory=list)
    input_geneset: set[str] = field(default_factory=set)
    terms: pd.DataFrame = field(default_factory=pd.DataFrame)
    input_equivalent_terms: pd.DataFrame = field(default_factory=pd.DataFrame)
    distance_matrix: np.ndarray = field(default_factory=lambda: np.empty((0, 0)))
    term_distance_matrix: np.ndarray = field(default_factory=lambda: np.empty((0, 0)))
    coordinates: np.ndarray = field(default_factory=lambda: np.empty((0, 2)))
    pcoa_info: dict[str, Any] = field(default_factory=dict)
    cluster_labels: np.ndarray = field(default_factory=lambda: np.array([], dtype=int))
    clustering_diagnostics: pd.DataFrame = field(default_factory=pd.DataFrame)
    clustering_sensitivity: dict[str, Any] = field(default_factory=dict)
    input_distances: dict[str, float] = field(default_factory=dict)


@dataclass
class PCoAResult:
    scatter: go.Figure | None
    network: go.Figure | None
    input_similarity: go.Figure | None
    plot_data: pd.DataFrame
    leading_terms: pd.DataFrame
    error: str | None
    warnings: list[str] = field(default_factory=list)
    diagnostics: dict[str, Any] = field(default_factory=dict)
    artifacts: dict[str, Any] = field(default_factory=dict)


def _dataframe_tsv_bytes(df: pd.DataFrame, *, index: bool = False) -> bytes:
    return df.to_csv(sep="\t", index=index).encode("utf-8")


def _read_file_bytes(path):
    return Path(path).read_bytes() if path and Path(path).is_file() else None


def _empty_leading_terms() -> pd.DataFrame:
    return pd.DataFrame(columns=LEADING_TERM_COLUMNS)


def _empty_result(
    message: str,
    *,
    warnings: Iterable[str] | None = None,
    diagnostics: dict[str, Any] | None = None,
    artifacts: dict[str, Any] | None = None,
) -> PCoAResult:
    diagnostics_out = dict(diagnostics or {})
    artifacts_out = dict(artifacts or {})
    filter_stages = diagnostics_out.get("filter_stages")
    if filter_stages is not None and not artifacts_out.get("filter_stages_tsv"):
        stage_df = pd.DataFrame(
            filter_stages,
            columns=[
                "stage_name",
                "count_before",
                "count_removed",
                "count_remaining",
                "parameter",
                "affects",
            ],
        )
        artifacts_out["filter_stages_tsv"] = _dataframe_tsv_bytes(stage_df)
    return PCoAResult(
        scatter=None,
        network=None,
        input_similarity=None,
        plot_data=pd.DataFrame(),
        leading_terms=_empty_leading_terms(),
        error=str(message),
        warnings=list(warnings or []),
        diagnostics=diagnostics_out,
        artifacts=artifacts_out,
    )


def _structured_pcoa_run(func):
    """Convert unexpected failures into the stable public result contract."""
    from functools import wraps

    @wraps(func)
    def wrapped(*args, **kwargs):
        try:
            result = func(*args, **kwargs)
            if isinstance(result, PCoAResult):
                return result
            LOGGER.error("Internal contract violation: %s returned %r", func.__name__, type(result))
            return _empty_result("Analysis failed because an internal result contract was violated.")
        except Exception as exc:  # last-resort boundary; detailed context goes to logs
            LOGGER.exception("Unexpected PCoA analysis failure")
            return _empty_result(f"Analysis failed: {exc}")

    return wrapped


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
    """Compatibility helper for optional columns only.

    Required analytical columns are resolved by ``load_and_validate_input`` and
    must never pass through this placeholder-producing helper.
    """
    found = _find_column(df, candidates, default=None)
    if found is not None:
        return found
    df[col_name] = fill_value
    return col_name


def _required_column_candidates(
    *,
    overlapped_col="OverlappedID",
    unique_input_col="uniqueIDofInput",
    unique_term_col="uniqueIDofCuratedset",
    term_col="Term",
    fdr_col="FDR",
):
    return {
        "overlap genes": [
            overlapped_col,
            "OverlappedID",
            "overlappedid",
            "Overlapped Id",
            "OverlapIDs",
            "OverlapID",
            "Overlapped",
        ],
        "input-only genes": [
            unique_input_col,
            "uniqueIDofInput",
            "unique_id_of_input",
            "UIDofInput",
            "UID1",
            "uniqueinput",
            "uniqueinputid",
        ],
        "curated-term-only genes": [
            unique_term_col,
            "uniqueIDofCuratedset",
            "unique_id_of_curatedset",
            "UIDofCuratedSet",
            "UID2",
            "uniqueterm",
        ],
        "term name": [term_col, "Term", "term", "SetName", "setname", "Set Name"],
        "FDR": [fdr_col, "FDR", "fdr", "BH", "Fdr"],
    }


def load_and_validate_input(
    input_file,
    *,
    sheet_name=0,
    overlapped_col="OverlappedID",
    unique_input_col="uniqueIDofInput",
    unique_term_col="uniqueIDofCuratedset",
    term_col="Term",
    fdr_col="FDR",
    max_upload_bytes=None,
    max_terms=None,
):
    """Load a supported WormExp table and resolve all required logical columns."""
    path = os.fspath(input_file)
    lower_name = path.lower()

    if max_upload_bytes is not None:
        size = os.path.getsize(path)
        if size > int(max_upload_bytes):
            raise ValueError(
                f"Input file is too large ({size:,} bytes); configured maximum is "
                f"{int(max_upload_bytes):,} bytes."
            )

    if lower_name.endswith(".csv.gz"):
        df = pd.read_csv(path, sep=",", compression="gzip", dtype=str)
    elif lower_name.endswith((".tsv.gz", ".txt.gz")):
        df = pd.read_csv(path, sep="\t", compression="gzip", dtype=str)
    elif lower_name.endswith(".gz"):
        raise ValueError(
            "Unsupported compressed input format. Use .csv.gz, .tsv.gz, or .txt.gz."
        )
    elif lower_name.endswith((".tsv", ".txt")):
        df = pd.read_csv(path, sep="\t", dtype=str)
    elif lower_name.endswith(".csv"):
        df = pd.read_csv(path, sep=",", dtype=str)
    elif lower_name.endswith(".xlsx"):
        df = pd.read_excel(path, sheet_name=sheet_name, engine="openpyxl", dtype=str)
    elif lower_name.endswith(".xls"):
        try:
            df = pd.read_excel(path, sheet_name=sheet_name, engine="xlrd", dtype=str)
        except Exception as excel_exc:
            # Historical WormExp exports sometimes used an .xls suffix for TSV.
            LOGGER.warning("Excel .xls load failed; trying legacy TSV fallback: %s", excel_exc)
            df = pd.read_csv(path, sep="\t", dtype=str)
    else:
        # Preserve the historical permissive path, but use controlled delimiter
        # detection and let the required-column check validate the result.
        df = pd.read_csv(path, sep=None, engine="python", dtype=str)

    if df.empty:
        raise ValueError("The uploaded enrichment table contains no rows.")
    if len(df.columns) == 1:
        gene_id_pattern = re.compile(r"WBGene\d{8}", re.IGNORECASE)
        header_is_gene_id = bool(gene_id_pattern.fullmatch(str(df.columns[0]).strip()))
        sample = df.iloc[:20, 0].dropna().astype(str).str.strip()
        sample_is_gene_ids = bool(
            len(sample) and sample.map(lambda value: bool(gene_id_pattern.fullmatch(value))).mean() >= 0.8
        )
        if header_is_gene_id or sample_is_gene_ids:
            raise ValueError(
                "This is a gene-ID list, not a WormExp enrichment-results table. "
                "Upload the gene list on the WormExp home page, run enrichment, "
                "then use Run PCoA on those results."
            )
    if max_terms is not None and len(df) > int(max_terms):
        raise ValueError(
            f"Input contains {len(df):,} enrichment terms; configured maximum is "
            f"{int(max_terms):,}. The analysis was rejected before pairwise allocation."
        )

    candidates = _required_column_candidates(
        overlapped_col=overlapped_col,
        unique_input_col=unique_input_col,
        unique_term_col=unique_term_col,
        term_col=term_col,
        fdr_col=fdr_col,
    )
    resolved = {
        logical: _find_column(df, aliases, default=None)
        for logical, aliases in candidates.items()
    }
    missing = [logical for logical, actual in resolved.items() if actual is None]
    if missing:
        available = ", ".join(map(str, df.columns)) or "(none)"
        raise ValueError(
            f"Missing required WormExp columns: {', '.join(missing)}. "
            f"Available columns: {available}"
        )

    return df, resolved


def construct_gene_sets(df, resolved_columns):
    """Parse row-level fields without applying a row-wise operation to emptiness."""
    if df is None or df.empty:
        return pd.DataFrame(columns=list(df.columns) if df is not None else [])
    out = df.copy()
    overlap_col = resolved_columns["overlap genes"]
    input_only_col = resolved_columns["input-only genes"]
    term_only_col = resolved_columns["curated-term-only genes"]
    out["InputGenes"] = out[overlap_col].fillna("").apply(_parse_set_cell)
    out["UniqueGenes"] = out[input_only_col].fillna("").apply(_parse_set_cell)
    out["UniqueTermGenes"] = out[term_only_col].fillna("").apply(_parse_set_cell)
    out["TermGenes"] = [
        set(overlap) | set(term_only)
        for overlap, term_only in zip(out["InputGenes"], out["UniqueTermGenes"])
    ]
    return out


def _record_filter_stage(stages, name, before, after, parameter, affects):
    stages.append(
        {
            "stage_name": str(name),
            "count_before": int(before),
            "count_removed": int(before - after),
            "count_remaining": int(after),
            "parameter": str(parameter),
            "affects": str(affects),
        }
    )


def filter_terms(df, mask, *, stages, name, parameter, affects):
    """Apply one transparent filtering stage and record survivor counts."""
    before = len(df)
    out = df.loc[mask].copy().reset_index(drop=True)
    _record_filter_stage(stages, name, before, len(out), parameter, affects)
    return out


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


def set_distance(
    a,
    b,
    mode="jaccard",
    w=None,
    alpha=0.7,
    beta=0.3,
    symmetric_tversky=False,
):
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
        if symmetric_tversky:
            return 0.5 * (
                tversky_distance(a, b, alpha=alpha, beta=beta)
                + tversky_distance(b, a, alpha=alpha, beta=beta)
            )
        return tversky_distance(a, b, alpha=alpha, beta=beta)

    raise ValueError(f"Unknown distance mode: {mode}")


def term_set_distance(a, b, mode="jaccard", w=None, alpha=0.7, beta=0.3):
    """Distance for symmetric term-term ordination, clustering, and networks."""
    return set_distance(
        a,
        b,
        mode=mode,
        w=w,
        alpha=alpha,
        beta=beta,
        symmetric_tversky=True,
    )


def query_set_distance(query, term, mode="jaccard", w=None, alpha=0.7, beta=0.3):
    """Directional query-to-term distance used only for query ranking."""
    return set_distance(
        query,
        term,
        mode=mode,
        w=w,
        alpha=alpha,
        beta=beta,
        symmetric_tversky=False,
    )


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
        out[term] = query_set_distance(
            input_geneset,
            geneset,
            mode=mode,
            w=gene_w,
            alpha=alpha,
            beta=beta,
        )
    return out


def calculate_distances(
    term_sets,
    input_geneset,
    *,
    mode="jaccard",
    weighting="tfidf",
    alpha=0.7,
    beta=0.3,
):
    """Build row-order-invariant symmetric analytical distance matrices."""
    term_sets = [set(s) for s in term_sets]
    input_geneset = set(input_geneset)
    all_sets = term_sets + [input_geneset]
    weights = None
    if str(mode).lower() in {"weighted", "weighted_jaccard", "jaccard_weighted"}:
        weights = build_gene_weights(all_sets, scheme=weighting)

    # Binary gene incidence gives every pair's intersection in one sparse
    # matrix product. The formulas below match term_set_distance, including
    # empty sets and the weighted zero-denominator fallback.
    n_items = len(all_sets)
    gene_index = {gene: index for index, gene in enumerate(set().union(*all_sets))}
    rows = [row for row, genes in enumerate(all_sets) for _ in genes]
    cols = [gene_index[gene] for genes in all_sets for gene in genes]
    incidence = sparse.csr_matrix(
        (np.ones(len(rows), dtype=np.int32), (rows, cols)),
        shape=(n_items, len(gene_index)),
    )
    counts = np.asarray(incidence.sum(axis=1), dtype=float).ravel()
    intersection = (incidence @ incidence.T).toarray().astype(float)
    union = counts[:, None] + counts[None, :] - intersection
    mode = str(mode).lower()
    if mode == "jaccard":
        matrix = np.zeros_like(intersection)
        np.divide(intersection, union, out=matrix, where=union > 0)
        matrix = np.where(union > 0, 1.0 - matrix, 0.0)
    elif mode in {"weighted", "weighted_jaccard", "jaccard_weighted"}:
        gene_weights = np.zeros(len(gene_index), dtype=float)
        for gene, index in gene_index.items():
            gene_weights[index] = weights.get(gene, 0.0)
        weighted_intersection = (
            incidence.multiply(gene_weights) @ incidence.T
        ).toarray()
        weighted_counts = np.asarray(incidence @ gene_weights).ravel()
        weighted_union = (
            weighted_counts[:, None] + weighted_counts[None, :]
            - weighted_intersection
        )
        similarity = np.zeros_like(weighted_intersection)
        np.divide(weighted_intersection, weighted_union, out=similarity,
                  where=weighted_union > 0)
        fallback = np.zeros_like(intersection)
        np.divide(intersection, union, out=fallback, where=union > 0)
        fallback = np.where(union > 0, fallback, 1.0)
        matrix = 1.0 - np.where(weighted_union > 0, similarity, fallback)
    elif mode == "tversky":
        only_a = counts[:, None] - intersection
        only_b = counts[None, :] - intersection
        forward_denom = intersection + alpha * only_a + beta * only_b
        reverse_denom = intersection + alpha * only_b + beta * only_a
        forward = np.zeros_like(intersection)
        reverse = np.zeros_like(intersection)
        np.divide(intersection, forward_denom, out=forward,
                  where=forward_denom != 0)
        np.divide(intersection, reverse_denom, out=reverse,
                  where=reverse_denom != 0)
        forward = np.where(forward_denom != 0, 1.0 - forward, 0.0)
        reverse = np.where(reverse_denom != 0, 1.0 - reverse, 0.0)
        matrix = 0.5 * (forward + reverse)
    else:
        raise ValueError(f"Unknown distance mode: {mode}")
    np.fill_diagonal(matrix, 0.0)
    term_matrix = matrix[: len(term_sets), : len(term_sets)].copy()
    return matrix, term_matrix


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
        except Exception as exc:
            LOGGER.warning("Silhouette calculation failed for %s (%s): %s", method, param, exc)
            sil = np.nan

    return {
        "method": method,
        "param": param,
        "n_clusters": n_clusters,
        "assigned_fraction": 1.0 - unassigned_fraction,
        "unassigned_fraction": unassigned_fraction,
        "largest_cluster_fraction": largest_cluster_fraction,
        "silhouette": sil,
    }


def _score_clustering_runs(results_df, giant_cluster_penalty):
    """Reward coverage modestly while still penalising an oversized cluster."""
    scored = results_df.copy()
    scored["assigned_fraction"] = 1.0 - scored["unassigned_fraction"]
    scored["silhouette_filled"] = scored["silhouette"].fillna(-1.0)
    scored["coverage_bonus"] = 0.15 * scored["assigned_fraction"]
    scored["adjusted_score"] = (
        scored["silhouette_filled"] + scored["coverage_bonus"]
        - float(giant_cluster_penalty) * scored["largest_cluster_fraction"]
    )
    scored["high_noise"] = scored["unassigned_fraction"] > 0.5
    return scored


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

    df = _score_clustering_runs(df, giant_cluster_penalty)

    df = df.sort_values(
        ["adjusted_score", "silhouette_filled", "n_clusters"],
        ascending=[False, False, False],
    )

    return df.iloc[0].to_dict()


def _normalize_cluster_methods(cluster_methods):
    if cluster_methods is None:
        return ("hdbscan", "agglo")
    if isinstance(cluster_methods, str):
        value = cluster_methods.strip().lower()
        if value in {"auto", "automatic", "compare"}:
            return ("hdbscan", "agglo")
        cluster_methods = (value,)
    normalized = []
    for method in cluster_methods:
        value = str(method).strip().lower()
        if value in {"agglomerative", "agglomeration"}:
            value = "agglo"
        if value not in normalized:
            normalized.append(value)
    return tuple(normalized)


def perform_clustering(
    term_dist,
    *,
    cluster_methods=("hdbscan", "agglo"),
    agglo_k_values=(2, 3),
    hdbscan_min_cluster_sizes=(5, 8, 10, 15),
    hdbscan_min_samples_values=(2, 3, 5, 8, 10),
    force_cluster_method=None,
    giant_cluster_penalty=0.35,
):
    """Evaluate all valid requested cluster configurations through one scorer."""
    matrix = np.asarray(term_dist, dtype=float)
    n_terms = matrix.shape[0]
    warnings = []
    if n_terms == 0:
        return np.array([], dtype=int), pd.DataFrame(), None, warnings
    if n_terms == 1:
        return np.array([-1], dtype=int), pd.DataFrame(), None, warnings

    methods = _normalize_cluster_methods(cluster_methods)
    force = str(force_cluster_method).strip().lower() if force_cluster_method else None
    if force in {"agglomerative", "agglomeration"}:
        force = "agglo"
    runs = []
    hdbscan_run_count = 0

    if "hdbscan" in methods:
        try:
            import hdbscan as hdbscan_lib
        except Exception as exc:
            warning = f"HDBSCAN is unavailable ({exc}); continuing with available clustering methods."
            warnings.append(warning)
            LOGGER.warning(warning)
        else:
            sizes = list(dict.fromkeys(int(value) for value in hdbscan_min_cluster_sizes))
            samples_values = list(dict.fromkeys(hdbscan_min_samples_values))
            for min_size in sizes:
                if min_size < 2 or min_size > n_terms:
                    continue
                for min_samples in samples_values:
                    if min_samples is not None:
                        min_samples = int(min_samples)
                        if min_samples < 1 or min_samples > n_terms:
                            continue
                    try:
                        model = hdbscan_lib.HDBSCAN(
                            metric="precomputed",
                            min_cluster_size=min_size,
                            min_samples=min_samples,
                        )
                        labels = model.fit_predict(matrix)
                        param = f"min_cluster_size={min_size};min_samples={min_samples}"
                        summary = _cluster_summary(labels, matrix, method="hdbscan", param=param)
                        persistence = getattr(model, "cluster_persistence_", None)
                        persistence_values = (
                            [float(value) for value in persistence]
                            if persistence is not None else []
                        )
                        summary["cluster_persistence"] = persistence_values
                        summary["mean_cluster_persistence"] = (
                            float(np.mean(persistence_values)) if persistence_values else None
                        )
                        summary["parameters"] = {
                            "min_cluster_size": min_size,
                            "min_samples": min_samples,
                        }
                        summary["labels"] = np.asarray(labels, dtype=int)
                        runs.append(summary)
                        hdbscan_run_count += 1
                    except Exception as exc:
                        warning = (
                            f"HDBSCAN configuration min_cluster_size={min_size}, "
                            f"min_samples={min_samples} failed: {exc}"
                        )
                        warnings.append(warning)
                        LOGGER.warning(warning)

    use_agglo = "agglo" in methods
    if "hdbscan" in methods and hdbscan_run_count == 0 and not use_agglo:
        warning = (
            "HDBSCAN produced no usable configuration; continuing with "
            "agglomerative clustering as the available fallback."
        )
        warnings.append(warning)
        LOGGER.warning(warning)
        use_agglo = True

    if use_agglo:
        for k in dict.fromkeys(int(value) for value in agglo_k_values):
            if k < 2 or k > n_terms:
                continue
            try:
                try:
                    model = AgglomerativeClustering(
                        n_clusters=k,
                        metric="precomputed",
                        linkage="average",
                    )
                except TypeError:  # scikit-learn < 1.2 compatibility
                    model = AgglomerativeClustering(
                        n_clusters=k,
                        affinity="precomputed",
                        linkage="average",
                    )
                labels = model.fit_predict(matrix)
                summary = _cluster_summary(
                    labels,
                    matrix,
                    method="agglo",
                    param=f"k={k};linkage=average",
                )
                summary["parameters"] = {"n_clusters": k, "linkage": "average"}
                summary["labels"] = np.asarray(labels, dtype=int)
                runs.append(summary)
            except Exception as exc:
                warning = f"Agglomerative configuration k={k} failed: {exc}"
                warnings.append(warning)
                LOGGER.warning(warning)

    if not runs:
        warnings.append("No requested clustering configuration completed successfully; terms are unassigned.")
        return np.full(n_terms, -1, dtype=int), pd.DataFrame(), None, warnings

    debug_df = _score_clustering_runs(
        pd.DataFrame(runs).drop(columns=["labels"], errors="ignore"),
        giant_cluster_penalty,
    )
    # Keep candidate memberships only in the in-memory analytical state. They
    # are needed to avoid recommending an equivalent partition, and never
    # become columns in the exported clustering diagnostics TSV.
    candidate_labels = {
        run["param"]: np.asarray(run["labels"], dtype=int).copy()
        for run in runs if run["method"] == "hdbscan"
    }
    if force and force not in set(debug_df["method"]):
        warnings.append(
            f"Forced clustering method '{force}' produced no valid run; selection continued across available methods."
        )
    best = _choose_best_clustering(
        debug_df,
        giant_cluster_penalty=giant_cluster_penalty,
        force_cluster_method=force,
    )
    if best is None:
        warnings.append("No configuration formed an assigned cluster; all terms are unassigned.")
        debug_df.attrs["hdbscan_candidate_labels"] = candidate_labels
        return np.full(n_terms, -1, dtype=int), debug_df, None, warnings
    matched = next(
        (
            run
            for run in runs
            if run["method"] == best["method"] and run["param"] == best["param"]
        ),
        None,
    )
    labels = (
        np.asarray(matched["labels"], dtype=int)
        if matched is not None
        else np.full(n_terms, -1, dtype=int)
    )
    debug_df["selected"] = (
        (debug_df["method"] == best["method"])
        & (debug_df["param"] == best["param"])
    )
    selected = {
        key: value
        for key, value in best.items()
        if key not in {"silhouette_filled"}
    }
    if selected["unassigned_fraction"] > 0.5:
        warnings.append(
            f"Most terms ({selected['unassigned_fraction']:.1%}) are unassigned/noise "
            "in the selected clustering; interpret its clusters cautiously."
        )
    evaluated_df = debug_df.reset_index(drop=True)
    evaluated_df.attrs["hdbscan_candidate_labels"] = candidate_labels
    return labels, evaluated_df, selected, warnings


def _metric_clustering_sensitivity(
    term_sets,
    input_geneset,
    baseline_labels,
    selected,
    baseline_metric,
    *,
    weighting,
    alpha,
    beta,
    max_terms=800,
):
    """Refit the selected configuration on alternate term metrics, without a new sweep."""
    result = {
        "pcoa_dimensions": (
            "Cluster labels are independent of 2D versus 3D PCoA display because "
            "clustering uses the full term-distance matrix, not PCoA coordinates."
        ),
        "metric_comparison_scope": (
            "Same filtered terms and selected clustering parameters; only the "
            "term-term distance metric is changed."
        ),
        "baseline_metric": baseline_metric,
        "metric_comparisons": [],
    }
    n_terms = len(term_sets)
    if selected is None:
        result["status"] = "unavailable: no selected clustering"
        return result
    if n_terms > max_terms or max_terms <= 0:
        result["status"] = f"skipped: {n_terms} terms exceed sensitivity limit {max_terms}"
        return result

    method = selected["method"]
    parameters = selected.get("parameters") or {}
    result["status"] = "tested"
    result["fixed_method"] = method
    result["fixed_parameters"] = parameters
    baseline = np.asarray(baseline_labels, dtype=int)
    for metric in ("jaccard", "weighted", "tversky"):
        if metric == baseline_metric:
            continue
        try:
            _, alternate_matrix = calculate_distances(
                term_sets, input_geneset, mode=metric, weighting=weighting,
                alpha=alpha, beta=beta,
            )
            if method == "hdbscan":
                alternate, _, alternate_selected, _ = perform_clustering(
                    alternate_matrix,
                    cluster_methods=("hdbscan",),
                    hdbscan_min_cluster_sizes=(parameters["min_cluster_size"],),
                    hdbscan_min_samples_values=(parameters["min_samples"],),
                    force_cluster_method="hdbscan",
                )
            else:
                alternate, _, alternate_selected, _ = perform_clustering(
                    alternate_matrix,
                    cluster_methods=("agglo",),
                    agglo_k_values=(parameters["n_clusters"],),
                    force_cluster_method="agglo",
                )
            if alternate_selected is not None and alternate_selected["method"] != method:
                raise ValueError("the fixed clustering method was unavailable")
            alternate = np.asarray(alternate, dtype=int)
            base_assigned = baseline != -1
            alt_assigned = alternate != -1
            common_assigned = base_assigned & alt_assigned
            assigned_union = base_assigned | alt_assigned
            assigned_jaccard = (
                float(np.count_nonzero(common_assigned) / np.count_nonzero(assigned_union))
                if np.any(assigned_union) else None
            )
            common_ari = (
                float(adjusted_rand_score(
                    baseline[common_assigned], alternate[common_assigned]
                ))
                if np.count_nonzero(common_assigned) >= 2
                and len(set(baseline[common_assigned])) >= 2
                and len(set(alternate[common_assigned])) >= 2
                else None
            )
            result["metric_comparisons"].append({
                "metric": metric,
                "status": "tested" if alternate_selected is not None else "all_noise",
                "adjusted_rand_all_terms": float(adjusted_rand_score(baseline, alternate)),
                "adjusted_rand_common_assigned": common_ari,
                "common_assigned_terms": int(np.count_nonzero(common_assigned)),
                "assigned_set_jaccard": assigned_jaccard,
                "assigned_fraction": float(np.mean(alt_assigned)),
                "number_of_clusters": len(set(alternate[alt_assigned])),
            })
        except Exception as exc:
            LOGGER.warning("Metric sensitivity test failed for %s: %s", metric, exc)
            result["metric_comparisons"].append({
                "metric": metric, "status": "failed", "reason": str(exc)
            })
    return result


def _pcoa_eigensystem(distance_matrix):
    D = np.asarray(distance_matrix, dtype=float)
    n = D.shape[0]
    centering = np.eye(n) - np.ones((n, n), dtype=float) / n
    gram = -0.5 * centering @ (D ** 2) @ centering
    eigvals, eigvecs = np.linalg.eigh(gram)
    order = np.argsort(eigvals)[::-1]
    return eigvals[order], eigvecs[:, order]


def _eigenvalue_diagnostics(eigvals, *, correction_method, approximate):
    values = np.asarray(eigvals, dtype=float)
    tol = 1e-12
    positive = values[values > tol]
    negative = values[values < -tol]
    abs_total = float(np.sum(np.abs(values)))
    negative_sum_abs = float(abs(np.sum(values[values < 0])))
    return {
        "eigenvalues": [float(x) for x in values],
        "n_positive": int(len(positive)),
        "n_negative": int(len(negative)),
        "sum_positive": float(np.sum(positive)),
        "absolute_sum_negative": negative_sum_abs,
        "negative_fraction": negative_sum_abs / abs_total if abs_total > 0 else 0.0,
        "correction_method": str(correction_method),
        "approximate": bool(approximate),
    }


def _coordinates_from_eigensystem(eigvals, eigvecs, n_components):
    tol = 1e-12
    positive_mask = np.asarray(eigvals) > tol
    if not np.any(positive_mask):
        raise ValueError("PCoA failed: no positive eigenvalues found")
    positive_values = np.asarray(eigvals)[positive_mask]
    positive_vectors = np.asarray(eigvecs)[:, positive_mask]
    k = min(int(n_components), len(positive_values))
    coords = positive_vectors[:, :k] * np.sqrt(positive_values[:k])
    if k < n_components:
        coords = np.hstack([coords, np.zeros((coords.shape[0], n_components - k))])
    total_positive = float(np.sum(positive_values))
    explained = [
        float(positive_values[i] / total_positive)
        if i < len(positive_values) and total_positive > 0
        else np.nan
        for i in range(int(n_components))
    ]
    return coords[:, :n_components], explained


def _run_pcoa_layout(
    dist_matrix,
    n_components=2,
    *,
    negative_fraction_threshold=0.01,
    correction="lingoes",
):
    """Classical PCoA with explicit non-Euclidean diagnostics and correction."""
    D = np.asarray(dist_matrix, dtype=float).copy()
    if D.ndim != 2 or D.shape[0] != D.shape[1]:
        raise ValueError("dist_matrix must be a square distance matrix")
    if D.shape[0] == 0:
        raise ValueError("dist_matrix is empty")
    if not np.all(np.isfinite(D)):
        raise ValueError("dist_matrix contains non-finite values")
    if not np.allclose(D, D.T, atol=1e-12, rtol=1e-12):
        raise ValueError("dist_matrix must be symmetric for PCoA")

    D[D < 0] = 0.0
    np.fill_diagonal(D, 0.0)
    raw_eigvals, raw_eigvecs = _pcoa_eigensystem(D)
    raw_diag = _eigenvalue_diagnostics(
        raw_eigvals,
        correction_method="none",
        approximate=False,
    )

    requested = str(correction or "none").strip().lower()
    threshold = max(float(negative_fraction_threshold), 0.0)
    substantial = raw_diag["negative_fraction"] > threshold
    used_D = D
    used_eigvals = raw_eigvals
    used_eigvecs = raw_eigvecs
    correction_constant = 0.0
    correction_error = None
    correction_method = "none"

    if substantial and requested == "lingoes":
        try:
            correction_constant = max(0.0, -float(np.min(raw_eigvals)))
            corrected_squared = D ** 2 + 2.0 * correction_constant
            used_D = np.sqrt(np.maximum(corrected_squared, 0.0))
            np.fill_diagonal(used_D, 0.0)
            used_eigvals, used_eigvecs = _pcoa_eigensystem(used_D)
            correction_method = "lingoes"
        except Exception as exc:
            correction_error = str(exc)
            LOGGER.exception("Lingoes correction failed; retaining uncorrected PCoA")
            used_D = D
            used_eigvals = raw_eigvals
            used_eigvecs = raw_eigvecs
    elif substantial and requested not in {"none", "uncorrected"}:
        raise ValueError(f"Unknown PCoA correction policy: {correction!r}")

    final_diag = _eigenvalue_diagnostics(
        used_eigvals,
        correction_method=correction_method,
        approximate=False,
    )
    approximate = bool(
        substantial
        and (
            correction_method == "none"
            or final_diag["negative_fraction"] > threshold
            or correction_error is not None
        )
    )
    final_diag["approximate"] = approximate
    coords, variance_explained = _coordinates_from_eigensystem(
        used_eigvals,
        used_eigvecs,
        n_components,
    )

    info = dict(final_diag)
    info.update(
        {
            "variance_explained": variance_explained,
            "negative_fraction_threshold": threshold,
            "correction_constant": correction_constant,
            "correction_error": correction_error,
            "uncorrected": raw_diag,
            "corrected": final_diag if correction_method != "none" else None,
            "distance_matrix_corrected": correction_method != "none",
        }
    )
    return coords, info


def perform_ordination(dist_matrix, **kwargs):
    return _run_pcoa_layout(dist_matrix, **kwargs)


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


def _safe_spearman_correlation(left, right):
    """Return a finite Spearman correlation or ``None`` for degenerate data."""
    pairs = pd.DataFrame(
        {
            "left": pd.to_numeric(pd.Series(left), errors="coerce"),
            "right": pd.to_numeric(pd.Series(right), errors="coerce"),
        }
    ).dropna()
    if len(pairs) < 2 or pairs["left"].nunique() < 2 or pairs["right"].nunique() < 2:
        return None
    correlation = pairs["left"].corr(pairs["right"], method="spearman")
    return float(correlation) if pd.notna(correlation) and np.isfinite(correlation) else None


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
        return set(), {
            "n_rows": len(df),
            "n_nonempty_rows": 0,
            "n_unique_reconstructed_inputs": 0,
            "modal_count": 0,
            "modal_size": 0,
            "inconsistent_row_examples": [],
        }

    sig_counts = Counter(x["signature"] for x in nonempty)
    modal_signature = min(sig_counts, key=lambda signature: (-sig_counts[signature], signature))
    modal_count = sig_counts[modal_signature]
    input_geneset = set(modal_signature)

    diag = {
        "n_rows": len(df),
        "n_nonempty_rows": len(nonempty),
        "n_unique_reconstructed_inputs": len(sig_counts),
        "modal_count": modal_count,
        "modal_size": len(input_geneset),
        "inconsistent_row_examples": [],
    }

    if len(sig_counts) > 1:
        examples = [x for x in nonempty if x["signature"] != modal_signature][:max_examples]
        diag["inconsistent_row_examples"] = [
            {
                "row_idx": int(ex["row_idx"]) if isinstance(ex["row_idx"], (int, np.integer)) else str(ex["row_idx"]),
                "term": str(ex["term"]),
                "size": int(ex["size"]),
            }
            for ex in examples
        ]

    return input_geneset, diag


def validate_and_reconstruct_input(df, term_col_actual="Term", max_examples=5):
    return reconstruct_input_geneset_with_validation(
        df,
        term_col_actual=term_col_actual,
        max_examples=max_examples,
    )


def add_actual_overlap_metrics(df, input_geneset):
    out = df.copy()
    input_geneset = set(input_geneset)
    out["ActualOverlap"] = out["TermGenes"].apply(lambda genes: set(genes) & input_geneset)
    out["Overlap"] = out["ActualOverlap"].apply(len)
    out["TermCoveragePercentage"] = [
        100.0 * len(overlap) / len(term_genes) if len(term_genes) else 0.0
        for overlap, term_genes in zip(out["ActualOverlap"], out["TermGenes"])
    ]
    out["InputCoveragePercentage"] = [
        100.0 * len(overlap) / len(input_geneset) if input_geneset else 0.0
        for overlap in out["ActualOverlap"]
    ]
    out["OverlapCoefficient"] = [
        len(overlap) / min(len(term_genes), len(input_geneset))
        if min(len(term_genes), len(input_geneset)) > 0
        else 0.0
        for overlap, term_genes in zip(out["ActualOverlap"], out["TermGenes"])
    ]
    # Transitional compatibility alias.  All internal scientific decisions use
    # the explicit primary name above.
    out["OverlapPercentage"] = out["TermCoveragePercentage"]
    return out


def merge_identical_term_sets(
    df,
    term_col_actual,
    fdr_col_actual,
    input_geneset,
    force_terms=None,
):
    """Merge identical curated sets while retaining full representative provenance."""
    if df is None or df.empty:
        columns = list(df.columns) if df is not None else []
        for column in [
            "RepresentativeTerm",
            "MergedGroupSize",
            "MergedTerms",
            "MinimumFDR",
            "IndividualFDRValues",
            "RepresentativeSelectionRule",
        ]:
            if column not in columns:
                columns.append(column)
        return pd.DataFrame(columns=columns)

    forced = {str(value).strip() for value in (force_terms or [])}
    rows = df.to_dict("records")
    term_names = df[term_col_actual].astype(str).tolist()
    numeric_fdr = pd.to_numeric(df[fdr_col_actual], errors="coerce").tolist()
    overlap_counts = df["ActualOverlap"].map(len).tolist()
    groups: dict[tuple[str, ...], list[int]] = {}
    for index, row in enumerate(rows):
        genes_tuple = tuple(sorted(set(row["TermGenes"])))
        groups.setdefault(genes_tuple, []).append(index)

    records = []
    input_geneset = set(input_geneset)
    for genes_tuple, indices in groups.items():
        minimum_fdr = min(float(numeric_fdr[index]) for index in indices
                          if pd.notna(numeric_fdr[index]))
        candidates = [index for index in indices
                      if numeric_fdr[index] == minimum_fdr]
        chosen_index = min(
            candidates,
            key=lambda index: (
                term_names[index] not in forced,
                -overlap_counts[index],
                term_names[index],
            ),
        )
        chosen = dict(rows[chosen_index])
        chosen["TermGenes"] = set(genes_tuple)
        chosen["ActualOverlap"] = set(genes_tuple) & input_geneset
        chosen["RepresentativeTerm"] = term_names[chosen_index]
        chosen["MergedGroupSize"] = len(indices)
        chosen["MergedTerms"] = "; ".join(sorted(term_names[index] for index in indices))
        chosen["MinimumFDR"] = minimum_fdr
        chosen["IndividualFDRValues"] = "; ".join(
            f"{float(numeric_fdr[index]):.12g}" for index in indices
            if pd.notna(numeric_fdr[index])
        )
        chosen["RepresentativeSelectionRule"] = (
            "minimum FDR, then forced-label preference, then actual overlap, then term name"
        )
        chosen[fdr_col_actual] = minimum_fdr
        records.append(chosen)

    merged = pd.DataFrame(records).reset_index(drop=True)
    return add_actual_overlap_metrics(merged, input_geneset)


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

    required_cluster_columns = {
        "Cluster",
        "Overlap",
        "FDR",
        "InputDistance",
        "Term",
    }
    has_cluster_schema = isinstance(leading_df, pd.DataFrame) and (
        required_cluster_columns <= set(leading_df.columns)
    )
    if leading_df is not None and not isinstance(leading_df, pd.DataFrame):
        LOGGER.warning(
            "Cluster-based network selection received %s instead of a DataFrame; "
            "using nearest and explicitly selected terms only.",
            type(leading_df).__name__,
        )
    elif (
        isinstance(leading_df, pd.DataFrame)
        and not leading_df.empty
        and not has_cluster_schema
    ):
        LOGGER.warning(
            "Cluster-based network selection is missing required columns %s; "
            "using nearest and explicitly selected terms only.",
            sorted(required_cluster_columns - set(leading_df.columns)),
        )

    if has_cluster_schema and not leading_df.empty:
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
    selected_cluster=None,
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
    dpi=150,
    return_artifacts=False,
    svg_only=False,
):
    """
    Heatmap for one selected cluster or, when explicitly requested, unassigned terms.
    """
    def empty_return():
        return {} if return_artifacts else []

    if cluster_df is None or cluster_df.empty:
        LOGGER.warning("No cluster_df available; skipping cluster heatmap.")
        return empty_return()

    work = cluster_df.copy()
    if cluster_col not in work.columns:
        LOGGER.warning("Column '%s' not found; skipping cluster heatmap.", cluster_col)
        return empty_return()

    # Keep automatic selection on assigned clusters. Only an explicit -1
    # selection treats unassigned terms as a display group.
    if selected_cluster != -1:
        work = work[work[cluster_col] != -1].copy()
    if work.empty:
        LOGGER.warning("No assigned clusters found; skipping cluster heatmap.")
        return empty_return()

    cluster_labels = sorted(work[cluster_col].dropna().unique())
    if not cluster_labels:
        LOGGER.warning("No valid assigned cluster labels found; skipping cluster heatmap.")
        return empty_return()

    if selected_cluster is not None:
        target_cluster = selected_cluster
        if target_cluster not in cluster_labels:
            LOGGER.warning("Requested heatmap cluster %r is unavailable.", target_cluster)
            return empty_return()
    elif str(cluster_heatmap_mode).strip().lower() == "first":
        target_cluster = cluster_labels[0]
    else:
        target_cluster = work[cluster_col].value_counts().sort_values(ascending=False).index[0]

    work = work[work[cluster_col] == target_cluster].copy()
    if work.empty:
        LOGGER.warning("Selected cluster is empty; skipping cluster heatmap.")
        return empty_return()

    if gene_set_col not in work.columns:
        LOGGER.warning("Column '%s' not found; skipping cluster heatmap.", gene_set_col)
        return empty_return()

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
    if len(selected_terms) < 2 and not svg_only:
        LOGGER.warning("Selected cluster has fewer than 2 terms; skipping cluster heatmap.")
        return empty_return()

    rows = []
    for _, r in work.iterrows():
        term = r[term_col_actual]
        genes = r[gene_set_col]
        if not isinstance(genes, set):
            continue
        for g in genes:
            rows.append((term, g))

    if not rows:
        LOGGER.warning("No genes found for selected cluster heatmap.")
        return empty_return()

    long_df = pd.DataFrame(rows, columns=["Term", "Gene"]).drop_duplicates()
    binary_df = pd.crosstab(long_df["Term"], long_df["Gene"]).astype(int)

    term_names = [t for t in selected_terms if t in binary_df.index]
    binary_df = binary_df.reindex(term_names)

    if binary_df.shape[0] < 2 and not svg_only:
        LOGGER.warning("Not enough terms after crosstab for cluster heatmap.")
        return empty_return()

    cross_prod = binary_df.values @ binary_df.values.T
    diag_vals = np.diag(cross_prod).astype(float)

    pct_mat = np.divide(
        cross_prod * 100.0,
        diag_vals[:, None],
        out=np.zeros_like(cross_prod, dtype=float),
        where=diag_vals[:, None] > 0,
    )


    try:
        col_dist = pdist(pct_mat.T, metric="euclidean")
        Z = linkage(col_dist, method="complete")
        col_order = leaves_list(Z)
    except Exception as e:
        LOGGER.warning("Clustering failed for selected cluster heatmap: %s", e)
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
    overlap_pct_export.index.name = "Percentage of row-term genes covered by the column term"
    overlap_count_export.index.name = "Row term (gene overlap count with column term)"
    
    if use_after_colon_labels:
        overlap_pct_export.index = [after_colon(x) for x in overlap_pct_export.index]
        overlap_pct_export.columns = [after_colon(x) for x in overlap_pct_export.columns]
    
        overlap_count_export.index = [after_colon(x) for x in overlap_count_export.index]
        overlap_count_export.columns = [after_colon(x) for x in overlap_count_export.columns]
    
    overlap_pct_path = root + "_overlap_percent.tsv"
    overlap_count_path = root + "_overlap_counts.tsv"
    
    if not svg_only:
        overlap_pct_export.to_csv(
            overlap_pct_path,
            sep="\t",
            float_format="%.1f"
        )

        overlap_count_export.to_csv(
            overlap_count_path,
            sep="\t"
        )

        LOGGER.info("Saved directional overlap percentage matrix: %s", overlap_pct_path)
        LOGGER.info("Saved overlap count matrix: %s", overlap_count_path)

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
    
        title_text = (
            "Gene Overlap Heatmap: Unassigned terms (not a cluster)"
            if target_cluster == -1
            else f"Gene Overlap Heatmap: {target_cluster_display}"
        )
    
    dpi = max(int(dpi), 1)
    fig = plt.figure(figsize=(width / dpi, height / dpi), facecolor="white")
    try:

        gs = gridspec.GridSpec(
            2,
            4,
            # Give the long overlap legend title room before the heatmap body.
            # Balance the extra legend space against the label column so the
            # heatmap itself keeps its current width.
            width_ratios=[0.44, 1.00, 0.045, 0.88],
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
        cbar_overlap.ax.set_title("Row-term genes\ncovered [%]", fontsize=11, pad=8, loc="left")

        cax_fdr = ax_leg.inset_axes([0.08, 0.18, 0.16, 0.25])
        cbar_fdr = plt.colorbar(mesh_fdr, cax=cax_fdr)
        cbar_fdr.ax.tick_params(labelsize=12, length=0)
        cbar_fdr.outline.set_linewidth(0.8)
        cbar_fdr.outline.set_edgecolor("#CFCFCF")
        cbar_fdr.ax.set_title("-log10(FDR)", fontsize=13, pad=8, loc="left")

        directional_semantics = "Percentage of row-term genes covered by the column term"
        fig.text(0.5, 0.015, directional_semantics, ha="center", va="bottom", fontsize=10)
        LOGGER.info("Selected cluster heatmap floor used: %.3e", fdr_floor)
        LOGGER.info("Selected cluster heatmap -log10(FDR) vmax used: %.3f", fdr_vmax)
        LOGGER.info("Selected cluster: %s (%d terms)", target_cluster, len(ordered_terms))

        root, ext = os.path.splitext(out_prefix)
        if ext.lower() not in {".png", ".svg"}:
            root = out_prefix
        png_path = root + ".png"
        svg_path = root + ".svg"
        selected_terms_path = root + "_selected_terms.tsv"

        if not svg_only:
            fig.savefig(png_path, dpi=dpi, bbox_inches="tight", facecolor="white")
        fig.savefig(svg_path, format="svg", bbox_inches="tight", facecolor="white")
        if not svg_only:
            pd.DataFrame(
                {
                    "Rank": np.arange(1, len(ordered_terms) + 1),
                    "Term": ordered_terms,
                    "DisplayLabel": [after_colon(term) for term in ordered_terms],
                }
            ).to_csv(selected_terms_path, sep="\t", index=False)

    finally:
        plt.close(fig)
    LOGGER.info("Saved selected-cluster overlap heatmap: %s", svg_path)

    if return_artifacts:
        return {
            "selected_terms": ordered_terms,
            "target_cluster": target_cluster,
            "directional_semantics": directional_semantics,
            "png_path": None if svg_only else png_path,
            "svg_path": svg_path,
            "overlap_percent_tsv_path": None if svg_only else overlap_pct_path,
            "overlap_counts_tsv_path": None if svg_only else overlap_count_path,
            "selected_terms_tsv_path": None if svg_only else selected_terms_path,
            "width": int(width),
            "height": int(height),
            "dpi": dpi,
        }
    return ordered_terms


# -----------------------------
# Main function
# -----------------------------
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


def _scatter_label_layout(all_points, label_points, labels, *, width=890, height=470):
    """Place scatter labels in sparse space, measured in approximate plot pixels."""
    if not labels:
        return {}, None, None
    points = np.asarray(all_points, dtype=float).reshape(-1, 2)
    points = points[np.isfinite(points).all(axis=1)]
    if not len(points):
        return {}, None, None
    low = points.min(axis=0)
    span = np.maximum(np.ptp(points, axis=0), 1e-6)
    x_range = (float(low[0] - 0.13 * span[0]), float(low[0] + 1.13 * span[0]))
    y_range = (float(low[1] - 0.15 * span[1]), float(low[1] + 1.15 * span[1]))

    def pixel(xy):
        return (
            (float(xy[0]) - x_range[0]) / (x_range[1] - x_range[0]) * width,
            height - (float(xy[1]) - y_range[0]) / (y_range[1] - y_range[0]) * height,
        )

    point_pixels = [pixel(point) for point in points]

    def overlap(first, second):
        return max(0.0, min(first[2], second[2]) - max(first[0], second[0])) * max(
            0.0, min(first[3], second[3]) - max(first[1], second[1])
        )

    occupied = []
    offsets = {}
    for key, text in labels.items():
        point = np.asarray(label_points[key], dtype=float)
        if not np.isfinite(point).all():
            continue
        px, py = pixel(point)
        box_width = min(205.0, max(52.0, len(text) * 5.6 + 14.0))
        box_height = 18.0
        half = box_width / 2.0
        candidates = []
        for reach in (35.0, 65.0, 100.0, 135.0):
            for side in (-1.0, 1.0):
                for rise in (0.0, -30.0, 30.0):
                    candidates.append((side * (half + reach), rise))
            for rise in (-1.0, 1.0):
                candidates.append((0.0, rise * (reach + 18.0)))
        best = None
        for ax, ay in candidates:
            cx, cy = px + ax, py + ay
            box = (cx - half, cy - box_height / 2, cx + half, cy + box_height / 2)
            area = box_width * box_height
            label_penalty = sum(overlap(box, prior) for prior in occupied) / area
            point_penalty = sum(
                overlap(box, (nx - 8, ny - 8, nx + 8, ny + 8))
                for nx, ny in point_pixels
            ) / area
            outside = (
                max(0.0, 5.0 - box[0]) + max(0.0, box[2] - width + 5.0)
            ) / box_width + (
                max(0.0, 32.0 - box[1]) + max(0.0, box[3] - height + 5.0)
            ) / box_height
            score = 1000.0 * label_penalty + 65.0 * point_penalty + 1000.0 * outside
            score += 0.07 * math.hypot(ax, ay)
            if best is None or score < best[0]:
                best = (score, ax, ay, box)
        _, ax, ay, box = best
        offsets[key] = (ax, ay)
        occupied.append(box)
    return offsets, x_range, y_range


def build_scatter(terms_df, input_df, cluster_display_order, cluster_display_color_map, global_pcoa_info):
    """Render a scatter from explicit plotted data and ordination diagnostics."""
    if terms_df.empty:
        fig_scatter = go.Figure()
    else:
        scatter_hover_template = (
            "Term Group: %{customdata[0]}<br>"
            "PCoA1: %{x:.4f}<br>"
            "PCoA2: %{y:.4f}<br>"
            "Overlap: %{customdata[1]}<br>"
            "Label: %{customdata[2]}<br>"
            "GeneCount: %{customdata[3]}<br>"
            "FDR: %{customdata[4]:.3g}<br>"
            "InputDistance: %{customdata[5]:.4g}<br>"
            "TermCoverage%: %{customdata[6]:.1f}%<br>"
            "InputCoverage%: %{customdata[7]:.1f}%"
            "<extra></extra>"
        )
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
            custom_data=[
                "ClusterDisplay", "Overlap", "Label", "GeneCount", "FDR",
                "InputDistance", "TermCoveragePercentage", "InputCoveragePercentage",
            ],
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
        fig_scatter.update_traces(hovertemplate=scatter_hover_template)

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
                customdata=input_df[[
                    "Overlap", "GeneCount", "Label", "InputDistance",
                    "TermCoveragePercentage", "InputCoveragePercentage",
                ]].to_numpy(dtype=object),
                hovertemplate=(
                    "Term Group: Query Geneset<br>"
                    "PCoA1: %{x:.4f}<br>"
                    "PCoA2: %{y:.4f}<br>"
                    "Overlap: %{customdata[0]}<br>"
                    "Label: %{customdata[2]}<br>"
                    "GeneCount: %{customdata[1]}<br>"
                    "FDR: N/A<br>"
                    "InputDistance: %{customdata[3]:.4g}<br>"
                    "TermCoverage%: %{customdata[4]:.1f}%<br>"
                    "InputCoverage%: %{customdata[5]:.1f}%"
                    "<extra></extra>"
                ),
            )
        )

    explained = global_pcoa_info.get("variance_explained", [np.nan, np.nan])
    axis_one_pct = float(explained[0]) * 100.0 if pd.notna(explained[0]) else 0.0
    axis_two_pct = float(explained[1]) * 100.0 if pd.notna(explained[1]) else 0.0
    axis_one_label = f"PCoA1 ({axis_one_pct:.1f}%)"
    axis_two_label = f"PCoA2 ({axis_two_pct:.1f}%)"
    fig_scatter = apply_pub_style(fig_scatter, xlab=axis_one_label, ylab=axis_two_label)
    # Reserve a separate band for the analytical-method note above the plot.
    # Increasing height by the same amount keeps the plotting area unchanged.
    fig_scatter.update_layout(height=620, margin=dict(l=70, r=20, t=80, b=70))
    uncorrected_negative = global_pcoa_info.get("uncorrected", {}).get("negative_fraction", 0.0)
    if global_pcoa_info.get("approximate"):
        fig_scatter.add_annotation(
            xref="paper",
            yref="paper",
            x=0.01,
            y=1.02,
            xanchor="left",
            text=(
                "Approximate PCoA projection; negative eigenvalue fraction = "
                f"{global_pcoa_info.get('negative_fraction', 0.0):.3f}"
            ),
            showarrow=False,
            font=dict(size=11, color="#9C2F2F"),
        )
    elif global_pcoa_info.get("correction_method") == "lingoes":
        fig_scatter.add_annotation(
            xref="paper",
            yref="paper",
            x=0.01,
            y=1.02,
            xanchor="left",
            text=f"Lingoes-corrected PCoA (uncorrected negative fraction = {uncorrected_negative:.3f})",
            showarrow=False,
            font=dict(size=11, color="#555555"),
        )

    # Clean legend labels like "Cluster A, Term" -> "Cluster A"
    seen_legend = set()
    assigned_order = [name for name in cluster_display_order if name.startswith("Cluster ")]
    assigned_ranks = {name: index for index, name in enumerate(assigned_order)}
    for tr in fig_scatter.data:
        if tr.name == "Query Geneset":
            tr.legendrank = len(assigned_order) + 2
            continue

        clean_name = tr.name.split(",")[0].strip()
        tr.name = clean_name
        tr.legendgroup = clean_name

        if clean_name in seen_legend:
            tr.showlegend = False
        else:
            seen_legend.add(clean_name)
        if clean_name in assigned_ranks:
            rank = assigned_ranks[clean_name]
            tr.meta = {"opacity_role": "cluster", "opacity_group": clean_name}
            tr.marker.opacity = 0.90
            tr.marker.line = dict(width=0.6, color="rgba(25,35,50,0.65)")
            tr.legendrank = rank
        elif clean_name == "Unassigned":
            tr.meta = {"opacity_role": "unassigned", "opacity_group": clean_name}
            tr.marker.opacity = 0.18
            tr.marker.line = dict(width=0.45, color="rgba(45,45,45,0.35)")
            tr.legendrank = len(assigned_order)
        else:
            tr.meta = {"opacity_role": "fixed"}
            tr.marker.opacity = 0.90
            tr.legendrank = len(assigned_order) + 1
    # Paint the low-opacity unassigned cloud first so it cannot hide assigned terms.
    fig_scatter.data = tuple(sorted(
        fig_scatter.data,
        key=lambda trace: 0 if trace.name == "Unassigned" else (
            2 if trace.name in ("Input-equivalent", "Query Geneset") else 1
        ),
    ))
    # -----------------------------
    # Direct input-similarity plot
    # -----------------------------
    return fig_scatter


def build_input_similarity_plot(nearest_input_df, cluster_display_order, cluster_display_color_map,
                                input_distance_mode, input_distance_label_terms):
    """Render directional query ranking without recomputing analytical state."""
    fig_input_distance = None
    if not nearest_input_df.empty:
        input_plot_df = nearest_input_df.copy()
        input_plot_df["DisplayLabelShort"] = input_plot_df["DisplayLabel"].apply(
            lambda s: shorten_label(s, 34)
        )

        similarity_hover_template = (
            "Term Group: %{customdata[0]}<br>"
            "Term: %{customdata[1]}<br>"
            "Input Similarity: %{x:.4f}<br>"
            "Overlap: %{customdata[2]}<br>"
            "GeneCount: %{customdata[3]}<br>"
            "FDR: %{customdata[4]:.3g}<br>"
            "InputDistance: %{customdata[5]:.4g}<br>"
            "InputCoverage%: %{customdata[6]:.1f}%<br>"
            "TermCoverage%: %{customdata[7]:.1f}%"
            "<extra></extra>"
        )
        fig_input_distance = px.scatter(
            input_plot_df,
            x="InputSimilarity",
            y="TermCoveragePercentage",
            color="ClusterDisplay",
            category_orders={"ClusterDisplay": cluster_display_order},
            labels={"ClusterDisplay": "Term groups"},
            size="Overlap",
            size_max=30,                       # change size of points here
            custom_data=[
                "ClusterDisplay", "Term", "Overlap", "GeneCount", "FDR",
                "InputDistance", "InputCoveragePercentage", "TermCoveragePercentage",
            ],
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
        fig_input_distance.update_traces(hovertemplate=similarity_hover_template)

        assigned_order = [name for name in cluster_display_order if name.startswith("Cluster ")]
        assigned_ranks = {name: index for index, name in enumerate(assigned_order)}
        for tr in fig_input_distance.data:
            if tr.name == "Unassigned":
                tr.meta = {"opacity_role": "unassigned", "opacity_group": tr.name}
                tr.marker.size = 6
                tr.legendrank = len(assigned_order)
            elif tr.name in assigned_ranks:
                tr.meta = {"opacity_role": "cluster", "opacity_group": tr.name}
                tr.legendrank = assigned_ranks[tr.name]
            else:
                tr.meta = {"opacity_role": "fixed"}
                tr.legendrank = len(assigned_order) + 1
        # Draw the faint unassigned points beneath the assigned clusters.
        fig_input_distance.data = tuple(sorted(
            fig_input_distance.data,
            key=lambda trace: 0 if trace.name == "Unassigned" else 1,
        ))

        fig_input_distance = apply_pub_style(
            fig_input_distance,
            xlab=f"Input similarity (1 - {input_distance_mode} distance)",
            ylab="Term coverage (%)",
        )
        for tr in fig_input_distance.data:
            if tr.name == "Unassigned":
                tr.marker.opacity = 0.30
            elif tr.meta.get("opacity_role") == "cluster":
                tr.marker.opacity = 0.75
        fig_input_distance.update_layout(height=620, margin=dict(l=70, r=20, t=80, b=70))

        input_annot_df = input_plot_df[input_plot_df["Term"].isin(input_distance_label_terms)].copy()

        similarity_cut = input_plot_df["InputSimilarity"].quantile(0.90)
        fig_input_distance.add_vline(
            x=similarity_cut,
            line_width=1,
            line_dash="dash",
            line_color="rgba(0,0,0,0.35)",
        )

        x_center = input_plot_df["InputSimilarity"].median()
        y_center = input_plot_df["TermCoveragePercentage"].median()

        for _, row in input_annot_df.iterrows():
            ax, ay = annotation_offset_from_center(
                row["InputSimilarity"],
                row["TermCoveragePercentage"],
                x_center=x_center,
                y_center=y_center,
                dx=22,
                dy=18,
            )
            fig_input_distance.add_annotation(
                x=row["InputSimilarity"],
                y=row["TermCoveragePercentage"],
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
    return fig_input_distance


@dataclass
class NetworkResult:
    figure: go.Figure
    selected_terms: list[str]
    diagnostics: dict[str, Any]
    artifacts: dict[str, Any]
    warnings: list[str]
    filter_stages: list[dict[str, Any]]


def _spread_connected_network_positions(graph, positions):
    """Give dense connected groups more room without moving isolated nodes."""
    if graph.number_of_edges() == 0:
        return positions

    spread = dict(positions)
    all_points = np.asarray(list(positions.values()), dtype=float)
    target_spacing = 0.04 * max(float(np.ptp(all_points, axis=0).max()), 1e-9)
    for component in nx.connected_components(graph):
        if len(component) < 2:
            continue
        nodes = sorted(component, key=str)
        points = np.asarray([positions[node] for node in nodes], dtype=float)
        nearest = cKDTree(points).query(points, k=2)[0][:, 1]
        typical_spacing = float(np.median(nearest))
        if not np.isfinite(typical_spacing) or typical_spacing <= 0:
            continue
        factor = min(3.5, max(1.0, target_spacing / typical_spacing))
        center = points.mean(axis=0)
        for node, point in zip(nodes, points):
            spread[node] = center + (point - center) * factor
    return spread


def _compact_network_satellites(graph, positions):
    """Place tiny disconnected groups near a dominant network component."""
    components = sorted(nx.connected_components(graph), key=len, reverse=True)
    if (
        len(components) < 2
        or len(components[0]) < 0.6 * graph.number_of_nodes()
        or any(len(component) > 3 for component in components[1:])
    ):
        return positions

    compact = dict(positions)
    main_points = np.asarray([positions[node] for node in components[0]], dtype=float)
    main_min = main_points.min(axis=0)
    main_max = main_points.max(axis=0)
    main_center = (main_min + main_max) / 2
    main_half_span = (main_max - main_min) / 2
    gap = 0.2 * max(float(np.ptp(main_points, axis=0).max()), 0.1)
    angles = (np.pi / 3, 2 * np.pi / 3, -np.pi / 3, -2 * np.pi / 3)
    for index, component in enumerate(components[1:]):
        nodes = sorted(component, key=str)
        points = np.asarray([positions[node] for node in nodes], dtype=float)
        component_center = (points.min(axis=0) + points.max(axis=0)) / 2
        component_half_span = np.ptp(points, axis=0) / 2
        angle = angles[index % len(angles)]
        ring = index // len(angles) + 1
        reach = main_half_span + component_half_span + ring * gap
        target_center = main_center + reach * np.array([np.cos(angle), np.sin(angle)])
        for node, point in zip(nodes, points):
            compact[node] = point + target_center - component_center
    return compact


def _network_label_offsets(positions, labels, *, width=950, height=790):
    """Choose short leader lines while avoiding other labels and node markers."""
    if not labels:
        return {}
    points = np.asarray(list(positions.values()), dtype=float)
    low = points.min(axis=0)
    span = np.maximum(np.ptp(points, axis=0), 1e-9)
    pixel_positions = {
        node: (
            0.08 * width + (float(xy[0]) - low[0]) / span[0] * 0.84 * width,
            0.08 * height + (float(xy[1]) - low[1]) / span[1] * 0.84 * height,
        )
        for node, xy in positions.items()
    }

    def overlap(first, second):
        return max(0.0, min(first[2], second[2]) - max(first[0], second[0])) * max(
            0.0, min(first[3], second[3]) - max(first[1], second[1])
        )

    placed = []
    offsets = {}
    for node, label in labels.items():
        px, py = pixel_positions[node]
        label_width = min(205.0, max(48.0, len(label) * 5.5 + 10.0))
        label_height = 17.0
        side = label_width / 2 + 24.0
        candidates = (
            (0, -34), (0, 34), (side, 0), (-side, 0),
            (side, -30), (-side, -30), (side, 30), (-side, 30),
            (0, -66), (0, 66), (side + 40, -24), (-side - 40, -24),
            (side + 40, 24), (-side - 40, 24),
        )
        best = None
        for ax, ay in candidates:
            center_x, center_y = px + ax, py + ay
            box = (
                center_x - label_width / 2,
                center_y - label_height / 2,
                center_x + label_width / 2,
                center_y + label_height / 2,
            )
            area = label_width * label_height
            label_penalty = sum(overlap(box, prior) for prior in placed) / area
            node_penalty = sum(
                overlap(box, (nx - 13, ny - 13, nx + 13, ny + 13))
                for nx, ny in pixel_positions.values()
            ) / area
            outside = (
                max(0.0, -box[0]) + max(0.0, box[2] - width)
            ) / label_width + (
                max(0.0, -box[1]) + max(0.0, box[3] - height)
            ) / label_height
            score = 1000 * label_penalty + 60 * node_penalty + 1000 * outside
            score += 0.08 * math.hypot(ax, ay)
            if best is None or score < best[0]:
                best = (score, ax, ay, box)
        _, ax, ay, box = best
        offsets[node] = (ax, ay)
        placed.append(box)
    return offsets


def build_network(cluster_df, term_col_actual, fdr_col_actual, dist_matrix, input_geneset,
                  input_equiv_terms, leading_df, nearest_terms, label_terms_full_clean, *,
                  term_distance_mode="jaccard", label_top_n_nearest=25,
                  network_frac_per_cluster=0.5, network_min_per_cluster=2,
                  network_max_per_cluster=50, network_edge_distance_threshold=0.9,
                  network_max_edges=10000, network_edge_width_bins=4):
    """Build the selected-term graph and figures; writes no files or shared state."""
    warnings, filter_stages, artifacts, diagnostics = [], [], {}, {}
    cluster_terms = cluster_df[term_col_actual].tolist()
    term_clusters = cluster_df["Cluster"].to_numpy()
    input_equiv_term_names = input_equiv_terms[term_col_actual].tolist()
    input_equiv_fdr_dict = dict(zip(input_equiv_term_names, input_equiv_terms[fdr_col_actual]))
    input_dist_dict = dict(zip(cluster_terms, cluster_df["InputDistance"]))
    overlap_dict = dict(zip(cluster_terms, cluster_df["ActualOverlap"].apply(len)))
    fdr_dict = dict(zip(cluster_terms, cluster_df[fdr_col_actual]))
    special_terms_in_data = [term for term in cluster_terms if term in label_terms_full_clean]
    cluster_label_map, cluster_display_color_map, cluster_display_order = build_cluster_display_map(term_clusters)
    if input_equiv_term_names:
        cluster_display_order.insert(0, "Input-equivalent")
        cluster_display_color_map["Input-equivalent"] = "#000000"
    NETWORK_USE_DISPLAY_LABEL = True

    # Selection / density
    network_frac_per_cluster = float(network_frac_per_cluster)
    network_min_per_cluster = int(network_min_per_cluster)
    network_max_per_cluster = int(network_max_per_cluster)
    network_edge_distance_threshold = float(network_edge_distance_threshold)
    network_max_edges = int(network_max_edges) if network_max_edges is not None else None
    network_edge_width_bins = max(1, int(network_edge_width_bins))

    # Layout tuning
    network_layout_seed = 42
    network_layout_k = 0.62
    network_layout_iterations = 500

    left_shift = -0.18

    # Keep the fixed-size overview above the variable-height cluster legend.
    # When the legend grows, it can extend downward without covering the box.
    network_legend_x = 1.02
    network_legend_y = 0.68
    network_annotation_x = 1.02
    network_annotation_y = 1.00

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
    _record_filter_stage(
        filter_stages,
        "Terms selected for network visualisation",
        len(cluster_df) + len(input_equiv_term_names),
        len(network_terms),
        (
            f"fraction={network_frac_per_cluster}; min={network_min_per_cluster}; "
            f"max={network_max_per_cluster}; nearest={label_top_n_nearest}; forced included"
        ),
        "network",
    )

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
        provenance_row = (
            cluster_df.iloc[term_idx[t]]
            if t in term_idx and term_idx[t] < len(cluster_df)
            else None
        )

        G.add_node(
            t,
            cluster=cl,
            cluster_display=cl_display,
            raw_label=t,
            display_label=after_colon(t),
            overlap=overlap_val,
            fdr=fdr_val,
            input_distance=input_dist_val,
            merged_group_size=(
                int(provenance_row.get("MergedGroupSize", 1)) if provenance_row is not None else 1
            ),
            merged_terms=(
                str(provenance_row.get("MergedTerms", t)) if provenance_row is not None else t
            ),
            term_coverage=(
                float(provenance_row.get("TermCoveragePercentage", 100.0))
                if provenance_row is not None else 100.0
            ),
            input_coverage=(
                float(provenance_row.get("InputCoveragePercentage", 100.0))
                if provenance_row is not None else 100.0
            ),
            overlap_coefficient=(
                float(provenance_row.get("OverlapCoefficient", 1.0))
                if provenance_row is not None else 1.0
            ),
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

    network_edges_df = pd.DataFrame(
        [
            {
                "SourceTerm": u,
                "TargetTerm": v,
                "Distance": edge_data["distance"],
                "Similarity": edge_data["weight"],
                "SimilarityPercentage": edge_data["similarity_pct"],
                "TermDistanceMetric": term_distance_mode,
                "EdgeDistanceThreshold": network_edge_distance_threshold,
            }
            for u, v, edge_data in candidate_edges
        ],
        columns=[
            "SourceTerm",
            "TargetTerm",
            "Distance",
            "Similarity",
            "SimilarityPercentage",
            "TermDistanceMetric",
            "EdgeDistanceThreshold",
        ],
    )
    artifacts["network_edges_tsv"] = _dataframe_tsv_bytes(network_edges_df)
    network_guard_triggered = bool(
        network_max_edges is not None and len(candidate_edges) > network_max_edges
    )
    if network_guard_triggered:
        warnings.append(
            f"Network rendering was skipped because {len(candidate_edges):,} threshold-qualified "
            f"edges exceed the configured rendering guard of {network_max_edges:,}. No edges "
            "were silently truncated; exact candidate edges remain downloadable."
        )
    else:
        for u, v, edge_data in candidate_edges:
            G.add_edge(u, v, **edge_data)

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
    except Exception as exc:
        warning = f"Network spring layout failed; a circular fallback was used: {exc}"
        warnings.append(warning)
        LOGGER.exception(warning)
        pos = nx.circular_layout(G) if G.number_of_nodes() else {}

    pos = _compact_network_satellites(G, _spread_connected_network_positions(G, pos))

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
    edge_traces = []
    if edge_sims:
        similarities = np.asarray(edge_sims, dtype=float)
        if np.ptp(similarities) <= 0:
            bin_ids = np.zeros(len(similarities), dtype=int)
        else:
            boundaries = np.linspace(
                float(similarities.min()),
                float(similarities.max()),
                network_edge_width_bins + 1,
            )
            bin_ids = np.digitize(similarities, boundaries[1:-1], right=False)
        scaled_widths = _rescale(similarities, out_min=0.6, out_max=3.0)
        for bin_id in sorted(set(bin_ids.tolist())):
            xs = []
            ys = []
            widths = []
            for edge_index, (u, v, edge_data) in enumerate(edge_list):
                if int(bin_ids[edge_index]) != int(bin_id):
                    continue
                x0, y0 = pos[u]
                x1, y1 = pos[v]
                xs.extend([x0, x1, None])
                ys.extend([y0, y1, None])
                widths.append(float(scaled_widths[edge_index]))
            edge_traces.append(
                go.Scatter(
                    x=xs,
                    y=ys,
                    mode="lines",
                    line=dict(width=float(np.mean(widths)), color="rgba(80,80,80,0.18)"),
                    hoverinfo="skip",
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
                G.nodes[n]["term_coverage"],
                G.nodes[n]["input_coverage"],
                G.nodes[n]["overlap_coefficient"],
                G.nodes[n]["merged_group_size"],
                G.nodes[n]["merged_terms"],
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
                    "<br>Term coverage: %{customdata[7]:.1f}%"
                    "<br>Input coverage: %{customdata[8]:.1f}%"
                    "<br>Overlap coefficient: %{customdata[9]:.3f}"
                    "<br>Merged group size: %{customdata[10]}"
                    "<br>Equivalent terms: %{customdata[11]}"
                    "<extra></extra>"
                ),
            )
        )

    # -----------------------------
    # Figure
    # -----------------------------
    fig_network = go.Figure(
        data=edge_traces + node_traces,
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
                y=network_legend_y,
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

    ordered_labels = sorted(
        label_nodes,
        key=lambda node: (-G.nodes[node]["weighted_degree"], str(node)),
    )
    label_text = {
        node: shorten_label(
            G.nodes[node].get("display_label", after_colon(node))
            if NETWORK_USE_DISPLAY_LABEL else G.nodes[node].get("raw_label", node),
            max_chars=34,
        )
        for node in ordered_labels
    }
    label_offsets = _network_label_offsets(pos, label_text)

    for n in ordered_labels:
        x, y = pos[n]
        text_label = label_text[n]
        ax, ay = label_offsets[n]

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
            bgcolor="rgba(255,255,255,0.88)",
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
    diagnostics["network"] = {
        "selected_node_count": int(n_nodes_total),
        "candidate_edge_count": int(len(candidate_edges)),
        "rendered_edge_count": int(n_edges_total),
        "intercluster_edge_count": int(n_intercluster_edges),
        "term_distance_metric": term_distance_mode,
        "edge_distance_threshold": float(network_edge_distance_threshold),
        "max_rendered_edges": network_max_edges,
        "density_guard_triggered": network_guard_triggered,
        "edge_trace_count": len(edge_traces),
    }

    hub_lines = [
        f"{i}. {shorten_label(after_colon(n), max_chars=30)} (n={G.nodes[n]['degree']})"
        for i, n in enumerate(top_hub_nodes, start=1)
    ]

    network_box_text = (
        "<b>Network overview</b><br>"
        f"Nodes: {n_nodes_total}<br>"
        f"Threshold-qualified edges: {len(candidate_edges)}<br>"
        f"Rendered edges: {n_edges_total}<br>"
        f"Between-cluster edges: {n_intercluster_edges}<br><br>"
        f"Edge rule: {term_distance_mode} distance &lt;= {network_edge_distance_threshold:.3f}<br>"
        + ("Rendering guard triggered; exact edges are in the TSV.<br><br>" if network_guard_triggered else "<br>")
        + "<b>Top connected terms</b><br>"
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
    return NetworkResult(fig_network, network_terms, diagnostics, artifacts, warnings, filter_stages)


@_structured_pcoa_run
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
    label_terms_full=None,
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
    hdbscan_min_cluster_sizes=None,
    hdbscan_min_samples_values=None,
    force_cluster_method=None,
    save_clustering_debug_tsv=None,
    save_nearest_input_tsv=None,
    save_leading_terms_tsv=None,
    save_cluster_overlap_heatmap=None,
    cluster_heatmap_mode="largest",
    cluster_heatmap_cluster=None,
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
    network_max_edges=10000,
    network_edge_width_bins=4,
    input_equivalent_offset_fraction=0.02,
    pcoa_negative_fraction_threshold=0.01,
    pcoa_correction="lingoes",
    max_upload_bytes=None,
    max_terms=10000,
    max_unique_genes=None,
    max_distance_matrix_bytes=536870912,
    metric_sensitivity_max_terms=800,
    analysis_state=None,
):
    warnings = []
    filter_stages = []
    diagnostics = {
        "filter_stages": filter_stages,
        "compatibility": {
            "OverlapPercentage": (
                "Deprecated compatibility alias; exactly equal to "
                "TermCoveragePercentage. New consumers should use the explicit field."
            )
        },
        "membership_scope": {
            "scatter_and_clustering": "post-global-filter term set",
            "leading_terms": "within-cluster representative filter",
            "network": "top-ranked cluster representatives, terms nearest to the input, and input-equivalent terms when present",
            "heatmap": "selected assigned cluster or explicitly selected unassigned terms with its own top_n setting",
        },
    }
    artifacts = {
        "heatmap_png": None,
        "heatmap_svg": None,
        "heatmap_overlap_percent_tsv": None,
        "heatmap_overlap_counts_tsv": None,
        "heatmap_selected_terms_tsv": None,
        "network_edges_tsv": None,
        "clustering_diagnostics_tsv": None,
        "filter_stages_tsv": None,
    }
    # Plot labels are selected from this run's results unless callers explicitly
    # request particular terms. No biological term receives default priority.
    label_terms_full = () if label_terms_full is None else label_terms_full
    LOGGER.info("Starting run_term_gene_pcoa_network for %s", excel_file)

    distance_mode = str(distance_mode).strip().lower() if distance_mode is not None else "jaccard"
    term_distance_mode = distance_mode if term_distance_mode is None else str(term_distance_mode).strip().lower()
    input_distance_mode = term_distance_mode if input_distance_mode is None else str(input_distance_mode).strip().lower()
    weighting = str(weighting).strip().lower()
    if hdbscan_min_cluster_sizes is None:
        hdbscan_min_cluster_sizes = tuple(
            dict.fromkeys([hdbscan_min_cluster_size, 5, 8, 10, 15])
        )
    if hdbscan_min_samples_values is None:
        hdbscan_min_samples_values = tuple(
            dict.fromkeys([hdbscan_min_samples, 2, 3, 5, 8, 10])
        )
    analysis_signature = {
        "term_distance_mode": term_distance_mode,
        "input_distance_mode": input_distance_mode,
        "weighting": weighting,
        "tversky_alpha": float(tversky_alpha),
        "tversky_beta": float(tversky_beta),
        "max_fdr": float(max_fdr),
        "max_input_distance": float(max_input_distance),
        "use_input_distance": bool(use_input_distance),
        "max_genes_cap": int(max_genes_cap),
        "overlap_percentile": float(overlap_percentile),
        "min_overlap_percentage": float(min_overlap_percentage),
        "max_fdr_combined": float(max_fdr_combined),
        "use_dynamic_filter": bool(use_dynamic_filter),
        "use_combined_filter": bool(use_combined_filter),
        "use_overlap_count_filter": bool(use_overlap_count_filter),
        "use_post_clustering_filter": bool(use_post_clustering_filter),
        "label_terms_full": sorted(str(value).strip() for value in label_terms_full),
        "cluster_methods": list(_normalize_cluster_methods(cluster_methods)),
        "agglo_k_values": list(agglo_k_values),
        "hdbscan_min_cluster_sizes": list(hdbscan_min_cluster_sizes),
        "hdbscan_min_samples_values": list(hdbscan_min_samples_values),
        "force_cluster_method": force_cluster_method,
        "giant_cluster_penalty": float(giant_cluster_penalty),
        "pcoa_negative_fraction_threshold": float(pcoa_negative_fraction_threshold),
        "pcoa_correction": str(pcoa_correction).lower(),
        "max_upload_bytes": int(max_upload_bytes) if max_upload_bytes is not None else None,
        "max_terms": int(max_terms) if max_terms is not None else None,
        "max_unique_genes": int(max_unique_genes) if max_unique_genes is not None else None,
        "max_distance_matrix_bytes": (
            int(max_distance_matrix_bytes) if max_distance_matrix_bytes is not None else None
        ),
        "metric_sensitivity_max_terms": int(metric_sensitivity_max_terms),
    }

    LOGGER.info("term_distance_mode=%s", term_distance_mode)
    LOGGER.info("input_distance_mode=%s", input_distance_mode)

    if term_distance_mode != input_distance_mode:
        LOGGER.info("Clustering/ordination and input-ranking metrics differ by design")

    if force_cluster_method is None:
        LOGGER.info("Cluster selection mode: compare all requested methods fairly")
    else:
        LOGGER.info("Cluster selection mode restricted to method=%s", force_cluster_method)

    input_path = Path(excel_file).resolve()
    try:
        input_stat = input_path.stat()
        requested_identity = f"{input_path}|{input_stat.st_size}|{input_stat.st_mtime_ns}"
    except OSError:
        requested_identity = str(input_path)
    reuse_analytical_state = bool(
        isinstance(analysis_state, AnalysisState)
        and not analysis_state.validated_input.empty
        and analysis_state.resolved_columns
        and analysis_state.parameter_signature == analysis_signature
        and analysis_state.input_file_identity == requested_identity
    )
    if analysis_state is not None and not reuse_analytical_state:
        warnings.append(
            "The supplied AnalysisState did not match the input identity or analytical parameters; "
            "analytical stages were recomputed."
        )
    elif reuse_analytical_state:
        for cached_warning in analysis_state.analysis_warnings:
            if cached_warning not in warnings:
                warnings.append(cached_warning)
        if CACHE_REUSE_WARNING not in warnings:
            warnings.append(CACHE_REUSE_WARNING)
    diagnostics["analysis_state_reused"] = reuse_analytical_state

    if reuse_analytical_state:
        df = analysis_state.validated_input.copy(deep=True)
        resolved_columns = dict(analysis_state.resolved_columns)
    else:
        try:
            df, resolved_columns = load_and_validate_input(
                excel_file,
                sheet_name=sheet_name,
                overlapped_col=overlapped_col,
                unique_input_col=unique_input_col,
                unique_term_col=unique_term_col,
                term_col=term_col,
                fdr_col=fdr_col,
                max_upload_bytes=max_upload_bytes,
                max_terms=max_terms,
            )
        except Exception as exc:
            LOGGER.exception("Input loading or required-column validation failed")
            return _empty_result(str(exc), warnings=warnings, diagnostics=diagnostics, artifacts=artifacts)
    validated_input_df = df.copy(deep=True)

    overlapped_col_actual = resolved_columns["overlap genes"]
    unique_input_col_actual = resolved_columns["input-only genes"]
    unique_term_col_actual = resolved_columns["curated-term-only genes"]
    term_col_actual = resolved_columns["term name"]
    fdr_col_actual = resolved_columns["FDR"]
    df[term_col_actual] = df[term_col_actual].fillna("").astype(str).str.strip()
    if (df[term_col_actual] == "").any():
        return _empty_result(
            f"Required term-name column '{term_col_actual}' contains empty values.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    df[fdr_col_actual] = pd.to_numeric(df[fdr_col_actual], errors="coerce")
    df = filter_terms(
        df,
        df[fdr_col_actual].notna()
        & (df[fdr_col_actual] >= 0)
        & (df[fdr_col_actual] <= 1),
        stages=filter_stages,
        name="valid FDR",
        parameter="0 <= FDR <= 1 and finite",
        affects="clustering, representatives, network, heatmap",
    )
    if df.empty:
        return _empty_result(
            "No valid enrichment terms remain after FDR filtering.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )
    df = filter_terms(
        df,
        df[fdr_col_actual] <= float(max_fdr),
        stages=filter_stages,
        name="maximum FDR",
        parameter=f"FDR <= {max_fdr}",
        affects="clustering, representatives, network, heatmap",
    )
    if df.empty:
        return _empty_result(
            "No valid enrichment terms remain after FDR filtering.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    df = construct_gene_sets(df, resolved_columns)
    if reuse_analytical_state:
        input_geneset = set(analysis_state.input_geneset)
        input_validation_info = dict(analysis_state.input_validation)
    else:
        input_geneset, input_validation_info = validate_and_reconstruct_input(
            df,
            term_col_actual=term_col_actual,
        )
    diagnostics["input_validation"] = input_validation_info
    input_size = len(input_geneset)
    if input_size == 0:
        warnings.append("The reconstructed input gene set is empty.")
        return _empty_result(
            "No validated input genes remain after reconstructing the uploaded rows.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )
    if input_validation_info.get("n_unique_reconstructed_inputs", 0) > 1:
        warnings.append(
            "Inconsistent row-level input gene sets were detected; the modal reconstructed "
            f"input of {input_size} genes ({input_validation_info.get('modal_count', 0)} rows) was used."
        )

    df = add_actual_overlap_metrics(df, input_geneset)
    min_gene_count = max(2, int(0.05 * input_size))
    max_gene_count = int(max_genes_cap)
    min_overlap_count = max(3, math.ceil(0.01 * input_size))

    df["IsInputEquivalent"] = df["TermGenes"].apply(lambda genes: set(genes) == input_geneset)
    input_equiv_terms = df[df["IsInputEquivalent"]].copy().reset_index(drop=True)
    before_input_equivalent = len(df)
    df = df[~df["IsInputEquivalent"]].copy().reset_index(drop=True)
    _record_filter_stage(
        filter_stages,
        "input-equivalent removal",
        before_input_equivalent,
        len(df),
        "TermGenes != validated input set",
        "clustering, representatives, network, heatmap",
    )
    if not input_equiv_terms.empty:
        exported = input_equiv_terms[[term_col_actual, fdr_col_actual, "TermGenes"]].copy()
        exported["TermGenes"] = exported["TermGenes"].apply(lambda values: ";".join(sorted(values)))
        artifacts["input_equivalent_terms_tsv"] = _dataframe_tsv_bytes(exported)
    if df.empty:
        return _empty_result(
            "All valid enrichment terms are input-equivalent; no terms remain for clustering.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    df = filter_terms(
        df,
        df["TermGenes"].apply(lambda genes: min_gene_count <= len(genes) <= max_gene_count),
        stages=filter_stages,
        name="gene-count range",
        parameter=f"{min_gene_count} <= genes <= {max_gene_count}",
        affects="clustering, representatives, network, heatmap",
    )
    if df.empty:
        return _empty_result(
            "No enrichment terms remain after gene-count filtering.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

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

    cluster_df["InputDistance"] = cluster_df[term_col_actual].map(input_dist_dict)
    if use_input_distance:
        cluster_df = filter_terms(
            cluster_df,
            cluster_df["InputDistance"] <= float(max_input_distance),
            stages=filter_stages,
            name="input-distance filter",
            parameter=f"{input_distance_mode} distance <= {max_input_distance}",
            affects="clustering, representatives, network, heatmap",
        )
    else:
        _record_filter_stage(
            filter_stages,
            "input-distance filter",
            len(cluster_df),
            len(cluster_df),
            "disabled",
            "clustering, representatives, network, heatmap",
        )
    if cluster_df.empty:
        return _empty_result(
            "No enrichment terms remain after input-distance filtering.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    # -----------------------------
    # Absolute overlap count filter
    # -----------------------------
    if use_overlap_count_filter:
        cluster_df = filter_terms(
            cluster_df,
            cluster_df["ActualOverlap"].apply(len) >= min_overlap_count,
            stages=filter_stages,
            name="absolute-overlap filter",
            parameter=f"ActualOverlap >= {min_overlap_count}",
            affects="clustering, representatives, network, heatmap",
        )
    else:
        _record_filter_stage(
            filter_stages,
            "absolute-overlap filter",
            len(cluster_df),
            len(cluster_df),
            "disabled",
            "clustering, representatives, network, heatmap",
        )
    if cluster_df.empty:
        return _empty_result(
            "No enrichment terms remain after absolute-overlap filtering.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    label_terms_full_clean = {str(x).strip() for x in label_terms_full}
    if label_terms_full_clean:
        diagnostics["membership_scope"]["network"] += ", plus any explicitly selected terms that remain after filtering"

    # -----------------------------
    # Merge identical term-gene sets
    # -----------------------------
    before_merge = len(cluster_df)
    cluster_df = merge_identical_term_sets(
        cluster_df,
        term_col_actual,
        fdr_col_actual,
        input_geneset,
        force_terms=label_terms_full_clean,
    )
    _record_filter_stage(
        filter_stages,
        "identical-set merging",
        before_merge,
        len(cluster_df),
        "one representative per identical TermGenes set",
        "clustering, representatives, network, heatmap",
    )
    if cluster_df.empty:
        return _empty_result(
            "No enrichment terms remain after identical-set merging.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    duplicate_term_mask = cluster_df[term_col_actual].duplicated(keep=False)
    if duplicate_term_mask.any():
        duplicate_terms = sorted(
            cluster_df.loc[duplicate_term_mask, term_col_actual]
            .astype(str)
            .unique()
            .tolist()
        )
        examples = ", ".join(duplicate_terms[:5])
        suffix = "" if len(duplicate_terms) <= 5 else ", ..."
        return _empty_result(
            "Duplicate term names refer to different gene sets and cannot be "
            f"analysed unambiguously: {examples}{suffix}. Term names must be unique "
            "after identical-set merging.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    # -----------------------------
    # Overlap percentage filters
    # -----------------------------
    overlap_threshold = 0.0
    if use_dynamic_filter:
        overlap_threshold = float(
            np.percentile(cluster_df["TermCoveragePercentage"], float(overlap_percentile))
        )
        cluster_df = filter_terms(
            cluster_df,
            cluster_df["TermCoveragePercentage"] >= overlap_threshold,
            stages=filter_stages,
            name="global overlap-percentile filter",
            parameter=(
                f"TermCoveragePercentage >= {overlap_threshold:.6g} "
                f"({overlap_percentile}th percentile)"
            ),
            affects="clustering, representatives, network, heatmap",
        )
    else:
        _record_filter_stage(
            filter_stages,
            "global overlap-percentile filter",
            len(cluster_df),
            len(cluster_df),
            "disabled",
            "clustering, representatives, network, heatmap",
        )
    if cluster_df.empty:
        return _empty_result(
            "No enrichment terms remain after global overlap-percentile filtering.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    if use_combined_filter:
        cluster_df = filter_terms(
            cluster_df,
            (cluster_df["TermCoveragePercentage"] >= float(min_overlap_percentage))
            & (cluster_df[fdr_col_actual] <= float(max_fdr_combined)),
            stages=filter_stages,
            name="minimum term-coverage/FDR combined filter",
            parameter=(
                f"TermCoveragePercentage >= {min_overlap_percentage}; "
                f"FDR <= {max_fdr_combined}"
            ),
            affects="clustering, representatives, network, heatmap",
        )
    else:
        _record_filter_stage(
            filter_stages,
            "minimum term-coverage/FDR combined filter",
            len(cluster_df),
            len(cluster_df),
            "disabled",
            "clustering, representatives, network, heatmap",
        )
    if cluster_df.empty:
        return _empty_result(
            "No enrichment terms remain after the combined term-coverage/FDR filter.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    cluster_df = cluster_df.sort_values(term_col_actual, kind="stable").reset_index(drop=True)
    cluster_terms = cluster_df[term_col_actual].astype(str).tolist()
    cluster_term_sets = cluster_df["TermGenes"].tolist()
    cluster_fdr_values = cluster_df[fdr_col_actual].astype(float).tolist()
    _record_filter_stage(
        filter_stages,
        "Terms entering clustering",
        len(cluster_df),
        len(cluster_df),
        "post-global-filter term set",
        "clustering and scatter",
    )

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
    if max_unique_genes is not None and len(all_genes) > int(max_unique_genes):
        return _empty_result(
            f"Analysis contains {len(all_genes):,} unique genes; configured maximum is "
            f"{int(max_unique_genes):,}.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )
    n_items = len(all_items)
    estimated_matrix_bytes = n_items * n_items * 8 * 3
    diagnostics["resource_estimate"] = {
        "terms": len(cluster_terms),
        "unique_genes": len(all_genes),
        "estimated_distance_working_bytes": int(estimated_matrix_bytes),
        "configured_max_distance_matrix_bytes": (
            int(max_distance_matrix_bytes) if max_distance_matrix_bytes is not None else None
        ),
    }
    if (
        max_distance_matrix_bytes is not None
        and estimated_matrix_bytes > int(max_distance_matrix_bytes)
    ):
        return _empty_result(
            f"Estimated distance/ordination working memory is {estimated_matrix_bytes:,} bytes; "
            f"configured maximum is {int(max_distance_matrix_bytes):,} bytes. The analysis was "
            "rejected before pairwise allocation.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    # -----------------------------
    # Distance matrix (term metric)
    # -----------------------------
    cached_shapes_match = bool(
        reuse_analytical_state
        and analysis_state.distance_matrix.shape == (len(cluster_terms) + 1, len(cluster_terms) + 1)
        and analysis_state.term_distance_matrix.shape == (len(cluster_terms), len(cluster_terms))
    )
    if cached_shapes_match:
        dist_matrix = analysis_state.distance_matrix.copy()
        term_dist = analysis_state.term_distance_matrix.copy()
    else:
        dist_matrix, term_dist = calculate_distances(
            cluster_term_sets,
            input_geneset,
            mode=term_distance_mode,
            weighting=weighting,
            alpha=tversky_alpha,
            beta=tversky_beta,
        )

    # -----------------------------
    # Global PCoA ordination
    # -----------------------------
    try:
        if cached_shapes_match and analysis_state.coordinates.shape == (len(cluster_terms) + 1, 2):
            coords = analysis_state.coordinates.copy()
            global_pcoa_info = dict(analysis_state.pcoa_info)
        else:
            coords, global_pcoa_info = perform_ordination(
                dist_matrix,
                n_components=2,
                negative_fraction_threshold=pcoa_negative_fraction_threshold,
                correction=pcoa_correction,
            )
    except Exception as exc:
        LOGGER.exception("Global PCoA failed")
        return _empty_result(
            f"Global PCoA failed: {exc}",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )
    diagnostics["pcoa"] = global_pcoa_info
    if global_pcoa_info.get("approximate"):
        warnings.append(
            "The PCoA projection remains approximate; negative eigenvalue fraction is "
            f"{global_pcoa_info.get('negative_fraction', float('nan')):.4f}."
        )
    elif global_pcoa_info.get("correction_method") == "lingoes":
        warnings.append(
            "A Lingoes correction was applied because the uncorrected distance matrix had "
            "substantial negative eigenvalues."
        )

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

    diagnostics["pcoa"]["distance_preservation_spearman"] = (
        _safe_spearman_correlation(
            diag_df["PlotMetricInputDistance"],
            diag_df["Plot2DDistanceToInput"],
        )
    )

    if term_distance_mode != input_distance_mode:
        query_diag_df = pd.DataFrame(
            {
                "Term": cluster_terms,
                "QueryInputDistance": [input_dist_dict.get(t, np.nan) for t in cluster_terms],
                "Plot2DDistanceToInput": plot_input_dist_2d,
            }
        )
        diagnostics["pcoa"]["query_metric_to_projection_spearman"] = (
            _safe_spearman_correlation(
                query_diag_df["QueryInputDistance"],
                query_diag_df["Plot2DDistanceToInput"],
            )
        )

    # -----------------------------
    # Clustering comparison
    # -----------------------------
    np.fill_diagonal(term_dist, 0)
    n_terms = term_dist.shape[0]

    cached_clustering_matches = bool(
        cached_shapes_match and len(analysis_state.cluster_labels) == len(cluster_terms)
    )
    if cached_clustering_matches:
        term_clusters = np.asarray(analysis_state.cluster_labels, dtype=int).copy()
        clustering_debug_df = analysis_state.clustering_diagnostics.copy(deep=True)
        selected_rows = (
            clustering_debug_df[clustering_debug_df.get("selected", False).astype(bool)]
            if "selected" in clustering_debug_df.columns
            else pd.DataFrame()
        )
        selected_clustering = (
            selected_rows.iloc[0].to_dict() if not selected_rows.empty else None
        )
        clustering_warnings = []
    else:
        term_clusters, clustering_debug_df, selected_clustering, clustering_warnings = (
            perform_clustering(
                term_dist,
                cluster_methods=cluster_methods,
                agglo_k_values=agglo_k_values,
                hdbscan_min_cluster_sizes=hdbscan_min_cluster_sizes,
                hdbscan_min_samples_values=hdbscan_min_samples_values,
                force_cluster_method=force_cluster_method,
                giant_cluster_penalty=giant_cluster_penalty,
            )
        )
    warnings.extend(clustering_warnings)
    if not clustering_debug_df.empty:
        artifacts["clustering_diagnostics_tsv"] = _dataframe_tsv_bytes(clustering_debug_df)
        if save_clustering_debug_tsv:
            try:
                clustering_debug_df.to_csv(save_clustering_debug_tsv, sep="\t", index=False)
            except Exception as exc:
                warning = f"Could not write clustering diagnostics TSV: {exc}"
                warnings.append(warning)
                LOGGER.exception(warning)

    evaluated_configs = (
        clustering_debug_df.replace({np.nan: None}).to_dict(orient="records")
        if not clustering_debug_df.empty
        else []
    )
    diagnostics["clustering"] = {
        "selected_method": selected_clustering.get("method") if selected_clustering else None,
        "selected_parameters": selected_clustering.get("parameters") if selected_clustering else None,
        "selected_parameter_label": selected_clustering.get("param") if selected_clustering else None,
        "number_of_clusters": selected_clustering.get("n_clusters") if selected_clustering else 0,
        "unassigned_fraction": (
            selected_clustering.get("unassigned_fraction") if selected_clustering else 1.0
        ),
        "largest_cluster_fraction": (
            selected_clustering.get("largest_cluster_fraction") if selected_clustering else 0.0
        ),
        "silhouette_score": selected_clustering.get("silhouette") if selected_clustering else None,
        "assigned_fraction": selected_clustering.get("assigned_fraction") if selected_clustering else 0.0,
        "cluster_persistence": (
            selected_clustering.get("cluster_persistence") if selected_clustering
            and selected_clustering.get("method") == "hdbscan" else None
        ),
        "mean_cluster_persistence": (
            selected_clustering.get("mean_cluster_persistence") if selected_clustering
            and selected_clustering.get("method") == "hdbscan" else None
        ),
        "quality_flag": (
            "high_noise" if selected_clustering
            and selected_clustering.get("unassigned_fraction", 0.0) > 0.5
            else "no_clusters" if selected_clustering is None else "none"
        ),
        "adjusted_score": selected_clustering.get("adjusted_score") if selected_clustering else None,
        "evaluated_configurations": evaluated_configs,
    }
    if selected_clustering and selected_clustering.get("unassigned_fraction", 0.0) > 0.5:
        noise_warning = (
            f"Most terms ({selected_clustering['unassigned_fraction']:.1%}) are "
            "unassigned/noise in the selected clustering; interpret its clusters cautiously."
        )
        if noise_warning not in warnings:
            warnings.append(noise_warning)
    elif selected_clustering is None and len(term_clusters) > 0:
        warnings.append("No clustering configuration formed assigned clusters; all terms are unassigned.")
    if cached_clustering_matches:
        sensitivity = dict(getattr(analysis_state, "clustering_sensitivity", {}) or {})
    else:
        sensitivity = _metric_clustering_sensitivity(
            cluster_term_sets, input_geneset, term_clusters, selected_clustering,
            term_distance_mode, weighting=weighting, alpha=tversky_alpha,
            beta=tversky_beta, max_terms=metric_sensitivity_max_terms,
        ) if force_cluster_method is None else {
            "status": "not run: clustering method was manually selected",
            "pcoa_dimensions": (
                "Cluster labels are independent of 2D versus 3D PCoA display because "
                "clustering uses the full term-distance matrix, not PCoA coordinates."
            ),
        }
    diagnostics["clustering"]["sensitivity"] = sensitivity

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
    cluster_options = []
    assigned_counts = cluster_df.loc[cluster_df["Cluster"] != -1, "Cluster"].value_counts()
    for raw_cluster, size in assigned_counts.sort_index().items():
        display = cluster_label_map.get(int(raw_cluster), f"Cluster {raw_cluster}")
        cluster_options.append(
            {
                "value": int(raw_cluster),
                "display_label": display,
                "size": int(size),
                "option_label": f"{display} - {int(size)} terms",
            }
        )
    unassigned_count = int(cluster_df["Cluster"].eq(-1).sum())
    if unassigned_count:
        cluster_options.append(
            {
                "value": -1,
                "display_label": "Unassigned terms",
                "size": unassigned_count,
                "option_label": f"Unassigned terms (not a cluster) - {unassigned_count} gene sets",
            }
        )
    diagnostics["cluster_options"] = cluster_options
    analysis_warnings_for_cache = [
        warning
        for warning in warnings
        if warning != CACHE_REUSE_WARNING
        and not warning.startswith("Could not write clustering diagnostics TSV:")
    ]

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
                key=lambda i: (-len(cluster_df["ActualOverlap"].iloc[i]), cluster_fdr_values[i]),
            )

            for i in sorted_idx:
                row = cluster_df.iloc[i]
                leading_terms.append(
                    {
                        "Cluster": cluster_label,
                        "ClusterDisplay": cluster_label_map.get(cluster_label, str(cluster_label)),
                        "Term": cluster_terms[i],
                        "RepresentativeTerm": row.get("RepresentativeTerm", cluster_terms[i]),
                        "FDR": cluster_fdr_values[i] if i < len(cluster_fdr_values) else np.nan,
                        "MinimumFDR": row.get("MinimumFDR", cluster_fdr_values[i]),
                        "GeneCount": len(cluster_term_sets[i]) if i < len(cluster_term_sets) else 0,
                        "Overlap": len(row["ActualOverlap"]),
                        "TermCoveragePercentage": row["TermCoveragePercentage"],
                        "InputCoveragePercentage": row["InputCoveragePercentage"],
                        "OverlapCoefficient": row["OverlapCoefficient"],
                        "OverlapPercentage": row["TermCoveragePercentage"],
                        "InputDistance": input_dist_dict.get(cluster_terms[i], np.nan),
                        "MergedGroupSize": row.get("MergedGroupSize", 1),
                        "MergedTerms": row.get("MergedTerms", cluster_terms[i]),
                        "IndividualFDRValues": row.get("IndividualFDRValues", str(cluster_fdr_values[i])),
                        "RepresentativeSelectionRule": row.get(
                            "RepresentativeSelectionRule",
                            "minimum FDR, then actual overlap, then term name",
                        ),
                    }
                )

    leading_df = (
        pd.DataFrame(leading_terms).sort_values(
            ["Cluster", "Overlap", "FDR"],
            ascending=[True, False, True],
        )
        if leading_terms
        else _empty_leading_terms()
    )

    before_representative_filter = len(leading_df)
    if use_post_clustering_filter and not leading_df.empty:
        filtered_parts = []
        for cluster_label in leading_df["Cluster"].unique():
            part = leading_df[leading_df["Cluster"] == cluster_label]
            if not part.empty:
                try:
                    thr = np.percentile(part["TermCoveragePercentage"], overlap_percentile)
                except Exception as exc:
                    LOGGER.warning(
                        "Within-cluster representative percentile failed for cluster %s: %s",
                        cluster_label,
                        exc,
                    )
                    thr = 0.0
                kept = part[part["TermCoveragePercentage"] >= thr]
                filtered_parts.append(kept)

        if filtered_parts:
            leading_df = pd.concat(filtered_parts).sort_values(
                ["Cluster", "Overlap", "FDR"],
                ascending=[True, False, True],
            )
        else:
            leading_df = pd.DataFrame(columns=leading_df.columns)

    _record_filter_stage(
        filter_stages,
        "within-cluster representative filter",
        before_representative_filter,
        len(leading_df),
        (
            f"within-cluster {overlap_percentile}th percentile of TermCoveragePercentage"
            if use_post_clustering_filter
            else "disabled"
        ),
        "representatives and network",
    )
    _record_filter_stage(
        filter_stages,
        "Terms retained as cluster representatives",
        before_representative_filter,
        len(leading_df),
        "post within-cluster representative filter",
        "representatives and network",
    )
    if save_leading_terms_tsv:
        try:
            leading_df.to_csv(save_leading_terms_tsv, sep="\t", index=False)
        except Exception as exc:
            warning = f"Could not write leading-terms TSV: {exc}"
            warnings.append(warning)
            LOGGER.exception(warning)
    artifacts["leading_terms_tsv"] = _dataframe_tsv_bytes(leading_df)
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
            "Overlap": cluster_df["ActualOverlap"].apply(len).tolist(),
            "GeneCount": [len(s) for s in cluster_term_sets],
            "TermCoveragePercentage": cluster_df["TermCoveragePercentage"].tolist(),
            "InputCoveragePercentage": cluster_df["InputCoveragePercentage"].tolist(),
            "OverlapCoefficient": cluster_df["OverlapCoefficient"].tolist(),
            "FDR": cluster_fdr_values,
            "OverlapPercentage": cluster_df["TermCoveragePercentage"].tolist(),
            "RepresentativeTerm": cluster_df["RepresentativeTerm"].tolist(),
            "MergedGroupSize": cluster_df["MergedGroupSize"].tolist(),
            "MergedTerms": cluster_df["MergedTerms"].tolist(),
            "MinimumFDR": cluster_df["MinimumFDR"].tolist(),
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
        except Exception as exc:
            warning = f"Could not write nearest-input TSV: {exc}"
            warnings.append(warning)
            LOGGER.exception(warning)
    artifacts["nearest_input_tsv"] = _dataframe_tsv_bytes(nearest_input_df)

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
    heatmap_result = {}
    if save_cluster_overlap_heatmap:
        try:
            selected_heatmap_cluster = cluster_heatmap_cluster
            if isinstance(selected_heatmap_cluster, str):
                try:
                    selected_heatmap_cluster = int(selected_heatmap_cluster)
                except ValueError:
                    pass
            heatmap_result = save_selected_cluster_overlap_heatmap(
                cluster_df=cluster_df,
                term_col_actual=term_col_actual,
                fdr_col_actual=fdr_col_actual,
                cluster_col="Cluster",
                cluster_heatmap_mode=cluster_heatmap_mode,
                selected_cluster=selected_heatmap_cluster,
                gene_set_col=cluster_heatmap_gene_set_col,
                top_n=cluster_heatmap_top_n,
                out_prefix=save_cluster_overlap_heatmap,
                width=cluster_heatmap_width,
                height=cluster_heatmap_height,
                label_max_chars=70,
                title_text=None,
                return_artifacts=True,
            )
            if heatmap_result:
                artifacts["heatmap_png"] = _read_file_bytes(heatmap_result.get("png_path"))
                artifacts["heatmap_svg"] = _read_file_bytes(heatmap_result.get("svg_path"))
                artifacts["heatmap_overlap_percent_tsv"] = _read_file_bytes(
                    heatmap_result.get("overlap_percent_tsv_path")
                )
                artifacts["heatmap_overlap_counts_tsv"] = _read_file_bytes(
                    heatmap_result.get("overlap_counts_tsv_path")
                )
                artifacts["heatmap_selected_terms_tsv"] = _read_file_bytes(
                    heatmap_result.get("selected_terms_tsv_path")
                )
                diagnostics["heatmap"] = {
                    key: value
                    for key, value in heatmap_result.items()
                    if not key.endswith("_path") and key != "selected_terms"
                }
                diagnostics["heatmap"]["selected_term_count"] = len(
                    heatmap_result.get("selected_terms", [])
                )
        except Exception as exc:
            warning = f"Could not build the selected-cluster heatmap: {exc}"
            warnings.append(warning)
            LOGGER.exception(warning)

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
                "Overlap": cluster_df["ActualOverlap"].apply(len).tolist() + [len(input_geneset)],
                "ActualOverlap": cluster_df["ActualOverlap"].tolist() + [set(input_geneset)],
                "FDR": cluster_fdr_values + [np.nan],
                "TermCoveragePercentage": cluster_df["TermCoveragePercentage"].tolist() + [100.0],
                "InputCoveragePercentage": cluster_df["InputCoveragePercentage"].tolist() + [100.0],
                "OverlapCoefficient": cluster_df["OverlapCoefficient"].tolist() + [1.0],
                "OverlapPercentage": cluster_df["TermCoveragePercentage"].tolist() + [100.0],
                "RepresentativeTerm": cluster_df["RepresentativeTerm"].tolist() + ["Input Geneset"],
                "MergedGroupSize": cluster_df["MergedGroupSize"].tolist() + [1],
                "MergedTerms": cluster_df["MergedTerms"].tolist() + ["Input Geneset"],
                "MinimumFDR": cluster_df["MinimumFDR"].tolist() + [np.nan],
                "DisplayOffset": [False] * len(all_items),
                "TruePCoA1": coords[:, 0],
                "TruePCoA2": coords[:, 1],
                "DisplayOffsetNote": [""] * len(all_items),
            }
        )
    except Exception as exc:
        LOGGER.exception("Failed building plotting dataframe")
        return _empty_result(
            f"Failed building plotting dataframe: {exc}",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    # Add input-equivalent terms to global PCoA with slight deterministic offsets
    if input_equiv_term_names:
        input_x = float(coords[input_idx, 0])
        input_y = float(coords[input_idx, 1])

        equiv_rows = []
        n_equiv = max(len(input_equiv_term_names), 1)
        x_span = float(np.ptp(coords[:, 0])) if len(coords) else 0.0
        y_span = float(np.ptp(coords[:, 1])) if len(coords) else 0.0
        coordinate_span = max(x_span, y_span)
        radius = (
            max(float(input_equivalent_offset_fraction), 0.0) * coordinate_span
            if coordinate_span > 0
            else 0.0
        )
        offset_note = (
            "Coordinates are display offsets around the query point to prevent overplotting; "
            "the true distance to the query is zero."
        )
        diagnostics["input_equivalent_offsets"] = {
            "count": len(input_equiv_term_names),
            "coordinate_span": coordinate_span,
            "offset_fraction": float(input_equivalent_offset_fraction),
            "display_radius": radius,
            "true_input_distance": 0.0,
            "description": offset_note,
        }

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
                    "Overlap": len(input_geneset),
                    "ActualOverlap": set(input_geneset),
                    "FDR": input_equiv_fdr_dict.get(t, np.nan),
                    "TermCoveragePercentage": 100.0,
                    "InputCoveragePercentage": 100.0,
                    "OverlapCoefficient": 1.0,
                    "OverlapPercentage": 100.0,
                    "RepresentativeTerm": t,
                    "MergedGroupSize": 1,
                    "MergedTerms": t,
                    "MinimumFDR": input_equiv_fdr_dict.get(t, np.nan),
                    "DisplayOffset": True,
                    "TruePCoA1": input_x,
                    "TruePCoA2": input_y,
                    "DisplayOffsetNote": offset_note,
                }
            )

        plot_df = pd.concat([plot_df, pd.DataFrame(equiv_rows)], ignore_index=True)

    if plot_df.empty:
        return _empty_result(
            "No terms to plot after filtering.",
            warnings=warnings,
            diagnostics=diagnostics,
            artifacts=artifacts,
        )

    term_df = plot_df.copy()
    term_df["DisplayLabel"] = term_df["Label"].apply(after_colon)
    term_df.loc[term_df["Type"] == "Input Geneset", "DisplayLabel"] = "Query Geneset"

    term_df["ClusterRaw"] = term_df["Cluster"]
    term_df["Symbol"] = [
        "circle" if t == "Term"
        else ("diamond" if t == "Input Geneset" else "square")
        for t in term_df["Type"]
    ]

    overlap_dict = {t: len(s) for t, s in zip(cluster_terms, cluster_df["ActualOverlap"].tolist())}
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

    # Values above are retained as transitional dictionaries for the network;
    # the plotting table already carries explicit validated coverage metrics.

    # -----------------------------
    # Scatter plots
    # -----------------------------
    terms_df = term_df[term_df["Type"].isin(["Term", "Input-equivalent"])].copy()
    input_df = term_df[term_df["Type"] == "Input Geneset"].copy()

    fig_scatter = build_scatter(
        terms_df, input_df, cluster_display_order, cluster_display_color_map, global_pcoa_info
    )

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
                "TermCoveragePercentage": [100.0] * len(input_equiv_term_names),
                "InputCoveragePercentage": [100.0] * len(input_equiv_term_names),
                "FDR": [input_equiv_fdr_dict.get(t, np.nan) for t in input_equiv_term_names],
                "OverlapPercentage": [100.0] * len(input_equiv_term_names),
                "RepresentativeTerm": input_equiv_term_names,
                "MergedGroupSize": [1] * len(input_equiv_term_names),
                "MergedTerms": input_equiv_term_names,
                "MinimumFDR": [input_equiv_fdr_dict.get(t, np.nan) for t in input_equiv_term_names],
                "ClusterDisplay": ["Input-equivalent"] * len(input_equiv_term_names),
            }
        )
        nearest_input_df = pd.concat([equiv_nearest_df, nearest_input_df], ignore_index=True)

    nearest_input_df["InputSimilarity"] = 1.0 - nearest_input_df["InputDistance"]
    nearest_input_df["PlotMetricInputSimilarity"] = 1.0 - nearest_input_df["PlotMetricInputDistance"]

    fig_input_distance = build_input_similarity_plot(
        nearest_input_df, cluster_display_order, cluster_display_color_map,
        input_distance_mode, input_distance_label_terms,
    )

    annotate_terms = list(dict.fromkeys(representative_terms + nearest_terms + special_terms_in_data + input_equiv_term_names))

    try:
        annot_df = term_df[
            (term_df["Type"].isin(["Term", "Input-equivalent"]))
            & (term_df["Label"].isin(annotate_terms))
        ].copy()
        label_order = {term: index for index, term in enumerate(annotate_terms)}
        annot_df["_label_order"] = annot_df["Label"].map(label_order)
        annot_df = annot_df.sort_values("_label_order", kind="stable")
        label_points = {
            index: (row["PCoA1"], row["PCoA2"])
            for index, row in annot_df.iterrows()
        }
        label_texts = {
            index: shorten_label(str(row["DisplayLabel"]), 34)
            for index, row in annot_df.iterrows()
        }
        offsets, x_range, y_range = _scatter_label_layout(
            term_df[["PCoA1", "PCoA2"]].to_numpy(), label_points, label_texts
        )
        if offsets:
            fig_scatter.update_xaxes(range=x_range)
            fig_scatter.update_yaxes(range=y_range)
        for index, row in annot_df.iterrows():
            if index not in offsets:
                continue
            ax, ay = offsets[index]
            fig_scatter.add_annotation(
                x=row["PCoA1"],
                y=row["PCoA2"],
                text=html.escape(label_texts[index], quote=False),
                showarrow=True,
                arrowhead=1,
                arrowwidth=1.1,
                arrowcolor="rgba(31,41,55,0.72)",
                standoff=3,
                startstandoff=2,
                ax=ax,
                ay=ay,
                bgcolor="rgba(255,255,255,0.88)",
                bordercolor="rgba(60,70,85,0.24)",
                borderpad=2,
                font=dict(size=10, color="black"),
            )
    except Exception as e:
        warning = f"Failed adding global scatter annotations: {e}"
        warnings.append(warning)
        LOGGER.warning(warning)
    
    # -----------------------------
    # Network plot (publication-refined)
    # -----------------------------
    network_result = build_network(
        cluster_df, term_col_actual, fdr_col_actual, dist_matrix, input_geneset,
        input_equiv_terms, leading_df, nearest_terms, label_terms_full_clean,
        term_distance_mode=term_distance_mode, label_top_n_nearest=label_top_n_nearest,
        network_frac_per_cluster=network_frac_per_cluster,
        network_min_per_cluster=network_min_per_cluster,
        network_max_per_cluster=network_max_per_cluster,
        network_edge_distance_threshold=network_edge_distance_threshold,
        network_max_edges=network_max_edges, network_edge_width_bins=network_edge_width_bins,
    )
    fig_network = network_result.figure
    network_terms = network_result.selected_terms
    warnings.extend(network_result.warnings)
    filter_stages.extend(network_result.filter_stages)
    artifacts.update(network_result.artifacts)
    diagnostics.update(network_result.diagnostics)

    note_lines = []
    note_lines.append(f"term metric: {term_distance_mode}")
    note_lines.append(f"input ranking: {input_distance_mode}")
    if selected_clustering:
        note_lines.append(
            f"clustering: {selected_clustering.get('method')} ({selected_clustering.get('param')})"
        )
    note_lines.append(f"PCoA correction: {global_pcoa_info.get('correction_method', 'none')}")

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
                    y=1.16 if fig is fig_scatter or fig is fig_input_distance else 1.08,
                    text=note_text,
                    showarrow=False,
                    font=dict(size=11, color="gray"),
                    align="center",
                )
            except Exception as exc:
                LOGGER.warning("Could not add analytical-method annotation: %s", exc)

    # -----------------------------
    # Save HTML
    # -----------------------------
    if save_html_scatter:
        try:
            fig_scatter.write_html(save_html_scatter, include_plotlyjs=True, full_html=True)
            artifacts["scatter_html"] = _read_file_bytes(save_html_scatter)
        except Exception as exc:
            warning = f"Could not write global scatter HTML: {exc}"
            warnings.append(warning)
            LOGGER.exception(warning)

    if save_html_network:
        try:
            fig_network.write_html(save_html_network, include_plotlyjs=True, full_html=True)
            artifacts["network_html"] = _read_file_bytes(save_html_network)
        except Exception as exc:
            warning = f"Could not write network HTML: {exc}"
            warnings.append(warning)
            LOGGER.exception(warning)

    if save_svg_network:
        try:
            fig_network.write_image(
                save_svg_network,
                format="svg",
                width=1450,
                height=980
            )
            artifacts["network_svg"] = _read_file_bytes(save_svg_network)
        except Exception as exc:
            warning = f"Could not write network SVG: {exc}"
            warnings.append(warning)
            LOGGER.exception(warning)

    if save_html_input_distance and fig_input_distance is not None:
        try:
            fig_input_distance.write_html(
                save_html_input_distance,
                include_plotlyjs=True,
                full_html=True,
            )
            artifacts["input_similarity_html"] = _read_file_bytes(save_html_input_distance)
        except Exception as exc:
            warning = f"Could not write input-similarity HTML: {exc}"
            warnings.append(warning)
            LOGGER.exception(warning)

    # -----------------------------
    # Final return
    # -----------------------------
    for column in LEADING_TERM_COLUMNS:
        if column not in leading_df.columns:
            leading_df[column] = pd.Series(index=leading_df.index, dtype=object)
    leading_df = leading_df[LEADING_TERM_COLUMNS]
    artifacts["filter_stages_tsv"] = _dataframe_tsv_bytes(pd.DataFrame(filter_stages))
    if artifacts["clustering_diagnostics_tsv"] is None:
        artifacts["clustering_diagnostics_tsv"] = _dataframe_tsv_bytes(clustering_debug_df)
    diagnostics["membership_scope"].update(
        {
            "terms_entering_clustering": len(cluster_df),
            "terms_retained_as_cluster_representatives": len(leading_df),
            "terms_selected_for_network_visualisation": len(network_terms),
            "heatmap_selected_term_count": len(heatmap_result.get("selected_terms", [])),
        }
    )
    analysis_state_out = AnalysisState(
        input_file_identity=requested_identity,
        parameter_signature=dict(analysis_signature),
        validated_input=validated_input_df.copy(deep=True),
        resolved_columns=dict(resolved_columns),
        input_validation=dict(input_validation_info),
        filter_stages=[dict(stage) for stage in filter_stages],
        analysis_warnings=analysis_warnings_for_cache,
        input_geneset=set(input_geneset),
        terms=cluster_df.copy(),
        input_equivalent_terms=input_equiv_terms.copy(),
        distance_matrix=dist_matrix.copy(),
        term_distance_matrix=term_dist.copy(),
        coordinates=coords.copy(),
        pcoa_info=dict(global_pcoa_info),
        cluster_labels=np.asarray(term_clusters, dtype=int).copy(),
        clustering_diagnostics=clustering_debug_df.copy(),
        clustering_sensitivity=dict(sensitivity),
        input_distances=dict(input_dist_dict),
    )
    artifacts["analysis_state"] = analysis_state_out
    return PCoAResult(
        scatter=fig_scatter,
        network=fig_network,
        input_similarity=fig_input_distance,
        plot_data=plot_df,
        leading_terms=leading_df,
        error=None,
        warnings=warnings,
        diagnostics=diagnostics,
        artifacts=artifacts,
    )
