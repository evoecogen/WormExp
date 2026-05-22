# pcoa_service.py

import os
import tempfile
import logging
import base64
import json
import uuid
import time
import shutil

os.environ.setdefault("MPLBACKEND", "Agg")

import pandas as pd
from flask import Flask, request, Response, Request, redirect, url_for
from flask_cors import CORS

from pcoa_core import run_term_gene_pcoa_network


app = Flask(__name__)
CORS(app, supports_credentials=True)

CACHE_DIR = os.path.join(tempfile.gettempdir(), "wormexp_pcoa_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

CACHE_TTL_SECONDS = 0.3 * 60 * 60  # keep uploaded files for 25 minutes
# Increase allowed upload size
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024   # 500MB


# ----------------------------------------------------
#  Custom Request class to increase max_form_parts
# ----------------------------------------------------
class CustomRequest(Request):
    max_form_parts = 50000  # support huge TSV uploads


app.request_class = CustomRequest

# Logging
app.logger.setLevel(logging.INFO)
app.logger.info("PCoA service initialized.")
app.logger.info(f"MAX_CONTENT_LENGTH = {app.config['MAX_CONTENT_LENGTH']}")
app.logger.info(f"max_form_parts = {CustomRequest.max_form_parts}")


def _b64_utf8(s: str) -> str:
    """Base64 encode a UTF-8 string -> ASCII base64 string."""
    return base64.b64encode(s.encode("utf-8")).decode("ascii")

def _b64_file(path: str) -> str:
    """Base64 encode a binary file -> ASCII base64 string."""
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def _guess_suffix(filename: str) -> str:
    """
    Preserve extension so pcoa_core.py loader can correctly detect .gz/.xlsx/.xls etc.
    """
    fn = (filename or "").lower().strip()
    if fn.endswith(".tsv.gz") or fn.endswith(".txt.gz") or fn.endswith(".csv.gz") or fn.endswith(".gz"):
        return ".tsv.gz"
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

def _cleanup_old_cached_inputs():
    """Remove old cached upload files."""
    now = time.time()
    try:
        for name in os.listdir(CACHE_DIR):
            path = os.path.join(CACHE_DIR, name)
            if os.path.isfile(path) and now - os.path.getmtime(path) > CACHE_TTL_SECONDS:
                os.remove(path)
    except Exception as e:
        app.logger.warning(f"Could not clean PCoA cache: {e}")


def _safe_float(name, default, min_value=None, max_value=None):
    raw = request.args.get(name, default)
    try:
        raw = str(raw).replace(",", ".")
        val = float(raw)
    except Exception:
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


def _safe_choice(name, default, allowed):
    val = str(request.args.get(name, default)).strip().lower()
    allowed = set(allowed)
    return val if val in allowed else default


def _get_pcoa_params():
    """Read user-adjustable PCoA/network parameters from GET query string."""
    return {
        "overlap_percentile": _safe_float("overlap_percentile", 70, 0, 100),
        "min_overlap_percentage": _safe_float("min_overlap_percentage", 5.0, 0, 100),

        "term_distance_mode": _safe_choice(
            "term_distance_mode",
            "jaccard",
            {"jaccard", "tversky", "weighted", "weighted_jaccard", "jaccard_weighted"},
        ),
        "input_distance_mode": _safe_choice(
            "input_distance_mode",
            "jaccard",
            {"jaccard", "tversky", "weighted", "weighted_jaccard", "jaccard_weighted"},
        ),

        "cluster_heatmap_top_n": _safe_int("cluster_heatmap_top_n", 30, 2, 200),

        "network_frac_per_cluster": _safe_float("network_frac_per_cluster", 0.50, 0.01, 1.0),
        "network_min_per_cluster": _safe_int("network_min_per_cluster", 2, 1, 100),
        "network_max_per_cluster": _safe_int("network_max_per_cluster", 50, 1, 300),
        "network_edge_distance_threshold": _safe_float("network_edge_distance_threshold", 0.90, 0.0, 1.0),
    }


# ====================================================
#                ROUTE: /pcoa_network_page
# ====================================================
@app.route("/pcoa", methods=["GET", "POST"])
@app.route("/pcoa_network_page", methods=["GET", "POST"])
def pcoa_network_page():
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
            return "<div style='color:red'>No file uploaded (field: excel_file).</div>", 400

        suffix = _guess_suffix(uploaded.filename)
        run_id = uuid.uuid4().hex
        cached_input_path = os.path.join(CACHE_DIR, run_id + suffix)

        uploaded.save(cached_input_path)
        app.logger.info(f"Cached PCoA input at {cached_input_path}")

        return redirect(url_for(
            "pcoa_network_page",
            run_id=run_id,
            overlap_percentile=70,
            min_overlap_percentage=5.0,
            term_distance_mode="jaccard",
            input_distance_mode="jaccard",
            cluster_heatmap_top_n=30,
            network_frac_per_cluster=0.50,
            network_min_per_cluster=2,
            network_max_per_cluster=50,
            network_edge_distance_threshold=0.90,
        ))

    # ----------------------------------------------------
    # GET without run_id = show upload page
    # ----------------------------------------------------
    run_id = request.args.get("run_id", "").strip()

    if not run_id:
        return """
        <!doctype html>
        <html>
        <head>
          <meta charset="utf-8" />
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
                <form method="POST" enctype="multipart/form-data">
                  <div class="mb-3">
                    <label class="form-label">WormExp result file</label>
                    <input class="form-control" type="file" name="excel_file" required>
                    <div class="form-text">Supports TSV, TXT, CSV, XLS, XLSX, and gzipped text files.</div>
                  </div>
                  <button class="btn btn-primary" type="submit">Run PCoA</button>
                </form>
              </div>
            </div>
          </div>
        </body>
        </html>
        """, 200

    # ----------------------------------------------------
    # GET with run_id = rerun analysis using cached file
    # ----------------------------------------------------
    matching_files = [
        os.path.join(CACHE_DIR, x)
        for x in os.listdir(CACHE_DIR)
        if x.startswith(run_id)
    ]

    if not matching_files:
        return (
            "<div style='color:red'>This PCoA run has expired or the cached input file was not found. "
            "Please upload the WormExp result file again.</div>"
        ), 404

    upload_path = matching_files[0]
    params = _get_pcoa_params()

    work_dir = tempfile.mkdtemp(prefix="pcoa_outputs_")
    heatmap_prefix = os.path.join(work_dir, "largest_cluster_overlap")

    try:
        size_bytes = os.path.getsize(upload_path)
        app.logger.info(f"Saved upload to {upload_path} ({size_bytes} bytes)")

        # Run PCoA pipeline
        fig_scatter, fig_network, fig_input_distance, plot_df, leading_df, error_msg = run_term_gene_pcoa_network(
            excel_file=upload_path,
            sheet_name=0,
            overlapped_col="OverlappedID",
            unique_input_col="uniqueIDofInput",
            unique_term_col="uniqueIDofCuratedset",
            term_col="Term",
            fdr_col="FDR",

            # Filtering
            max_fdr=0.05,
            max_input_distance=0.99,
            use_input_distance=True,
            max_genes_cap=30000,

            overlap_percentile=params["overlap_percentile"],
            min_overlap_percentage=params["min_overlap_percentage"],
            max_fdr_combined=0.05,
            use_dynamic_filter=True,
            use_combined_filter=True,
            use_post_clustering_filter=True,
            use_overlap_count_filter=True,

            # Distance settings
            term_distance_mode=params["term_distance_mode"],
            input_distance_mode=params["input_distance_mode"],
            weighting="tfidf",
            tversky_alpha=0.7,
            tversky_beta=0.3,

            # Clustering
            cluster_methods=("hdbscan", "agglo"),
            agglo_k_values=(2, 3, 4),
            hdbscan_min_cluster_size=5,
            hdbscan_min_samples=None,
            force_cluster_method="hdbscan",

            # Do not save standalone Plotly/debug files from Flask
            save_html_scatter=None,
            save_html_network=None,
            save_html_input_distance=None,
            save_svg_network=None,
            save_clustering_debug_tsv=None,
            save_nearest_input_tsv=None,
            save_leading_terms_tsv=None,

            # Heatmap output: PNG for display, SVG for download
            save_cluster_overlap_heatmap=heatmap_prefix,
            cluster_heatmap_mode="largest",
            cluster_heatmap_gene_set_col="TermGenes",
            cluster_heatmap_top_n=params["cluster_heatmap_top_n"],
            cluster_heatmap_width=2400,
            cluster_heatmap_height=2400,


            network_frac_per_cluster=params["network_frac_per_cluster"],
            network_min_per_cluster=params["network_min_per_cluster"],
            network_max_per_cluster=params["network_max_per_cluster"],
            network_edge_distance_threshold=params["network_edge_distance_threshold"],

            label_top_n_nearest=5,
            giant_cluster_penalty=0.10,
        )

    finally:
        # Do not delete upload_path here.
        # It is the cached uploaded file needed for GET reruns.
        pass
    
        # ----------------------------------------------------
    #  Largest cluster heatmap: PNG display + SVG download
    # ----------------------------------------------------
    heatmap_png = heatmap_prefix + ".png"
    heatmap_svg = heatmap_prefix + ".svg"

    if os.path.exists(heatmap_png):
        heatmap_png_b64 = _b64_file(heatmap_png)
        heatmap_html = f"""
        <img
          src="data:image/png;base64,{heatmap_png_b64}"
          class="img-fluid"
          alt="Largest cluster overlap heatmap"
          style="width:100%; height:auto;"
        />
        """
    else:
        heatmap_png_b64 = ""
        heatmap_html = (
            "<div style='color:#666;font-style:italic'>"
            "No largest cluster heatmap was generated. "
            "This can happen if no assigned cluster has at least two terms."
            "</div>"
        )

    if os.path.exists(heatmap_svg):
        heatmap_svg_b64 = _b64_file(heatmap_svg)
    else:
        heatmap_svg_b64 = ""

    # Now that PNG/SVG are embedded in memory, remove temporary output folder
    try:
        if os.path.exists(work_dir):
            shutil.rmtree(work_dir)
    except Exception as e:
        app.logger.warning(f"Could not remove temporary PCoA output directory: {e}")

    # ----------------------------------------------------
    #  Leading terms HTML + TSV
    # ----------------------------------------------------
    if leading_df is not None and not leading_df.empty:
        leading_sorted = leading_df.sort_values(
            ["Cluster", "Overlap", "FDR"], ascending=[True, False, True]
        )
        leading_table_html = leading_sorted.to_html(
            index=False,
            escape=True,
            classes="table table-striped table-sm align-middle mb-0",
            border=0,
            table_id="leadingTermsTable"
        )
        leading_terms_tsv = leading_sorted.to_csv(sep="\t", index=False)
    else:
        leading_table_html = (
            "<div style='font-style:italic;color:#666'>No leading terms available.</div>"
        )
        leading_terms_tsv = "Cluster\tTerm\tFDR\tGeneCount\tOverlap\tOverlapPercentage\tInputDistance\n"

    # ----------------------------------------------------
    #  Inline plot HTML (include plotlyjs ONCE)
    # ----------------------------------------------------
    if fig_scatter:
        scatter_html = fig_scatter.to_html(full_html=False, include_plotlyjs="cdn")
    else:
        scatter_html = "<div style='color:#666;font-style:italic'>No scatter plot.</div>"

    if fig_network:
        network_html = fig_network.to_html(full_html=False, include_plotlyjs=False)
    else:
        network_html = "<div style='color:#666;font-style:italic'>No network plot.</div>"

    error_section = f"<div class='alert alert-danger'>{error_msg}</div>" if error_msg else ""

    # ----------------------------------------------------
    #  Standalone downloadable artifacts
    #  NOTE: using include_plotlyjs='cdn' keeps files small, but needs internet to open.
    #        If you want fully offline HTML, change to include_plotlyjs=True (bigger).
    # ----------------------------------------------------
    if fig_scatter:
        scatter_file_html = fig_scatter.to_html(full_html=True, include_plotlyjs="cdn")
    else:
        scatter_file_html = "<html><body><h3>No scatter plot available</h3></body></html>"

    if fig_network:
        network_file_html = fig_network.to_html(full_html=True, include_plotlyjs="cdn")
    else:
        network_file_html = "<html><body><h3>No network plot available</h3></body></html>"
    if fig_input_distance:
        input_distance_html = fig_input_distance.to_html(
            full_html=False,
            include_plotlyjs=False
        )
    else:
        input_distance_html = (
            "<div style='color:#666;font-style:italic'>"
            "No input-similarity plot.</div>"
        )
    if fig_input_distance:
        input_distance_file_html = fig_input_distance.to_html(
            full_html=True,
            include_plotlyjs="cdn"
        )
    else:
        input_distance_file_html = (
            "<html><body><h3>No input-similarity plot available</h3></body></html>"
        )

    scatter_b64_js = json.dumps(_b64_utf8(scatter_file_html))
    network_b64_js = json.dumps(_b64_utf8(network_file_html))
    terms_b64_js = json.dumps(_b64_utf8(leading_terms_tsv))
    input_distance_b64_js = json.dumps(_b64_utf8(input_distance_file_html))
    heatmap_svg_b64_js = json.dumps(heatmap_svg_b64)

    # ----------------------------------------------------
    #  Add the parameter form to the results page
    # ----------------------------------------------------
    rerun_action_url = "http://127.0.0.1:5000/pcoa_network_page"

    controls_html = f"""
    <form method="GET" action="{rerun_action_url}" class="row g-2 align-items-end">
      <input type="hidden" name="run_id" value="{run_id}">

      <div class="col-md-2">
        <label class="form-label small">Overlap percentile</label>
        <input class="form-control form-control-sm" type="number" step="1" min="0" max="100"
               name="overlap_percentile" value="{params['overlap_percentile']}">
      </div>

      <div class="col-md-2">
        <label class="form-label small">Min overlap %</label>
        <input class="form-control form-control-sm" type="number" step="0.1" min="0" max="100"
               name="min_overlap_percentage" value="{params['min_overlap_percentage']}">
      </div>

      <div class="col-md-2">
        <label class="form-label small">Term distance</label>
        <select class="form-select form-select-sm" name="term_distance_mode">
          <option value="jaccard" {"selected" if params["term_distance_mode"] == "jaccard" else ""}>jaccard</option>
          <option value="tversky" {"selected" if params["term_distance_mode"] == "tversky" else ""}>tversky</option>
          <option value="weighted" {"selected" if params["term_distance_mode"] == "weighted" else ""}>weighted</option>
        </select>
      </div>

      <div class="col-md-2">
        <label class="form-label small">Input distance</label>
        <select class="form-select form-select-sm" name="input_distance_mode">
          <option value="jaccard" {"selected" if params["input_distance_mode"] == "jaccard" else ""}>jaccard</option>
          <option value="tversky" {"selected" if params["input_distance_mode"] == "tversky" else ""}>tversky</option>
          <option value="weighted" {"selected" if params["input_distance_mode"] == "weighted" else ""}>weighted</option>
        </select>
      </div>

      <div class="col-md-2">
        <label class="form-label small">Heatmap top N</label>
        <input class="form-control form-control-sm" type="number" min="2" max="200"
               name="cluster_heatmap_top_n" value="{params['cluster_heatmap_top_n']}">
      </div>

      <div class="col-md-2">
        <label class="form-label small">Network frac/cluster</label>
        <input class="form-control form-control-sm" type="number" step="0.05" min="0.01" max="1"
               name="network_frac_per_cluster" value="{params['network_frac_per_cluster']}">
      </div>

      <div class="col-md-2">
        <label class="form-label small">Network min/cluster</label>
        <input class="form-control form-control-sm" type="number" min="1" max="100"
               name="network_min_per_cluster" value="{params['network_min_per_cluster']}">
      </div>

      <div class="col-md-2">
        <label class="form-label small">Network max/cluster</label>
        <input class="form-control form-control-sm" type="number" min="1" max="300"
               name="network_max_per_cluster" value="{params['network_max_per_cluster']}">
      </div>

      <div class="col-md-2">
        <label class="form-label small">Network edge cutoff</label>
        <input class="form-control form-control-sm" type="number" step="0.01" min="0" max="1"
               name="network_edge_distance_threshold" value="{params['network_edge_distance_threshold']}">
      </div>

      <div class="col-md-2">
        <button class="btn btn-warning btn-sm w-100" type="submit">
          Rerun clustering
        </button>
      </div>
    </form>
    """

    # ----------------------------------------------------
    #  Results page HTML with 3 download buttons
    # ----------------------------------------------------
    html = f"""
    <!doctype html>
    <html lang="en">
      <head>
        <meta charset="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <title>PCoA Results</title>

        <!-- Bootstrap CSS (CDN). If you need offline/intranet-only, serve locally. -->
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/css/bootstrap.min.css" rel="stylesheet">

        <style>
          /* Keep plotly responsive inside cards */
          .plot-container, .js-plotly-plot {{
            width: 100% !important;
          }}
          .card-title {{
            margin-bottom: 0;
          }}
          /* Make table header sticky inside scroll container */
          .table-sticky thead th {{
            position: sticky;
            top: 0;
            background: var(--bs-body-bg);
            z-index: 1;
          }}
        </style>
        <style>
          /* --- Leading terms table alignment fix --- */
          #leadingTermsTable {{ width: 100%; }}

          #leadingTermsTable thead th {{
            text-align: left !important;
            white-space: nowrap;
            vertical-align: middle;
          }}

          /* Term column (2nd column) */
          #leadingTermsTable th:nth-child(2),
          #leadingTermsTable td:nth-child(2) {{
            text-align: left !important;
            white-space: normal;
            word-break: break-word;
          }}

          /* Numeric columns: from FDR onward (3rd column and later) */
          #leadingTermsTable td:nth-child(n+3),
          #leadingTermsTable th:nth-child(n+3) {{
            text-align: right !important;
            font-variant-numeric: tabular-nums;
          }}
        </style>
      </head>

      <body class="bg-light">
        <div class="container-xl py-4">

          
          <div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-3">
             <div>
               <h1 class="h4 mb-0">PCoA Results</h1>
               <div class="text-muted small">Scatter, input similarity, network, heatmap and leading terms</div>
             </div>
          </div>

          {error_section}
          <div class="card shadow-sm mb-3">
            <div class="card-header bg-white">
              <h2 class="h6 card-title mb-0">Rerun PCoA / clustering with new parameters</h2>
            </div>
            <div class="card-body">
              {controls_html}
              <div class="text-muted small mt-2">
              </div>
            </div>
          </div>

          <div class="row g-3">
            <div class="col-12">
              <div class="card shadow-sm">
                <div class="card-header bg-white d-flex align-items-center justify-content-between gap-2">
                  <h2 class="h6 card-title mb-0">Scatter plot</h2>
                  <button class="btn btn-primary btn-sm" id="downloadScatter">
                    Download scatter (HTML)
                  </button>
                </div>
                <div class="card-body">
                  {scatter_html}
                </div>
              </div>
            </div>

            <div class="col-12">
              <div class="card shadow-sm">
                <div class="card-header bg-white d-flex align-items-center justify-content-between gap-2">
                  <h2 class="h6 card-title mb-0">Input similarity plot</h2>
                  <button class="btn btn-outline-success btn-sm" id="downloadInputDistance">
                    Download input similarity (HTML)
                  </button>
                </div>
                <div class="card-body">
                  {input_distance_html}
                </div>
              </div>
            </div>
            <div class="col-12">
              <div class="card shadow-sm">
                <div class="card-header bg-white d-flex align-items-center justify-content-between gap-2">
                  <h2 class="h6 card-title mb-0">Network plot</h2>
                  <button class="btn btn-outline-primary btn-sm" id="downloadNetwork">
                    Download network (HTML)
                  </button>
                </div>
                <div class="card-body">
                  {network_html}
                </div>
              </div>
            </div>
            <div class="col-12">
              <div class="card shadow-sm">
                <div class="card-header bg-white d-flex align-items-center justify-content-between gap-2">
                  <h2 class="h6 card-title mb-0">Largest cluster overlap heatmap</h2>
                  <button class="btn btn-outline-dark btn-sm" id="downloadHeatmapSvg">
                    Download heatmap (SVG)
                  </button>
                </div>
                <div class="card-body">
                  {heatmap_html}
                </div>
              </div>
            </div>

            <div class="col-12">
              <div class="card shadow-sm">
                <div class="card-header bg-white d-flex align-items-center justify-content-between gap-2">
                  <h2 class="h6 card-title mb-0">Leading terms</h2>
                  <button class="btn btn-success btn-sm" id="downloadTerms">
                    Download leading terms (TSV)
                  </button>
                </div>
                <div class="card-body">
                  <div class="table-responsive table-sticky" style="max-height: 60vh;">
                    {leading_table_html}
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div class="text-muted small mt-3">
          </div>

        </div>

        <!-- Bootstrap JS (optional; only needed if you add components that require JS) -->
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/js/bootstrap.bundle.min.js"></script>

        <script>
        (function() {{
          const SCATTER_B64 = {scatter_b64_js};
          const NETWORK_B64 = {network_b64_js};
          const TERMS_B64   = {terms_b64_js};
          const INPUT_DISTANCE_B64 = {input_distance_b64_js};
          const HEATMAP_SVG_B64 = {heatmap_svg_b64_js};

          function b64ToUint8(b64) {{
            const bin = atob(b64);
            const bytes = new Uint8Array(bin.length);
            for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
            return bytes;
          }}

          function downloadB64(b64, filename, mime) {{
            const bytes = b64ToUint8(b64);
            const blob = new Blob([bytes], {{ type: mime }});
            const url = URL.createObjectURL(blob);

            const a = document.createElement("a");
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();

            setTimeout(() => URL.revokeObjectURL(url), 1000);
          }}

          document.getElementById("downloadScatter").addEventListener("click", function() {{
            downloadB64(SCATTER_B64, "pcoa_scatter.html", "text/html;charset=utf-8");
          }});

          document.getElementById("downloadNetwork").addEventListener("click", function() {{
            downloadB64(NETWORK_B64, "pcoa_network.html", "text/html;charset=utf-8");
          }});

          document.getElementById("downloadTerms").addEventListener("click", function() {{
            downloadB64(TERMS_B64, "leading_terms.tsv", "text/tab-separated-values;charset=utf-8");
          }});

          document.getElementById("downloadInputDistance").addEventListener("click", function() {{
            downloadB64(
              INPUT_DISTANCE_B64,
              "pcoa_input_similarity.html",
              "text/html;charset=utf-8"
            );
          }});
          document.getElementById("downloadHeatmapSvg").addEventListener("click", function() {{
          if (!HEATMAP_SVG_B64) {{
            alert("No SVG heatmap was generated for this result.");
            return;
          }}

          downloadB64(
            HEATMAP_SVG_B64,
            "largest_cluster_overlap_heatmap.svg",
            "image/svg+xml;charset=utf-8"
          );
        }});
        }})();
        </script>
      </body>
    </html>
    """    
    return Response(html, mimetype="text/html")


# ====================================================
#                MAIN ENTRY
# ====================================================
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)