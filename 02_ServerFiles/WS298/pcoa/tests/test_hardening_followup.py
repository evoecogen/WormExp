from __future__ import annotations

import importlib.util
import io
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from pathlib import Path

import matplotlib.figure
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import adjusted_rand_score

import pcoa_core as core


def test_shuffled_rows_preserve_tversky_partition_and_pcoa_pairwise_distances(
    tmp_path, synthetic_df, lightweight_analysis_kwargs
):
    kwargs = dict(lightweight_analysis_kwargs, term_distance_mode="tversky")
    first_path, shuffled_path = tmp_path / "first.tsv", tmp_path / "shuffled.tsv"
    synthetic_df.to_csv(first_path, sep="\t", index=False)
    synthetic_df.sample(frac=1, random_state=14).to_csv(shuffled_path, sep="\t", index=False)
    first = core.run_term_gene_pcoa_network(first_path, **kwargs)
    shuffled = core.run_term_gene_pcoa_network(shuffled_path, **kwargs)
    assert first.error is None and shuffled.error is None
    left, right = first.artifacts["analysis_state"], shuffled.artifacts["analysis_state"]
    assert left.terms.Term.tolist() == right.terms.Term.tolist()
    assert np.allclose(left.term_distance_matrix, right.term_distance_matrix)
    assert adjusted_rand_score(left.cluster_labels, right.cluster_labels) == 1
    from scipy.spatial.distance import pdist
    assert np.allclose(pdist(left.coordinates), pdist(right.coordinates))


def test_modal_tie_is_independent_of_row_order():
    frame = pd.DataFrame({"Term": ["a", "b"], "InputGenes": [{"z"}, {"a"}], "UniqueGenes": [set(), set()]})
    forward, _ = core.validate_and_reconstruct_input(frame)
    reverse, _ = core.validate_and_reconstruct_input(frame.iloc[::-1])
    assert forward == reverse == {"a"}


def test_replacing_input_file_invalidates_analytical_cache(tmp_path, synthetic_df, lightweight_analysis_kwargs, monkeypatch):
    path = tmp_path / "input.tsv"
    synthetic_df.to_csv(path, sep="\t", index=False)
    first = core.run_term_gene_pcoa_network(path, **lightweight_analysis_kwargs)
    assert first.error is None
    changed = synthetic_df.copy()
    changed["FDR"] = pd.to_numeric(changed["FDR"], errors="coerce") / 2
    changed.to_csv(path, sep="\t", index=False)
    loader = core.load_and_validate_input
    loaded = []
    def observe(*args, **kwargs):
        loaded.append(True)
        return loader(*args, **kwargs)
    monkeypatch.setattr(core, "load_and_validate_input", observe)
    second = core.run_term_gene_pcoa_network(path, analysis_state=first.artifacts["analysis_state"], **lightweight_analysis_kwargs)
    assert second.error is None and loaded
    assert core.CACHE_REUSE_WARNING not in second.warnings


def test_heatmap_failure_releases_matplotlib_figure(monkeypatch, tmp_path):
    frame = pd.DataFrame({"Term": ["a", "b"], "FDR": [0.01, 0.02], "Cluster": [0, 0],
                          "ClusterDisplay": ["Cluster A", "Cluster A"], "TermGenes": [{"a", "b"}, {"b", "c"}]})
    previous = set(plt.get_fignums())
    def fail_save(*args, **kwargs):
        raise OSError("forced save failure")
    monkeypatch.setattr(matplotlib.figure.Figure, "savefig", fail_save)
    with pytest.raises(OSError, match="forced save failure"):
        core.save_selected_cluster_overlap_heatmap(frame, "Term", "FDR", out_prefix=str(tmp_path / "heatmap"), width=480, height=480)
    assert set(plt.get_fignums()) == previous


def test_fraction_control_accepts_arbitrary_decimals(service_module, service_client, fake_success_result, monkeypatch, synthetic_df):
    client, _ = service_client
    monkeypatch.setattr(service_module, "run_term_gene_pcoa_network", lambda **kwargs: fake_success_result)
    response = client.post("/pcoa_network_page", data={"excel_file": (io.BytesIO(synthetic_df.to_csv(sep="\t", index=False).encode()), "input.tsv")}, content_type="multipart/form-data")
    location = urlsplit(response.headers["Location"])
    query = dict(parse_qsl(location.query))
    query["network_frac_per_cluster"] = "0.333"
    page = client.get(urlunsplit(location._replace(query=urlencode(query)))).get_data(as_text=True)
    control = re.search(r'<input[^>]*name="network_frac_per_cluster"[^>]*>', page).group()
    assert 'step="any"' in control and 'value="0.333"' in control


def test_network_retains_all_threshold_qualified_zero_similarity_edges(tmp_path, lightweight_analysis_kwargs):
    frame = pd.DataFrame({"Term": ["a", "b", "c"], "FDR": [0.01]*3,
                          "OverlappedID": ["q1", "q2", "q3"],
                          "uniqueIDofInput": ["q2;q3", "q1;q3", "q1;q2"],
                          "uniqueIDofCuratedset": ["x", "y", "z"]})
    path = tmp_path / "disjoint.tsv"; frame.to_csv(path, sep="\t", index=False)
    kwargs = dict(lightweight_analysis_kwargs, network_edge_distance_threshold=1.0)
    result = core.run_term_gene_pcoa_network(path, **kwargs)
    assert result.error is None
    network = result.diagnostics["network"]
    assert network["candidate_edge_count"] == network["rendered_edge_count"] == 3


def test_backend_download_is_accepted_by_real_pcoa_pipeline():
    path = Path(__file__).resolve().parents[2] / "build" / "backend_results.tsv"
    if not path.exists():
        pytest.skip("Run build.ps1 -Test to generate the Java HTTP download fixture")
    frame, columns = core.load_and_validate_input(path)
    genes = core.construct_gene_sets(frame, columns)
    query, validation = core.validate_and_reconstruct_input(genes)
    assert len(query) == 150 and validation["n_unique_reconstructed_inputs"] == 1
    assert genes.TermGenes.apply(len).tolist() == frame.PopHit.astype(int).tolist()
    result = core.run_term_gene_pcoa_network(path, max_fdr=1.0, use_dynamic_filter=False,
                                            use_combined_filter=False, use_overlap_count_filter=False,
                                            use_post_clustering_filter=False)
    assert result.error is None, result.error


def test_annotation_preparation_requires_declared_matching_release(tmp_path):
    import gzip
    script = Path(__file__).resolve().parents[2] / "tools" / "prepare_annotation.py"
    spec = importlib.util.spec_from_file_location("prepare_annotation", script)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    source = tmp_path / "genes.gtf.gz"
    with gzip.open(source, "wt") as handle:
        handle.write('#!genebuild-version WS298\nI\tWormBase\tgene\t1\t10\t.\t+\t.\tgene_id "WBGene00000001"; gene_biotype "ncRNA";\n')
    output = tmp_path / "biotypes.tsv"
    metadata = module.prepare(source, output, "WS298", "https://example.test/WS298.gtf.gz")
    assert metadata["biotype_counts"] == {"ncRNA": 1}
    assert pd.read_csv(output, sep="\t").iloc[0].Biotype == "ncRNA"
    with pytest.raises(ValueError, match="declares WS298"):
        module.prepare(source, output, "WS299", "https://example.test/WS299.gtf.gz")


def test_real_universe_artifacts_sum_to_32813():
    root = Path(__file__).resolve().parents[2] / "webapp" / "WEB-INF" / "data"
    members = pd.read_csv(root / "gene_universe_members.tsv", sep="\t")
    summary = pd.read_csv(root / "gene_universe_summary.tsv", sep="\t")
    assert len(members) == members.GeneID.nunique() == summary.Count.sum() == 32813
    assert members.SourceAnnotationRelease.eq("WS298").all()
    assert summary.loc[summary.Biotype.eq("Unclassified"), "Count"].iloc[0] == 19
    assert summary.loc[summary.Biotype.eq("protein_coding"), "Count"].iloc[0] == 19918
