from __future__ import annotations

import inspect

import pandas as pd

import pcoa_core as core


def test_layout_has_no_legacy_cluster_letter_geometry_rules():
    source = inspect.getsource(core)
    forbidden_identifiers = (
        "green_cluster_label",
        "cluster_pull_map",
        "cluster_scale_map",
        "cluster_offset_map",
    )
    assert not any(identifier in source for identifier in forbidden_identifiers)


def test_oversized_terms_rejected_before_distance_allocation(
    monkeypatch, tmp_path, synthetic_df
):
    path = tmp_path / "too-many.tsv"
    synthetic_df.head(5).to_csv(path, sep="\t", index=False)
    allocated = False

    def forbidden_allocation(*args, **kwargs):
        nonlocal allocated
        allocated = True
        raise AssertionError("distance matrix should not be allocated")

    monkeypatch.setattr(core, "calculate_distances", forbidden_allocation)
    result = core.run_term_gene_pcoa_network(path, max_terms=4)
    assert result.error is not None
    assert "configured maximum" in result.error
    assert allocated is False


def test_filter_stage_artifact_has_required_columns():
    stages = [
        {
            "stage_name": "Terms entering clustering",
            "count_before": 5,
            "count_removed": 1,
            "count_remaining": 4,
            "parameter": "example",
            "affects": "clustering",
        }
    ]
    result = core._empty_result("stopped", diagnostics={"filter_stages": stages})
    table = pd.read_csv(
        __import__("io").BytesIO(result.artifacts["filter_stages_tsv"]),
        sep="\t",
    )
    assert list(table.columns) == [
        "stage_name",
        "count_before",
        "count_removed",
        "count_remaining",
        "parameter",
        "affects",
    ]
