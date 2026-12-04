from __future__ import annotations

import sys
import types

import numpy as np
import pandas as pd
import pytest

import pcoa_core as core


def test_term_tversky_is_symmetric_but_query_tversky_is_directional():
    a = {"a", "b", "c", "d"}
    b = {"a", "b"}

    forward = core.term_set_distance(a, b, mode="tversky", alpha=0.8, beta=0.2)
    reverse = core.term_set_distance(b, a, mode="tversky", alpha=0.8, beta=0.2)
    assert forward == pytest.approx(reverse)

    query_forward = core.query_set_distance(
        a, b, mode="tversky", alpha=0.8, beta=0.2
    )
    query_reverse = core.query_set_distance(
        b, a, mode="tversky", alpha=0.8, beta=0.2
    )
    assert query_forward != pytest.approx(query_reverse)


@pytest.mark.parametrize("mode", ["jaccard", "weighted_jaccard", "tversky"])
def test_distance_matrix_is_finite_symmetric_and_zero_diagonal(mode):
    terms = [
        {"a", "b", "c"},
        {"a", "b", "d"},
        {"x", "y"},
        {"x", "z"},
    ]
    full, term = core.calculate_distances(
        terms,
        {"a", "x"},
        mode=mode,
        alpha=0.8,
        beta=0.2,
    )
    assert full.shape == (5, 5)
    assert term.shape == (4, 4)
    assert np.isfinite(full).all()
    assert np.allclose(full, full.T)
    assert np.allclose(np.diag(full), 0.0)


def test_term_distance_matrix_is_row_order_invariant_for_tversky():
    terms = [
        {"a", "b", "c"},
        {"a", "d"},
        {"x", "y", "z", "q"},
        {"x", "q"},
        {"m", "n"},
    ]
    _, baseline = core.calculate_distances(
        terms, {"a", "x"}, mode="tversky", alpha=0.75, beta=0.25
    )
    permutation = np.array([3, 0, 4, 1, 2])
    shuffled = [terms[i] for i in permutation]
    _, shuffled_matrix = core.calculate_distances(
        shuffled, {"a", "x"}, mode="tversky", alpha=0.75, beta=0.25
    )
    inverse = np.argsort(permutation)
    reordered = shuffled_matrix[np.ix_(inverse, inverse)]
    assert np.allclose(baseline, reordered)


@pytest.mark.parametrize("mode", ["jaccard", "weighted", "tversky"])
@pytest.mark.parametrize("weighting", ["tfidf", "invfreq"])
def test_sparse_distance_matrix_matches_pairwise_definition(mode, weighting):
    rng = np.random.default_rng(42)
    universe = [f"gene_{index}" for index in range(260)]
    terms = [
        set(rng.choice(universe, size=size, replace=False))
        for size in (0, 1, 15, 140, 200, 230)
    ]
    terms.append(set(terms[4]))
    query = set(universe[:210])
    all_sets = terms + [query]
    weights = (
        core.build_gene_weights(all_sets, scheme=weighting)
        if mode == "weighted" else None
    )
    expected = np.zeros((len(all_sets), len(all_sets)))
    for row in range(len(all_sets)):
        for column in range(row + 1, len(all_sets)):
            expected[row, column] = expected[column, row] = core.term_set_distance(
                all_sets[row], all_sets[column], mode=mode, w=weights,
                alpha=0.8, beta=0.2,
            )
    actual, _ = core.calculate_distances(
        terms, query, mode=mode, weighting=weighting, alpha=0.8, beta=0.2,
    )
    np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-12)


def test_weighted_matrix_preserves_empty_set_and_zero_weight_fallback():
    terms = [set(), set(), {"shared"}, {"shared"}]
    matrix, _ = core.calculate_distances(
        terms, {"shared"}, mode="weighted", weighting="tfidf"
    )
    assert matrix[0, 1] == pytest.approx(0.0)
    assert matrix[2, 3] == pytest.approx(0.0)
    assert matrix[0, 2] == pytest.approx(1.0)


def test_hdbscan_sweep_evaluates_every_valid_grid_combination(monkeypatch):
    calls: list[tuple[int, int | None]] = []

    class FakeHDBSCAN:
        def __init__(self, *, metric, min_cluster_size, min_samples):
            assert metric == "precomputed"
            calls.append((min_cluster_size, min_samples))
            self.cluster_persistence_ = np.array([0.7, 0.8])

        def fit_predict(self, matrix):
            return np.arange(len(matrix), dtype=int) % 2

    fake_module = types.ModuleType("hdbscan")
    fake_module.HDBSCAN = FakeHDBSCAN
    monkeypatch.setitem(sys.modules, "hdbscan", fake_module)

    choose_calls = []
    real_choose = core._choose_best_clustering

    def choose_spy(results_df, *args, **kwargs):
        choose_calls.append(results_df.copy())
        return real_choose(results_df, *args, **kwargs)

    monkeypatch.setattr(core, "_choose_best_clustering", choose_spy)
    matrix = np.ones((8, 8), dtype=float) - np.eye(8)
    labels, diagnostics, selected, warnings = core.perform_clustering(
        matrix,
        cluster_methods=("hdbscan",),
        hdbscan_min_cluster_sizes=(2, 4, 99),
        hdbscan_min_samples_values=(None, 2, 99),
    )

    assert set(calls) == {(2, None), (2, 2), (4, None), (4, 2)}
    assert len(diagnostics) == 4
    assert "labels" not in diagnostics.columns
    candidate_labels = diagnostics.attrs["hdbscan_candidate_labels"]
    assert len(candidate_labels) == 4
    assert all(len(value) == 8 for value in candidate_labels.values())
    assert len(choose_calls) == 1
    assert selected["method"] == "hdbscan"
    assert selected["cluster_persistence"] == pytest.approx([0.7, 0.8])
    assert selected["mean_cluster_persistence"] == pytest.approx(0.75)
    assert diagnostics["assigned_fraction"].eq(1.0).all()
    assert diagnostics["coverage_bonus"].eq(0.15).all()
    assert len(labels) == 8
    assert not warnings


def test_single_agglomerative_k_selects_requested_cluster_count():
    positions = np.array([0.0, 0.1, 2.0, 2.1, 4.0, 4.1])
    matrix = np.abs(positions[:, None] - positions[None, :])

    labels, diagnostics, selected, warnings = core.perform_clustering(
        matrix, cluster_methods=("agglo",), agglo_k_values=(4,),
        force_cluster_method="agglo",
    )

    assert len(diagnostics) == 1
    assert selected["parameters"]["n_clusters"] == 4
    assert len(set(labels)) == 4
    assert diagnostics.iloc[0]["selected"]
    assert not warnings


def test_coverage_bonus_does_not_overrule_separation_or_giant_cluster_penalty():
    candidates = pd.DataFrame([
        {"method": "hdbscan", "param": "well separated", "n_clusters": 2,
         "silhouette": 0.70, "unassigned_fraction": 0.45,
         "largest_cluster_fraction": 0.30},
        {"method": "agglo", "param": "giant weak cluster", "n_clusters": 2,
         "silhouette": 0.10, "unassigned_fraction": 0.00,
         "largest_cluster_fraction": 0.95},
    ])
    selected = core._choose_best_clustering(candidates)
    assert selected["param"] == "well separated"
    assert selected["assigned_fraction"] == pytest.approx(0.55)
    assert selected["coverage_bonus"] == pytest.approx(0.15 * 0.55)

    equally_separated = candidates.iloc[[0, 0]].copy().reset_index(drop=True)
    equally_separated.loc[1, "param"] = "more assigned"
    equally_separated.loc[1, "unassigned_fraction"] = 0.15
    assert core._choose_best_clustering(equally_separated)["param"] == "more assigned"


def test_high_noise_configuration_is_flagged_even_with_two_clusters(monkeypatch):
    class FakeHDBSCAN:
        def __init__(self, **kwargs):
            self.cluster_persistence_ = np.array([0.2, 0.3])

        def fit_predict(self, matrix):
            return np.array([0, 0, 1, 1] + [-1] * (len(matrix) - 4))

    fake_module = types.ModuleType("hdbscan")
    fake_module.HDBSCAN = FakeHDBSCAN
    monkeypatch.setitem(sys.modules, "hdbscan", fake_module)
    matrix = np.ones((10, 10), dtype=float) - np.eye(10)
    _, evaluated, selected, warnings = core.perform_clustering(
        matrix, cluster_methods=("hdbscan",),
        hdbscan_min_cluster_sizes=(2,), hdbscan_min_samples_values=(2,),
    )
    assert selected["high_noise"]
    assert selected["unassigned_fraction"] == pytest.approx(0.6)
    assert evaluated.loc[0, "high_noise"]
    assert any("Most terms (60.0%)" in warning for warning in warnings)


def test_metric_sensitivity_reports_partition_and_assignment_consistency():
    term_sets = [
        {"a", "b", "c"}, {"a", "b", "d"}, {"a", "c", "d"},
        {"x", "y", "z"}, {"x", "y", "w"}, {"x", "z", "w"},
    ]
    query = {"a", "x"}
    full_matrix, term_matrix = core.calculate_distances(term_sets, query)
    labels, _, selected, _ = core.perform_clustering(
        term_matrix, cluster_methods=("agglo",), agglo_k_values=(2,),
    )
    two_d, _ = core.perform_ordination(full_matrix, n_components=2)
    three_d, _ = core.perform_ordination(full_matrix, n_components=3)
    assert two_d.shape == (7, 2)
    assert three_d.shape == (7, 3)
    assert np.array_equal(labels, core.perform_clustering(
        term_matrix, cluster_methods=("agglo",), agglo_k_values=(2,)
    )[0])

    sensitivity = core._metric_clustering_sensitivity(
        term_sets, query, labels, selected, "jaccard",
        weighting="tfidf", alpha=0.7, beta=0.3,
    )
    assert sensitivity["status"] == "tested"
    assert "full term-distance matrix" in sensitivity["pcoa_dimensions"]
    assert {item["metric"] for item in sensitivity["metric_comparisons"]} == {
        "weighted", "tversky",
    }
    assert all(item["status"] == "tested" for item in sensitivity["metric_comparisons"])
    assert all(0 <= item["assigned_set_jaccard"] <= 1
               for item in sensitivity["metric_comparisons"])


def test_hdbscan_unavailable_warns_and_uses_agglomerative(monkeypatch):
    monkeypatch.setitem(sys.modules, "hdbscan", None)
    matrix = np.array(
        [
            [0.0, 0.1, 0.9, 0.9],
            [0.1, 0.0, 0.9, 0.9],
            [0.9, 0.9, 0.0, 0.1],
            [0.9, 0.9, 0.1, 0.0],
        ]
    )
    labels, diagnostics, selected, warnings = core.perform_clustering(
        matrix,
        cluster_methods=("hdbscan", "agglo"),
        agglo_k_values=(2,),
        hdbscan_min_cluster_sizes=(2,),
        hdbscan_min_samples_values=(None,),
    )
    assert selected["method"] == "agglo"
    assert set(labels) == {0, 1}
    assert (diagnostics["method"] == "agglo").all()
    assert any("unavailable" in warning.lower() for warning in warnings)


def test_hdbscan_only_falls_back_when_dependency_is_unavailable(monkeypatch):
    monkeypatch.setitem(sys.modules, "hdbscan", None)
    matrix = np.array(
        [
            [0.0, 0.1, 0.9, 0.9],
            [0.1, 0.0, 0.9, 0.9],
            [0.9, 0.9, 0.0, 0.1],
            [0.9, 0.9, 0.1, 0.0],
        ]
    )

    labels, diagnostics, selected, warnings = core.perform_clustering(
        matrix,
        cluster_methods=("hdbscan",),
        force_cluster_method="hdbscan",
        agglo_k_values=(2,),
        hdbscan_min_cluster_sizes=(2,),
        hdbscan_min_samples_values=(None,),
    )

    assert selected["method"] == "agglo"
    assert set(labels) == {0, 1}
    assert (diagnostics["method"] == "agglo").all()
    assert any("agglomerative" in warning.lower() for warning in warnings)


def test_clustering_partitions_broad_synthetic_structure(synthetic_df):
    resolved = {
        "overlap genes": "OverlappedID",
        "input-only genes": "uniqueIDofInput",
        "curated-term-only genes": "uniqueIDofCuratedset",
        "term name": "Term",
        "FDR": "FDR",
    }
    scientific = synthetic_df[synthetic_df["Term"].str.match(r"Synthetic:[ABC]\d$")]
    scientific = core.construct_gene_sets(scientific, resolved)
    _, matrix = core.calculate_distances(
        scientific["TermGenes"].tolist(), set(), mode="jaccard"
    )
    labels, _, selected, _ = core.perform_clustering(
        matrix,
        cluster_methods=("agglo",),
        agglo_k_values=(3,),
        force_cluster_method="agglo",
    )
    # Compare partitions, never arbitrary display letters or numeric labels.
    for prefix in "ABC":
        indices = [
            i for i, term in enumerate(scientific["Term"])
            if term.startswith(f"Synthetic:{prefix}")
        ]
        assert len(set(labels[indices])) == 1
    assert len(set(labels)) == 3
    assert selected["method"] == "agglo"
