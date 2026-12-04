"""Flask service for WormExp PCoA analysis.

Production configuration is environment-driven. Important settings are
``PCOA_DEBUG`` (false by default), ``PCOA_CORS_ALLOWED_ORIGINS`` (unset means
same-origin), ``PCOA_CACHE_TTL_SECONDS``, ``PCOA_MAX_UPLOAD_BYTES``,
``PCOA_MAX_TERMS``, ``PCOA_MAX_UNIQUE_GENES``,
``PCOA_MAX_DISTANCE_MATRIX_BYTES``, and ``PCOA_DOWNLOAD_PLOTLY_MODE``
(``inline`` by default; set ``cdn`` only when internet-dependent downloads are
acceptable). A production WSGI server should import the module-level ``app``.
"""

from __future__ import annotations

import base64
import io
import inspect
import json
import logging
import math
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
import weakref
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

os.environ.setdefault("MPLBACKEND", "Agg")

import numpy as np
import pandas as pd
from flask import Flask, Request, Response, redirect, render_template_string, request, url_for
from markupsafe import Markup

from pcoa_core import PCoAResult, run_term_gene_pcoa_network, save_selected_cluster_overlap_heatmap


def _overlap_symbol_lookup(analysis_state: Any) -> dict[str, str]:
    """Read display names paired with canonical overlap IDs in the uploaded TSV."""
    frame = getattr(analysis_state, "validated_input", None)
    resolved = getattr(analysis_state, "resolved_columns", None)
    if not isinstance(frame, pd.DataFrame) or not isinstance(resolved, Mapping):
        return {}
    id_column = resolved.get("overlap genes")
    if id_column not in frame or "OverlappedID_symbols" not in frame:
        return {}
    lookup: dict[str, str] = {}
    conflicting: set[str] = set()
    for id_cell, symbol_cell in zip(frame[id_column], frame["OverlappedID_symbols"]):
        ids = [value.strip() for value in id_cell.split(";")] if isinstance(id_cell, str) else []
        symbols = [value.strip() for value in symbol_cell.split(";")] if isinstance(symbol_cell, str) else []
        if len(ids) != len(symbols):
            continue
        for gene_id, symbol in zip(ids, symbols):
            if not gene_id or not symbol or symbol == gene_id or gene_id in conflicting:
                continue
            previous = lookup.setdefault(gene_id, symbol)
            if previous != symbol:
                lookup.pop(gene_id, None)
                conflicting.add(gene_id)
    return lookup


def _overlap_symbols_by_term(plot_data: pd.DataFrame, symbols: Mapping[str, str]) -> dict[str, str]:
    """Use the recomputed overlap from PCoA, with IDs as missing-name fallbacks."""
    if not isinstance(plot_data, pd.DataFrame) or not {"Label", "ActualOverlap"} <= set(plot_data):
        return {}
    by_term: dict[str, str] = {}
    for label, overlap in zip(plot_data["Label"], plot_data["ActualOverlap"]):
        if isinstance(overlap, (set, frozenset, list, tuple)):
            gene_ids = sorted(str(gene_id) for gene_id in overlap)
            by_term[str(label)] = ";".join(symbols.get(gene_id, gene_id) for gene_id in gene_ids)
    return by_term


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, *, minimum: int = 0) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return max(minimum, default)


def _env_float(name: str, default: float, *, minimum: float = 0.0) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, value) if math.isfinite(value) else default


def _env_int_tuple(name: str, default: tuple[int, ...]) -> tuple[int, ...]:
    values: list[int] = []
    for item in os.getenv(name, ",".join(str(x) for x in default)).split(","):
        try:
            value = int(item.strip())
        except ValueError:
            continue
        if value > 0 and value not in values:
            values.append(value)
    return tuple(values) or default


def _env_optional_int_tuple(
    name: str,
    default: tuple[int | None, ...],
) -> tuple[int | None, ...]:
    default_text = ",".join("none" if x is None else str(x) for x in default)
    values: list[int | None] = []
    for item in os.getenv(name, default_text).split(","):
        token = item.strip().lower()
        if token in {"", "none", "null"}:
            value = None
        else:
            try:
                value = int(token)
            except ValueError:
                continue
            if value <= 0:
                continue
        if value not in values:
            values.append(value)
    return tuple(values) or default


def _clustering_interpretation(diagnostics, plot_df, requested_method):
    """Describe the selected clustering from its actual term assignments."""
    clustering = diagnostics.get("clustering")
    if not isinstance(clustering, Mapping) or not isinstance(plot_df, pd.DataFrame):
        return None
    if "Type" not in plot_df or "Cluster" not in plot_df:
        return None
    terms = plot_df.loc[plot_df["Type"] == "Term", "Cluster"]
    if terms.empty:
        return None
    labels = pd.to_numeric(terms, errors="coerce")
    if labels.isna().any():
        return None
    assigned = labels >= 0
    assigned_count = int(assigned.sum())
    total = len(labels)
    cluster_count = int(labels[assigned].nunique())
    if cluster_count == 0:
        subject = (
            "HDBSCAN" if requested_method == "hdbscan" else
            "The selected clustering settings"
        )
        return (
            f"{subject} did not identify stable clusters under the selected "
            "parameters. Consider exploring alternative clustering parameters "
            "or distance settings."
        )
    unassigned_count = total - assigned_count
    if unassigned_count / total <= 0.5:
        return None
    method = str(clustering.get("selected_method") or requested_method).lower()
    method_label = "HDBSCAN" if method == "hdbscan" else "Clustering"
    cluster_word = "cluster" if cluster_count == 1 else "clusters"
    return (
        f"{method_label} identified {cluster_count} {cluster_word} containing "
        f"{assigned_count} of {total} gene sets ({assigned_count / total:.1%}). "
        f"The remaining {unassigned_count} gene sets ({unassigned_count / total:.1%}) "
        "were not assigned to a cluster. Interpret the identified clusters as "
        "exploratory groupings rather than distinct biological categories."
    )


def _is_replaced_clustering_warning(message):
    """Keep operational warnings; replace only duplicate cluster-status prose."""
    return (
        message.startswith("Most terms (") and "unassigned/noise" in message
        or message in {
            "No configuration formed an assigned cluster; all terms are unassigned.",
            "No clustering configuration formed assigned clusters; all terms are unassigned.",
        }
    )


def _partition_signature(labels):
    """Treat numeric cluster labels as arbitrary while preserving noise."""
    if labels is None:
        return None
    values = np.asarray(labels, dtype=int)
    groups = [
        frozenset(np.flatnonzero(values == label).tolist())
        for label in set(values) if label >= 0
    ]
    return frozenset(groups), frozenset(np.flatnonzero(values < 0).tolist())


def _hdbscan_alternatives(clustering, candidate_labels=None, selected_labels=None):
    """Offer distinct coverage/separation trade-offs from the existing sweep."""
    if not isinstance(clustering, Mapping) or clustering.get("selected_method") != "hdbscan":
        return []
    selected_params = clustering.get("selected_parameters")
    if not isinstance(selected_params, Mapping):
        return []
    selected_size = selected_params.get("min_cluster_size")
    selected_samples = selected_params.get("min_samples")
    if selected_size is None or selected_samples is None:
        return []
    selected_fraction = clustering.get("assigned_fraction")
    if not isinstance(selected_fraction, (int, float)) or not math.isfinite(selected_fraction):
        return []
    selected_silhouette = clustering.get("silhouette_score")
    selected_silhouette = (
        float(selected_silhouette)
        if isinstance(selected_silhouette, (int, float)) and math.isfinite(selected_silhouette)
        else None
    )
    selected_count = int(clustering.get("number_of_clusters") or 0)
    memberships = candidate_labels if isinstance(candidate_labels, Mapping) else {}
    selected_signature = _partition_signature(selected_labels)
    candidates = []
    for row in clustering.get("evaluated_configurations") or []:
        if not isinstance(row, Mapping) or row.get("method") != "hdbscan":
            continue
        params = row.get("parameters")
        if not isinstance(params, Mapping):
            continue
        try:
            size = int(params["min_cluster_size"])
            samples = int(params["min_samples"])
            clusters = int(row["n_clusters"])
            fraction = float(row["assigned_fraction"])
            silhouette = float(row["silhouette"])
            largest = float(row["largest_cluster_fraction"])
        except (KeyError, TypeError, ValueError):
            continue
        if (size, samples) == (int(selected_size), int(selected_samples)) or clusters < 2:
            continue
        if not all(math.isfinite(x) for x in (fraction, silhouette, largest)) or fraction <= 0:
            continue
        param_label = f"min_cluster_size={size};min_samples={samples}"
        signature = _partition_signature(memberships.get(param_label))
        if selected_signature is not None and signature is not None:
            if selected_signature == signature:
                continue
        elif (
            clusters == selected_count
            and math.isclose(fraction, selected_fraction, abs_tol=1e-12)
            and selected_silhouette is not None
            and math.isclose(silhouette, selected_silhouette, abs_tol=1e-12)
            and math.isclose(largest, float(clustering.get("largest_cluster_fraction") or 0), abs_tol=1e-12)
        ):
            # Older cached states may lack candidate labels. Avoid obvious
            # duplicates, while the current state uses actual memberships.
            continue
        candidates.append({
            "min_cluster_size": size,
            "min_samples": samples,
            "n_clusters": clusters,
            "assigned_fraction": fraction,
            "silhouette": silhouette,
            "imbalance": largest / fraction,
            "coverage_change_pp": 100 * (fraction - selected_fraction),
            "signature": signature,
        })

    chosen = []
    coverage = [
        row for row in candidates
        if row["assigned_fraction"] >= selected_fraction + 0.02
        and row["imbalance"] <= 0.80
    ]
    if coverage:
        winner = max(coverage, key=lambda row: (
            row["assigned_fraction"], row["silhouette"], -row["imbalance"]
        ))
        chosen.append({**winner, "title": "Higher coverage"})
    separation = [
        row for row in candidates
        if (selected_silhouette is None or row["silhouette"] >= selected_silhouette + 0.02
            or row["n_clusters"] > selected_count)
        and all(
            (row["min_cluster_size"], row["min_samples"])
            != (other["min_cluster_size"], other["min_samples"])
            and (row["signature"] is None or other["signature"] is None
                 or row["signature"] != other["signature"])
            for other in chosen
        )
    ]
    if separation:
        winner = max(separation, key=lambda row: (
            row["silhouette"], row["n_clusters"], row["assigned_fraction"]
        ))
        title = (
            "Higher separation" if selected_silhouette is None
            or winner["silhouette"] >= selected_silhouette + 0.02
            else "Finer clustering"
        )
        chosen.append({**winner, "title": title})
    return chosen


CACHE_TTL_SECONDS = _env_int("PCOA_CACHE_TTL_SECONDS", 1500, minimum=60)
MAX_UPLOAD_BYTES = _env_int("PCOA_MAX_UPLOAD_BYTES", 500 * 1024 * 1024, minimum=1)
MAX_TERMS = _env_int("PCOA_MAX_TERMS", 10000, minimum=2)
MAX_UNIQUE_GENES = _env_int("PCOA_MAX_UNIQUE_GENES", 0, minimum=0) or None
MAX_DISTANCE_MATRIX_BYTES = _env_int(
    "PCOA_MAX_DISTANCE_MATRIX_BYTES",
    512 * 1024 * 1024,
    minimum=1024,
)
NETWORK_MAX_EDGES = _env_int("PCOA_NETWORK_MAX_EDGES", 10000, minimum=1)
NETWORK_EDGE_WIDTH_BINS = _env_int("PCOA_NETWORK_EDGE_WIDTH_BINS", 4, minimum=1)
PCOA_NEGATIVE_FRACTION_THRESHOLD = _env_float(
    "PCOA_NEGATIVE_FRACTION_THRESHOLD", 0.01
)
PCOA_CORRECTION = os.getenv("PCOA_CORRECTION", "lingoes").strip().lower() or "lingoes"
INPUT_EQUIVALENT_OFFSET_FRACTION = _env_float(
    "PCOA_INPUT_EQUIVALENT_OFFSET_FRACTION", 0.02
)
AGGLO_K_VALUES = _env_int_tuple("PCOA_AGGLO_K_VALUES", (2, 3, 4))
HDBSCAN_MIN_CLUSTER_SIZES = _env_int_tuple(
    "PCOA_HDBSCAN_MIN_CLUSTER_SIZES", (5, 8, 10, 15)
)
HDBSCAN_MIN_SAMPLES_VALUES = _env_optional_int_tuple(
    "PCOA_HDBSCAN_MIN_SAMPLES_VALUES", (2, 3, 5, 8, 10)
)
METRIC_SENSITIVITY_MAX_TERMS = _env_int(
    "PCOA_METRIC_SENSITIVITY_MAX_TERMS", 800, minimum=0
)
DOWNLOAD_PLOTLY_MODE = os.getenv("PCOA_DOWNLOAD_PLOTLY_MODE", "inline").strip().lower()
DOWNLOAD_PLOTLYJS: bool | str = "cdn" if DOWNLOAD_PLOTLY_MODE == "cdn" else True

CACHE_DIR = os.getenv(
    "PCOA_CACHE_DIR",
    os.path.join(tempfile.gettempdir(), "wormexp_pcoa_cache"),
)
os.makedirs(CACHE_DIR, exist_ok=True)


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES

# Same-origin is the safe default. Cross-origin support is optional and requires
# both an explicit allowlist and the optional flask-cors package.
_cors_origins = tuple(
    origin.strip()
    for origin in os.getenv("PCOA_CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
)
if _cors_origins:
    try:
        from flask_cors import CORS
    except ImportError:
        app.logger.warning(
            "PCOA_CORS_ALLOWED_ORIGINS is set, but flask-cors is unavailable; "
            "continuing with same-origin behavior."
        )
    else:
        cors_credentials = _env_bool("PCOA_CORS_ALLOW_CREDENTIALS", False)
        if cors_credentials and "*" in _cors_origins:
            app.logger.warning(
                "Ignoring PCOA_CORS_ALLOW_CREDENTIALS because the configured "
                "origin allowlist contains a wildcard."
            )
            cors_credentials = False
        CORS(
            app,
            origins=list(_cors_origins),
            supports_credentials=cors_credentials,
        )

class CustomRequest(Request):
    # A file upload is one part; TSV rows do not consume multipart parts.
    max_form_parts = _env_int("PCOA_MAX_FORM_PARTS", 1000, minimum=10)


app.request_class = CustomRequest

# Logging
app.logger.setLevel(logging.INFO)
app.logger.info("PCoA service initialized.")
app.logger.info("MAX_CONTENT_LENGTH = %s", app.config["MAX_CONTENT_LENGTH"])
app.logger.info("max_form_parts = %s", CustomRequest.max_form_parts)


@dataclass
class _AnalysisCacheEntry:
    expires_at: float
    state: Any


_ANALYSIS_CACHE: dict[tuple[str, str], _AnalysisCacheEntry] = {}
_ANALYSIS_KEY_LOCKS = weakref.WeakValueDictionary()
_ANALYSIS_CACHE_LOCK = threading.RLock()
_RUN_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_SUPPORTED_SUFFIXES = (
    ".csv.gz",
    ".tsv.gz",
    ".xlsx",
    ".xls",
    ".tsv",
    ".txt",
    ".csv",
)


def _guess_suffix(filename: str) -> str:
    """
    Preserve extension so pcoa_core.py loader can correctly detect .gz/.xlsx/.xls etc.
    """
    fn = (filename or "").lower().strip()
    if fn.endswith(".csv.gz"):
        return ".csv.gz"
    if fn.endswith((".tsv.gz", ".txt.gz")):
        return ".tsv.gz"
    if fn.endswith(".gz"):
        raise ValueError(
            "Unsupported compressed file type. Use .csv.gz, .tsv.gz, or .txt.gz."
        )
    if fn.endswith(".tsv"):
        return ".tsv"
    if fn.endswith(".txt"):
        return ".txt"
    if fn.endswith(".csv"):
        return ".csv"
    if fn.endswith(".xlsx"):
        return ".xlsx"
    if fn.endswith(".xls"):
        return ".xls"
    # default (your WormExp flow posts TSV)
    return ".tsv"


def _normalise_run_id(raw_run_id: str) -> str | None:
    run_id = (raw_run_id or "").strip().lower()
    if not _RUN_ID_RE.fullmatch(run_id):
        return None
    try:
        return uuid.UUID(hex=run_id).hex
    except ValueError:
        return None


def _resolve_cached_input(run_id: str) -> str | None:
    """Resolve one exact UUID-named upload; never accept cache-key prefixes."""
    normalised = _normalise_run_id(run_id)
    if normalised is None:
        return None
    matches = [
        os.path.join(CACHE_DIR, normalised + suffix)
        for suffix in _SUPPORTED_SUFFIXES
        if os.path.isfile(os.path.join(CACHE_DIR, normalised + suffix))
    ]
    return matches[0] if len(matches) == 1 else None


def _owned_cache_entry_run_id(filename: str) -> str | None:
    """Return the run id only for files created by this service."""
    name = str(filename).lower()
    if len(name) <= 32 or not _RUN_ID_RE.fullmatch(name[:32]):
        return None
    suffix = name[32:]
    if suffix == ".json" or suffix in _SUPPORTED_SUFFIXES:
        return name[:32]
    return None


def _metadata_path(run_id: str) -> str:
    return os.path.join(CACHE_DIR, f"{run_id}.json")


def _save_run_metadata(run_id: str, original_filename: str) -> None:
    with open(_metadata_path(run_id), "w", encoding="utf-8") as handle:
        json.dump(
            {"original_filename": os.path.basename(original_filename or "")[:255]},
            handle,
            ensure_ascii=False,
        )


def _load_run_metadata(run_id: str) -> dict[str, Any]:
    try:
        with open(_metadata_path(run_id), "r", encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def _drop_analysis_cache_for_run(run_id: str) -> None:
    with _ANALYSIS_CACHE_LOCK:
        stale_keys = [key for key in _ANALYSIS_CACHE if key[0] == run_id]
        for key in stale_keys:
            _ANALYSIS_CACHE.pop(key, None)


def _cleanup_expired_analysis_cache(now: float | None = None) -> None:
    current_time = time.time() if now is None else now
    with _ANALYSIS_CACHE_LOCK:
        stale_keys = [
            key for key, entry in _ANALYSIS_CACHE.items()
            if entry.expires_at <= current_time
        ]
        for key in stale_keys:
            _ANALYSIS_CACHE.pop(key, None)


def _cleanup_old_cached_inputs():
    """Remove old cached upload files."""
    now = time.time()
    expired_run_ids: set[str] = set()
    try:
        with os.scandir(CACHE_DIR) as entries:
            for entry in entries:
                if not entry.is_file(follow_symlinks=False):
                    continue
                owned_run_id = _owned_cache_entry_run_id(entry.name)
                if owned_run_id is None:
                    continue
                if now - entry.stat(follow_symlinks=False).st_mtime <= CACHE_TTL_SECONDS:
                    continue
                os.remove(entry.path)
                expired_run_ids.add(owned_run_id)
    except Exception as e:
        app.logger.warning("Could not clean PCoA cache: %s", e)
    for run_id in expired_run_ids:
        _drop_analysis_cache_for_run(run_id)
    _cleanup_expired_analysis_cache(now)


def _hdbscan_grid(params: Mapping[str, Any]) -> tuple[tuple[int, ...], tuple[int | None, ...]]:
    sizes = (
        (params["hdbscan_min_cluster_size"],)
        if params["hdbscan_min_cluster_size"] is not None
        else HDBSCAN_MIN_CLUSTER_SIZES
    )
    samples = (
        (params["hdbscan_min_samples"],)
        if params["hdbscan_min_samples"] is not None
        else HDBSCAN_MIN_SAMPLES_VALUES
    )
    return sizes, samples


def _agglo_grid(params: Mapping[str, Any]) -> tuple[int, ...]:
    selected_k = params["agglomerative_k"]
    return (selected_k,) if selected_k is not None else AGGLO_K_VALUES


def _analysis_signature(params: Mapping[str, Any]) -> str:
    """Return a stable signature excluding network/heatmap-only controls."""
    hdbscan_sizes, hdbscan_samples = _hdbscan_grid(params)
    analytical = {
        "schema": 3,
        "overlap_percentile": params["overlap_percentile"],
        "min_overlap_percentage": params["min_overlap_percentage"],
        "term_distance_mode": params["term_distance_mode"],
        "input_distance_mode": params["input_distance_mode"],
        "clustering_method": params["clustering_method"],
        "max_fdr": 0.05,
        "max_input_distance": 0.99,
        "max_genes_cap": 30000,
        "weighting": "tfidf",
        "tversky_alpha": 0.7,
        "tversky_beta": 0.3,
        "agglo_k_values": _agglo_grid(params),
        "hdbscan_min_cluster_sizes": hdbscan_sizes,
        "hdbscan_min_samples_values": hdbscan_samples,
        "pcoa_negative_fraction_threshold": PCOA_NEGATIVE_FRACTION_THRESHOLD,
        "pcoa_correction": PCOA_CORRECTION,
        "max_upload_bytes": MAX_UPLOAD_BYTES,
        "max_terms": MAX_TERMS,
        "max_unique_genes": MAX_UNIQUE_GENES,
        "max_distance_matrix_bytes": MAX_DISTANCE_MATRIX_BYTES,
        "metric_sensitivity_max_terms": METRIC_SENSITIVITY_MAX_TERMS,
    }
    return json.dumps(analytical, sort_keys=True, separators=(",", ":"))


def _analysis_cache_key(run_id: str, params: Mapping[str, Any]) -> tuple[str, str]:
    return run_id, _analysis_signature(params)


def _analysis_key_lock(key: tuple[str, str]) -> threading.RLock:
    with _ANALYSIS_CACHE_LOCK:
        return _ANALYSIS_KEY_LOCKS.setdefault(key, threading.RLock())


def _get_cached_analysis_state(key: tuple[str, str]) -> Any | None:
    now = time.time()
    with _ANALYSIS_CACHE_LOCK:
        entry = _ANALYSIS_CACHE.get(key)
        if entry is None:
            return None
        if entry.expires_at <= now:
            _ANALYSIS_CACHE.pop(key, None)
            return None
        return entry.state


def _put_cached_analysis_state(key: tuple[str, str], state: Any) -> None:
    if state is None:
        return
    with _ANALYSIS_CACHE_LOCK:
        _ANALYSIS_CACHE[key] = _AnalysisCacheEntry(
            expires_at=time.time() + CACHE_TTL_SECONDS,
            state=state,
        )


def _safe_float(name, default, min_value=None, max_value=None):
    raw = request.args.get(name, default)
    try:
        raw = str(raw).replace(",", ".")
        val = float(raw)
    except Exception:
        val = float(default)
    if not math.isfinite(val):
        val = float(default)

    if min_value is not None:
        val = max(float(min_value), val)
    if max_value is not None:
        val = min(float(max_value), val)

    return val


def _safe_int(name, default, min_value=None, max_value=None):
    raw = request.args.get(name, default)
    try:
        val = int(raw)
    except Exception:
        val = int(default)

    if min_value is not None:
        val = max(int(min_value), val)
    if max_value is not None:
        val = min(int(max_value), val)

    return val


def _safe_optional_int(name, min_value=None, max_value=None):
    raw = request.args.get(name, "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    if min_value is not None:
        value = max(int(min_value), value)
    if max_value is not None:
        value = min(int(max_value), value)
    return value


def _safe_choice(name, default, allowed):
    val = str(request.args.get(name, default)).strip().lower()
    allowed = set(allowed)
    return val if val in allowed else default


def _safe_text(name: str, default: str = "", max_length: int = 200) -> str:
    return str(request.args.get(name, default)).strip()[:max_length]


def _get_pcoa_params():
    """Read user-adjustable PCoA/network parameters from GET query string."""
    clustering_method = _safe_choice(
        "clustering_method",
        "auto",
        {"auto", "hdbscan", "agglo", "agglomerative"},
    )
    if clustering_method == "agglomerative":
        clustering_method = "agglo"
    distance_aliases = {"weighted_jaccard": "weighted", "jaccard_weighted": "weighted"}
    term_distance_mode = _safe_choice(
        "term_distance_mode",
        "jaccard",
        {"jaccard", "tversky", "weighted", *distance_aliases},
    )
    input_distance_mode = _safe_choice(
        "input_distance_mode",
        "jaccard",
        {"jaccard", "tversky", "weighted", *distance_aliases},
    )
    params = {
        "overlap_percentile": _safe_float("overlap_percentile", 70, 0, 100),
        "min_overlap_percentage": _safe_float("min_overlap_percentage", 5.0, 0, 100),
        "hdbscan_min_cluster_size": _safe_optional_int("hdbscan_min_cluster_size", 2, MAX_TERMS),
        "hdbscan_min_samples": _safe_optional_int("hdbscan_min_samples", 1, MAX_TERMS),
        "agglomerative_k": _safe_optional_int("agglomerative_k", 2, MAX_TERMS),
        "term_distance_mode": distance_aliases.get(term_distance_mode, term_distance_mode),
        "input_distance_mode": distance_aliases.get(input_distance_mode, input_distance_mode),
        "cluster_heatmap_top_n": _safe_int("cluster_heatmap_top_n", 30, 2, 200),
        "cluster_heatmap_cluster": _safe_text("cluster_heatmap_cluster"),
        "cluster_heatmap_width": _safe_int("cluster_heatmap_width", 2400, 400, 4000),
        "cluster_heatmap_height": _safe_int("cluster_heatmap_height", 2400, 400, 4000),

        "clustering_method": clustering_method,

        "network_frac_per_cluster": _safe_float("network_frac_per_cluster", 0.50, 0.01, 1.0),
        "network_min_per_cluster": _safe_int("network_min_per_cluster", 2, 1, 100),
        "network_max_per_cluster": _safe_int("network_max_per_cluster", 50, 1, 300),
        "network_edge_distance_threshold": _safe_float("network_edge_distance_threshold", 0.90, 0.0, 1.0),
    }
    params["network_min_per_cluster"] = min(
        params["network_min_per_cluster"], params["network_max_per_cluster"]
    )
    return params


def _call_core(
    upload_path: str,
    params: Mapping[str, Any],
    work_dir: str,
    analysis_state: Any | None,
) -> PCoAResult:
    heatmap_prefix = os.path.join(work_dir, "cluster_overlap")
    clustering_method = params["clustering_method"]
    hdbscan_sizes, hdbscan_samples = _hdbscan_grid(params)
    selected_cluster: str | int | None = params["cluster_heatmap_cluster"] or None
    if isinstance(selected_cluster, str) and re.fullmatch(r"-?\d+", selected_cluster):
        selected_cluster = int(selected_cluster)
    core_kwargs: dict[str, Any] = {
        "excel_file": upload_path,
        "sheet_name": 0,
        "overlapped_col": "OverlappedID",
        "unique_input_col": "uniqueIDofInput",
        "unique_term_col": "uniqueIDofCuratedset",
        "term_col": "Term",
        "fdr_col": "FDR",
        "max_fdr": 0.05,
        "max_input_distance": 0.99,
        "use_input_distance": True,
        "max_genes_cap": 30000,
        "overlap_percentile": params["overlap_percentile"],
        "min_overlap_percentage": params["min_overlap_percentage"],
        "max_fdr_combined": 0.05,
        "use_dynamic_filter": True,
        "use_combined_filter": True,
        "use_post_clustering_filter": True,
        "use_overlap_count_filter": True,
        "term_distance_mode": params["term_distance_mode"],
        "input_distance_mode": params["input_distance_mode"],
        "weighting": "tfidf",
        "tversky_alpha": 0.7,
        "tversky_beta": 0.3,
        "cluster_methods": (
            ("hdbscan", "agglo") if clustering_method == "auto" else (clustering_method,)
        ),
        "agglo_k_values": _agglo_grid(params),
        "hdbscan_min_cluster_size": hdbscan_sizes[0],
        "hdbscan_min_samples": hdbscan_samples[0],
        "hdbscan_min_cluster_sizes": hdbscan_sizes,
        "hdbscan_min_samples_values": hdbscan_samples,
        "force_cluster_method": None if clustering_method == "auto" else clustering_method,
        "save_html_scatter": None,
        "save_html_network": None,
        "save_html_input_distance": None,
        "save_svg_network": None,
        "save_clustering_debug_tsv": os.path.join(work_dir, "clustering_diagnostics.tsv"),
        "save_nearest_input_tsv": None,
        "save_leading_terms_tsv": None,
        "save_cluster_overlap_heatmap": heatmap_prefix,
        "cluster_heatmap_mode": "largest",
        "cluster_heatmap_cluster": selected_cluster,
        "cluster_heatmap_gene_set_col": "TermGenes",
        "cluster_heatmap_top_n": params["cluster_heatmap_top_n"],
        "cluster_heatmap_width": params["cluster_heatmap_width"],
        "cluster_heatmap_height": params["cluster_heatmap_height"],
        "network_frac_per_cluster": params["network_frac_per_cluster"],
        "network_min_per_cluster": params["network_min_per_cluster"],
        "network_max_per_cluster": params["network_max_per_cluster"],
        "network_edge_distance_threshold": params["network_edge_distance_threshold"],
        "network_max_edges": NETWORK_MAX_EDGES,
        "network_edge_width_bins": NETWORK_EDGE_WIDTH_BINS,
        "label_top_n_nearest": 5,
        "giant_cluster_penalty": 0.10,
        "max_upload_bytes": MAX_UPLOAD_BYTES,
        "max_terms": MAX_TERMS,
        "max_unique_genes": MAX_UNIQUE_GENES,
        "max_distance_matrix_bytes": MAX_DISTANCE_MATRIX_BYTES,
        "metric_sensitivity_max_terms": METRIC_SENSITIVITY_MAX_TERMS,
        "pcoa_negative_fraction_threshold": PCOA_NEGATIVE_FRACTION_THRESHOLD,
        "pcoa_correction": PCOA_CORRECTION,
        "input_equivalent_offset_fraction": INPUT_EQUIVALENT_OFFSET_FRACTION,
        "analysis_state": analysis_state,
    }

    # This permits a rolling deployment with an older core while still passing
    # every supported hardening/cache option to the current core.
    signature = inspect.signature(run_term_gene_pcoa_network)
    accepts_var_kwargs = any(
        parameter.kind == inspect.Parameter.VAR_KEYWORD
        for parameter in signature.parameters.values()
    )
    if not accepts_var_kwargs:
        core_kwargs = {
            key: value for key, value in core_kwargs.items()
            if key in signature.parameters
        }

    result = run_term_gene_pcoa_network(**core_kwargs)
    required_fields = (
        "scatter",
        "network",
        "input_similarity",
        "plot_data",
        "leading_terms",
        "error",
        "warnings",
        "diagnostics",
        "artifacts",
    )
    missing_fields = [name for name in required_fields if not hasattr(result, name)]
    if missing_fields:
        raise TypeError(
            "PCoA core returned an invalid result; missing named fields: "
            + ", ".join(missing_fields)
        )
    return result


_ARTIFACT_KEYS = (
    "heatmap_png",
    "heatmap_svg",
    "heatmap_overlap_percent_tsv",
    "heatmap_overlap_counts_tsv",
    "heatmap_selected_terms_tsv",
    "network_edges_tsv",
    "clustering_diagnostics_tsv",
    "filter_stages_tsv",
)


def _artifact_bytes(value: Any, work_dir: str) -> bytes | None:
    """Convert an in-memory artifact or an explicit request-local path to bytes."""
    if value is None:
        return None
    if isinstance(value, bytes):
        return value
    if isinstance(value, (bytearray, memoryview)):
        return bytes(value)
    if isinstance(value, pd.DataFrame):
        return value.to_csv(sep="\t", index=False).encode("utf-8")

    if isinstance(value, os.PathLike):
        candidate = Path(value)
        is_explicit_path = True
    elif isinstance(value, str):
        candidate = Path(value)
        try:
            is_explicit_path = candidate.is_file()
        except (OSError, ValueError):
            is_explicit_path = False
        if not is_explicit_path:
            return value.encode("utf-8")
    else:
        return json.dumps(value, default=str, ensure_ascii=False).encode("utf-8")

    if not candidate.is_absolute():
        candidate = Path(work_dir) / candidate
    resolved_candidate = candidate.resolve()
    resolved_work_dir = Path(work_dir).resolve()
    try:
        resolved_candidate.relative_to(resolved_work_dir)
    except ValueError as exc:
        raise ValueError("Core artifact path escaped its request work directory.") from exc
    return resolved_candidate.read_bytes()


def _collect_artifact_payloads(
    result: PCoAResult,
    work_dir: str,
    warning_messages: list[str] | None = None,
) -> dict[str, bytes]:
    artifacts = dict(result.artifacts or {})
    prefix = os.path.join(work_dir, "cluster_overlap")
    fallbacks = {
        "heatmap_png": prefix + ".png",
        "heatmap_svg": prefix + ".svg",
        "heatmap_overlap_percent_tsv": prefix + "_overlap_percent.tsv",
        "heatmap_overlap_counts_tsv": prefix + "_overlap_counts.tsv",
        "heatmap_selected_terms_tsv": prefix + "_selected_terms.tsv",
        "clustering_diagnostics_tsv": os.path.join(
            work_dir, "clustering_diagnostics.tsv"
        ),
    }
    payloads: dict[str, bytes] = {}
    for key in _ARTIFACT_KEYS:
        source = artifacts.get(key)
        fallback = fallbacks.get(key)
        if source is None and fallback and os.path.isfile(fallback):
            source = Path(fallback)
        if source is None:
            continue
        try:
            payload = _artifact_bytes(source, work_dir)
        except Exception:
            app.logger.exception("Could not read PCoA artifact %s", key)
            if warning_messages is not None:
                warning_messages.append(
                    f"The generated {key.replace('_', ' ')} artifact could not be read."
                )
            continue
        if payload is not None:
            payloads[key] = payload
    return payloads


def _zip_artifacts(members: list[tuple[str, bytes]]) -> bytes:
    """Bundle request-local downloads without writing another temporary file."""
    with io.BytesIO() as output:
        with zipfile.ZipFile(output, "w") as archive:
            for filename, payload in members:
                entry = zipfile.ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
                entry.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(entry, payload)
        return output.getvalue()


def _all_cluster_heatmap_zip(state: Any, params: Mapping[str, Any], work_dir: str) -> bytes:
    """Render assigned-cluster SVGs plus an unassigned-terms SVG when present."""
    terms = state.terms
    if not isinstance(terms, pd.DataFrame) or terms.empty or "Cluster" not in terms:
        raise ValueError("No terms are available for heatmap download.")
    groups = terms.loc[terms["Cluster"].notna()]
    if groups.empty:
        raise ValueError("No terms are available for heatmap download.")

    columns = state.resolved_columns
    term_col = columns.get("term name", "Term")
    fdr_col = columns.get("FDR", "FDR")
    members: list[tuple[str, bytes]] = []
    cluster_ids = sorted(groups.loc[groups["Cluster"].ne(-1), "Cluster"].unique())
    if groups["Cluster"].eq(-1).any():
        cluster_ids.append(-1)
    for cluster_id in cluster_ids:
        cluster_rows = groups.loc[groups["Cluster"].eq(cluster_id)]
        if cluster_id == -1:
            display = "Unassigned terms"
            stem = "unassigned_terms_heatmap"
        else:
            display = str(cluster_rows["ClusterDisplay"].iloc[0]) if "ClusterDisplay" in cluster_rows else f"Cluster {cluster_id}"
            slug = re.sub(r"[^A-Za-z0-9_-]+", "_", display).strip("_") or "Cluster"
            stem = f"{slug}_id_{cluster_id}_heatmap"
        rendered = save_selected_cluster_overlap_heatmap(
            cluster_df=terms,
            term_col_actual=term_col,
            fdr_col_actual=fdr_col,
            selected_cluster=cluster_id,
            gene_set_col="TermGenes",
            top_n=params["cluster_heatmap_top_n"],
            out_prefix=os.path.join(work_dir, stem),
            width=params["cluster_heatmap_width"],
            height=params["cluster_heatmap_height"],
            return_artifacts=True,
            svg_only=True,
        )
        if not rendered or not os.path.isfile(rendered["svg_path"]):
            raise ValueError(f"Could not render the heatmap for {display}.")
        with open(rendered["svg_path"], "rb") as svg_file:
            members.append((stem + ".svg", svg_file.read()))
    return _zip_artifacts(members)


def _render_error_page(message: str, status: int) -> tuple[str, int]:
    return render_template_string(
        """
        <!doctype html><html lang="en"><head><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>PCoA error</title></head><body>
        <main><h1>PCoA could not be completed</h1><p>{{ message }}</p>
        <p><a href="{{ upload_url }}">Upload a WormExp result again</a></p></main>
        </body></html>
        """,
        message=message,
        upload_url=url_for("pcoa_network_page"),
    ), status


def _normalise_cluster_options(value: Any) -> list[dict[str, str]]:
    if isinstance(value, pd.DataFrame):
        value = value.to_dict(orient="records")
    if isinstance(value, Mapping):
        value = value.get("options", value)
        if isinstance(value, Mapping):
            value = [
                {"value": key, "size": item}
                for key, item in value.items()
            ]
    if not isinstance(value, (list, tuple)):
        return []

    options: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, Mapping):
            item = {"value": item}
        raw_value = item.get("value", item.get("cluster", item.get("id")))
        if raw_value is None:
            continue
        display = str(
            item.get(
                "option_label",
                item.get("display_label", item.get("label", f"Cluster {raw_value}")),
            )
        )
        size = item.get("size", item.get("count", item.get("n_terms")))
        if size is not None and "term" not in display.lower():
            display = f"{display} — {size} terms"
        options.append({"value": str(raw_value), "label": display})
    return options


def _plot_fragments(*figures: Any) -> list[Markup]:
    fragments: list[Markup] = []
    include_plotly: bool | str = "cdn"
    for figure in figures:
        if figure is None:
            fragments.append(Markup(""))
            continue
        # Plotly output is the sole deliberate trusted-HTML boundary. All service
        # messages, filenames, warnings, and diagnostics remain Jinja-escaped.
        fragments.append(
            Markup(
                figure.to_html(
                    full_html=False,
                    include_plotlyjs=include_plotly,
                )
            )
        )
        include_plotly = False
    return fragments


@app.errorhandler(413)
def _upload_too_large(_error):
    return _render_error_page(
        f"The upload exceeds the configured {MAX_UPLOAD_BYTES} byte limit.",
        413,
    )


# ====================================================
#                ROUTE: /pcoa_network_page
# ====================================================
@app.route("/pcoa", methods=["GET", "POST"])
@app.route("/pcoa_network_page", methods=["GET", "POST"])
def pcoa_network_page():
    # A long-running service can outlive cleanup of its /tmp cache directory.
    # Recreate it per request instead of relying on the import-time mkdir.
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
    except OSError:
        app.logger.exception("PCoA upload cache is unavailable: %s", CACHE_DIR)
        return _render_error_page(
            "The PCoA upload cache is unavailable. Please try again later.", 503
        )
    _cleanup_old_cached_inputs()

    # ----------------------------------------------------
    # POST = first file upload only
    # Save uploaded file in cache, then redirect to GET
    # ----------------------------------------------------
    if request.method == "POST":
        app.logger.info("Received POST for /pcoa_network_page")
        app.logger.info(f"Content-Length={request.content_length}")
        app.logger.info(f"MIME={request.headers.get('Content-Type')}")
        app.logger.info("Form keys=%s", list(request.form.keys()))
        app.logger.info("Files keys=%s", list(request.files.keys()))

        uploaded = request.files.get("excel_file")
        if not uploaded:
            return _render_error_page("No file was uploaded (field: excel_file).", 400)

        try:
            suffix = _guess_suffix(uploaded.filename)
        except ValueError as exc:
            return _render_error_page(str(exc), 400)
        run_id = uuid.uuid4().hex
        cached_input_path = os.path.join(CACHE_DIR, run_id + suffix)

        try:
            try:
                uploaded.save(cached_input_path)
            except FileNotFoundError:
                # The temporary cache can disappear between the check above
                # and opening the destination file; the stream is still unread.
                os.makedirs(CACHE_DIR, exist_ok=True)
                uploaded.save(cached_input_path)
            size_bytes = os.path.getsize(cached_input_path)
            if size_bytes > MAX_UPLOAD_BYTES:
                raise ValueError(
                    f"The upload exceeds the configured {MAX_UPLOAD_BYTES} byte limit."
                )
            _save_run_metadata(run_id, uploaded.filename or "")
        except Exception as exc:
            for path in (cached_input_path, _metadata_path(run_id)):
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    app.logger.warning("Could not remove incomplete upload %s", path)
            if isinstance(exc, ValueError):
                return _render_error_page(str(exc), 413)
            app.logger.exception("Could not cache PCoA upload for run %s", run_id)
            return _render_error_page("The uploaded file could not be stored.", 500)
        app.logger.info("Cached PCoA input for run %s (%s bytes)", run_id, size_bytes)

        return redirect(url_for(
            "pcoa_network_page",
            run_id=run_id,
            overlap_percentile=70,
            min_overlap_percentage=5.0,
            term_distance_mode="jaccard",
            input_distance_mode="jaccard",
            clustering_method="auto",
            cluster_heatmap_top_n=30,
            cluster_heatmap_width=2400,
            cluster_heatmap_height=2400,
            network_frac_per_cluster=0.50,
            network_min_per_cluster=2,
            network_max_per_cluster=50,
            network_edge_distance_threshold=0.90,
        ))

    # ----------------------------------------------------
    # GET without run_id = show upload page
    # ----------------------------------------------------
    raw_run_id = request.args.get("run_id", "").strip()

    if not raw_run_id:
        return render_template_string("""
        <!doctype html>
        <html lang="en">
        <head>
          <meta charset="utf-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1" />
          <title>WormExp PCoA</title>
          <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/css/bootstrap.min.css" rel="stylesheet">
        </head>
        <body class="bg-light">
          <div class="container py-5">
            <div class="card shadow-sm">
              <div class="card-header bg-white">
                <h1 class="h5 mb-0">Upload WormExp enrichment result</h1>
              </div>
              <div class="card-body">
                <form method="POST" action="{{ upload_url }}" enctype="multipart/form-data">
                  <div class="mb-3">
                    <label class="form-label">WormExp result file</label>
                    <input class="form-control" type="file" name="excel_file"
                           accept=".tsv,.txt,.csv,.xls,.xlsx,.tsv.gz,.txt.gz,.csv.gz" required>
                    <div class="form-text">
                      Supports TSV, TXT, CSV, XLS, XLSX, CSV.GZ, TSV.GZ, and TXT.GZ.
                    </div>
                  </div>
                  <button class="btn btn-primary" type="submit">Run PCoA</button>
                </form>
                <hr>
                <h2 class="h6">Configured resource limits</h2>
                <ul class="small text-muted mb-0">
                  <li>Maximum upload: {{ upload_mb }} MiB</li>
                  <li>Maximum enrichment terms: {{ max_terms }}</li>
                  <li>Maximum unique genes: {{ max_unique_genes }}</li>
                  <li>Maximum distance-matrix allocation: {{ matrix_mb }} MiB</li>
                  <li>Cached uploads expire after {{ cache_minutes }} minutes.</li>
                  <li>Standalone Plotly downloads: {{ plotly_download_mode }}.</li>
                </ul>
              </div>
            </div>
          </div>
        </body>
        </html>
        """,
            upload_url=url_for("pcoa_network_page"),
            upload_mb=round(MAX_UPLOAD_BYTES / (1024 * 1024), 1),
            max_terms=MAX_TERMS,
            max_unique_genes=MAX_UNIQUE_GENES or "not configured",
            matrix_mb=round(MAX_DISTANCE_MATRIX_BYTES / (1024 * 1024), 1),
            cache_minutes=round(CACHE_TTL_SECONDS / 60, 1),
            plotly_download_mode=(
                "internet-dependent CDN mode"
                if DOWNLOAD_PLOTLYJS == "cdn"
                else "fully offline with embedded JavaScript"
            ),
        ), 200

    # ----------------------------------------------------
    # GET with run_id = rerun analysis using cached file
    # ----------------------------------------------------
    run_id = _normalise_run_id(raw_run_id)
    upload_path = _resolve_cached_input(raw_run_id)
    if run_id is None or upload_path is None:
        return _render_error_page(
            "This PCoA run has expired or its cached input was not found. "
            "Please upload the WormExp result file again.",
            404,
        )

    params = _get_pcoa_params()

    if request.args.get("download_all_cluster_heatmaps") == "1":
        work_dir = tempfile.mkdtemp(prefix="pcoa_heatmaps_")
        try:
            cache_key = _analysis_cache_key(run_id, params)
            with _analysis_key_lock(cache_key):
                state = _get_cached_analysis_state(cache_key)
                if state is None:
                    result = _call_core(upload_path, params, work_dir, None)
                    if result.error:
                        raise ValueError(str(result.error))
                    artifacts = result.artifacts or {}
                    state = artifacts.get("_analysis_state", artifacts.get("analysis_state"))
                    _put_cached_analysis_state(cache_key, state)
            if state is None:
                raise ValueError("The clustering results are unavailable. Please rerun the analysis.")
            bundle = _all_cluster_heatmap_zip(state, params, work_dir)
            response = Response(json.dumps({
                "filename": "all_cluster_heatmaps_svg.zip",
                "b64": base64.b64encode(bundle).decode("ascii"),
            }), mimetype="application/json")
            response.headers["Cache-Control"] = "no-store"
            return response
        except ValueError as exc:
            return Response(json.dumps({"error": str(exc)}), status=400, mimetype="application/json")
        except Exception:
            app.logger.exception("Could not generate all cluster heatmaps for run %s", run_id)
            return Response(json.dumps({"error": "Could not generate all cluster heatmaps. Check the server log."}),
                            status=500, mimetype="application/json")
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    work_dir = tempfile.mkdtemp(prefix="pcoa_outputs_")
    artifact_payloads: dict[str, bytes] = {}
    artifact_warnings: list[str] = []
    try:
        size_bytes = os.path.getsize(upload_path)
        app.logger.info("Running PCoA for run %s (%s bytes)", run_id, size_bytes)
        cache_key = _analysis_cache_key(run_id, params)
        with _analysis_key_lock(cache_key):
            cached_state = _get_cached_analysis_state(cache_key)
            result = _call_core(upload_path, params, work_dir, cached_state)
            result_artifacts = dict(result.artifacts or {})
            new_state = result_artifacts.get(
                "_analysis_state", result_artifacts.get("analysis_state")
            )
            _put_cached_analysis_state(cache_key, new_state)
        artifact_payloads = _collect_artifact_payloads(
            result, work_dir, artifact_warnings
        )
    except Exception:
        app.logger.exception("Unexpected PCoA service failure for run %s", run_id)
        return _render_error_page(
            "The analysis failed unexpectedly. The server log contains diagnostic details.",
            500,
        )
    finally:
        try:
            shutil.rmtree(work_dir)
        except Exception:
            app.logger.exception(
                "Could not remove temporary PCoA output directory for run %s", run_id
            )

    fig_scatter = result.scatter
    fig_network = result.network
    fig_input_distance = result.input_similarity
    plot_df = result.plot_data
    leading_df = result.leading_terms
    overlap_symbols = _overlap_symbols_by_term(plot_df, _overlap_symbol_lookup(new_state))
    error_msg = str(result.error) if result.error else None
    warnings = [str(item) for item in (result.warnings or [])] + artifact_warnings
    diagnostics = dict(result.diagnostics or {})
    clustering_interpretation = _clustering_interpretation(
        diagnostics, plot_df, params["clustering_method"]
    )
    if clustering_interpretation:
        warnings = [warning for warning in warnings if not _is_replaced_clustering_warning(warning)]

    leading_table_columns = [
        "ClusterDisplay",
        "Term",
        "FDR",
        "GeneCount",
        "Overlap",
        "TermCoveragePercentage",
        "InputCoveragePercentage",
        "InputDistance",
    ]
    display_column_names = {
        "ClusterDisplay": "Cluster",
        "Label": "Term",
        "TermCoveragePercentage": "TermCoverage%",
        "InputCoveragePercentage": "InputCoverage%",
    }

    leading_parts = []
    if isinstance(leading_df, pd.DataFrame) and not leading_df.empty:
        sort_spec = [
            ("Cluster", True),
            ("Overlap", False),
            ("FDR", True),
        ]
        sort_columns = [name for name, _ascending in sort_spec if name in leading_df]
        ascending = [flag for name, flag in sort_spec if name in leading_df]
        leading_sorted = (
            leading_df.sort_values(sort_columns, ascending=ascending)
            if sort_columns else leading_df.copy()
        )
        leading_parts.append(leading_sorted[leading_table_columns])

    unassigned_columns = ["ClusterDisplay", "Label", "FDR", "GeneCount",
                          "Overlap", "TermCoveragePercentage",
                          "InputCoveragePercentage", "InputDistance"]
    if (isinstance(plot_df, pd.DataFrame)
            and set(unassigned_columns + ["Type"]) <= set(plot_df.columns)):
        unassigned = plot_df.loc[
            plot_df["ClusterDisplay"].eq("Unassigned") & plot_df["Type"].eq("Term"),
            unassigned_columns,
        ].copy()
        if not unassigned.empty:
            # Match the core's within-cluster representative filter, treating
            # Unassigned as its own display group without changing clustering.
            threshold = np.percentile(
                unassigned["TermCoveragePercentage"], params["overlap_percentile"]
            )
            unassigned = unassigned.loc[
                unassigned["TermCoveragePercentage"] >= threshold
            ]
            unassigned = unassigned.sort_values(
                ["Overlap", "FDR", "Label"], ascending=[False, True, True]
            ).rename(columns={"Label": "Term"})
            leading_parts.append(unassigned[leading_table_columns])

    leading_display = pd.concat(leading_parts, ignore_index=True).rename(
        columns=display_column_names
    ) if leading_parts else pd.DataFrame(
        columns=[display_column_names.get(column, column) for column in leading_table_columns]
    )
    if not leading_display.empty:
        leading_table_html = Markup(
            leading_display.to_html(
                index=False,
                escape=True,
                classes="table table-striped table-sm align-middle mb-0",
                border=0,
                table_id="leadingTermsTable",
            )
        )
    else:
        leading_table_html = Markup(
            "<div class='text-muted fst-italic'>No leading terms available.</div>"
        )

    scatter_html, network_html, input_distance_html = _plot_fragments(
        fig_scatter, fig_network, fig_input_distance
    )
    def opacity_controls_for(figure):
        controls = []
        if figure is None:
            return controls
        seen_opacity_groups = set()
        for trace in sorted(figure.data, key=lambda item: item.legendrank or 0):
            meta = trace.meta if isinstance(trace.meta, dict) else {}
            group = meta.get("opacity_group")
            if meta.get("opacity_role") not in ("cluster", "unassigned") or not group or group in seen_opacity_groups:
                continue
            seen_opacity_groups.add(group)
            color = trace.marker.color
            controls.append({
                "name": group,
                "color": color if isinstance(color, str) else "#6c757d",
                "value": round(100 * float(trace.marker.opacity)),
                "index": len(controls),
            })
        return controls

    opacity_controls_by_plot = {
        "scatter": opacity_controls_for(fig_scatter),
        "input_similarity": opacity_controls_for(fig_input_distance),
    }

    downloads: list[dict[str, str]] = []

    def add_download(label: str, filename: str, mime: str, payload: bytes | str | None):
        if payload is None:
            return
        payload_bytes = payload.encode("utf-8") if isinstance(payload, str) else payload
        downloads.append(
            {
                "label": label,
                "filename": filename,
                "mime": mime,
                "b64": base64.b64encode(payload_bytes).decode("ascii"),
            }
        )

    for figure, label, filename in (
        (fig_scatter, "Download scatter HTML", "pcoa_scatter.html"),
        (fig_input_distance, "Download input similarity HTML", "pcoa_input_similarity.html"),
        (fig_network, "Download network HTML", "pcoa_network.html"),
    ):
        if figure is not None:
            try:
                add_download(
                    label,
                    filename,
                    "text/html;charset=utf-8",
                    figure.to_html(full_html=True, include_plotlyjs=DOWNLOAD_PLOTLYJS),
                )
            except Exception:
                app.logger.exception("Could not convert %s for run %s", filename, run_id)
                warnings.append(f"The downloadable {label.lower()} could not be generated.")

    leading_export = leading_display.copy()
    leading_export.insert(
        leading_export.columns.get_loc("Overlap") + 1,
        "OverlappedID_symbols",
        leading_export["Term"].map(overlap_symbols).fillna(""),
    )
    add_download(
        "Download leading terms",
        "leading_terms.tsv",
        "text/tab-separated-values;charset=utf-8",
        leading_export.to_csv(sep="\t", index=False),
    )
    input_similarity_columns = [
        "ClusterDisplay", "Label", "FDR", "GeneCount", "Overlap",
        "TermCoveragePercentage", "InputCoveragePercentage", "InputDistance",
    ]
    if fig_input_distance is not None:
        required_columns = set(input_similarity_columns) | {"Type"}
        if isinstance(plot_df, pd.DataFrame) and required_columns <= set(plot_df.columns):
            all_terms = plot_df.loc[
                plot_df["Type"].isin(("Term", "Input-equivalent")),
                input_similarity_columns,
            ].copy()
            all_terms["InputSimilarity"] = 1.0 - pd.to_numeric(
                all_terms["InputDistance"], errors="coerce"
            )
            all_terms.insert(
                all_terms.columns.get_loc("Overlap") + 1,
                "OverlappedID_symbols",
                all_terms["Label"].map(overlap_symbols).fillna(""),
            )
            all_terms = all_terms.sort_values(
                ["ClusterDisplay", "InputDistance", "FDR", "Label"],
                kind="stable",
            )
            all_terms_display = all_terms.rename(columns=display_column_names)
            add_download(
                "Download all Input similarity terms",
                "input_similarity_terms.tsv",
                "text/tab-separated-values;charset=utf-8",
                all_terms_display.to_csv(sep="\t", index=False),
            )
        else:
            app.logger.warning("Input similarity term download is unavailable: plot data is incomplete")
            warnings.append("The all Input similarity terms download could not be generated.")
    if isinstance(plot_df, pd.DataFrame) and not plot_df.empty:
        add_download(
            "Download plotted term data",
            "pcoa_plot_data.tsv",
            "text/tab-separated-values;charset=utf-8",
            plot_df.to_csv(sep="\t", index=False),
        )

    artifact_downloads = {
        "heatmap_png": (
            "Download heatmap PNG", "cluster_overlap_heatmap.png", "image/png"
        ),
        "heatmap_svg": (
            "Download heatmap SVG", "cluster_overlap_heatmap.svg", "image/svg+xml"
        ),
        "heatmap_overlap_percent_tsv": (
            "Download directional percentages",
            "cluster_overlap_directional_percent.tsv",
            "text/tab-separated-values;charset=utf-8",
        ),
        "heatmap_overlap_counts_tsv": (
            "Download overlap counts",
            "cluster_overlap_counts.tsv",
            "text/tab-separated-values;charset=utf-8",
        ),
        "heatmap_selected_terms_tsv": (
            "Download selected terms",
            "cluster_overlap_selected_terms.tsv",
            "text/tab-separated-values;charset=utf-8",
        ),
        "network_edges_tsv": (
            "Download network edges",
            "pcoa_network_edges.tsv",
            "text/tab-separated-values;charset=utf-8",
        ),
    }
    for artifact_key, (label, filename, mime) in artifact_downloads.items():
        add_download(label, filename, mime, artifact_payloads.get(artifact_key))

    download_indices = {item["filename"]: index for index, item in enumerate(downloads)}
    download_specs = {
        "scatter": (
            ("Scatter HTML", "pcoa_scatter.html"),
            ("Scatter SVG", "pcoa_scatter.svg"),
            ("Plotted term data TSV", "pcoa_plot_data.tsv"),
        ),
        "input_similarity": (
            ("Similarity HTML", "pcoa_input_similarity.html"),
            ("Similarity SVG", "pcoa_input_similarity.svg"),
            ("All plotted terms TSV", "input_similarity_terms.tsv"),
        ),
        "network": (
            ("Network HTML", "pcoa_network.html"),
            ("Network SVG", "pcoa_network.svg"),
            ("Network edges", "pcoa_network_edges.tsv"),
        ),
        "heatmap": (
            ("Heatmap SVG", "cluster_overlap_heatmap.svg"),
            ("Heatmap PNG", "cluster_overlap_heatmap.png"),
            ("Directional percentages", "cluster_overlap_directional_percent.tsv"),
            ("Selected terms", "cluster_overlap_selected_terms.tsv"),
        ),
        "leading_terms": (
            ("Leading terms", "leading_terms.tsv"),
            ("All Input similarity terms", "input_similarity_terms.tsv"),
            ("Overlap counts", "cluster_overlap_counts.tsv"),
        ),
    }
    svg_figures = {
        "scatter": fig_scatter,
        "input_similarity": fig_input_distance,
        "network": fig_network,
    }
    download_menus = {}
    for group, specs in download_specs.items():
        items = []
        if group == "heatmap" and _normalise_cluster_options(diagnostics.get("cluster_options")):
            bundle_args = request.args.to_dict(flat=True)
            bundle_args["download_all_cluster_heatmaps"] = "1"
            items.append({
                "label": "All cluster heatmaps + unassigned (SVG ZIP)",
                "bundle_url": url_for("pcoa_network_page", **bundle_args),
                "filename": "all_cluster_heatmaps_svg.zip",
            })
        for label, filename in specs:
            if filename in download_indices:
                items.append({"label": label, "index": download_indices[filename]})
            elif filename.endswith(".svg") and svg_figures.get(group) is not None:
                items.append({"label": label, "svg_group": group, "filename": filename})
        download_menus[group] = items

    membership_scope = diagnostics.get("membership_scope") or {
        "Terms entering clustering": "post-global-filter term set used by scatter and clustering",
        "Terms retained as cluster representatives": "within-cluster representative filter used by the leading-term table",
        "Terms selected for network visualisation": "top-ranked cluster representatives, terms nearest to the input, and input-equivalent terms when present",
        "Terms selected for the heatmap": "selected assigned cluster or explicitly selected unassigned terms with its own top-N setting",
    }
    if isinstance(membership_scope, Mapping):
        scope_labels = {
            "scatter_and_clustering": "Terms entering clustering",
            "leading_terms": "Terms retained as cluster representatives",
            "network": "Terms selected for network visualisation",
            "heatmap": "Terms selected for the heatmap",
        }
        scope_items = [
            (scope_labels.get(str(key), str(key)), str(value))
            for key, value in membership_scope.items()
        ]
    else:
        scope_items = [("Membership scope", str(membership_scope))]

    cluster_options = _normalise_cluster_options(diagnostics.get("cluster_options"))
    clustering_summary = diagnostics.get("clustering")
    selected_clustering_metrics = []
    clustering_sensitivity_summary = ""
    selected_parameters_readable = "Not available"
    alternative_recommendations = []
    if isinstance(clustering_summary, Mapping):
        selected_clustering_method = str(
            clustering_summary.get("selected_method") or
            (params["clustering_method"] if params["clustering_method"] != "auto" else "not available")
        )
        selected_params = clustering_summary.get("selected_parameters")
        if isinstance(selected_params, Mapping) and selected_params:
            selected_parameters_readable = " · ".join(
                f"{key} = {value}" for key, value in selected_params.items()
            )
        candidate_labels = {}
        selected_labels = None
        if new_state is not None:
            candidate_labels = getattr(
                getattr(new_state, "clustering_diagnostics", None), "attrs", {}
            ).get("hdbscan_candidate_labels", {})
            selected_labels = getattr(new_state, "cluster_labels", None)
        alternative_recommendations = _hdbscan_alternatives(
            clustering_summary, candidate_labels, selected_labels
        )
        for label, key, percent in (
            ("Assigned terms", "assigned_fraction", True),
            ("Silhouette", "silhouette_score", False),
            ("Mean HDBSCAN persistence", "mean_cluster_persistence", False),
        ):
            value = clustering_summary.get(key)
            if isinstance(value, (int, float)) and math.isfinite(value):
                selected_clustering_metrics.append(
                    f"{label}: {value:.1%}" if percent else f"{label}: {value:.3f}"
                )
        sensitivity = clustering_summary.get("sensitivity")
        if isinstance(sensitivity, Mapping):
            comparisons = []
            for comparison in sensitivity.get("metric_comparisons", []):
                if not isinstance(comparison, Mapping):
                    continue
                if comparison.get("status") == "all_noise":
                    comparisons.append(
                        f"{comparison.get('metric', 'other')}: all terms unassigned"
                    )
                    continue
                if comparison.get("status") != "tested":
                    continue
                ari = comparison.get("adjusted_rand_all_terms")
                overlap = comparison.get("assigned_set_jaccard")
                if all(isinstance(value, (int, float)) and math.isfinite(value)
                       for value in (ari, overlap)):
                    comparisons.append(
                        f"{comparison.get('metric', 'other')}: ARI {ari:.3f}, "
                        f"assigned-set overlap {overlap:.3f}"
                    )
            if comparisons:
                clustering_sensitivity_summary = "; ".join(comparisons)
            elif str(sensitivity.get("status", "")).startswith("skipped"):
                clustering_sensitivity_summary = str(sensitivity["status"])
    else:
        selected_clustering_method = "not available"
    heatmap_png = artifact_payloads.get("heatmap_png")
    heatmap_png_b64 = (
        base64.b64encode(heatmap_png).decode("ascii") if heatmap_png else ""
    )
    source_name = str(_load_run_metadata(run_id).get("original_filename", ""))

    html = render_template_string(
        """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PCoA Results</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/css/bootstrap.min.css" rel="stylesheet">
  <style>
    .plot-container,.js-plotly-plot{width:100%!important}
    .table-sticky thead th{position:sticky;top:0;background:white;z-index:1}
    #leadingTermsTable{width:100%}
    #leadingTermsTable th,#leadingTermsTable td{vertical-align:middle}
    #leadingTermsTable th:nth-child(2),#leadingTermsTable td:nth-child(2){text-align:left;white-space:normal;word-break:break-word}
    .rerun-card{border-radius:.65rem;overflow:hidden}
    .rerun-card .card-header{padding:1rem 1.25rem;background:#f8f9fb!important}
    .rerun-card .card-header h2{display:flex;align-items:center;gap:.75rem;font-size:1.4rem;font-weight:700;color:#172338}
    .rerun-card .settings-icon{font-size:1.55rem;line-height:1;color:#4e5c73}
    .rerun-card .card-body{padding:1.25rem}
    .rerun-form{display:grid;gap:1.35rem}
    .rerun-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1rem;align-items:end}
    .rerun-grid-network{grid-template-columns:repeat(4,minmax(0,1fr)) minmax(9rem,.8fr)}
    .rerun-field{min-width:0}
    .rerun-field .form-label{display:block;margin-bottom:.45rem;color:#25314a;font-size:.92rem;font-weight:500}
    .rerun-field .form-control,.rerun-field .form-select{min-height:2.5rem;font-size:.95rem}
    .rerun-submit{min-height:2.5rem;font-weight:600}
    .rerun-help{border-top:1px solid #dee2e6;padding-top:1rem;margin-top:1.35rem;color:#667085}
    .folded-card>summary{display:flex;align-items:center;justify-content:space-between;cursor:pointer;list-style:none}
    .folded-card>summary::-webkit-details-marker{display:none}
    .folded-card>summary::marker{content:""}
    .folded-card>summary::after{content:"▾";color:#667085;font-size:1.2rem;line-height:1}
    .folded-card[open]>summary::after{transform:rotate(180deg)}
    .folded-card>summary:focus-visible{outline:2px solid #0d6efd;outline-offset:-2px}
    .download-menu{position:relative}
    .download-menu>summary{display:flex;align-items:center;gap:.5rem;cursor:pointer;list-style:none}
    .download-menu>summary::-webkit-details-marker{display:none}
    .download-menu>summary::marker{content:""}
    .download-menu>summary::after{content:"";width:.5rem;height:.5rem;border-right:1.5px solid currentColor;border-bottom:1.5px solid currentColor;transform:rotate(45deg);margin:-.2rem .1rem 0 .2rem}
    .download-menu[open]>summary::after{transform:rotate(225deg);margin:.2rem .1rem 0 .2rem}
    .download-menu-list{position:absolute;right:0;top:calc(100% + .25rem);z-index:20;min-width:13rem;padding:.35rem 0;background:#fff;border:1px solid #dee2e6;border-radius:.375rem;box-shadow:0 .5rem 1rem rgba(0,0,0,.15)}
    .download-menu-list button{display:block;width:100%;padding:.4rem .85rem;text-align:left;border:0;background:#fff;color:#212529}
    .download-menu-list button:hover,.download-menu-list button:focus{background:#e9ecef}
    .card-header:has(.download-menu[open]){z-index:21}
    .plot-opacity-controls{display:flex;flex-wrap:wrap;align-items:flex-start;gap:.75rem;border-top:1px solid #dee2e6;padding-top:.85rem;margin-top:.5rem}
    .plot-opacity-control{flex:0 1 13rem;max-width:100%;min-width:0;color:#344054}
    .plot-opacity-heading{display:flex;align-items:center;gap:.35rem;font-size:.8rem;font-weight:600}
    .plot-opacity-heading label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .plot-opacity-heading output{margin-left:auto;font-variant-numeric:tabular-nums;font-weight:400}
    .plot-opacity-swatch{flex:none;width:.7rem;height:.7rem;border-radius:50%;background:var(--cluster-color)}
    .plot-opacity-control input[type=range]{display:block;width:100%;margin:.35rem 0 0;accent-color:var(--cluster-color);cursor:pointer}
    .selected-config{border-left:3px solid #0d6efd;padding-left:.9rem}
    .selected-config-heading,.alternative-heading{display:flex;align-items:center;justify-content:space-between;gap:.75rem}
    .selected-config-parameters{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;overflow-wrap:anywhere}
    .alternative-row{display:flex;align-items:center;justify-content:space-between;gap:1rem;border:1px solid #dee2e6;border-radius:.5rem;padding:.75rem .9rem}
    .alternative-row+.alternative-row{margin-top:.55rem}
    .alternative-row .btn{flex:none}
    @media(max-width:575.98px){.alternative-row{align-items:flex-start;flex-direction:column}.alternative-row .btn{width:100%}}
    @media(max-width:991.98px){.rerun-grid,.rerun-grid-network{grid-template-columns:repeat(2,minmax(0,1fr))}.rerun-submit{grid-column:1/-1}}
    @media(max-width:575.98px){.rerun-grid,.rerun-grid-network{grid-template-columns:minmax(0,1fr)}}
  </style>
</head>
<body class="bg-light">
{% macro download_menu(group) %}
  {% if download_menus[group] %}
  <details class="download-menu">
    <summary class="btn btn-outline-secondary btn-sm" aria-label="Download {{ group | replace('_', ' ') }} files"><span aria-hidden="true">&#x2913;</span> Download</summary>
    <div class="download-menu-list">
      {% for item in download_menus[group] %}
      <button type="button" class="artifact-download" {% if item.bundle_url is defined %}data-bundle-url="{{ item.bundle_url }}" data-filename="{{ item.filename }}"{% elif item.index is defined %}data-download-index="{{ item.index }}"{% else %}data-svg-group="{{ item.svg_group }}" data-filename="{{ item.filename }}"{% endif %}>{{ item.label }}</button>
      {% endfor %}
    </div>
  </details>
  {% endif %}
{% endmacro %}
<main class="container-xl py-4">
  <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
    <div>
      <h1 class="h4 mb-0">PCoA Results</h1>
      <div class="text-muted small">Scatter, input similarity, network, heatmap, and leading terms</div>
      {% if source_name %}<div class="text-muted small">Uploaded file: {{ source_name }}</div>{% endif %}
    </div>
    <div class="d-flex align-items-center gap-2">
      <a class="btn btn-outline-secondary btn-sm" href="index.do">Home</a>
      <a class="btn btn-outline-secondary btn-sm" href="{{ upload_url }}">New upload</a>
    </div>
  </div>

  {% if error_msg %}<div class="alert alert-danger" role="alert">{{ error_msg }}</div>{% endif %}
  {% if warnings %}
  <div class="alert alert-warning" role="alert">
    <h2 class="h6">Analysis warnings</h2>
    <ul class="mb-0">{% for warning in warnings %}<li>{{ warning }}</li>{% endfor %}</ul>
  </div>
  {% endif %}

  <section class="card shadow-sm mb-3 rerun-card">
    <div class="card-header"><h2 class="mb-0"><span class="settings-icon" aria-hidden="true">&#9881;</span>Rerun analysis</h2></div>
    <div class="card-body">
      <form method="GET" action="{{ rerun_url }}" class="rerun-form" id="rerun-analysis-form">
        <input type="hidden" name="run_id" value="{{ run_id }}">
        <div class="rerun-grid">
          <div class="rerun-field"><label class="form-label" for="rerun-clustering-method">Clustering method</label>
          <select class="form-select" id="rerun-clustering-method" name="clustering_method">
            <option value="auto" {% if params.clustering_method == "auto" %}selected{% endif %}>Automatic comparison</option>
            <option value="hdbscan" {% if params.clustering_method == "hdbscan" %}selected{% endif %}>HDBSCAN only</option>
            <option value="agglo" {% if params.clustering_method == "agglo" %}selected{% endif %}>Agglomerative only</option>
          </select></div>
          <div class="rerun-field"><label class="form-label" for="rerun-term-distance">Term-term distance</label>
          <select class="form-select" id="rerun-term-distance" name="term_distance_mode">
            {% for choice in ["jaccard","tversky","weighted"] %}<option value="{{ choice }}" {% if params.term_distance_mode == choice %}selected{% endif %}>{{ choice }}</option>{% endfor %}
          </select></div>
          <div class="rerun-field"><label class="form-label" for="rerun-query-distance">Term-query ranking distance</label>
          <select class="form-select" id="rerun-query-distance" name="input_distance_mode">
            {% for choice in ["jaccard","tversky","weighted"] %}<option value="{{ choice }}" {% if params.input_distance_mode == choice %}selected{% endif %}>{{ choice }}</option>{% endfor %}
          </select></div>
          <div class="rerun-field"><label class="form-label" for="rerun-heatmap-cluster">Heatmap group</label>
          <select class="form-select" id="rerun-heatmap-cluster" name="cluster_heatmap_cluster">
            <option value="">Largest assigned cluster (default)</option>
            {% for option in cluster_options %}<option value="{{ option.value }}" {% if params.cluster_heatmap_cluster == option.value %}selected{% endif %}>{{ option.label }}</option>{% endfor %}
          </select></div>
        </div>
        <div class="rerun-grid">
          <div class="rerun-field"><label class="form-label" for="rerun-overlap-percentile">Overlap percentile</label>
          <input class="form-control" id="rerun-overlap-percentile" type="number" step="1" min="0" max="100" name="overlap_percentile" value="{{ params.overlap_percentile }}"></div>
          <div class="rerun-field"><label class="form-label" for="rerun-minimum-coverage">Minimum term coverage %</label>
          <input class="form-control" id="rerun-minimum-coverage" type="number" step="0.1" min="0" max="100" name="min_overlap_percentage" value="{{ params.min_overlap_percentage }}"></div>
          <div class="rerun-field"><label class="form-label" for="rerun-hdbscan-min-cluster-size">HDBSCAN min cluster size</label>
          <input class="form-control" id="rerun-hdbscan-min-cluster-size" type="number" step="1" min="2" max="{{ max_terms }}" name="hdbscan_min_cluster_size" value="{{ params.hdbscan_min_cluster_size if params.hdbscan_min_cluster_size is not none else '' }}" placeholder="Auto sweep"></div>
          <div class="rerun-field"><label class="form-label" for="rerun-hdbscan-min-samples">HDBSCAN min samples</label>
          <input class="form-control" id="rerun-hdbscan-min-samples" type="number" step="1" min="1" max="{{ max_terms }}" name="hdbscan_min_samples" value="{{ params.hdbscan_min_samples if params.hdbscan_min_samples is not none else '' }}" placeholder="Auto sweep"></div>
        </div>
        <div class="rerun-grid">
          <div class="rerun-field"><label class="form-label" for="rerun-agglomerative-k">Agglomerative_k</label>
          <input class="form-control" id="rerun-agglomerative-k" type="number" step="1" min="2" max="{{ max_terms }}" name="agglomerative_k" value="{{ params.agglomerative_k if params.agglomerative_k is not none else '' }}" placeholder="Default sweep"></div>
          <div class="rerun-field"><label class="form-label" for="rerun-heatmap-width">Heatmap width (px)</label>
          <input class="form-control" id="rerun-heatmap-width" type="number" min="400" max="4000" name="cluster_heatmap_width" value="{{ params.cluster_heatmap_width }}"></div>
          <div class="rerun-field"><label class="form-label" for="rerun-heatmap-height">Heatmap height (px)</label>
          <input class="form-control" id="rerun-heatmap-height" type="number" min="400" max="4000" name="cluster_heatmap_height" value="{{ params.cluster_heatmap_height }}"></div>
          <div class="rerun-field"><label class="form-label" for="rerun-heatmap-top-n">Heatmap top N</label>
          <input class="form-control" id="rerun-heatmap-top-n" type="number" min="2" max="200" name="cluster_heatmap_top_n" value="{{ params.cluster_heatmap_top_n }}"></div>
        </div>
        <div class="rerun-grid rerun-grid-network">
          <div class="rerun-field"><label class="form-label" for="rerun-network-fraction">Network fraction/cluster</label>
          <input class="form-control" id="rerun-network-fraction" type="number" step="any" min="0.01" max="1" name="network_frac_per_cluster" value="{{ params.network_frac_per_cluster }}"></div>
          <div class="rerun-field"><label class="form-label" for="rerun-network-minimum">Network minimum/cluster</label>
          <input class="form-control" id="rerun-network-minimum" type="number" min="1" max="100" name="network_min_per_cluster" value="{{ params.network_min_per_cluster }}"></div>
          <div class="rerun-field"><label class="form-label" for="rerun-network-maximum">Network maximum/cluster</label>
          <input class="form-control" id="rerun-network-maximum" type="number" min="1" max="300" name="network_max_per_cluster" value="{{ params.network_max_per_cluster }}"></div>
          <div class="rerun-field"><label class="form-label" for="rerun-network-threshold">Network edge distance threshold</label>
          <input class="form-control" id="rerun-network-threshold" type="number" step="0.01" min="0" max="1" name="network_edge_distance_threshold" value="{{ params.network_edge_distance_threshold }}"></div>
          <button class="btn btn-warning w-100 rerun-submit" type="submit">Rerun analysis</button>
        </div>
      </form>
      <p class="small rerun-help mb-0">Term-term distance controls ordination, clustering, and network similarity. Term-query distance controls ranking against the uploaded query. Leave either HDBSCAN field blank to compare its configured values. Leave Agglomerative_k blank to compare its configured values; choose Agglomerative only to display the specified k. Network and heatmap-only changes reuse cached analytical state.</p>
    </div>
  </section>

  <div class="row g-3">
    {% for group, title, plot, empty_text in [("scatter","PCoA scatter",scatter_html,"No scatter plot was generated."),("input_similarity","Input similarity",input_distance_html,"No input-similarity plot was generated."),("network","Term network",network_html,"No network plot was generated.")] %}
    <div class="col-12"><section class="card shadow-sm" id="plot-{{ group }}"><div class="card-header bg-white d-flex align-items-center justify-content-between gap-2"><h2 class="h6 mb-0">{{ title }}</h2>{{ download_menu(group) }}</div>
      <div class="card-body">{% if plot %}{{ plot }}{% if opacity_controls_by_plot.get(group) %}<div class="plot-opacity-controls" aria-label="{{ title }} cluster point opacity">{% for control in opacity_controls_by_plot[group] %}<div class="plot-opacity-control" style="--cluster-color:{{ control.color }}"><div class="plot-opacity-heading"><span class="plot-opacity-swatch" aria-hidden="true"></span><label for="{{ group }}-opacity-{{ control.index }}">{{ control.name }}</label><output id="{{ group }}-opacity-value-{{ control.index }}" for="{{ group }}-opacity-{{ control.index }}">{{ control.value }}%</output></div><input id="{{ group }}-opacity-{{ control.index }}" class="plot-opacity-slider" type="range" min="5" max="100" step="1" value="{{ control.value }}" data-plot-group="{{ group }}" data-opacity-group="{{ control.name }}" aria-label="{{ title }} {{ control.name }} point opacity"></div>{% endfor %}</div>{% endif %}{% else %}<p class="text-muted fst-italic">{{ empty_text }}</p>{% endif %}</div></section></div>
    {% endfor %}

    <div class="col-12"><section class="card shadow-sm">
      <div class="card-header bg-white d-flex align-items-center justify-content-between gap-2"><h2 class="h6 mb-0">Selected-group directional overlap heatmap</h2>{{ download_menu("heatmap") }}</div>
      <div class="card-body">
        <p><strong>Cell definition:</strong> Percentage of row-term genes covered by the column term. This matrix is directional and is not a symmetric generic overlap percentage.</p>
        {% if params.cluster_heatmap_cluster == '-1' %}<p class="text-muted small">Unassigned terms are not a cluster. This display shows up to {{ params.cluster_heatmap_top_n }} terms ordered by FDR, then input distance, to explore shared genes.</p>{% endif %}
        {% if heatmap_png_b64 %}<img src="data:image/png;base64,{{ heatmap_png_b64 }}" class="img-fluid" alt="Percentage of row-term genes covered by the column term">{% else %}<p class="text-muted fst-italic">No heatmap was generated; select a group with at least two terms.</p>{% endif %}
      </div></section></div>

    <div class="col-12"><section class="card shadow-sm">
      <div class="card-header bg-white d-flex align-items-center justify-content-between gap-2"><h2 class="h6 mb-0">Leading terms / cluster representatives</h2>{{ download_menu("leading_terms") }}</div>
      <div class="card-body"><p class="small text-muted">Term coverage is overlap divided by term size; input coverage is overlap divided by query size. The {{ params.overlap_percentile }}th-percentile TermCoverage% representative filter applies separately to each assigned cluster and to Unassigned. The Leading terms download matches this table; All Input similarity terms includes every plotted term, including those filtered from this table.</p>
        <div class="table-responsive table-sticky" style="max-height:60vh">{{ leading_table_html }}</div></div>
    </section></div>
  </div>

  <details class="card shadow-sm mb-3 folded-card" id="selectedClusteringDetails">
    <summary class="card-header bg-white"><h2 class="h6 mb-0">Selected clustering method</h2><span class="badge rounded-pill text-bg-light ms-2">{{ selected_clustering_method|upper }}</span></summary>
    <div class="card-body">
      <div class="selected-config mb-3">
        <div class="selected-config-heading mb-2"><h3 class="h6 mb-0">Current configuration</h3><span class="badge rounded-pill text-bg-primary">{% if clustering_summary and clustering_summary.number_of_clusters %}Selected{% else %}No clusters{% endif %}</span></div>
        <p class="selected-config-parameters small mb-1">{{ selected_parameters_readable }}</p>
        {% if selected_clustering_metrics %}<p class="small text-muted mb-2">{{ selected_clustering_metrics|join(" · ") }}</p>{% endif %}
        {% if clustering_sensitivity_summary %}<p class="small mb-2">Term-metric consistency (same clustering settings): {{ clustering_sensitivity_summary }}</p>{% endif %}
        {% if clustering_interpretation %}<div class="small" role="status"><strong><span aria-hidden="true">&#9432;</span> Clustering interpretation:</strong> {{ clustering_interpretation }}</div>{% endif %}
      </div>
      {% if clustering_summary and clustering_summary.selected_method == "hdbscan" %}
      <section class="border-top pt-3" aria-label="Explore alternative configurations">
        <div class="alternative-heading mb-2"><h3 class="h6 mb-0">Explore alternative configurations</h3></div>
        <p class="small text-muted mb-2">Alternative parameters may reveal different groupings of enriched gene sets; these trade-offs do not establish better biological clustering. Choose a suggestion to fill the rerun controls, then start the rerun yourself.</p>
        {% if alternative_recommendations %}
          {% for alternative in alternative_recommendations %}
          <div class="alternative-row">
            <div><strong>{{ alternative.title }}</strong>
              <div class="small selected-config-parameters mt-1">min_cluster_size = {{ alternative.min_cluster_size }} · min_samples = {{ alternative.min_samples }}</div>
              <div class="small text-muted">{{ alternative.n_clusters }} clusters · Assigned: {{ "%.1f%%"|format(alternative.assigned_fraction * 100) }} · Silhouette: {{ "%.3f"|format(alternative.silhouette) }} · Coverage change: {{ "%+.1f"|format(alternative.coverage_change_pp) }} percentage points</div>
            </div>
            <button type="button" class="btn btn-outline-secondary btn-sm use-hdbscan-parameters" data-min-cluster-size="{{ alternative.min_cluster_size }}" data-min-samples="{{ alternative.min_samples }}">Use these parameters</button>
          </div>
          {% endfor %}
        {% else %}<p class="small text-muted mb-0">No distinct alternative in the evaluated HDBSCAN configurations met these trade-off criteria.</p>{% endif %}
      </section>
      {% endif %}
    </div>
  </details>

  <details class="card shadow-sm mb-3 folded-card" id="termMembershipDetails">
    <summary class="card-header bg-white"><h2 class="h6 mb-0">Term membership by output</h2></summary>
    <div class="card-body"><ul class="mb-0">{% for label, description in scope_items %}<li><strong>{{ label }}:</strong> {{ description }}</li>{% endfor %}</ul></div>
  </details>

</main>
<script>
(() => {
  document.querySelectorAll(".use-hdbscan-parameters").forEach((button) => {
    button.addEventListener("click", () => {
      const method = document.getElementById("rerun-clustering-method");
      const size = document.getElementById("rerun-hdbscan-min-cluster-size");
      const samples = document.getElementById("rerun-hdbscan-min-samples");
      if (!method || !size || !samples) return;
      method.value = "hdbscan";
      size.value = button.dataset.minClusterSize;
      samples.value = button.dataset.minSamples;
      document.querySelector(".rerun-card").scrollIntoView({behavior: "smooth", block: "start"});
      size.focus({preventScroll: true});
    });
  });
  document.querySelectorAll(".plot-opacity-slider").forEach((slider) => {
    slider.addEventListener("input", () => {
      const opacityValue = slider.parentElement.querySelector("output");
      if (opacityValue) opacityValue.value = `${slider.value}%`;
      const plot = document.querySelector(`#plot-${slider.dataset.plotGroup} .js-plotly-plot`);
      if (!plot || !plot.data || !window.Plotly) return;
      const indices = [];
      plot.data.forEach((trace, index) => {
        const meta = trace.meta || {};
        if (meta.opacity_group === slider.dataset.opacityGroup) indices.push(index);
      });
      if (indices.length) Plotly.restyle(plot, {"marker.opacity": Number(slider.value) / 100}, indices);
    });
  });
  const downloads = {{ downloads | tojson }};
  function decodeBase64(value) {
    const binary = atob(value);
    const bytes = new Uint8Array(binary.length);
    for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
    return bytes;
  }
  function saveLink(url, filename) {
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
  }
  document.querySelectorAll(".artifact-download").forEach((button) => {
    button.addEventListener("click", async () => {
      if (button.dataset.bundleUrl) {
        const originalLabel = button.textContent;
        button.disabled = true;
        button.textContent = "Preparing SVG ZIP...";
        try {
          const response = await fetch(button.dataset.bundleUrl, {credentials: "same-origin"});
          const bundle = await response.json();
          if (!response.ok || bundle.error) throw new Error(bundle.error || "Download failed.");
          const blobUrl = URL.createObjectURL(new Blob([decodeBase64(bundle.b64)], {type: "application/zip"}));
          saveLink(blobUrl, bundle.filename);
          setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
        } catch (error) {
          console.error("Could not generate cluster heatmaps", error);
          window.alert(error.message || "Could not generate the SVG ZIP. Please try again.");
          return;
        } finally {
          button.disabled = false;
          button.textContent = originalLabel;
        }
      } else if (button.dataset.svgGroup) {
        const plot = document.querySelector(`#plot-${button.dataset.svgGroup} .js-plotly-plot`);
        if (!plot || !window.Plotly) {
          window.alert("The plot is still loading. Please try the SVG download again.");
          return;
        }
        try {
          const svgUrl = await Plotly.toImage(plot, {format: "svg"});
          saveLink(svgUrl, button.dataset.filename);
        } catch (error) {
          console.error("Could not export plot SVG", error);
          window.alert("Could not create the SVG download. Please try again.");
          return;
        }
      } else {
        const item = downloads[Number(button.dataset.downloadIndex)];
        const blobUrl = URL.createObjectURL(new Blob([decodeBase64(item.b64)], {type: item.mime}));
        saveLink(blobUrl, item.filename);
        setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
      }
      button.closest(".download-menu").open = false;
    });
  });
})();
</script>
</body>
</html>
        """,
        source_name=source_name,
        upload_url=url_for("pcoa_network_page"),
        rerun_url=request.path,
        run_id=run_id,
        params=params,
        max_terms=MAX_TERMS,
        cluster_options=cluster_options,
        error_msg=error_msg,
        warnings=warnings,
        clustering_interpretation=clustering_interpretation,
        scope_items=scope_items,
        scatter_html=scatter_html,
        opacity_controls_by_plot=opacity_controls_by_plot,
        network_html=network_html,
        input_distance_html=input_distance_html,
        heatmap_png_b64=heatmap_png_b64,
        leading_table_html=leading_table_html,
        downloads=downloads,
        download_menus=download_menus,
        selected_clustering_method=selected_clustering_method,
        selected_parameters_readable=selected_parameters_readable,
        selected_clustering_metrics=selected_clustering_metrics,
        clustering_sensitivity_summary=clustering_sensitivity_summary,
        clustering_summary=clustering_summary,
        alternative_recommendations=alternative_recommendations,
    )
    return Response(html, mimetype="text/html")


# ====================================================
#                MAIN ENTRY
# ====================================================
if __name__ == "__main__":
    app.run(
        host=os.getenv("PCOA_HOST", "127.0.0.1"),
        port=_env_int("PCOA_PORT", 5000, minimum=1),
        debug=_env_bool("PCOA_DEBUG", False),
    )
