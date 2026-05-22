<%@ page language="java" import="java.util.*" pageEncoding="UTF-8"%>
<%@ page import="com.dem.test.ResultTable" %>
<%@ taglib uri="/WEB-INF/struts-html.tld" prefix="html" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>

<%
    // Prepare parameters
    LinkedHashMap<String, ResultTable> sessionRtc =
        (LinkedHashMap<String, ResultTable>) request.getSession().getAttribute("ResultsTable");

    int sessionCutcount = 2, topcount = 10;
    double sessionPcut = 0.1, sessionFdr = sessionPcut, sessionPval = 2.0, sessionBenj = 2.0;
    String thres = "fdr";

    try {
        if (request.getParameter("pcut") != null) sessionPcut = Double.parseDouble(request.getParameter("pcut"));
        sessionFdr = sessionPcut;
        if (request.getParameter("count") != null) sessionCutcount = Integer.parseInt(request.getParameter("count"));
        if (request.getParameter("top") != null) topcount = Integer.parseInt(request.getParameter("top"));
        if (request.getParameter("threshold") != null) thres = request.getParameter("threshold");

        if (thres.equals("bonferroni")) {
            sessionFdr = sessionPval = 2.0;
            sessionBenj = sessionPcut;
        }
        if (thres.equals("pvalue")) {
            sessionFdr = sessionBenj = 2.0;
            sessionPval = sessionPcut;
        }
    } catch (NumberFormatException e) {
        out.println("<div class='alert alert-danger'>Invalid parameter format, using defaults</div>");
    }

    // Store in request scope for access throughout
    request.setAttribute("rtc", sessionRtc);
    request.setAttribute("cutcount", sessionCutcount);
    request.setAttribute("topcount", topcount);
    request.setAttribute("pcut", sessionPcut);
    request.setAttribute("threshold", thres);
    request.setAttribute("fdr", sessionFdr);
    request.setAttribute("pval", sessionPval);
    request.setAttribute("benj", sessionBenj);
%>

<div class="container-md px-0 mx-auto" style="max-width: 83.33333%;">
  <div class="card shadow-sm mb-4">
    <div class="card-header bg-light">
      <h2 class="h5 mb-0">Results Table</h2>
    </div>
    <div class="card-body">

      <!-- Refresh form -->
      <form id="headerform" action="ResTable.do" method="get" class="mb-4">
        <div class="row g-3 align-items-center">
          <div class="col-auto">
            <label class="col-form-label">Thresholds:</label>
          </div>

          <div class="col-auto">
            <label class="col-form-label">Count</label>
          </div>
          <div class="col-auto">
            <input type="number" class="form-control form-control-sm" name="count" value="${cutcount}" min="1">
          </div>

          <div class="col-auto">
            <label class="col-form-label">Probability</label>
          </div>
          <div class="col-auto">
            <select name="threshold" class="form-select form-select-sm">
              <option value="fdr" <c:if test="${threshold == 'fdr'}">selected</c:if>>FDR</option>
              <option value="bonferroni" <c:if test="${threshold == 'bonferroni'}">selected</c:if>>Bonferroni</option>
              <option value="pvalue" <c:if test="${threshold == 'pvalue'}">selected</c:if>>P-value</option>
            </select>
          </div>

          <div class="col-auto">
            <input type="number" step="0.01" class="form-control form-control-sm" name="pcut" value="${pcut}" min="0" max="1">
          </div>

          <div class="col-auto">
            <button type="submit" class="btn btn-primary btn-sm">Refresh Results</button>
          </div>
        </div>
        <small class="text-muted">Will update the results below</small>
      </form>

      <c:choose>
        <c:when test="${not empty listerror}">
          <div class="alert alert-danger"> Error: ${listerror} Might be removed due to a long time! </div>
          <% request.getSession().removeAttribute("listerror"); %>
        </c:when>

        <c:when test="${empty rtc}">
          <div class="alert alert-warning">
            There is no result! It might be deleted due to a long time! Please upload list and run the analysis again!
          </div>
        </c:when>

        <c:otherwise>
        <%
            // Retrieve from request scope
            LinkedHashMap<String, ResultTable> resultRtc =
                (LinkedHashMap<String, ResultTable>) request.getAttribute("rtc");
            int resultCutcount = (Integer) request.getAttribute("cutcount");
            double resultFdr = (Double) request.getAttribute("fdr");
            double resultPval = (Double) request.getAttribute("pval");
            double resultBenj = (Double) request.getAttribute("benj");

            ResultTable rt = resultRtc.get("org");
            if (rt == null) {
        %>
            <div class="alert alert-danger">ResultTable 'org' not found in session!</div>
        <%
            } else {
                Integer[] index = rt.getIndex();
                String[] setname = rt.getSetname();
                String[] catename = rt.getDescription();
                String[] reflink = rt.getRefs();
                Integer[] counts = rt.getCounts();
                ArrayList<String>[] overlapGenes = rt.getOverlapID();
                ArrayList<String>[] uID1 = rt.getuID1();
                ArrayList<String>[] uID2 = rt.getuID2();
                Integer[] sizeofset = rt.getSizeofSet();
                int popsize = rt.getPopsize();
                int setsize = rt.getSetsize();
                int testSize = rt.getTestSize();
                Double[] pvalue = rt.getPvalue();
                Double[] bf = rt.getBonferroni();
                Double[] bh = rt.getBH();

                if (index == null) {
        %>
                    <div class="alert alert-danger">Index array is null!</div>
        <%
                } else if (setname == null || catename == null || counts == null ||
                           sizeofset == null || pvalue == null || bf == null || bh == null) {
        %>
                    <div class="alert alert-danger">One or more result arrays are null!</div>
        <%
                } else if (index.length == 0) {
        %>
                    <div class="alert alert-info">No results to display.</div>
        <%
                } else {
        %>

        <!-- ====================== Download and Results Table Block ===================== -->
        <form action="Download.do" method="POST" id="downloadForm" class="mb-4 p-3 border rounded bg-light">
          <input type="hidden" name="count" value="${cutcount}" />
          <input type="hidden" name="pcut" value="${pcut}" />
          <input type="hidden" name="threshold" value="${threshold}" />
          <input type="hidden" name="top" value="${topcount}" />

          <div class="d-flex flex-wrap align-items-center mb-3">
            <span class="fw-bold me-3">Total of Dataset: <%= popsize %></span>

            <div class="form-check form-check-inline me-3">
              <input class="form-check-input" type="checkbox" name="IDselect" value="overlapped" id="overlapped" checked>
              <label class="form-check-label" for="overlapped">Shared IDs</label>
            </div>

            <div class="form-check form-check-inline me-3">
              <input class="form-check-input" type="checkbox" name="IDselect" value="uid1" id="uid1">
              <label class="form-check-label" for="uid1">UID of Input</label>
            </div>

            <div class="form-check form-check-inline me-3">
              <input class="form-check-input" type="checkbox" name="IDselect" value="uid2" id="uid2">
              <label class="form-check-label" for="uid2">UID of Curated Set</label>
            </div>

            <input type="hidden" name="input" value="Download">
            <button type="submit" class="btn btn-primary btn-sm">
              <i class="bi bi-download me-1"></i> Download
            </button>

            <button type="button" class="btn btn-primary btn-sm ms-2" id="runPCOA">
              <i class="bi bi-bar-chart-line"></i> Run PCoA
            </button>
          </div>

          <div class="table-responsive">
            <table class="table table-striped table-hover table-sm">
              <thead class="table-light">
                <tr>
                  <th><input type="checkbox" id="checkAll" checked></th>
                  <th class="text-nowrap">Set Name</th>
                  <th class="text-nowrap">Description (Category)</th>
                  <th class="text-nowrap">Reference</th>
                  <th class="text-nowrap">Set Size (PopHit)</th>
                  <th class="text-nowrap">Overlap (Counts)</th>
                  <th class="text-nowrap">Test Size (ListSize)</th>
                  <th class="text-nowrap">Pop Size</th>
                  <th class="text-nowrap">P-value</th>
                  <th class="text-nowrap">Bonferroni</th>
                  <th class="text-nowrap">FDR (BH)</th>
                </tr>
              </thead>
              <tbody>
              <%
                boolean hasValidResults = false;
                for (int j = 0; j < index.length; ++j) {
                  int i = index[j];

                  if (pvalue[i] != null && counts[i] != null && bf[i] != null && bh[i] != null &&
                      pvalue[i] < resultPval && counts[i] >= resultCutcount &&
                      bf[i] < resultBenj && bh[i] < resultFdr) {

                    hasValidResults = true;
                    String fullSetName = setname[i] != null ? setname[i] : "";
                    String[] parts = fullSetName.split(":", 2);
                    String reference = parts.length > 0 ? parts[0] : "";
                    String setName = parts.length > 1 ? parts[1] : reference;
                    String wormbaseLink = "https://wormbase.org/species/c_elegans/expression_cluster/" + fullSetName;

                    // Prepare gene lists
                    String geneList = "";
                    if (overlapGenes != null && i < overlapGenes.length && overlapGenes[i] != null) {
                        List<String> cleanGenes = new ArrayList<>();
                        for (String g : overlapGenes[i]) {
                            if (g != null && !g.trim().isEmpty()) {
                                cleanGenes.add(g.trim());
                            }
                        }
                        geneList = String.join(",", cleanGenes);
                    }

                    String uID1List = "";
                    if (uID1 != null && i < uID1.length && uID1[i] != null) {
                        List<String> cleanUID1 = new ArrayList<>();
                        for (String g : uID1[i]) {
                            if (g != null && !g.trim().isEmpty()) {
                                cleanUID1.add(g.trim());
                            }
                        }
                        uID1List = String.join(",", cleanUID1);
                    }

                    String uID2List = "";
                    if (uID2 != null && i < uID2.length && uID2[i] != null) {
                        List<String> cleanUID2 = new ArrayList<>();
                        for (String g : uID2[i]) {
                            if (g != null && !g.trim().isEmpty()) {
                                cleanUID2.add(g.trim());
                            }
                        }
                        uID2List = String.join(",", cleanUID2);
                    }
              %>
                <tr>
                  <td>
                    <input type="checkbox" name="Setselect" class="set-element" value="<%= j %>" checked>
                  </td>
                  <td><%= setName %></td>
                  <td><%= (catename != null && i < catename.length && catename[i] != null) ? catename[i] : "N/A" %></td>
                  <td>
                    <a href="<%= wormbaseLink %>" target="_blank" rel="noopener noreferrer"
                       class="text-decoration-none" title="View on WormBase">
                      <%= reference %>
                    </a>
                  </td>
                  <td><%= sizeofset[i] != null ? sizeofset[i] : "N/A" %></td>
                  <td>
                    <a  role="button"
                        class="gene-list-link"
                        data-count="<%= counts[i] %>"
                        <%-- escape HTML for safety; empty string if none --%>
                        data-genes="<c:out value='<%= geneList %>'/>"
                        data-uid1="<c:out value='<%= uID1List %>'/>"
                        data-uid2="<c:out value='<%= uID2List %>'/>">
                        <%= counts[i] != null ? counts[i] : "N/A" %>
                    </a>
                  </td>

                  <td><%= testSize %></td>
                  <td><%= popsize %></td>
                  <td><%= String.format("%.2g", pvalue[i]) %></td>
                  <td><%= String.format("%.2g", bf[i]) %></td>
                  <td><%= String.format("%.2g", bh[i]) %></td>
                </tr>
              <%    }
                 }

                 if (!hasValidResults) {
              %>
                <tr>
                  <td colspan="11" class="text-center fst-italic">
                    No results match the current threshold criteria.
                  </td>
                </tr>
              <% } %>
              </tbody>
            </table>
          </div>
        </form>
        <!-- ==================== END Download and Table Block ==================== -->

        <!-- Hidden form originally used for Flask upload fallback -->
        <form id="pcoaForm" enctype="multipart/form-data" method="POST"
              action="http://127.0.0.1:5000/pcoa_network_page" target="_blank" style="display:none">
           <input type="file" name="excel_file" id="excelFileInput" accept=".xlsx,.xls" />
        </form>

        <%
                } // end else index.length > 0
            } // end else rt != null
        %>
        </c:otherwise>
      </c:choose>

    </div>
  </div>
</div>

<!-- Gene Details Modal -->
<div class="modal fade" id="geneModal" tabindex="-1" aria-labelledby="geneModalLabel" aria-hidden="true">
  <div class="modal-dialog modal-xl">
    <div class="modal-content">
      <div class="modal-header bg-light">
        <h5 class="modal-title" id="geneModalLabel">Overlapping Genes</h5>
        <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
      </div>
      <div class="modal-body">
        <div class="d-flex justify-content-between mb-3">
          <span class="badge bg-primary" id="geneCountBadge">0 genes</span>
          <div class="d-flex align-items-center">
            <input type="text" id="geneSearch" class="form-control form-control-sm" placeholder="Search genes...">
            <button class="btn btn-sm btn-outline-secondary ms-2" id="clearSearch">
              <i class="bi bi-x-lg"></i>
            </button>
          </div>
        </div>

        <div class="table-responsive" style="max-height: 60vh;">
          <table class="table table-sm table-striped">
            <thead class="sticky-top bg-light">
              <tr><th>Gene ID</th><th>Overview</th></tr>
            </thead>
            <tbody id="geneListBody">
              <!-- Populated by JS -->
            </tbody>
          </table>
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
      </div>
    </div>
  </div>
</div>

<!-- Scripts -->
<script src="js/jquery-3.6.0.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/js/bootstrap.bundle.min.js"></script>

<script src="js/jquery-3.6.0.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/js/bootstrap.bundle.min.js"></script>

<script>
(function () {
  // --- helpers ---
  function qs(sel, root)  { return (root||document).querySelector(sel); }
  function qsa(sel, root) { return Array.prototype.slice.call((root||document).querySelectorAll(sel)); }

  const modalEl       = document.getElementById('geneModal');
  const geneListBody  = document.getElementById('geneListBody');
  const geneCountBadge= document.getElementById('geneCountBadge');
  const geneSearch    = document.getElementById('geneSearch');
  const clearSearch   = document.getElementById('clearSearch');

  // Bootstrap Modal instance if available; otherwise a tiny fallback
  let geneModal;
  if (window.bootstrap && bootstrap.Modal) {
    geneModal = new bootstrap.Modal(modalEl);
  } else {
    geneModal = {
      show() { modalEl.classList.add('show'); modalEl.style.display = 'block'; modalEl.removeAttribute('aria-hidden'); },
      hide() { modalEl.classList.remove('show'); modalEl.style.display = 'none'; modalEl.setAttribute('aria-hidden', 'true'); }
    };
    // Close fallback on close button
    const closeBtn = modalEl.querySelector('[data-bs-dismiss="modal"], .btn-close');
    if (closeBtn) closeBtn.addEventListener('click', () => geneModal.hide());
  }

  let currentGenes = [];

  // Delegated click: works for dynamically rendered rows, with or without jQuery
  document.addEventListener('click', async function (e) {
    const link = e.target.closest('.gene-list-link');
    if (!link) return;

    e.preventDefault();

    // Pull attributes safely (dataset strings)
    const count = link.dataset.count ? parseInt(link.dataset.count, 10) : 0;

    // Normalize data-genes into an array (handles empty/missing gracefully)
    const raw = (link.dataset.genes || '').trim();
    const genes = raw ? raw.split(',').map(s => (s || '').trim()).filter(Boolean) : [];

    currentGenes = genes;
    geneCountBadge.textContent = (Number.isFinite(count) ? count : genes.length) + ' genes';

    await populateGeneTable(genes);
    geneModal.show();
  });

  // Search box behavior
  geneSearch.addEventListener('input', function () {
    const q = this.value.toLowerCase();
    const filtered = !q ? currentGenes : currentGenes.filter(g => g.toLowerCase().includes(q));
    populateGeneTable(filtered);
  });

  clearSearch.addEventListener('click', function () {
    geneSearch.value = '';
    populateGeneTable(currentGenes);
    geneSearch.focus();
  });

  async function populateGeneTable(genes) {
    geneListBody.innerHTML = '';

    if (!genes || genes.length === 0) {
      geneListBody.innerHTML = '<tr><td colspan="2" class="text-center py-4">No genes found</td></tr>';
      return;
    }

    // Render rows first w/ spinners, then fetch details in the background
    const rows = genes.map(geneId => {
      const tr = document.createElement('tr');

      const tdId = document.createElement('td');
      tdId.className = 'fw-bold';
      const a = document.createElement('a');
      a.href = 'https://www.wormbase.org/species/c_elegans/gene/' + encodeURIComponent(geneId);
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = geneId;
      tdId.appendChild(a);

      const tdOv = document.createElement('td');
      tdOv.dataset.geneId = geneId;
      tdOv.innerHTML = '<div class="spinner-border spinner-border-sm" role="status"></div>';

      tr.appendChild(tdId);
      tr.appendChild(tdOv);
      return tr;
    });

    rows.forEach(r => geneListBody.appendChild(r));

    // Fetch each gene’s overview via your servlet
    for (const geneId of genes) {
      const cell = geneListBody.querySelector('td[data-gene-id="'+CSS.escape(geneId)+'"]');
      if (!cell) continue;
      try {
        const resp = await fetch('<%=request.getContextPath()%>/gene/summary?geneId=' + encodeURIComponent(geneId), {
          credentials: 'same-origin'
        });
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        const data = await resp.json();
        const overview = data && data.overview ? data.overview : 'No overview available';
        cell.textContent = overview;
        // If servlet gave a nicer WormBase URL, use it
        if (data && data.wormbaseUrl) {
          const link = cell.parentElement.querySelector('a[href^="https://www.wormbase.org/"]');
          if (link) link.href = data.wormbaseUrl;
        }
      } catch (err) {
        console.error('Gene fetch failed:', geneId, err);
        cell.textContent = 'Error fetching data';
      }
    }
  }

  // Optional: jQuery “select all” checkbox keeps working
  if (window.jQuery) {
    $("#checkAll").on('change', function () {
      $(".set-element").prop('checked', this.checked);
    });
    $(document).on('change', '.set-element', function () {
      const all = $(".set-element").length === $(".set-element:checked").length;
      $("#checkAll").prop('checked', all);
    });
  }

  // PCoA button stays the same; just guard for missing form
  const pcoaBtn = document.getElementById('runPCOA');
  if (pcoaBtn) {
    pcoaBtn.addEventListener('click', async function () {
        const runBtn = this;
        const originalHtml = runBtn.innerHTML;

        try {
            runBtn.disabled = true;
            runBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span> Working...';

            // Force all IDs selected so file contains full overlap lists
            ['overlapped','uid1','uid2'].forEach(id => {
                const el = document.getElementById(id);
                if (el) el.checked = true;
            });

            // Select all sets
            document.querySelectorAll(".set-element").forEach(cb => cb.checked = true);

            // -----------------------------------
            // 1. Request the TSV from Download.do
            // -----------------------------------
            const formElem = document.getElementById("downloadForm");
            const formDataForTSV = new URLSearchParams(new FormData(formElem));

            const tsvResponse = await fetch("Download.do", {
                method: "POST",
                body: formDataForTSV,
                credentials: "same-origin"
            });

            if (!tsvResponse.ok) {
                throw new Error("Download.do failed: " + tsvResponse.status);
            }

            const tsvBlob = await tsvResponse.blob();

            // -----------------------------------
            // 2. Build FormData for ForwardToFlask
            // -----------------------------------
            const flaskData = new FormData();
            flaskData.append("excel_file", tsvBlob, "ResultsTable.tsv");

            // -----------------------------------
            // 3. Send TSV to servlet
            // -----------------------------------
            const resp = await fetch("ForwardToFlask", {
                method: "POST",
                body: flaskData
            });

            if (!resp.ok) {
                throw new Error("ForwardToFlask failed: " + resp.status);
            }

            // -----------------------------------
            // 4. Open returned HTML in new window
            // -----------------------------------
            const html = await resp.text();
            const url = URL.createObjectURL(new Blob([html], { type: "text/html" }));
            window.open(url, "_blank");

        } catch (err) {
            console.error(err);
            alert("PCoA failed: " + err.message);
        } finally {
            runBtn.disabled = false;
            runBtn.innerHTML = originalHtml;
        }
    });
  }
})();
</script>


<style>
  .gene-list-link {
    cursor: pointer;
    text-decoration: none;
    font-weight: 500;
    color: #0d6efd;
    transition: all 0.2s;
  }
  .gene-list-link:hover { text-decoration: underline; color: #0b5ed7; }
  #geneListBody tr { vertical-align: top; }
  #geneListBody td { padding: 0.75rem; }
  #geneListBody td:first-child { width: 20%; }
</style>
