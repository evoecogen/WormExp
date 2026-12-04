from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import pcoa_core as core


def assert_failure_contract(result, message_fragment):
    assert isinstance(result, core.PCoAResult)
    assert result.scatter is None
    assert result.network is None
    assert result.input_similarity is None
    assert isinstance(result.plot_data, pd.DataFrame) and result.plot_data.empty
    assert isinstance(result.leading_terms, pd.DataFrame) and result.leading_terms.empty
    assert list(result.leading_terms.columns) == core.LEADING_TERM_COLUMNS
    assert message_fragment.lower() in result.error.lower()
    assert isinstance(result.warnings, list)
    assert isinstance(result.diagnostics, dict)
    assert isinstance(result.artifacts, dict)


def test_empty_result_obeys_stable_failure_invariants():
    result = core._empty_result("clear failure", warnings=["context"])
    assert_failure_contract(result, "clear failure")
    assert result.warnings == ["context"]


@pytest.mark.parametrize("bad_fdr", ["", "not-a-number", "2", "-0.1", "0.9"])
def test_all_invalid_or_filtered_fdr_returns_clear_result(tmp_path, synthetic_df, bad_fdr):
    frame = synthetic_df.head(3).copy()
    frame["FDR"] = bad_fdr
    path = tmp_path / "invalid-fdr.tsv"
    frame.to_csv(path, sep="\t", index=False)
    result = core.run_term_gene_pcoa_network(path, max_fdr=0.05)
    assert_failure_contract(result, "No valid enrichment terms remain after FDR filtering")
    stages = result.diagnostics.get("filter_stages", [])
    assert stages
    assert stages[-1]["count_remaining"] == 0


def test_missing_required_columns_returns_structured_result(tmp_path):
    path = tmp_path / "missing.tsv"
    pd.DataFrame({"Term": ["x"], "FDR": [0.01]}).to_csv(
        path, sep="\t", index=False
    )
    result = core.run_term_gene_pcoa_network(path)
    assert_failure_contract(result, "Missing required WormExp columns")


def test_all_input_equivalent_terms_return_structured_result(tmp_path):
    genes = "a;b;c;d"
    frame = pd.DataFrame(
        {
            "OverlappedID": [genes, genes],
            "uniqueIDofInput": ["", ""],
            "uniqueIDofCuratedset": ["", ""],
            "Term": ["equivalent one", "equivalent two"],
            "FDR": [0.001, 0.002],
        }
    )
    path = tmp_path / "equivalent.tsv"
    frame.to_csv(path, sep="\t", index=False)
    result = core.run_term_gene_pcoa_network(path)
    assert_failure_contract(result, "input-equivalent")
    assert result.artifacts.get("input_equivalent_terms_tsv")


def test_duplicate_term_names_with_different_sets_are_rejected(tmp_path):
    frame = pd.DataFrame(
        {
            "OverlappedID": ["a;b;c", "a;b;c"],
            "uniqueIDofInput": ["d;e", "d;e"],
            "uniqueIDofCuratedset": ["x;y", "q;r"],
            "Term": ["ambiguous", "ambiguous"],
            "FDR": [0.001, 0.002],
        }
    )
    path = tmp_path / "duplicate-names.tsv"
    frame.to_csv(path, sep="\t", index=False)

    result = core.run_term_gene_pcoa_network(
        path,
        use_dynamic_filter=False,
        use_combined_filter=False,
        use_overlap_count_filter=False,
    )

    assert_failure_contract(result, "Duplicate term names refer to different gene sets")


def test_unexpected_loader_exception_still_returns_result(monkeypatch, synthetic_tsv):
    def explode(*args, **kwargs):
        raise RuntimeError("forced loader explosion")

    monkeypatch.setattr(core, "load_and_validate_input", explode)
    result = core.run_term_gene_pcoa_network(synthetic_tsv)
    assert_failure_contract(result, "forced loader explosion")


def test_success_path_returns_named_result_fields(
    synthetic_tsv, lightweight_analysis_kwargs
):
    result = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    assert isinstance(result, core.PCoAResult)
    assert result.error is None
    assert result.scatter is not None
    assert result.network is not None
    assert result.input_similarity is not None
    assert not result.plot_data.empty
    assert isinstance(result.leading_terms, pd.DataFrame)
    assert "filter_stages" in result.diagnostics
    assert "pcoa" in result.diagnostics
    assert "clustering" in result.diagnostics
    assert result.artifacts.get("analysis_state") is not None
