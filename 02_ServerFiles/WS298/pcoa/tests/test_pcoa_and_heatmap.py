from __future__ import annotations

from pathlib import Path
import math

import matplotlib.figure
from matplotlib.collections import QuadMesh
import numpy as np
import pandas as pd
from PIL import Image
import pytest

import pcoa_core as core


def test_negative_eigenvalue_fraction_for_known_vector():
    diagnostics = core._eigenvalue_diagnostics(
        np.array([3.0, 1.0, -2.0, 0.0]),
        correction_method="none",
        approximate=True,
    )
    assert diagnostics["n_positive"] == 2
    assert diagnostics["n_negative"] == 1
    assert diagnostics["sum_positive"] == pytest.approx(4.0)
    assert diagnostics["absolute_sum_negative"] == pytest.approx(2.0)
    assert diagnostics["negative_fraction"] == pytest.approx(2.0 / 6.0)
    assert diagnostics["approximate"] is True


def test_pcoa_returns_explained_percentages_and_correction_diagnostics():
    # A valid, non-Euclidean dissimilarity matrix with a negative eigenvalue.
    distances = np.array(
        [
            [0.0, 1.0, 1.0, 3.0],
            [1.0, 0.0, 1.0, 1.0],
            [1.0, 1.0, 0.0, 1.0],
            [3.0, 1.0, 1.0, 0.0],
        ]
    )
    coordinates, info = core.perform_ordination(
        distances,
        negative_fraction_threshold=0.0,
        correction="lingoes",
    )
    assert coordinates.shape == (4, 2)
    assert len(info["variance_explained"]) == 2
    assert all(value >= 0 for value in info["variance_explained"])
    assert info["uncorrected"]["negative_fraction"] > 0
    assert info["correction_method"] == "lingoes"
    assert info["corrected"] is not None


def _heatmap_frame():
    return pd.DataFrame(
        {
            "Term": ["A", "B", "C"],
            "FDR": [0.001, 0.002, 0.003],
            "Cluster": [0, 0, 0],
            "ClusterDisplay": ["Cluster A"] * 3,
            "InputDistance": [0.1, 0.2, 0.3],
            "TermGenes": [
                {"a", "b", "c"},
                {"a", "b"},
                {"a", "c", "d", "e"},
            ],
        }
    )


def test_heatmap_preserves_decimal_directional_percentages_and_artifacts(tmp_path):
    prefix = tmp_path / "directional"
    artifacts = core.save_selected_cluster_overlap_heatmap(
        _heatmap_frame(),
        term_col_actual="Term",
        fdr_col_actual="FDR",
        selected_cluster=0,
        out_prefix=str(prefix),
        width=480,
        height=360,
        dpi=120,
        use_after_colon_labels=False,
        return_artifacts=True,
    )
    percentage = pd.read_csv(
        artifacts["overlap_percent_tsv_path"], sep="\t", index_col=0
    )
    counts = pd.read_csv(
        artifacts["overlap_counts_tsv_path"], sep="\t", index_col=0
    )
    assert percentage.loc["A", "B"] == pytest.approx(66.7, abs=0.05)
    assert percentage.loc["B", "A"] == pytest.approx(100.0)
    assert counts.loc["A", "B"] == 2
    assert artifacts["directional_semantics"] == (
        "Percentage of row-term genes covered by the column term"
    )
    assert Path(artifacts["png_path"]).is_file()
    assert Path(artifacts["svg_path"]).is_file()
    assert Path(artifacts["selected_terms_tsv_path"]).is_file()

    with Image.open(artifacts["png_path"]) as image:
        # bbox_inches='tight' may adjust the exact canvas, but it must remain on
        # the requested scale instead of multiplying pixels by six.
        assert image.width < 2 * 480
        assert image.height < 2 * 360


def test_unassigned_heatmap_is_explicit_and_shows_gene_sharing(tmp_path):
    frame = pd.concat([
        _heatmap_frame(),
        pd.DataFrame({
            "Term": ["U1", "U2"],
            "FDR": [0.004, 0.005],
            "Cluster": [-1, -1],
            "ClusterDisplay": ["Unassigned", "Unassigned"],
            "InputDistance": [0.4, 0.5],
            "TermGenes": [{"shared", "u1"}, {"shared", "u2"}],
        }),
    ], ignore_index=True)
    default = core.save_selected_cluster_overlap_heatmap(
        frame, "Term", "FDR", out_prefix=str(tmp_path / "default"),
        width=480, height=360, return_artifacts=True,
    )
    unassigned = core.save_selected_cluster_overlap_heatmap(
        frame, "Term", "FDR", selected_cluster=-1,
        out_prefix=str(tmp_path / "unassigned"), width=480, height=360,
        return_artifacts=True,
    )
    assert default["target_cluster"] == 0
    assert unassigned["target_cluster"] == -1
    assert set(unassigned["selected_terms"]) == {"U1", "U2"}
    percentages = pd.read_csv(unassigned["overlap_percent_tsv_path"], sep="\t", index_col=0)
    assert percentages.loc["U1", "U2"] == pytest.approx(50.0)
    assert percentages.loc["U2", "U1"] == pytest.approx(50.0)
    assert "Unassigned terms (not a cluster)" in Path(unassigned["svg_path"]).read_text(encoding="utf-8")


def test_nominal_2400_heatmap_does_not_construct_14400_pixel_canvas(
    monkeypatch, tmp_path
):
    captured = []

    def fake_savefig(figure, target, *args, **kwargs):
        dpi = kwargs.get("dpi", figure.dpi)
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        all_axes = [axis for base in figure.axes for axis in (base, *base.child_axes)]
        legend = next(
            axis for axis in all_axes
            if axis.get_title(loc="left") == "Row-term genes\ncovered [%]"
        )
        heatmap = next(
            axis for axis in figure.axes
            if any(isinstance(collection, QuadMesh) and collection.get_array().size == 9
                   for collection in axis.collections)
        )
        captured.append(
            {
                "suffix": Path(target).suffix,
                "pixels": tuple(figure.get_size_inches() * dpi),
                "kwargs": kwargs,
                "legend_title_right": legend._left_title.get_window_extent(renderer).x1,
                "heatmap_left": heatmap.get_window_extent(renderer).x0,
            }
        )

    monkeypatch.setattr(matplotlib.figure.Figure, "savefig", fake_savefig)
    core.save_selected_cluster_overlap_heatmap(
        _heatmap_frame(),
        term_col_actual="Term",
        fdr_col_actual="FDR",
        selected_cluster=0,
        out_prefix=str(tmp_path / "large"),
        width=2400,
        height=2400,
        dpi=150,
        use_after_colon_labels=False,
        return_artifacts=True,
    )
    png = next(call for call in captured if call["suffix"] == ".png")
    svg = next(call for call in captured if call["suffix"] == ".svg")
    assert png["pixels"] == pytest.approx((2400, 2400))
    assert max(png["pixels"]) < 14400
    assert png["kwargs"]["dpi"] == 150
    assert "dpi" not in svg["kwargs"]
    assert png["heatmap_left"] - png["legend_title_right"] >= 20


def test_axis_labels_include_explained_percentages(
    synthetic_tsv, lightweight_analysis_kwargs
):
    result = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    assert result.error is None
    x_title = result.scatter.layout.xaxis.title.text
    y_title = result.scatter.layout.yaxis.title.text
    assert x_title.startswith("PCoA1 (") and x_title.endswith("%)")
    assert y_title.startswith("PCoA2 (") and y_title.endswith("%)")


def test_scatter_starts_assigned_clusters_equally_opaque_and_draws_unassigned_behind(
    synthetic_tsv, lightweight_analysis_kwargs
):
    result = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    assert result.error is None
    frame = result.plot_data.copy()
    frame["DisplayLabel"] = frame["Label"].apply(core.after_colon)
    frame["ClusterRaw"] = frame["Cluster"]
    terms = frame[frame["Type"].isin(["Term", "Input-equivalent"])].copy()
    terms.loc[terms.index[0], "ClusterDisplay"] = "Unassigned"
    query = frame[frame["Type"] == "Input Geneset"].copy()
    order = ["Cluster A", "Cluster B", "Cluster C", "Unassigned"]
    colors = {"Cluster A": "#4E79A7", "Cluster B": "#F28E2B",
              "Cluster C": "#59A14F", "Unassigned": "#BDBDBD"}
    figure = core.build_scatter(terms, query, order, colors, {"variance_explained": [0.1, 0.2]})
    assert figure.data[0].name == "Unassigned"
    assigned = [trace for trace in figure.data if trace.meta and trace.meta.get("opacity_role") == "cluster"]
    assert len(assigned) >= 2
    assert all(trace.marker.opacity == pytest.approx(0.90) for trace in assigned)
    assert all(trace.meta["opacity_group"] == trace.name for trace in assigned)
    assert figure.data[0].marker.opacity == pytest.approx(0.18)
    assert figure.data[0].meta["opacity_group"] == "Unassigned"
    assert figure.data[-1].name == "Query Geneset"


def test_scatter_labels_seek_open_space_and_keep_visible_leader_lines(
    synthetic_tsv, lightweight_analysis_kwargs
):
    dense = np.array([(x, y) for x in np.linspace(-0.2, 0.2, 15)
                      for y in np.linspace(-0.2, 0.2, 15)])
    labels = {0: "first representative", 1: "second representative",
              2: "upper-edge representative"}
    label_points = {0: (0.0, 0.0), 1: (0.02, 0.01), 2: (0.0, 0.2)}
    offsets, x_range, y_range = core._scatter_label_layout(dense, label_points, labels)
    assert len(offsets) == 3
    assert x_range[0] < -0.2 and x_range[1] > 0.2
    assert y_range[0] < -0.2 and y_range[1] > 0.2
    assert all(math.hypot(*offset) >= 45 for offset in offsets.values())
    assert offsets[0] != offsets[1]
    upper_point_y = 470 - (label_points[2][1] - y_range[0]) / (y_range[1] - y_range[0]) * 470
    assert upper_point_y + offsets[2][1] - 9 >= 32

    result = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    assert result.error is None
    term_labels = [annotation for annotation in result.scatter.layout.annotations
                   if annotation.showarrow]
    assert term_labels
    assert result.scatter.layout.margin.t == 80
    assert result.scatter.layout.height == 620
    method_note = next(annotation for annotation in result.scatter.layout.annotations
                       if not annotation.showarrow and "term metric:" in annotation.text)
    assert method_note.y == pytest.approx(1.16)
    assert all(annotation.arrowwidth >= 1 and annotation.standoff >= 3 for annotation in term_labels)
    assert all(math.hypot(annotation.ax, annotation.ay) >= 45 for annotation in term_labels)


def test_input_similarity_keeps_method_note_above_plot_and_exposes_cluster_opacity(
    synthetic_tsv, lightweight_analysis_kwargs
):
    result = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    assert result.error is None
    figure = result.input_similarity
    assert figure.layout.margin.t == 80
    assert figure.layout.height == 620
    method_note = next(annotation for annotation in figure.layout.annotations
                       if not annotation.showarrow and "term metric:" in annotation.text)
    assert method_note.y == pytest.approx(1.16)
    assigned = [trace for trace in figure.data if trace.name.startswith("Cluster ")]
    assert assigned
    assert all(trace.meta["opacity_group"] == trace.name for trace in assigned)
    assert all(trace.marker.opacity == pytest.approx(0.75) for trace in assigned)
    unassigned = [trace for trace in figure.data if trace.name == "Unassigned"]
    if unassigned:
        assert figure.data[0].name == "Unassigned"
        assert unassigned[0].meta["opacity_group"] == "Unassigned"
        assert unassigned[0].marker.opacity == pytest.approx(0.30)


def test_scatter_and_input_similarity_hover_fields_are_ordered_and_mapped(
    synthetic_tsv, lightweight_analysis_kwargs
):
    result = core.run_term_gene_pcoa_network(
        synthetic_tsv, **lightweight_analysis_kwargs
    )
    assert result.error is None

    def fields(template):
        return [part.split(":", 1)[0] for part in template.split("<extra>", 1)[0].split("<br>")]

    expected_scatter = [
        "Term Group", "PCoA1", "PCoA2", "Overlap", "Label", "GeneCount",
        "FDR", "InputDistance", "TermCoverage%", "InputCoverage%",
    ]
    assert all(fields(trace.hovertemplate) == expected_scatter for trace in result.scatter.data)
    term_trace = next(trace for trace in result.scatter.data if trace.name.startswith("Cluster "))
    term_hover = term_trace.customdata[0]
    term_row = result.plot_data.loc[result.plot_data["Label"].eq(term_hover[2])].iloc[0]
    assert term_hover[0] == term_trace.name
    assert term_hover[1] == term_row["Overlap"]
    assert term_hover[3] == term_row["GeneCount"]
    assert float(term_hover[5]) == pytest.approx(term_row["InputDistance"])
    assert float(term_hover[6]) == pytest.approx(term_row["TermCoveragePercentage"])
    assert float(term_hover[7]) == pytest.approx(term_row["InputCoveragePercentage"])

    expected_similarity = [
        "Term Group", "Term", "Input Similarity", "Overlap", "GeneCount",
        "FDR", "InputDistance", "InputCoverage%", "TermCoverage%",
    ]
    assert all(fields(trace.hovertemplate) == expected_similarity
               for trace in result.input_similarity.data)
    similarity_trace = next(trace for trace in result.input_similarity.data
                            if trace.name.startswith("Cluster "))
    similarity_hover = similarity_trace.customdata[0]
    similarity_row = result.plot_data.loc[
        result.plot_data["Label"].eq(similarity_hover[1])
    ].iloc[0]
    assert similarity_hover[0] == similarity_trace.name
    assert similarity_hover[2] == similarity_row["Overlap"]
    assert float(similarity_hover[5]) == pytest.approx(similarity_row["InputDistance"])
    assert float(similarity_hover[6]) == pytest.approx(similarity_row["InputCoveragePercentage"])
    assert float(similarity_hover[7]) == pytest.approx(similarity_row["TermCoveragePercentage"])


def test_input_equivalent_offset_is_scaled_and_explicitly_display_only(
    synthetic_tsv, lightweight_analysis_kwargs
):
    result = core.run_term_gene_pcoa_network(
        synthetic_tsv,
        input_equivalent_offset_fraction=0.025,
        **lightweight_analysis_kwargs,
    )
    assert result.error is None
    assert {"Type", "DisplayOffset", "TruePCoA1", "TruePCoA2", "DisplayOffsetNote"} <= set(
        result.plot_data.columns
    )
    equivalent = result.plot_data[
        result.plot_data["Type"].eq("Input-equivalent")
    ]
    assert not equivalent.empty
    assert (equivalent["InputDistance"] == 0).all()
    assert equivalent["DisplayOffset"].all()
    offset_diagnostics = result.diagnostics["input_equivalent_offsets"]
    assert offset_diagnostics["offset_fraction"] == pytest.approx(0.025)
    assert offset_diagnostics["true_input_distance"] == 0
    expected_radius = offset_diagnostics["display_radius"]
    radii = np.hypot(
        equivalent["PCoA1"] - equivalent["TruePCoA1"],
        equivalent["PCoA2"] - equivalent["TruePCoA2"],
    )
    assert np.allclose(radii, expected_radius)
    assert equivalent["DisplayOffsetNote"].str.contains(
        "display offsets", case=False
    ).all()
