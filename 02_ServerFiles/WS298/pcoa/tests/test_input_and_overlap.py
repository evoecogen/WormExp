from __future__ import annotations

import gzip
from pathlib import Path

import pandas as pd
import pytest

import pcoa_core as core


@pytest.mark.parametrize(
    ("filename", "separator"),
    [
        ("input.csv.gz", ","),
        ("input.tsv.gz", "\t"),
        ("input.txt.gz", "\t"),
    ],
)
def test_compressed_delimiter_is_selected_from_full_suffix(
    tmp_path, synthetic_df, filename, separator
):
    path = tmp_path / filename
    synthetic_df.head(2).to_csv(
        path, sep=separator, index=False, compression="gzip"
    )
    loaded, resolved = core.load_and_validate_input(path)
    assert loaded["Term"].tolist() == synthetic_df.head(2)["Term"].tolist()
    assert resolved["term name"] == "Term"


def test_unknown_compressed_suffix_is_rejected(tmp_path, synthetic_df):
    path = tmp_path / "input.data.gz"
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        synthetic_df.head(1).to_csv(stream, sep="\t", index=False)
    with pytest.raises(ValueError, match="Unsupported compressed input format"):
        core.load_and_validate_input(path)


def test_missing_required_columns_lists_logical_and_available_fields(tmp_path):
    path = tmp_path / "missing.tsv"
    pd.DataFrame({"Term": ["x"], "FDR": [0.01]}).to_csv(
        path, sep="\t", index=False
    )
    with pytest.raises(ValueError) as caught:
        core.load_and_validate_input(path)
    message = str(caught.value)
    assert "Missing required WormExp columns" in message
    assert "overlap genes" in message
    assert "curated-term-only genes" in message
    assert "Available columns: Term, FDR" in message


def test_term_limit_is_rejected_by_loader(tmp_path, synthetic_df):
    path = tmp_path / "oversized.tsv"
    synthetic_df.head(4).to_csv(path, sep="\t", index=False)
    with pytest.raises(ValueError, match=r"configured maximum is 3"):
        core.load_and_validate_input(path, max_terms=3)


def test_overlap_symbol_column_does_not_replace_gene_ids(tmp_path, synthetic_df):
    exported = synthetic_df.head(2).copy()
    exported.insert(
        exported.columns.get_loc("OverlappedID") + 1,
        "OverlappedID_symbols",
        ["friendly-1;friendly-2"] * len(exported),
    )
    path = tmp_path / "enrichment_results.tsv"
    exported.to_csv(path, sep="\t", index=False)

    loaded, resolved = core.load_and_validate_input(path)
    assert resolved["overlap genes"] == "OverlappedID"
    parsed = core.construct_gene_sets(loaded, resolved)
    assert parsed.iloc[0]["InputGenes"] == set(exported.iloc[0]["OverlappedID"].split(";"))


def test_modal_input_validation_reports_inconsistent_row(synthetic_df):
    resolved = {
        "overlap genes": "OverlappedID",
        "input-only genes": "uniqueIDofInput",
        "curated-term-only genes": "uniqueIDofCuratedset",
        "term name": "Term",
        "FDR": "FDR",
    }
    parsed = core.construct_gene_sets(synthetic_df, resolved)
    input_genes, diagnostics = core.validate_and_reconstruct_input(parsed, "Term")
    assert input_genes == {f"I{i:02d}" for i in range(1, 13)}
    assert diagnostics["n_rows"] == len(synthetic_df)
    assert diagnostics["n_nonempty_rows"] == len(synthetic_df)
    assert diagnostics["n_unique_reconstructed_inputs"] == 2
    assert diagnostics["modal_count"] == len(synthetic_df) - 1
    assert diagnostics["modal_size"] == 12
    assert diagnostics["inconsistent_row_examples"]
    assert diagnostics["inconsistent_row_examples"][0]["term"] == "Synthetic:B5"


def test_actual_overlap_and_coverage_metrics_use_validated_input():
    frame = pd.DataFrame(
        {
            "TermGenes": [{"a", "b", "c", "outside"}],
            # Deliberately contradictory row-level overlap; it must be ignored.
            "InputGenes": [{"outside"}],
        }
    )
    calculated = core.add_actual_overlap_metrics(frame, {"a", "b", "x", "y", "z"})
    row = calculated.iloc[0]
    assert row["ActualOverlap"] == {"a", "b"}
    assert row["Overlap"] == 2
    assert row["TermCoveragePercentage"] == pytest.approx(50.0)
    assert row["InputCoveragePercentage"] == pytest.approx(40.0)
    assert row["OverlapCoefficient"] == pytest.approx(0.5)
    assert row["OverlapPercentage"] == row["TermCoveragePercentage"]


def test_identical_term_sets_preserve_full_provenance():
    input_genes = {"a", "b", "x"}
    frame = pd.DataFrame(
        {
            "Term": ["second", "first", "different"],
            "FDR": [0.02, 0.01, 0.03],
            "TermGenes": [{"a", "b", "c"}, {"a", "b", "c"}, {"x", "q"}],
            "ActualOverlap": [{"a", "b"}, {"a", "b"}, {"x"}],
        }
    )
    merged = core.merge_identical_term_sets(
        frame,
        term_col_actual="Term",
        fdr_col_actual="FDR",
        input_geneset=input_genes,
    )
    duplicate = merged[merged["RepresentativeTerm"] == "first"].iloc[0]
    assert duplicate["MergedGroupSize"] == 2
    assert set(duplicate["MergedTerms"].split("; ")) == {"first", "second"}
    assert duplicate["MinimumFDR"] == pytest.approx(0.01)
    assert "minimum FDR" in duplicate["RepresentativeSelectionRule"]
    assert {float(value) for value in duplicate["IndividualFDRValues"].split("; ")} == {
        0.01,
        0.02,
    }


def test_identical_set_merge_keeps_forced_label_tie_breaker():
    frame = pd.DataFrame({
        "Term": ["Alpha", "Zeta"],
        "FDR": [0.01, 0.01],
        "TermGenes": [{"a", "b"}, {"a", "b"}],
        "ActualOverlap": [{"a"}, {"a"}],
    })
    merged = core.merge_identical_term_sets(
        frame, "Term", "FDR", {"a"}, force_terms={"Zeta"}
    )
    assert merged.iloc[0]["RepresentativeTerm"] == "Zeta"
    assert merged.iloc[0]["MergedTerms"] == "Alpha; Zeta"
