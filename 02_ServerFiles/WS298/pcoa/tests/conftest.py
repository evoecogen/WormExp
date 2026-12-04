from __future__ import annotations

import io
import sys
import types
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import pytest

from pcoa_core import PCoAResult


INPUT_GENES = tuple(f"I{i:02d}" for i in range(1, 13))


def _joined(values) -> str:
    return ";".join(sorted(values))


def build_synthetic_wormexp_frame() -> pd.DataFrame:
    """Deterministic WormExp table with the edge cases required by AGENT.md."""
    input_set = set(INPUT_GENES)
    rows: list[dict[str, str]] = []
    cluster_inputs = {
        "A": set(INPUT_GENES[0:4]),
        "B": set(INPUT_GENES[4:8]),
        "C": set(INPUT_GENES[8:12]),
    }

    for cluster_name, overlap in cluster_inputs.items():
        common_curated = {f"{cluster_name}{i}" for i in range(1, 6)}
        for member in range(6):
            curated = common_curated | {f"{cluster_name}_variant_{member}"}
            input_only = input_set - overlap
            # Exactly one row reconstructs a different input.  The modal input
            # remains INPUT_GENES and must be authoritative for every overlap.
            if cluster_name == "B" and member == 5:
                input_only = (input_only - {"I12"}) | {"I99"}
            rows.append(
                {
                    "OverlappedID": _joined(overlap),
                    "uniqueIDofInput": _joined(input_only),
                    "uniqueIDofCuratedset": _joined(curated),
                    "Term": f"Synthetic:{cluster_name}{member}",
                    "FDR": f"{0.001 + member * 0.0001:.4f}",
                }
            )

    # Duplicate A0's term-gene set under a different name and FDR.
    a_overlap = cluster_inputs["A"]
    a0_curated = {f"A{i}" for i in range(1, 6)} | {"A_variant_0"}
    rows.append(
        {
            "OverlappedID": _joined(a_overlap),
            "uniqueIDofInput": _joined(input_set - a_overlap),
            "uniqueIDofCuratedset": _joined(a0_curated),
            "Term": "Synthetic:A0 duplicate",
            "FDR": "0.004",
        }
    )
    # A true input-equivalent term; it must be removed only from ordination.
    rows.append(
        {
            "OverlappedID": _joined(input_set),
            "uniqueIDofInput": "",
            "uniqueIDofCuratedset": "",
            "Term": "Synthetic:input equivalent",
            "FDR": "0.0005",
        }
    )
    # Low-overlap and high-FDR controls exercise separate filters.
    rows.extend(
        [
            {
                "OverlappedID": "I01",
                "uniqueIDofInput": _joined(input_set - {"I01"}),
                "uniqueIDofCuratedset": "LOW1;LOW2;LOW3;LOW4",
                "Term": "Synthetic:low overlap",
                "FDR": "0.002",
            },
            {
                "OverlappedID": _joined(a_overlap),
                "uniqueIDofInput": _joined(input_set - a_overlap),
                "uniqueIDofCuratedset": "HIGH1;HIGH2;HIGH3;HIGH4",
                "Term": "Synthetic:high FDR",
                "FDR": "0.25",
            },
        ]
    )
    return pd.DataFrame(rows)


@pytest.fixture
def synthetic_df() -> pd.DataFrame:
    return build_synthetic_wormexp_frame()


@pytest.fixture
def synthetic_tsv(tmp_path: Path, synthetic_df: pd.DataFrame) -> Path:
    path = tmp_path / "synthetic.tsv"
    synthetic_df.to_csv(path, sep="\t", index=False)
    return path


@pytest.fixture
def lightweight_analysis_kwargs() -> dict:
    """Settings that preserve science but keep end-to-end tests inexpensive."""
    return {
        "max_fdr": 0.05,
        "use_input_distance": False,
        "use_dynamic_filter": False,
        "use_combined_filter": False,
        "use_post_clustering_filter": False,
        "use_overlap_count_filter": False,
        "overlap_percentile": 0,
        "min_overlap_percentage": 0,
        "cluster_methods": ("agglo",),
        "agglo_k_values": (3,),
        "force_cluster_method": "agglo",
        "label_terms_full": (),
        "network_frac_per_cluster": 0.34,
        "network_min_per_cluster": 1,
        "network_max_per_cluster": 3,
        "network_edge_distance_threshold": 0.75,
        "max_terms": 100,
    }


@pytest.fixture
def fake_success_result() -> PCoAResult:
    scatter = go.Figure(go.Scatter(x=[0.0, 1.0], y=[0.0, 1.0]))
    network = go.Figure(go.Scatter(x=[0.0], y=[0.0]))
    input_similarity = go.Figure(go.Bar(x=["term"], y=[0.8]))
    plot_data = pd.DataFrame(
        {
            "Label": ["term"], "Type": ["Term"], "ClusterDisplay": ["Cluster A"],
            "PCoA1": [0.0], "PCoA2": [0.0], "FDR": [0.001],
            "GeneCount": [12], "Overlap": [3], "TermCoveragePercentage": [25.0],
            "InputCoveragePercentage": [30.0], "InputDistance": [0.4],
        }
    )
    leading = pd.DataFrame(
        {
            "Cluster": [0],
            "ClusterDisplay": ["Cluster A"],
            "Term": ["term"],
            "FDR": [0.001],
            "GeneCount": [12],
            "Overlap": [3],
            "TermCoveragePercentage": [25.0],
            "InputCoveragePercentage": [30.0],
            "InputDistance": [0.4],
            "MergedTerms": ["term; equivalent term"],
        }
    )
    clustering = {
        "selected_method": "agglo",
        "selected_parameters": {"n_clusters": 3},
        "n_clusters": 3,
        "silhouette": 0.7,
    }
    artifacts = {
        "heatmap_png": b"fake-png",
        "heatmap_svg": b"<svg></svg>",
        "heatmap_overlap_percent_tsv": b"row\tterm\nterm\t100.0\n",
        "heatmap_overlap_counts_tsv": b"row\tterm\nterm\t3\n",
        "heatmap_selected_terms_tsv": b"Term\nterm\n",
        "network_edges_tsv": b"source\ttarget\tdistance\n",
        "clustering_diagnostics_tsv": b"method\tparam\nagglo\tk=3\n",
        "filter_stages_tsv": b"stage_name\tcount_remaining\nvalid FDR\t1\n",
    }
    return PCoAResult(
        scatter=scatter,
        network=network,
        input_similarity=input_similarity,
        plot_data=plot_data,
        leading_terms=leading,
        error=None,
        warnings=[],
        diagnostics={
            "clustering": clustering,
            "cluster_options": [
                {"value": 0, "label": "Cluster A — 1 term", "size": 1}
            ],
            "filter_stages": [
                {
                    "stage_name": "valid FDR",
                    "count_before": 1,
                    "count_removed": 0,
                    "count_remaining": 1,
                    "parameter": "valid",
                    "affects": "all",
                }
            ],
        },
        artifacts=artifacts,
    )


@pytest.fixture
def service_module(monkeypatch):
    """Import the service even in a minimal environment without flask-cors."""
    try:
        __import__("flask_cors")
    except ImportError:
        shim = types.ModuleType("flask_cors")

        def cors(app, *args, **kwargs):
            return app

        shim.CORS = cors
        monkeypatch.setitem(sys.modules, "flask_cors", shim)

    import importlib

    module = importlib.import_module("pcoa_service")
    module.app.config.update(TESTING=True)
    return module


@pytest.fixture
def service_client(service_module, monkeypatch, tmp_path: Path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    monkeypatch.setattr(service_module, "CACHE_DIR", str(cache_dir))
    with service_module._ANALYSIS_CACHE_LOCK:
        service_module._ANALYSIS_CACHE.clear()
        service_module._ANALYSIS_KEY_LOCKS.clear()
    yield service_module.app.test_client(), cache_dir
    with service_module._ANALYSIS_CACHE_LOCK:
        service_module._ANALYSIS_CACHE.clear()
        service_module._ANALYSIS_KEY_LOCKS.clear()


def multipart_upload_bytes(frame: pd.DataFrame, *, sep: str = "\t"):
    payload = frame.to_csv(sep=sep, index=False).encode("utf-8")
    return {"excel_file": (io.BytesIO(payload), "synthetic.tsv")}
