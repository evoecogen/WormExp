from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import networkx as nx
import pandas as pd
import pytest
from scipy.spatial.distance import pdist

import pcoa_core as core


@pytest.fixture
def pipeline_result(synthetic_tsv, lightweight_analysis_kwargs):
    result = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    assert result.error is None, result.error
    return result


def test_synthetic_pipeline_reports_input_inconsistency_and_uses_actual_overlap(
    pipeline_result,
):
    validation = pipeline_result.diagnostics["input_validation"]
    assert validation["n_unique_reconstructed_inputs"] == 2
    assert validation["modal_size"] == 12
    assert validation["inconsistent_row_examples"]
    assert any("inconsistent" in warning.lower() for warning in pipeline_result.warnings)

    required = {
        "Overlap",
        "TermCoveragePercentage",
        "InputCoveragePercentage",
        "OverlapCoefficient",
    }
    assert required <= set(pipeline_result.plot_data.columns)
    state_terms = pipeline_result.artifacts["analysis_state"].terms
    assert "ActualOverlap" in state_terms.columns
    actual_counts = dict(
        zip(state_terms["Term"], state_terms["ActualOverlap"].apply(len))
    )
    term_rows = pipeline_result.plot_data[
        pipeline_result.plot_data["Type"].eq("Term")
    ]
    for row in term_rows.itertuples():
        assert row.Overlap == actual_counts[row.Label]


def test_filter_survivor_table_has_all_named_scopes_and_consistent_counts(
    pipeline_result,
):
    stages = pipeline_result.diagnostics["filter_stages"]
    names = {stage["stage_name"] for stage in stages}
    required_names = {
        "valid FDR",
        "maximum FDR",
        "input-equivalent removal",
        "gene-count range",
        "input-distance filter",
        "absolute-overlap filter",
        "global overlap-percentile filter",
        "minimum term-coverage/FDR combined filter",
        "within-cluster representative filter",
        "Terms entering clustering",
        "Terms retained as cluster representatives",
        "Terms selected for network visualisation",
    }
    assert required_names <= names
    for stage in stages:
        assert stage["count_before"] - stage["count_removed"] == stage["count_remaining"]
        assert stage["count_before"] >= stage["count_remaining"] >= 0
        assert stage["parameter"]
        assert stage["affects"]

    scope = pipeline_result.diagnostics["membership_scope"]
    assert "post-global-filter" in scope["scatter_and_clustering"]
    assert "within-cluster" in scope["leading_terms"]
    assert "nearest" in scope["network"]
    assert "top_n" in scope["heatmap"]
    assert pipeline_result.artifacts["filter_stages_tsv"]


def test_clustering_diagnostics_expose_selected_and_all_evaluated_runs(
    pipeline_result,
):
    diagnostics = pipeline_result.diagnostics["clustering"]
    assert diagnostics["selected_method"] == "agglo"
    assert diagnostics["selected_parameters"]["n_clusters"] == 3
    assert diagnostics["number_of_clusters"] == 3
    assert 0 <= diagnostics["unassigned_fraction"] <= 1
    assert 0 <= diagnostics["largest_cluster_fraction"] <= 1
    assert diagnostics["silhouette_score"] is not None
    assert diagnostics["assigned_fraction"] == pytest.approx(
        1.0 - diagnostics["unassigned_fraction"]
    )
    assert diagnostics["cluster_persistence"] is None
    assert diagnostics["sensitivity"]["status"].startswith("not run")
    assert diagnostics["adjusted_score"] is not None
    assert diagnostics["evaluated_configurations"]
    assert pipeline_result.artifacts["clustering_diagnostics_tsv"]
    assert pipeline_result.diagnostics["cluster_options"]
    assert all(option["size"] > 0 for option in pipeline_result.diagnostics["cluster_options"])


def test_automatic_pipeline_reports_metric_sensitivity_and_pcoa_dimension_scope(
    synthetic_tsv, lightweight_analysis_kwargs,
):
    kwargs = dict(lightweight_analysis_kwargs)
    kwargs.update(
        force_cluster_method=None,
        cluster_methods=("hdbscan", "agglo"),
        hdbscan_min_cluster_sizes=(2, 3),
        hdbscan_min_samples_values=(2, 3),
        agglo_k_values=(2, 3),
    )
    result = core.run_term_gene_pcoa_network(synthetic_tsv, **kwargs)
    assert result.error is None
    clustering = result.diagnostics["clustering"]
    assert clustering["sensitivity"]["status"] == "tested"
    assert len(clustering["sensitivity"]["metric_comparisons"]) == 2
    assert "2D versus 3D" in clustering["sensitivity"]["pcoa_dimensions"]
    cached = core.run_term_gene_pcoa_network(
        synthetic_tsv, analysis_state=result.artifacts["analysis_state"], **kwargs
    )
    assert cached.error is None
    assert cached.diagnostics["clustering"]["sensitivity"] == clustering["sensitivity"]


def test_network_term_selection_tolerates_missing_cluster_metadata(caplog):
    incomplete_leading_terms = pd.DataFrame(
        {
            "Term": ["representative"],
            "Overlap": [3],
            "FDR": [0.001],
            "InputDistance": [0.2],
        }
    )

    selected = core.select_network_terms_from_clusters(
        incomplete_leading_terms,
        nearest_terms=["nearest"],
        special_terms=["forced"],
    )

    assert selected == ["nearest", "forced"]
    assert "missing required columns ['Cluster']" in caplog.text


def test_merged_duplicate_provenance_reaches_downloadable_leading_terms(
    pipeline_result,
):
    merged = pipeline_result.leading_terms[
        pipeline_result.leading_terms["MergedGroupSize"] > 1
    ]
    assert not merged.empty
    row = merged.iloc[0]
    assert "Synthetic:A0" in row["MergedTerms"]
    assert "Synthetic:A0 duplicate" in row["MergedTerms"]
    assert row["RepresentativeTerm"] == "Synthetic:A0"
    assert row["MinimumFDR"] == pytest.approx(0.001)
    exported = pd.read_csv(
        io.BytesIO(pipeline_result.artifacts["leading_terms_tsv"]), sep="\t"
    )
    assert {"RepresentativeTerm", "MergedGroupSize", "MergedTerms", "MinimumFDR"} <= set(
        exported.columns
    )


def test_named_gene_set_has_no_default_label_or_representative_priority(
    synthetic_df, lightweight_analysis_kwargs, tmp_path,
):
    named_term = "WBPaper00066050:dbl-1(nk3)_upregulated_OP50"
    frame = synthetic_df.copy()
    duplicate = frame["Term"].eq("Synthetic:A0 duplicate")
    frame.loc[duplicate, "Term"] = named_term
    frame.loc[duplicate, "FDR"] = "0.0010"
    path = tmp_path / "named-gene-set.tsv"
    frame.to_csv(path, sep="\t", index=False)

    kwargs = dict(lightweight_analysis_kwargs)
    kwargs.pop("label_terms_full")
    default_result = core.run_term_gene_pcoa_network(path, **kwargs)
    assert default_result.error is None
    default_terms = default_result.artifacts["analysis_state"].terms
    merged = default_terms[default_terms["MergedTerms"].str.contains(named_term, regex=False)]
    assert len(merged) == 1
    assert merged.iloc[0]["RepresentativeTerm"] == "Synthetic:A0"
    assert named_term not in set(default_result.plot_data["Label"])

    requested_result = core.run_term_gene_pcoa_network(
        path, label_terms_full=(named_term,), **kwargs
    )
    assert requested_result.error is None
    requested_terms = requested_result.artifacts["analysis_state"].terms
    requested_merged = requested_terms[
        requested_terms["MergedTerms"].str.contains(named_term, regex=False)
    ]
    assert requested_merged.iloc[0]["RepresentativeTerm"] == named_term


def test_network_uses_bounded_edge_trace_bins_and_exports_exact_edges(
    pipeline_result,
):
    network = pipeline_result.diagnostics["network"]
    assert network["selected_node_count"] >= 1
    assert network["candidate_edge_count"] >= network["rendered_edge_count"]
    assert network["edge_trace_count"] <= 4
    assert network["term_distance_metric"] == "jaccard"
    assert pipeline_result.artifacts["network_edges_tsv"]
    edges = pd.read_csv(
        io.BytesIO(pipeline_result.artifacts["network_edges_tsv"]), sep="\t"
    )
    assert {
        "SourceTerm",
        "TargetTerm",
        "Distance",
        "Similarity",
        "TermDistanceMetric",
        "EdgeDistanceThreshold",
    } <= set(edges.columns)
    # No invisible per-edge hover traces: every line trace represents a bin.
    line_traces = [trace for trace in pipeline_result.network.data if trace.mode == "lines"]
    assert len(line_traces) == network["edge_trace_count"]
    assert all(trace.hoverinfo == "skip" for trace in line_traces)


def test_connected_network_groups_spread_without_moving_isolated_nodes():
    graph = nx.complete_graph(4)
    graph.add_node("isolated")
    positions = {
        0: (0.0, 0.0),
        1: (0.01, 0.0),
        2: (0.0, 0.01),
        3: (0.01, 0.01),
        "isolated": (1.0, 1.0),
    }

    spread = core._spread_connected_network_positions(graph, positions)
    original_group = np.asarray([positions[node] for node in range(4)])
    spread_group = np.asarray([spread[node] for node in range(4)])
    assert np.allclose(spread_group.mean(axis=0), original_group.mean(axis=0))
    assert np.min(pdist(spread_group)) > 2 * np.min(pdist(original_group))
    assert np.allclose(spread["isolated"], positions["isolated"])
    assert graph.number_of_edges() == 6

    no_edges = nx.empty_graph(3)
    untouched = {node: (float(node), 0.0) for node in no_edges}
    assert core._spread_connected_network_positions(no_edges, untouched) == untouched


def test_isolated_term_no_longer_determines_dominant_network_canvas():
    graph = nx.path_graph(18)
    graph.add_node("isolated")
    positions = {
        node: (-0.55 + node * 0.035, -0.02 + (node % 4) * 0.06)
        for node in range(18)
    }
    positions["isolated"] = (-0.42, -1.0)

    compact = core._compact_network_satellites(graph, positions)
    assert all(np.allclose(compact[node], positions[node]) for node in range(18))
    assert compact["isolated"][1] > max(positions[node][1] for node in range(18))
    assert compact["isolated"][1] < 0.5
    assert graph.number_of_edges() == 17

    balanced = nx.disjoint_union_all([nx.path_graph(4) for _ in range(3)])
    balanced_positions = {node: (float(node), 0.0) for node in balanced}
    assert core._compact_network_satellites(balanced, balanced_positions) == balanced_positions


def test_dense_network_labels_get_separate_positions():
    positions = {
        "A": (0.45, 0.5), "B": (0.46, 0.5), "C": (0.47, 0.5),
        "left": (0.0, 0.0), "right": (1.0, 1.0),
    }
    labels = {node: f"{node} term with a long name" for node in ("A", "B", "C")}
    offsets = core._network_label_offsets(positions, labels)
    boxes = []
    for node, label in labels.items():
        x, y = positions[node]
        ax, ay = offsets[node]
        center_x = 0.08 * 950 + x * 0.84 * 950 + ax
        center_y = 0.08 * 790 + y * 0.84 * 790 + ay
        half_width = (len(label) * 5.5 + 10) / 2
        boxes.append((center_x - half_width, center_y - 8.5,
                      center_x + half_width, center_y + 8.5))
    for first_index, first in enumerate(boxes):
        for second in boxes[first_index + 1:]:
            horizontal_overlap = min(first[2], second[2]) - max(first[0], second[0])
            vertical_overlap = min(first[3], second[3]) - max(first[1], second[1])
            assert horizontal_overlap <= 0 or vertical_overlap <= 0


@pytest.mark.parametrize(
    ("rows", "kwargs", "expected_message", "last_stage"),
    [
        (
            [
                ("a", "b;c;d", "", "tiny one"),
                ("b", "a;c;d", "", "tiny two"),
            ],
            {"use_overlap_count_filter": False},
            "gene-count filtering",
            "gene-count range",
        ),
        (
            [
                ("a", "b;c;d", "x", "far one"),
                ("b", "a;c;d", "y", "far two"),
            ],
            {
                "use_input_distance": True,
                "max_input_distance": 0.0,
                "use_overlap_count_filter": False,
            },
            "input-distance filtering",
            "input-distance filter",
        ),
        (
            [
                ("a;b", "c;d", "x", "overlap one"),
                ("a;b", "c;d", "y", "overlap two"),
            ],
            {"use_overlap_count_filter": True},
            "absolute-overlap filtering",
            "absolute-overlap filter",
        ),
        (
            [
                ("a;b;c", "d", ";".join(f"x{i}" for i in range(30)), "coverage one"),
                ("a;b;c", "d", ";".join(f"y{i}" for i in range(30)), "coverage two"),
            ],
            {
                "use_overlap_count_filter": False,
                "use_combined_filter": True,
                "min_overlap_percentage": 99,
            },
            "combined term-coverage/FDR filter",
            "minimum term-coverage/FDR combined filter",
        ),
    ],
)
def test_major_empty_filter_stages_return_clear_contract(
    tmp_path, rows, kwargs, expected_message, last_stage
):
    frame = pd.DataFrame(
        [
            {
                "OverlappedID": overlap,
                "uniqueIDofInput": input_only,
                "uniqueIDofCuratedset": curated,
                "Term": term,
                "FDR": 0.001,
            }
            for overlap, input_only, curated, term in rows
        ]
    )
    path = tmp_path / "empty-stage.tsv"
    frame.to_csv(path, sep="\t", index=False)
    common = {
        "use_dynamic_filter": False,
        "use_combined_filter": False,
        "use_post_clustering_filter": False,
        "cluster_methods": ("agglo",),
        "agglo_k_values": (2,),
        "label_terms_full": (),
    }
    common.update(kwargs)
    result = core.run_term_gene_pcoa_network(path, **common)
    assert isinstance(result, core.PCoAResult)
    assert expected_message in result.error
    assert result.plot_data.empty
    assert result.leading_terms.empty
    assert result.diagnostics["filter_stages"][-1]["stage_name"] == last_stage
    assert result.diagnostics["filter_stages"][-1]["count_remaining"] == 0


@pytest.mark.parametrize(
    ("limit_name", "limit_value", "message"),
    [
        ("max_unique_genes", 2, "unique genes"),
        ("max_distance_matrix_bytes", 1, "rejected before pairwise allocation"),
    ],
)
def test_resource_guards_run_before_pairwise_allocation(
    monkeypatch,
    synthetic_tsv,
    lightweight_analysis_kwargs,
    limit_name,
    limit_value,
    message,
):
    allocated = False

    def forbidden_allocation(*args, **kwargs):
        nonlocal allocated
        allocated = True
        raise AssertionError("pairwise allocation occurred")

    monkeypatch.setattr(core, "calculate_distances", forbidden_allocation)
    kwargs = dict(lightweight_analysis_kwargs)
    kwargs[limit_name] = limit_value
    result = core.run_term_gene_pcoa_network(synthetic_tsv, **kwargs)
    assert result.error is not None and message in result.error
    assert allocated is False


def test_global_pcoa_failure_is_structured(
    monkeypatch, synthetic_tsv, lightweight_analysis_kwargs
):
    def explode(*args, **kwargs):
        raise RuntimeError("forced ordination failure")

    monkeypatch.setattr(core, "perform_ordination", explode)
    result = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    assert isinstance(result, core.PCoAResult)
    assert "Global PCoA failed: forced ordination failure" in result.error
    assert result.plot_data.empty
    assert result.leading_terms.empty


def test_cached_analysis_state_bypasses_all_analytical_stages(
    monkeypatch, synthetic_tsv, lightweight_analysis_kwargs
):
    first = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    assert first.error is None
    state = first.artifacts["analysis_state"]

    def forbidden(*args, **kwargs):
        raise AssertionError("cached analytical stage was recomputed")

    for name in (
        "load_and_validate_input",
        "calculate_distances",
        "perform_ordination",
        "perform_clustering",
    ):
        monkeypatch.setattr(core, name, forbidden)
    second_kwargs = dict(lightweight_analysis_kwargs)
    second_kwargs.update(
        {
            "analysis_state": state,
            "network_frac_per_cluster": 0.5,
            "network_edge_distance_threshold": 0.6,
            "cluster_heatmap_top_n": 5,
        }
    )
    second = core.run_term_gene_pcoa_network(synthetic_tsv, **second_kwargs)
    assert second.error is None
    assert second.scatter is not None
    assert second.network is not None


def test_cached_state_does_not_replay_request_specific_heatmap_warnings(
    monkeypatch, tmp_path, synthetic_tsv, lightweight_analysis_kwargs
):
    def fail_heatmap(*args, **kwargs):
        raise RuntimeError("first-render heatmap failure")

    monkeypatch.setattr(core, "save_selected_cluster_overlap_heatmap", fail_heatmap)
    first = core.run_term_gene_pcoa_network(
        synthetic_tsv,
        save_cluster_overlap_heatmap=str(tmp_path / "first"),
        **lightweight_analysis_kwargs,
    )
    assert first.error is None
    assert any("first-render heatmap failure" in warning for warning in first.warnings)
    state = first.artifacts["analysis_state"]
    assert not any(
        "first-render heatmap failure" in warning
        for warning in state.analysis_warnings
    )

    monkeypatch.setattr(
        core,
        "save_selected_cluster_overlap_heatmap",
        lambda *args, **kwargs: {},
    )
    second = core.run_term_gene_pcoa_network(
        synthetic_tsv,
        analysis_state=state,
        save_cluster_overlap_heatmap=str(tmp_path / "second"),
        **lightweight_analysis_kwargs,
    )
    assert second.error is None
    assert not any(
        "first-render heatmap failure" in warning for warning in second.warnings
    )


@pytest.mark.parametrize("distance_mode", ["jaccard", "weighted_jaccard", "tversky"])
def test_full_synthetic_analysis_smoke_for_every_distance_mode(
    synthetic_tsv, lightweight_analysis_kwargs, distance_mode
):
    kwargs = dict(lightweight_analysis_kwargs)
    kwargs.update(
        {
            "term_distance_mode": distance_mode,
            "input_distance_mode": distance_mode,
        }
    )
    result = core.run_term_gene_pcoa_network(synthetic_tsv, **kwargs)
    assert result.error is None, result.error
    assert result.scatter is not None
    assert result.network is not None
    assert result.input_similarity is not None
    assert result.diagnostics["network"]["term_distance_metric"] == distance_mode
    matrix = result.artifacts["analysis_state"].term_distance_matrix
    assert np.isfinite(matrix).all()
    assert np.allclose(matrix, matrix.T)


def test_synthetic_analysis_is_reproducible_up_to_sign_and_label_permutation(
    synthetic_tsv, lightweight_analysis_kwargs
):
    first = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    second = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    assert first.error is second.error is None
    first_state = first.artifacts["analysis_state"]
    second_state = second.artifacts["analysis_state"]
    assert np.allclose(first_state.term_distance_matrix, second_state.term_distance_matrix)
    # Pairwise coordinate distances ignore mathematically harmless axis signs.
    assert np.allclose(pdist(first_state.coordinates), pdist(second_state.coordinates))
    # Co-membership compares partitions without depending on arbitrary labels.
    first_labels = np.asarray(first_state.cluster_labels)
    second_labels = np.asarray(second_state.cluster_labels)
    assert np.array_equal(
        first_labels[:, None] == first_labels[None, :],
        second_labels[:, None] == second_labels[None, :],
    )
    assert first.diagnostics["network"]["candidate_edge_count"] == second.diagnostics[
        "network"
    ]["candidate_edge_count"]


def test_full_analysis_is_invariant_to_input_row_order(
    tmp_path, synthetic_df, lightweight_analysis_kwargs
):
    original_path = tmp_path / "original.tsv"
    shuffled_path = tmp_path / "shuffled.tsv"
    synthetic_df.to_csv(original_path, sep="\t", index=False)
    synthetic_df.sample(frac=1.0, random_state=19).to_csv(
        shuffled_path, sep="\t", index=False
    )

    original = core.run_term_gene_pcoa_network(
        original_path, **lightweight_analysis_kwargs
    )
    shuffled = core.run_term_gene_pcoa_network(
        shuffled_path, **lightweight_analysis_kwargs
    )
    assert original.error is shuffled.error is None

    original_state = original.artifacts["analysis_state"]
    shuffled_state = shuffled.artifacts["analysis_state"]
    original_terms = original_state.terms["Term"].tolist()
    shuffled_terms = shuffled_state.terms["Term"].tolist()
    reordered_indices = [shuffled_terms.index(term) for term in original_terms]

    reordered_matrix = shuffled_state.term_distance_matrix[
        np.ix_(reordered_indices, reordered_indices)
    ]
    assert np.allclose(original_state.term_distance_matrix, reordered_matrix)

    reordered_coordinates = np.vstack(
        [
            shuffled_state.coordinates[reordered_indices],
            shuffled_state.coordinates[-1],
        ]
    )
    assert np.allclose(
        pdist(original_state.coordinates),
        pdist(reordered_coordinates),
    )

    original_labels = np.asarray(original_state.cluster_labels)
    shuffled_labels = np.asarray(shuffled_state.cluster_labels)[reordered_indices]
    assert np.array_equal(
        original_labels[:, None] == original_labels[None, :],
        shuffled_labels[:, None] == shuffled_labels[None, :],
    )
