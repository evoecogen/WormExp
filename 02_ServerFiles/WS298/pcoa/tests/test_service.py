from __future__ import annotations

import base64
import gzip
import inspect
import io
import json
import os
import re
import time
import uuid
import zipfile
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urljoin, urlparse

import pytest
import pandas as pd
import numpy as np

import pcoa_core as core


def _cache_input(cache_dir: Path, frame, suffix: str = ".tsv") -> str:
    run_id = uuid.uuid4().hex
    path = cache_dir / f"{run_id}{suffix}"
    if suffix == ".csv.gz":
        path.write_bytes(gzip.compress(frame.to_csv(index=False).encode("utf-8")))
    else:
        frame.to_csv(path, sep="\t", index=False)
    return run_id


def _analysis_url(run_id: str, **updates) -> str:
    parameters = {
        "run_id": run_id,
        "overlap_percentile": 70,
        "min_overlap_percentage": 5,
        "term_distance_mode": "jaccard",
        "input_distance_mode": "jaccard",
        "clustering_method": "auto",
        "cluster_heatmap_top_n": 30,
        "cluster_heatmap_width": 800,
        "cluster_heatmap_height": 800,
        "network_frac_per_cluster": 0.5,
        "network_min_per_cluster": 2,
        "network_max_per_cluster": 50,
        "network_edge_distance_threshold": 0.9,
    }
    parameters.update(updates)
    from urllib.parse import urlencode

    return "/pcoa_network_page?" + urlencode(parameters)


def _redirect_run_id(response) -> str:
    return parse_qs(urlparse(response.headers["Location"]).query)["run_id"][0]


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("DATA.CSV.GZ", ".csv.gz"),
        ("data.tsv.gz", ".tsv.gz"),
        ("data.txt.gz", ".tsv.gz"),
        ("data.csv", ".csv"),
        ("data.tsv", ".tsv"),
        ("data.txt", ".txt"),
        ("data.xls", ".xls"),
        ("data.xlsx", ".xlsx"),
    ],
)
def test_service_preserves_supported_upload_suffixes(
    service_module, filename, expected
):
    assert service_module._guess_suffix(filename) == expected


def test_service_rejects_unknown_gzip_suffix(service_module):
    with pytest.raises(ValueError, match="Unsupported compressed file type"):
        service_module._guess_suffix("table.data.gz")


def test_cache_cleanup_only_removes_service_owned_files(
    service_module, service_client, monkeypatch
):
    _client, cache_dir = service_client
    run_id = uuid.uuid4().hex
    owned = cache_dir / f"{run_id}.tsv"
    unrelated = cache_dir / "unrelated-user-file.txt"
    owned.write_text("owned", encoding="utf-8")
    unrelated.write_text("preserve", encoding="utf-8")
    old_timestamp = time.time() - 120
    os.utime(owned, (old_timestamp, old_timestamp))
    os.utime(unrelated, (old_timestamp, old_timestamp))
    monkeypatch.setattr(service_module, "CACHE_TTL_SECONDS", 60)

    service_module._cleanup_old_cached_inputs()

    assert not owned.exists()
    assert unrelated.read_text(encoding="utf-8") == "preserve"


def test_normal_tsv_upload_redirects_and_renders_result(
    service_module,
    service_client,
    synthetic_df,
    fake_success_result,
    monkeypatch,
):
    client, cache_dir = service_client
    calls = []

    def fake_core(**kwargs):
        calls.append(kwargs)
        return fake_success_result

    monkeypatch.setattr(service_module, "run_term_gene_pcoa_network", fake_core)
    payload = synthetic_df.to_csv(sep="\t", index=False).encode("utf-8")
    uploaded = client.post(
        "/pcoa_network_page",
        data={"excel_file": (io.BytesIO(payload), "scientific.tsv")},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert uploaded.status_code == 302
    assert "run_id=" in uploaded.headers["Location"]
    assert len(list(cache_dir.glob("*.tsv"))) == 1
    assert len(list(cache_dir.glob("*.json"))) == 1

    rendered = client.get(uploaded.headers["Location"])
    assert rendered.status_code == 200
    assert b"PCoA Results" in rendered.data
    assert b"Leading terms" in rendered.data
    assert len(calls) == 1
    assert calls[0]["force_cluster_method"] is None
    assert tuple(calls[0]["cluster_methods"]) == ("hdbscan", "agglo")


def test_upload_recreates_cache_directory_removed_after_service_start(
    service_client, synthetic_df
):
    client, cache_dir = service_client
    cache_dir.rmdir()
    payload = synthetic_df.to_csv(sep="\t", index=False).encode("utf-8")
    response = client.post(
        "/pcoa_network_page",
        data={"excel_file": (io.BytesIO(payload), "scientific.tsv")},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert cache_dir.is_dir()
    assert len(list(cache_dir.glob("*.tsv"))) == 1
    assert len(list(cache_dir.glob("*.json"))) == 1


def test_upload_reports_unavailable_cache_without_debugger(
    service_client, synthetic_df
):
    client, cache_dir = service_client
    cache_dir.rmdir()
    cache_dir.write_text("not a directory", encoding="utf-8")
    payload = synthetic_df.to_csv(sep="\t", index=False).encode("utf-8")
    response = client.post(
        "/pcoa_network_page",
        data={"excel_file": (io.BytesIO(payload), "scientific.tsv")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 503
    assert b"upload cache is unavailable" in response.data
    assert b"Traceback" not in response.data


def test_gene_id_list_upload_explains_enrichment_step(service_client):
    client, _cache_dir = service_client
    payload = b"WBGene00000015\nWBGene00000029\nWBGene00000032\n"
    response = client.post(
        "/pcoa_network_page",
        data={"excel_file": (io.BytesIO(payload), "neurons_downregulated.csv")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"gene-ID list" in response.data
    assert b"WormExp home page" in response.data
    assert b"Run PCoA" in response.data


def test_default_term_limit_accepts_large_wormexp_enrichment_export(
    service_module, tmp_path
):
    terms = 10000
    assert service_module.MAX_TERMS == terms
    assert inspect.signature(core.run_term_gene_pcoa_network).parameters["max_terms"].default == terms
    table = pd.DataFrame({
        "OverlappedID": ["WBGene00000001"] * terms,
        "uniqueIDofInput": ["WBGene00000002"] * terms,
        "uniqueIDofCuratedset": ["WBGene00000003"] * terms,
        "Term": [f"Synthetic:term_{index}" for index in range(terms)],
        "FDR": ["0.01"] * terms,
    })
    input_file = tmp_path / "wormexp_results.tsv"
    table.to_csv(input_file, sep="\t", index=False)

    loaded, _columns = core.load_and_validate_input(
        input_file, max_terms=service_module.MAX_TERMS
    )
    assert len(loaded) == terms

    oversized_file = tmp_path / "too_many_terms.tsv"
    pd.concat([table, table.iloc[[0]]], ignore_index=True).to_csv(
        oversized_file, sep="\t", index=False
    )
    with pytest.raises(ValueError, match="configured maximum is 10,000"):
        core.load_and_validate_input(oversized_file, max_terms=service_module.MAX_TERMS)


def test_automatic_hdbscan_grid_varies_size_and_samples_independently(service_module):
    assert service_module.HDBSCAN_MIN_CLUSTER_SIZES == (5, 8, 10, 15)
    assert service_module.HDBSCAN_MIN_SAMPLES_VALUES == (2, 3, 5, 8, 10)
    params = {
        "hdbscan_min_cluster_size": None,
        "hdbscan_min_samples": None,
    }
    sizes, samples = service_module._hdbscan_grid(params)
    assert {(size, sample) for size in sizes for sample in samples} == {
        (size, sample)
        for size in (5, 8, 10, 15)
        for sample in (2, 3, 5, 8, 10)
    }


def test_real_tsv_upload_runs_through_flask_and_core(
    service_module, service_client, synthetic_df, monkeypatch
):
    client, _cache_dir = service_client
    monkeypatch.setattr(service_module, "DOWNLOAD_PLOTLYJS", "cdn")
    payload = synthetic_df.to_csv(sep="\t", index=False).encode("utf-8")
    uploaded = client.post(
        "/pcoa_network_page",
        data={"excel_file": (io.BytesIO(payload), "scientific.tsv")},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    run_id = _redirect_run_id(uploaded)

    response = client.get(
        _analysis_url(
            run_id,
            overlap_percentile=0,
            clustering_method="agglo",
            cluster_heatmap_top_n=5,
            cluster_heatmap_width=400,
            cluster_heatmap_height=400,
        )
    )
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "PCoA scatter" in body
    assert "Leading terms / cluster representatives" in body
    assert "Download directional percentages" in body
    assert "Selected clustering method" in body

    def forbidden_analytical_stage(*args, **kwargs):
        raise AssertionError("figure-only service rerun recomputed analytical state")

    for helper_name in (
        "load_and_validate_input",
        "calculate_distances",
        "perform_ordination",
        "perform_clustering",
    ):
        monkeypatch.setattr(core, helper_name, forbidden_analytical_stage)

    rerun = client.get(
        _analysis_url(
            run_id,
            overlap_percentile=0,
            clustering_method="agglo",
            cluster_heatmap_top_n=5,
            cluster_heatmap_width=400,
            cluster_heatmap_height=400,
            network_edge_distance_threshold=0.55,
        )
    )
    assert rerun.status_code == 200
    assert b"Cached analytical state was reused" in rerun.data


def test_csv_gz_upload_keeps_csv_gz_cache_suffix(
    service_client, synthetic_df
):
    client, cache_dir = service_client
    compressed = gzip.compress(synthetic_df.to_csv(index=False).encode("utf-8"))
    response = client.post(
        "/pcoa_network_page",
        data={"excel_file": (io.BytesIO(compressed), "scientific.csv.gz")},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert len(list(cache_dir.glob("*.csv.gz"))) == 1
    assert not list(cache_dir.glob("*.tsv.gz"))


def test_real_csv_gz_upload_is_analysed_as_comma_separated(
    service_module, service_client, synthetic_df, monkeypatch
):
    client, _cache_dir = service_client
    monkeypatch.setattr(service_module, "DOWNLOAD_PLOTLYJS", "cdn")
    compressed = gzip.compress(synthetic_df.to_csv(index=False).encode("utf-8"))
    uploaded = client.post(
        "/pcoa_network_page",
        data={"excel_file": (io.BytesIO(compressed), "scientific.csv.gz")},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    run_id = _redirect_run_id(uploaded)

    response = client.get(
        _analysis_url(
            run_id,
            overlap_percentile=0,
            clustering_method="agglo",
            cluster_heatmap_top_n=5,
            cluster_heatmap_width=400,
            cluster_heatmap_height=400,
        )
    )

    assert response.status_code == 200
    assert b"PCoA scatter" in response.data
    assert b"Missing required WormExp columns" not in response.data


def test_fdr_failure_and_warning_are_rendered_and_html_escaped(
    service_module,
    service_client,
    synthetic_df,
    monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    result = core._empty_result(
        "No valid enrichment terms remain after FDR filtering. <img src=x>",
        warnings=["inconsistent <script>alert(1)</script>"],
    )
    monkeypatch.setattr(
        service_module, "run_term_gene_pcoa_network", lambda **kwargs: result
    )
    response = client.get(_analysis_url(run_id))
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "No valid enrichment terms remain after FDR filtering" in body
    assert "&lt;img src=x&gt;" in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body
    assert "<script>alert(1)</script>" not in body


def test_real_service_pipeline_renders_empty_fdr_result(
    service_client, synthetic_df
):
    client, cache_dir = service_client
    frame = synthetic_df.head(3).copy()
    frame["FDR"] = "not-a-number"
    run_id = _cache_input(cache_dir, frame)

    response = client.get(_analysis_url(run_id, clustering_method="agglo"))

    assert response.status_code == 200
    assert b"No valid enrichment terms remain after FDR filtering" in response.data


def test_real_service_pipeline_renders_all_input_equivalent_result(service_client):
    client, cache_dir = service_client
    frame = pd.DataFrame(
        {
            "OverlappedID": ["a;b;c;d", "a;b;c;d"],
            "uniqueIDofInput": ["", ""],
            "uniqueIDofCuratedset": ["", ""],
            "Term": ["equivalent one", "equivalent two"],
            "FDR": [0.001, 0.002],
        }
    )
    run_id = _cache_input(cache_dir, frame)

    response = client.get(_analysis_url(run_id, clustering_method="agglo"))

    assert response.status_code == 200
    assert b"input-equivalent" in response.data.lower()


def test_work_directory_removed_after_success(
    service_module,
    service_client,
    synthetic_df,
    fake_success_result,
    monkeypatch,
    tmp_path,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    work_dir = tmp_path / "success-work"

    def fake_mkdtemp(*, prefix):
        work_dir.mkdir()
        return str(work_dir)

    monkeypatch.setattr(service_module.tempfile, "mkdtemp", fake_mkdtemp)
    monkeypatch.setattr(
        service_module,
        "run_term_gene_pcoa_network",
        lambda **kwargs: fake_success_result,
    )
    response = client.get(_analysis_url(run_id))
    assert response.status_code == 200
    assert not work_dir.exists()


def test_work_directory_removed_after_forced_analysis_exception(
    service_module,
    service_client,
    synthetic_df,
    monkeypatch,
    tmp_path,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    work_dir = tmp_path / "failure-work"

    def fake_mkdtemp(*, prefix):
        work_dir.mkdir()
        return str(work_dir)

    def explode(*args, **kwargs):
        raise RuntimeError("forced service test failure")

    monkeypatch.setattr(service_module.tempfile, "mkdtemp", fake_mkdtemp)
    monkeypatch.setattr(service_module, "_call_core", explode)
    response = client.get(_analysis_url(run_id))
    assert response.status_code == 500
    assert b"failed unexpectedly" in response.data
    assert b"forced service test failure" not in response.data
    assert not work_dir.exists()


def test_rerun_form_uses_active_service_url_and_exposes_cluster_controls(
    service_module,
    service_client,
    synthetic_df,
    fake_success_result,
    monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    monkeypatch.setattr(
        service_module,
        "run_term_gene_pcoa_network",
        lambda **kwargs: fake_success_result,
    )
    response = client.get(
        _analysis_url(run_id),
        base_url="https://analysis.example.org/wormexp/",
    )
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "127.0.0.1:5000" not in body
    assert re.search(r'<form[^>]+action="/pcoa', body)
    assert 'name="clustering_method"' in body
    assert "Automatic comparison" in body
    assert 'name="cluster_heatmap_cluster"' in body
    assert "Cluster A" in body and "1 term" in body
    assert 'href="index.do">Home</a>' in body
    assert body.index('href="index.do">Home</a>') < body.index('>New upload</a>')
    assert urljoin(
        "https://analysis.example.org/wormexp/pcoa_network_page",
        "index.do",
    ) == "https://analysis.example.org/wormexp/index.do"

    class RerunFormParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.inside = False
            self.depth = 0
            self.group_depth = None
            self.fields = []
            self.groups = []
            self.ids = set()
            self.labels = set()
            self.options = {}
            self.selected = {}
            self.select = None
            self.submit_group = None

        def handle_starttag(self, tag, pairs):
            attrs = dict(pairs)
            if tag == "form" and attrs.get("method") == "GET":
                self.inside = True
            if not self.inside:
                return
            if tag == "div":
                self.depth += 1
                if "rerun-grid" in attrs.get("class", "").split():
                    self.group_depth = self.depth
                    self.groups.append([])
            elif tag == "label":
                self.labels.add(attrs.get("for"))
            elif tag in {"input", "select"}:
                self.fields.append(attrs["name"])
                if self.group_depth is not None:
                    self.groups[-1].append(attrs["name"])
                if "id" in attrs:
                    self.ids.add(attrs["id"])
                if tag == "select":
                    self.select = attrs["name"]
                    self.options[self.select] = []
            elif tag == "option" and self.select:
                self.options[self.select].append(attrs["value"])
                if "selected" in attrs:
                    self.selected[self.select] = attrs["value"]
            elif tag == "button" and attrs.get("type") == "submit":
                self.submit_group = len(self.groups)

        def handle_endtag(self, tag):
            if tag == "select":
                self.select = None
            elif tag == "div" and self.inside:
                if self.depth == self.group_depth:
                    self.group_depth = None
                self.depth -= 1
            elif tag == "form":
                self.inside = False

    form = RerunFormParser()
    form.feed(body)
    assert form.groups == [
        ["clustering_method", "term_distance_mode", "input_distance_mode", "cluster_heatmap_cluster"],
        ["overlap_percentile", "min_overlap_percentage", "hdbscan_min_cluster_size", "hdbscan_min_samples"],
        ["agglomerative_k", "cluster_heatmap_width", "cluster_heatmap_height", "cluster_heatmap_top_n"],
        ["network_frac_per_cluster", "network_min_per_cluster", "network_max_per_cluster", "network_edge_distance_threshold"],
    ]
    assert form.fields == ["run_id", *(field for group in form.groups for field in group)]
    assert len(form.fields) == len(set(form.fields)) == 17
    assert form.ids == form.labels
    assert form.submit_group == 4
    assert form.options["clustering_method"] == ["auto", "hdbscan", "agglo"]
    assert form.options["term_distance_mode"] == form.options["input_distance_mode"] == ["jaccard", "tversky", "weighted"]
    assert form.selected == {"clustering_method": "auto", "term_distance_mode": "jaccard", "input_distance_mode": "jaccard"}
    assert 'name="hdbscan_min_cluster_size" value="" placeholder="Auto sweep"' in body
    assert 'name="hdbscan_min_samples" value="" placeholder="Auto sweep"' in body
    assert 'name="agglomerative_k" value="" placeholder="Default sweep"' in body


def test_artifact_downloads_render_without_diagnostics_panel(
    service_module,
    service_client,
    synthetic_df,
    fake_success_result,
    monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    monkeypatch.setattr(
        service_module,
        "run_term_gene_pcoa_network",
        lambda **kwargs: fake_success_result,
    )
    scatter = fake_success_result.scatter
    scatter.data[0].update(
        name="Cluster A", legendgroup="Cluster A", legendrank=0,
        meta={"opacity_role": "cluster", "opacity_group": "Cluster A"},
        marker={"color": "#4E79A7", "opacity": 0.9},
    )
    scatter.add_scatter(
        x=[0.2], y=[0.2], name="Cluster A", legendgroup="Cluster A",
        legendrank=0, showlegend=False,
        meta={"opacity_role": "cluster", "opacity_group": "Cluster A"},
        marker={"color": "#4E79A7", "opacity": 0.9},
    )
    scatter.add_scatter(
        x=[0.3], y=[0.3], name="Cluster B", legendgroup="Cluster B",
        legendrank=1, meta={"opacity_role": "cluster", "opacity_group": "Cluster B"},
        marker={"color": "#F28E2B", "opacity": 0.9},
    )
    scatter.add_scatter(
        x=[0.4], y=[0.4], name="Unassigned", legendgroup="Unassigned",
        legendrank=2, meta={"opacity_role": "unassigned", "opacity_group": "Unassigned"},
        marker={"color": "#BDBDBD", "opacity": 0.18},
    )
    similarity = fake_success_result.input_similarity
    similarity.data[0].update(
        name="Cluster A", legendgroup="Cluster A", legendrank=0,
        meta={"opacity_role": "cluster", "opacity_group": "Cluster A"},
        marker={"color": "#4E79A7", "opacity": 0.75},
    )
    similarity.add_scatter(
        x=[0.3], y=[0.3], name="Cluster B", legendgroup="Cluster B",
        legendrank=1, meta={"opacity_role": "cluster", "opacity_group": "Cluster B"},
        marker={"color": "#F28E2B", "opacity": 0.75},
    )
    similarity.add_scatter(
        x=[0.4], y=[0.4], name="Unassigned", legendgroup="Unassigned",
        legendrank=2, meta={"opacity_role": "unassigned", "opacity_group": "Unassigned"},
        marker={"color": "#BDBDBD", "opacity": 0.30},
    )
    response = client.get(_analysis_url(run_id))
    body = response.get_data(as_text=True)
    expected_labels = (
        "Scatter HTML", "Scatter SVG", "Plotted term data TSV",
        "Similarity HTML", "Similarity SVG", "All plotted terms TSV",
        "Network HTML", "Network SVG", "Network edges",
        "All cluster heatmaps + unassigned (SVG ZIP)", "Heatmap SVG", "Heatmap PNG",
        "Directional percentages", "Selected terms",
        "Leading terms", "All Input similarity terms", "Overlap counts",
    )
    for label in expected_labels:
        assert label in body
    expected_filenames = (
        "all_cluster_heatmaps_svg.zip",
        "cluster_overlap_heatmap.png",
        "cluster_overlap_heatmap.svg",
        "cluster_overlap_directional_percent.tsv",
        "cluster_overlap_counts.tsv",
        "cluster_overlap_selected_terms.tsv",
        "pcoa_network_edges.tsv",
        "input_similarity_terms.tsv",
    )
    for filename in expected_filenames:
        assert filename in body
    assert body.count('class="download-menu"') == 5
    assert body.count('data-svg-group=') == 3
    assert 'data-svg-group="scatter" data-filename="pcoa_scatter.svg"' in body
    scatter_card = body.split('id="plot-scatter"', 1)[1].split("</section>", 1)[0]
    assert scatter_card.count('class="plot-opacity-slider"') == 3
    assert 'data-plot-group="scatter"' in scatter_card
    assert 'data-opacity-group="Cluster A"' in scatter_card
    assert 'data-opacity-group="Cluster B"' in scatter_card
    assert 'data-opacity-group="Unassigned"' in scatter_card
    assert 'value="90" data-plot-group="scatter" data-opacity-group="Cluster A"' in scatter_card
    assert 'value="18" data-plot-group="scatter" data-opacity-group="Unassigned"' in scatter_card
    similarity_card = body.split('id="plot-input_similarity"', 1)[1].split("</section>", 1)[0]
    assert similarity_card.count('class="plot-opacity-slider"') == 3
    assert 'data-plot-group="input_similarity"' in similarity_card
    assert 'value="75" data-plot-group="input_similarity" data-opacity-group="Cluster A"' in similarity_card
    assert 'value="30" data-plot-group="input_similarity" data-opacity-group="Unassigned"' in similarity_card
    assert 'slider.dataset.plotGroup' in body
    assert 'meta.opacity_group === slider.dataset.opacityGroup' in body
    assert 'Plotly.restyle(plot, {"marker.opacity": Number(slider.value) / 100}, indices)' in body
    assert 'data-svg-group="input_similarity" data-filename="pcoa_input_similarity.svg"' in body
    assert 'data-svg-group="network" data-filename="pcoa_network.svg"' in body
    for card_id, labels in {
        "plot-scatter": ("Scatter HTML", "Scatter SVG", "Plotted term data TSV"),
        "plot-input_similarity": ("Similarity HTML", "Similarity SVG", "All plotted terms TSV"),
        "plot-network": ("Network HTML", "Network SVG", "Network edges"),
    }.items():
        card = body.split(f'id="{card_id}"', 1)[1].split("</section>", 1)[0]
        for label in labels:
            assert f">{label}</button>" in card
    for title, labels in {
        "Selected-group directional overlap heatmap": ("All cluster heatmaps + unassigned (SVG ZIP)", "Heatmap SVG", "Heatmap PNG", "Directional percentages", "Selected terms"),
        "Leading terms / cluster representatives": ("Leading terms", "All Input similarity terms", "Overlap counts"),
    }.items():
        card = body.split(f'>{title}</h2>', 1)[1].split("</section>", 1)[0]
        for label in labels:
            assert f">{label}</button>" in card
    assert '<h2 class="h6 mb-0">Downloads</h2>' not in body
    assert '<h2 class="h6 mb-0">Diagnostics</h2>' not in body
    assert 'id="pcoaDiagnosticDetails"' not in body
    assert 'pcoa_clustering_diagnostics.tsv' not in body
    assert 'pcoa_filter_stages.tsv' not in body
    assert "Selected clustering method" in body
    assert "agglo" in body
    assert "TermCoverage%" in body
    assert "Terms entering clustering" in body
    assert "Terms retained as cluster representatives" in body
    assert "Terms selected for network visualisation" in body
    positions = [
        body.index(f'<h2 class="h6 mb-0">{title}</h2>')
        for title in (
            "Leading terms / cluster representatives",
            "Selected clustering method",
            "Term membership by output",
        )
    ]
    assert positions == sorted(positions)
    for section_id in ("selectedClusteringDetails", "termMembershipDetails"):
        opening = re.search(rf'<details\b[^>]*\bid="{section_id}"[^>]*>', body)
        assert opening is not None
        assert "open" not in opening.group()
        assert body.count(f'id="{section_id}"') == 1


def test_all_cluster_heatmap_zip_includes_unassigned_from_cache(
    service_module, service_client, synthetic_df, monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    url = _analysis_url(run_id)
    state = SimpleNamespace(
        terms=pd.DataFrame({
            "Cluster": [0, 0, 1, 1, -1],
            "ClusterDisplay": ["Cluster A", "Cluster A", "Cluster B", "Cluster B", "Unassigned"],
        }),
        resolved_columns={"term name": "Term", "FDR": "FDR"},
    )
    with service_module.app.test_request_context(url):
        params = service_module._get_pcoa_params()
    service_module._put_cached_analysis_state(
        service_module._analysis_cache_key(run_id, params), state
    )

    calls = []

    def fake_heatmap(**kwargs):
        calls.append(kwargs)
        svg_path = Path(kwargs["out_prefix"] + ".svg")
        svg_path.write_text(f'<svg id="{kwargs["selected_cluster"]}"/>', encoding="utf-8")
        return {"svg_path": str(svg_path)}

    monkeypatch.setattr(service_module, "save_selected_cluster_overlap_heatmap", fake_heatmap)
    monkeypatch.setattr(service_module, "_call_core", lambda *args: pytest.fail("Recomputed analysis"))
    response = client.get(url + "&download_all_cluster_heatmaps=1")
    assert response.status_code == 200
    assert response.json["filename"] == "all_cluster_heatmaps_svg.zip"
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(response.json["b64"]))) as archive:
        assert archive.namelist() == ["Cluster_A_id_0_heatmap.svg", "Cluster_B_id_1_heatmap.svg", "unassigned_terms_heatmap.svg"]
        assert archive.read("Cluster_A_id_0_heatmap.svg") == b'<svg id="0"/>'
        assert archive.read("Cluster_B_id_1_heatmap.svg") == b'<svg id="1"/>'
        assert archive.read("unassigned_terms_heatmap.svg") == b'<svg id="-1"/>'
    assert [call["selected_cluster"] for call in calls] == [0, 1, -1]
    assert all(call["svg_only"] for call in calls)


def test_heatmap_menu_offers_unassigned_group_without_changing_clustering(
    service_module, service_client, synthetic_df, fake_success_result, monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    fake_success_result.diagnostics["cluster_options"].append({
        "value": -1,
        "display_label": "Unassigned terms",
        "size": 2,
        "option_label": "Unassigned terms (not a cluster) - 2 gene sets",
    })
    calls = []

    def fake_core(**kwargs):
        calls.append(kwargs)
        return fake_success_result

    monkeypatch.setattr(service_module, "run_term_gene_pcoa_network", fake_core)
    body = client.get(_analysis_url(run_id, cluster_heatmap_cluster="-1")).get_data(as_text=True)
    assert 'value="-1" selected' in body
    assert "Unassigned terms (not a cluster) - 2 gene sets" in body
    assert "Unassigned terms are not a cluster" in body
    assert calls[0]["cluster_heatmap_cluster"] == -1
    assert calls[0]["force_cluster_method"] is None


def test_all_cluster_heatmap_zip_reports_no_terms(
    service_module, service_client, synthetic_df,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    url = _analysis_url(run_id)
    with service_module.app.test_request_context(url):
        params = service_module._get_pcoa_params()
    service_module._put_cached_analysis_state(
        service_module._analysis_cache_key(run_id, params),
        SimpleNamespace(terms=pd.DataFrame({"Cluster": []}), resolved_columns={}),
    )
    response = client.get(url + "&download_all_cluster_heatmaps=1")
    assert response.status_code == 400
    assert "No terms" in response.json["error"]


def test_pcoa_diagnostics_are_not_rendered(
    service_module, service_client, synthetic_df, fake_success_result, monkeypatch
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    fake_success_result.diagnostics["pcoa"] = {"correction_method": "none"}
    monkeypatch.setattr(
        service_module, "run_term_gene_pcoa_network", lambda **kwargs: fake_success_result
    )

    body = client.get(_analysis_url(run_id)).get_data(as_text=True)
    assert '<h2 class="h6 mb-0">Diagnostics</h2>' not in body
    assert 'id="pcoaDiagnosticDetails"' not in body
    assert 'pcoaDiagnostics.open = false' not in body


def test_selected_clustering_summary_displays_quality_metrics_and_noise_warning(
    service_module, service_client, synthetic_df, fake_success_result, monkeypatch
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    diagnostics = dict(fake_success_result.diagnostics)
    diagnostics["clustering"] = {
        "selected_method": "hdbscan",
        "selected_parameters": {"min_cluster_size": 5, "min_samples": 8},
        "number_of_clusters": 2,
        "assigned_fraction": 66 / 326,
        "silhouette_score": 0.115,
        "mean_cluster_persistence": 0.052,
        "quality_flag": "high_noise",
        "sensitivity": {"metric_comparisons": [{
            "metric": "weighted", "status": "tested",
            "adjusted_rand_all_terms": 0.343,
            "assigned_set_jaccard": 0.626,
        }, {
            "metric": "tversky", "status": "all_noise",
        }]},
    }
    plot_data = pd.concat([fake_success_result.plot_data] * 326, ignore_index=True)
    plot_data["Label"] = [f"term-{index}" for index in range(326)]
    plot_data["Cluster"] = [0] * 33 + [1] * 33 + [-1] * 260
    plot_data["ClusterDisplay"] = (
        ["Cluster A"] * 33 + ["Cluster B"] * 33 + ["Unassigned"] * 260
    )
    monkeypatch.setattr(
        service_module, "run_term_gene_pcoa_network",
        lambda **kwargs: replace(fake_success_result, diagnostics=diagnostics,
                                  plot_data=plot_data, warnings=[
                                      "Most terms (79.8%) are unassigned/noise in the selected clustering; interpret its clusters cautiously.",
                                      "An unrelated input warning.",
                                  ]),
    )
    body = client.get(_analysis_url(run_id)).get_data(as_text=True)
    assert "Assigned terms: 20.2%" in body
    assert "Silhouette: 0.115" in body
    assert "Mean HDBSCAN persistence: 0.052" in body
    assert "weighted: ARI 0.343, assigned-set overlap 0.626" in body
    assert "tversky: all terms unassigned" in body
    assert "Clustering interpretation" in body
    assert "HDBSCAN identified 2 clusters containing 66 of 326 gene sets (20.2%)." in body
    assert "The remaining 260 gene sets (79.8%) were not assigned to a cluster." in body
    assert "exploratory groupings rather than distinct biological categories" in body
    assert "unassigned/noise" not in body
    assert "An unrelated input warning." in body
    assert body.count("Clustering interpretation") == 1


def test_clustering_interpretation_uses_actual_terms_and_strict_half_threshold(service_module):
    plots = pd.DataFrame({"Type": ["Term"] * 4 + ["Input Geneset"],
                          "Cluster": [0, 1, -1, -1, -1]})
    diagnostics = {"clustering": {"selected_method": "hdbscan", "quality_flag": "high_noise"}}
    assert service_module._clustering_interpretation(diagnostics, plots, "hdbscan") is None
    plots.loc[1, "Cluster"] = -1
    message = service_module._clustering_interpretation(diagnostics, plots, "hdbscan")
    assert "1 cluster containing 1 of 4 gene sets (25.0%)" in message
    assert "remaining 3 gene sets (75.0%)" in message


def test_no_cluster_interpretation_is_distinct_from_high_noise(service_module):
    plots = pd.DataFrame({"Type": ["Term"] * 3, "Cluster": [-1, -1, -1]})
    diagnostics = {"clustering": {"quality_flag": "no_clusters", "number_of_clusters": 0}}
    message = service_module._clustering_interpretation(diagnostics, plots, "hdbscan")
    assert message == (
        "HDBSCAN did not identify stable clusters under the selected parameters. "
        "Consider exploring alternative clustering parameters or distance settings."
    )
    assert "containing" not in message


def test_no_cluster_interpretation_renders_on_results_page(
    service_module, service_client, synthetic_df, fake_success_result, monkeypatch
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    plot_data = pd.concat([fake_success_result.plot_data] * 3, ignore_index=True)
    plot_data["Cluster"] = -1
    plot_data["ClusterDisplay"] = "Unassigned"
    diagnostics = dict(fake_success_result.diagnostics)
    diagnostics["clustering"] = {"selected_method": None, "number_of_clusters": 0,
                                 "quality_flag": "no_clusters"}
    monkeypatch.setattr(
        service_module, "run_term_gene_pcoa_network",
        lambda **kwargs: replace(
            fake_success_result, plot_data=plot_data, diagnostics=diagnostics,
            warnings=["No configuration formed an assigned cluster; all terms are unassigned."],
        ),
    )
    body = client.get(_analysis_url(run_id, clustering_method="hdbscan")).get_data(as_text=True)
    assert "Clustering interpretation" in body
    assert "HDBSCAN did not identify stable clusters under the selected parameters." in body
    assert "No configuration formed an assigned cluster; all terms are unassigned." not in body


def _hdbscan_recommendation_diagnostics():
    def run(size, samples, clusters, fraction, silhouette, largest):
        return {
            "method": "hdbscan", "parameters": {
                "min_cluster_size": size, "min_samples": samples,
            },
            "n_clusters": clusters, "assigned_fraction": fraction,
            "silhouette": silhouette, "largest_cluster_fraction": largest,
        }
    return {
        "selected_method": "hdbscan",
        "selected_parameters": {"min_cluster_size": 10, "min_samples": 2},
        "number_of_clusters": 2, "assigned_fraction": 0.5,
        "silhouette_score": 0.10, "largest_cluster_fraction": 0.25,
        "evaluated_configurations": [
            run(10, 2, 2, 0.5, 0.10, 0.25),
            run(5, 2, 2, 0.75, 0.08, 0.375),
            run(5, 8, 2, 0.375, 0.20, 0.25),
            run(8, 2, 2, 0.5, 0.25, 0.25),  # relabelled selected membership
            run(15, 2, 2, 0.875, 0.05, 0.75),  # extreme imbalance
            run(15, 10, 0, 0.0, None, 0.0),
        ],
    }


def _hdbscan_recommendation_memberships():
    return {
        "min_cluster_size=5;min_samples=2": np.array([0, 0, 0, 1, 1, 1, -1, -1]),
        "min_cluster_size=5;min_samples=8": np.array([0, 0, 1, -1, -1, -1, -1, -1]),
        "min_cluster_size=8;min_samples=2": np.array([1, 1, 0, 0, -1, -1, -1, -1]),
        "min_cluster_size=15;min_samples=2": np.array([0, 0, 0, 0, 0, 0, 1, -1]),
    }


def test_hdbscan_recommendations_select_distinct_coverage_and_separation(service_module):
    selected = np.array([0, 0, 1, 1, -1, -1, -1, -1])
    recommended = service_module._hdbscan_alternatives(
        _hdbscan_recommendation_diagnostics(),
        _hdbscan_recommendation_memberships(), selected,
    )
    assert [(item["title"], item["min_cluster_size"], item["min_samples"])
            for item in recommended] == [
                ("Higher coverage", 5, 2), ("Higher separation", 5, 8)
            ]
    assert recommended[0]["assigned_fraction"] == pytest.approx(0.75)
    assert recommended[1]["coverage_change_pp"] == pytest.approx(-12.5)


def test_hdbscan_recommendations_hide_invalid_and_agglomerative_cases(service_module):
    diagnostics = _hdbscan_recommendation_diagnostics()
    diagnostics["evaluated_configurations"] = [
        {"method": "hdbscan", "parameters": {"min_cluster_size": 5, "min_samples": 2},
         "n_clusters": 0, "assigned_fraction": 0.0, "silhouette": None,
         "largest_cluster_fraction": 0.0},
    ]
    assert service_module._hdbscan_alternatives(diagnostics) == []
    diagnostics["selected_method"] = "agglo"
    assert service_module._hdbscan_alternatives(diagnostics) == []
    diagnostics["selected_method"] = None
    diagnostics["number_of_clusters"] = 0
    diagnostics["assigned_fraction"] = 0.0
    assert service_module._hdbscan_alternatives(diagnostics) == []


def test_hdbscan_recommendations_render_controls_without_triggering_rerun(
    service_module, service_client, synthetic_df, fake_success_result, monkeypatch
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    calls = []
    diagnostics = dict(fake_success_result.diagnostics)
    diagnostics["clustering"] = _hdbscan_recommendation_diagnostics()
    from types import SimpleNamespace
    cluster_diagnostics = pd.DataFrame()
    cluster_diagnostics.attrs["hdbscan_candidate_labels"] = _hdbscan_recommendation_memberships()
    state = SimpleNamespace(
        clustering_diagnostics=cluster_diagnostics,
        cluster_labels=np.array([0, 0, 1, 1, -1, -1, -1, -1]),
    )
    artifacts = {**fake_success_result.artifacts, "analysis_state": state}

    def fake_core(**kwargs):
        calls.append(kwargs)
        return replace(fake_success_result, diagnostics=diagnostics, artifacts=artifacts)

    monkeypatch.setattr(service_module, "run_term_gene_pcoa_network", fake_core)
    body = client.get(_analysis_url(run_id)).get_data(as_text=True)
    assert len(calls) == 1
    assert "Current configuration" in body
    assert "min_cluster_size = 10 · min_samples = 2" in body
    assert "Higher coverage" in body and "Higher separation" in body
    assert 'data-min-cluster-size="5" data-min-samples="2"' in body
    assert 'data-min-cluster-size="5" data-min-samples="8"' in body
    assert body.count("Use these parameters") == 2
    assert 'type="button" class="btn btn-outline-secondary btn-sm use-hdbscan-parameters"' in body
    assert 'size.value = button.dataset.minClusterSize' in body
    assert 'samples.value = button.dataset.minSamples' in body
    assert 'method.value = "hdbscan"' in body
    assert "form.submit()" not in body

    # An explicit GET is the rerun; the panel then reflects that result.
    diagnostics["clustering"] = {
        **_hdbscan_recommendation_diagnostics(),
        "selected_parameters": {"min_cluster_size": 5, "min_samples": 8},
        "assigned_fraction": 0.375, "silhouette_score": 0.20,
    }
    rerun = client.get(_analysis_url(run_id, hdbscan_min_cluster_size=5,
                                     hdbscan_min_samples=8, clustering_method="hdbscan"))
    assert rerun.status_code == 200
    assert len(calls) == 2
    assert "min_cluster_size = 5 · min_samples = 8" in rerun.get_data(as_text=True)


def test_leading_terms_table_stays_compact_and_download_adds_overlap_symbols(
    service_module,
    service_client,
    synthetic_df,
    fake_success_result,
    monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    monkeypatch.setattr(
        service_module, "run_term_gene_pcoa_network", lambda **kwargs: fake_success_result
    )
    response = client.get(_analysis_url(run_id))
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    table_match = re.search(
        r'<table\b[^>]*id="leadingTermsTable"[^>]*>.*?</table>', body, re.S
    )
    assert table_match is not None
    table = table_match.group()
    expected_headers = [
        "Cluster", "Term", "FDR", "GeneCount", "Overlap",
        "TermCoverage%", "InputCoverage%", "InputDistance",
    ]
    assert re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S) == expected_headers
    assert "Cluster A" in table
    assert "ClusterDisplay" not in table
    assert "MergedTerms" not in table

    downloads_json = body.split("const downloads = ", 1)[1]
    downloads, _ = json.JSONDecoder().raw_decode(downloads_json)
    leading_download = next(
        item for item in downloads if item["filename"] == "leading_terms.tsv"
    )
    tsv_lines = base64.b64decode(leading_download["b64"]).decode("utf-8").splitlines()
    expected_download_headers = expected_headers.copy()
    expected_download_headers.insert(5, "OverlappedID_symbols")
    assert tsv_lines[0].split("\t") == expected_download_headers
    assert tsv_lines[1].split("\t")[0] == "Cluster A"

    empty_run_id = _cache_input(cache_dir, synthetic_df)
    monkeypatch.setattr(
        service_module,
        "run_term_gene_pcoa_network",
        lambda **kwargs: replace(fake_success_result, leading_terms=pd.DataFrame()),
    )
    empty_body = client.get(_analysis_url(empty_run_id)).get_data(as_text=True)
    empty_downloads, _ = json.JSONDecoder().raw_decode(
        empty_body.split("const downloads = ", 1)[1]
    )
    empty_leading = next(
        item for item in empty_downloads if item["filename"] == "leading_terms.tsv"
    )
    assert base64.b64decode(empty_leading["b64"]).decode("utf-8").splitlines() == [
        "\t".join(expected_download_headers)
    ]


def test_all_input_similarity_terms_download_includes_unassigned_and_input_equivalent(
    service_module, service_client, synthetic_df, fake_success_result, monkeypatch
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    records = []
    for label, kind, cluster, distance in (
        ("assigned:one", "Term", "Cluster A", 0.2),
        ("unknown:two", "Term", "Unassigned", 0.4),
        ("equivalent:three", "Input-equivalent", "Input-equivalent", 0.0),
        ("Input Geneset", "Input Geneset", "Unassigned", 0.0),
    ):
        record = fake_success_result.plot_data.iloc[0].to_dict()
        record.update(
            Label=label, Type=kind, ClusterDisplay=cluster,
            InputDistance=distance,
        )
        records.append(record)
    monkeypatch.setattr(
        service_module, "run_term_gene_pcoa_network",
        lambda **kwargs: replace(fake_success_result, plot_data=pd.DataFrame(records)),
    )
    response = client.get(_analysis_url(run_id))
    assert response.status_code == 200
    downloads, _ = json.JSONDecoder().raw_decode(
        response.get_data(as_text=True).split("const downloads = ", 1)[1]
    )
    item = next(item for item in downloads
                if item["filename"] == "input_similarity_terms.tsv")
    exported = pd.read_csv(io.BytesIO(base64.b64decode(item["b64"])), sep="\t")
    assert exported.columns.tolist() == [
        "Cluster", "Term", "FDR", "GeneCount", "Overlap",
        "OverlappedID_symbols", "TermCoverage%", "InputCoverage%",
        "InputDistance", "InputSimilarity",
    ]
    assert set(exported["Term"]) == {
        "assigned:one", "unknown:two", "equivalent:three",
    }
    assert dict(zip(exported["Term"], exported["Cluster"])) == {
        "assigned:one": "Cluster A",
        "unknown:two": "Unassigned",
        "equivalent:three": "Input-equivalent",
    }
    assert dict(zip(exported["Term"], exported["InputSimilarity"])) == pytest.approx({
        "assigned:one": 0.8,
        "unknown:two": 0.6,
        "equivalent:three": 1.0,
    })


def test_both_term_downloads_use_symbols_for_recomputed_overlap(
    service_module, service_client, synthetic_df, fake_success_result, monkeypatch
):
    client, cache_dir = service_client
    input_with_symbols = synthetic_df.copy()
    input_with_symbols["OverlappedID_symbols"] = input_with_symbols["OverlappedID"].fillna("").map(
        lambda value: ";".join("symbol-" + gene for gene in value.split(";") if gene)
    )
    run_id = _cache_input(cache_dir, input_with_symbols)
    state = SimpleNamespace(
        validated_input=input_with_symbols,
        resolved_columns={"overlap genes": "OverlappedID"},
    )
    plot_data = pd.concat(
        [
            fake_success_result.plot_data.assign(ActualOverlap=[{"I01", "I03"}]),
            fake_success_result.plot_data.assign(
                Label="equivalent", Type="Input-equivalent",
                ActualOverlap=[{"I01", "I02"}],
            ),
        ],
        ignore_index=True,
    )
    monkeypatch.setattr(
        service_module, "run_term_gene_pcoa_network",
        lambda **kwargs: replace(
            fake_success_result,
            plot_data=plot_data,
            artifacts={**fake_success_result.artifacts, "analysis_state": state},
        ),
    )
    body = client.get(_analysis_url(run_id)).get_data(as_text=True)
    downloads, _ = json.JSONDecoder().raw_decode(body.split("const downloads = ", 1)[1])
    for filename, expected in (
        ("leading_terms.tsv", {"term": "symbol-I01;symbol-I03"}),
        ("input_similarity_terms.tsv", {
            "term": "symbol-I01;symbol-I03",
            "equivalent": "symbol-I01;symbol-I02",
        }),
    ):
        item = next(item for item in downloads if item["filename"] == filename)
        exported = pd.read_csv(io.BytesIO(base64.b64decode(item["b64"])), sep="\t")
        assert dict(zip(exported["Term"], exported["OverlappedID_symbols"])) == expected
    table = re.search(r'<table\b[^>]*id="leadingTermsTable"[^>]*>.*?</table>', body, re.S).group()
    assert "OverlappedID_symbols" not in table


def test_unassigned_terms_follow_assigned_representatives_in_table_and_download(
    service_module, service_client, synthetic_df, fake_success_result, monkeypatch
):
    client, cache_dir = service_client
    plot_rows = []
    for label, kind, cluster, overlap, coverage in (
        ("assigned:one", "Term", "Cluster A", 3, 25.0),
        ("unassigned:lower", "Term", "Unassigned", 2, 20.0),
        ("unassigned:higher", "Term", "Unassigned", 4, 80.0),
        ("equivalent:three", "Input-equivalent", "Input-equivalent", 5, 100.0),
        ("Input Geneset", "Input Geneset", "Unassigned", 12, 100.0),
    ):
        row = fake_success_result.plot_data.iloc[0].to_dict()
        row.update(Label=label, Type=kind, ClusterDisplay=cluster, Overlap=overlap,
                   TermCoveragePercentage=coverage)
        plot_rows.append(row)
    plot_data = pd.DataFrame(plot_rows)

    def rows_for(leading_terms, overlap_percentile=70):
        run_id = _cache_input(cache_dir, synthetic_df)
        monkeypatch.setattr(
            service_module, "run_term_gene_pcoa_network",
            lambda **kwargs: replace(
                fake_success_result, plot_data=plot_data, leading_terms=leading_terms
            ),
        )
        body = client.get(_analysis_url(
            run_id, overlap_percentile=overlap_percentile
        )).get_data(as_text=True)
        table = re.search(
            r'<table\b[^>]*id="leadingTermsTable"[^>]*>.*?</table>', body, re.S
        ).group()
        displayed = [
            (cells[0], cells[1])
            for row in re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
            if (cells := re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S))
        ]
        downloads, _ = json.JSONDecoder().raw_decode(
            body.split("const downloads = ", 1)[1]
        )
        item = next(item for item in downloads if item["filename"] == "leading_terms.tsv")
        exported = pd.read_csv(io.BytesIO(base64.b64decode(item["b64"])), sep="\t")
        assert displayed == list(zip(exported["Cluster"], exported["Term"]))
        all_item = next(
            item for item in downloads if item["filename"] == "input_similarity_terms.tsv"
        )
        all_terms = pd.read_csv(io.BytesIO(base64.b64decode(all_item["b64"])), sep="\t")
        assert {"unassigned:lower", "unassigned:higher"} <= set(all_terms["Term"])
        return displayed

    assert rows_for(fake_success_result.leading_terms) == [
        ("Cluster A", "term"),
        ("Unassigned", "unassigned:higher"),
    ]
    assert rows_for(pd.DataFrame()) == [
        ("Unassigned", "unassigned:higher"),
    ]
    assert rows_for(fake_success_result.leading_terms, overlap_percentile=0) == [
        ("Cluster A", "term"),
        ("Unassigned", "unassigned:higher"),
        ("Unassigned", "unassigned:lower"),
    ]


def test_figure_only_rerun_reuses_cached_analytical_state(
    service_module,
    service_client,
    synthetic_df,
    fake_success_result,
    monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    cached_state = object()
    received_states = []

    def fake_core(**kwargs):
        received_states.append(kwargs.get("analysis_state"))
        artifacts = dict(fake_success_result.artifacts)
        artifacts["analysis_state"] = cached_state
        return replace(fake_success_result, artifacts=artifacts)

    monkeypatch.setattr(service_module, "run_term_gene_pcoa_network", fake_core)
    first = client.get(_analysis_url(run_id, network_edge_distance_threshold=0.9))
    second = client.get(_analysis_url(run_id, network_edge_distance_threshold=0.4))
    assert first.status_code == second.status_code == 200
    assert received_states == [None, cached_state]


def test_analytical_parameter_change_invalidates_cached_state(
    service_module,
    service_client,
    synthetic_df,
    fake_success_result,
    monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    cached_state = object()
    received_states = []

    def fake_core(**kwargs):
        received_states.append(kwargs.get("analysis_state"))
        artifacts = dict(fake_success_result.artifacts)
        artifacts["analysis_state"] = cached_state
        return replace(fake_success_result, artifacts=artifacts)

    monkeypatch.setattr(service_module, "run_term_gene_pcoa_network", fake_core)
    client.get(_analysis_url(run_id, term_distance_mode="jaccard"))
    client.get(_analysis_url(run_id, term_distance_mode="tversky"))
    assert received_states == [None, None]


def test_hdbscan_rerun_controls_restrict_grid_and_invalidate_cached_state(
    service_module,
    service_client,
    synthetic_df,
    fake_success_result,
    monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    cached_state = object()
    calls = []

    def fake_core(**kwargs):
        calls.append(kwargs)
        artifacts = dict(fake_success_result.artifacts)
        artifacts["analysis_state"] = cached_state
        return replace(fake_success_result, artifacts=artifacts)

    monkeypatch.setattr(service_module, "run_term_gene_pcoa_network", fake_core)
    assert client.get(_analysis_url(run_id)).status_code == 200
    assert calls[0]["hdbscan_min_cluster_sizes"] == service_module.HDBSCAN_MIN_CLUSTER_SIZES
    assert calls[0]["hdbscan_min_samples_values"] == service_module.HDBSCAN_MIN_SAMPLES_VALUES

    size_only = client.get(_analysis_url(run_id, hdbscan_min_cluster_size=7))
    assert size_only.status_code == 200
    assert calls[1]["hdbscan_min_cluster_sizes"] == (7,)
    assert calls[1]["hdbscan_min_samples_values"] == service_module.HDBSCAN_MIN_SAMPLES_VALUES
    assert calls[1]["analysis_state"] is None
    assert 'name="hdbscan_min_cluster_size" value="7"' in size_only.get_data(as_text=True)

    both = client.get(_analysis_url(run_id, hdbscan_min_cluster_size=7, hdbscan_min_samples=3))
    assert both.status_code == 200
    assert calls[2]["hdbscan_min_cluster_sizes"] == (7,)
    assert calls[2]["hdbscan_min_samples_values"] == (3,)
    assert calls[2]["analysis_state"] is None
    assert 'name="hdbscan_min_samples" value="3"' in both.get_data(as_text=True)

    assert client.get(_analysis_url(run_id, hdbscan_min_cluster_size=7, hdbscan_min_samples=3)).status_code == 200
    assert calls[3]["analysis_state"] is cached_state


def test_agglomerative_k_rerun_restricts_grid_and_invalidates_cached_state(
    service_module,
    service_client,
    synthetic_df,
    fake_success_result,
    monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    cached_state = object()
    calls = []

    def fake_core(**kwargs):
        calls.append(kwargs)
        artifacts = dict(fake_success_result.artifacts)
        artifacts["analysis_state"] = cached_state
        return replace(fake_success_result, artifacts=artifacts)

    monkeypatch.setattr(service_module, "run_term_gene_pcoa_network", fake_core)
    assert client.get(_analysis_url(run_id, clustering_method="agglo")).status_code == 200
    assert calls[0]["agglo_k_values"] == service_module.AGGLO_K_VALUES
    assert calls[0]["analysis_state"] is None

    custom = client.get(_analysis_url(run_id, clustering_method="agglo", agglomerative_k=4))
    assert custom.status_code == 200
    assert calls[1]["agglo_k_values"] == (4,)
    assert calls[1]["cluster_methods"] == ("agglo",)
    assert calls[1]["analysis_state"] is None
    assert 'name="agglomerative_k" value="4"' in custom.get_data(as_text=True)

    assert client.get(_analysis_url(run_id, clustering_method="agglo", agglomerative_k=4)).status_code == 200
    assert calls[2]["analysis_state"] is cached_state

    assert client.get(_analysis_url(run_id, clustering_method="agglo")).status_code == 200
    assert calls[3]["agglo_k_values"] == service_module.AGGLO_K_VALUES
    assert calls[3]["analysis_state"] is cached_state


def test_downloadable_plotly_html_uses_configured_offline_mode(
    service_module,
    service_client,
    synthetic_df,
    fake_success_result,
    monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df)
    monkeypatch.setattr(service_module, "DOWNLOAD_PLOTLYJS", True)
    monkeypatch.setattr(
        service_module,
        "run_term_gene_pcoa_network",
        lambda **kwargs: fake_success_result,
    )
    calls = []
    real_to_html = type(fake_success_result.scatter).to_html

    def spy_to_html(self, *args, **kwargs):
        calls.append(
            (kwargs.get("full_html", True), kwargs.get("include_plotlyjs", True))
        )
        return real_to_html(self, *args, **kwargs)

    monkeypatch.setattr(type(fake_success_result.scatter), "to_html", spy_to_html)
    response = client.get(_analysis_url(run_id))
    assert response.status_code == 200
    downloadable_calls = [include for full, include in calls if full]
    assert downloadable_calls
    assert all(include is True for include in downloadable_calls)


def test_same_origin_is_default(service_client):
    client, _ = service_client
    response = client.get("/pcoa_network_page", headers={"Origin": "https://evil.invalid"})
    assert response.status_code == 200
    assert "Access-Control-Allow-Origin" not in response.headers


def test_artifact_reader_rejects_path_outside_request_directory(
    service_module, tmp_path
):
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    outside = tmp_path / "secret.tsv"
    outside.write_text("secret", encoding="utf-8")
    with pytest.raises(ValueError, match="escaped its request work directory"):
        service_module._artifact_bytes(outside, str(work_dir))


def test_service_term_limit_rejected_before_distance_allocation(
    service_module,
    service_client,
    synthetic_df,
    monkeypatch,
):
    client, cache_dir = service_client
    run_id = _cache_input(cache_dir, synthetic_df.head(5))
    allocated = False

    def forbidden_allocation(*args, **kwargs):
        nonlocal allocated
        allocated = True
        raise AssertionError("distance matrix should not be allocated")

    monkeypatch.setattr(service_module, "MAX_TERMS", 4)
    monkeypatch.setattr(core, "calculate_distances", forbidden_allocation)
    response = client.get(_analysis_url(run_id))
    assert response.status_code == 200
    assert b"configured maximum is 4" in response.data
    assert allocated is False
