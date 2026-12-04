<%@ page language="java" import="java.util.*" pageEncoding="UTF-8"%>
<%@ page import="com.dem.test.ResultTable,com.dem.test.ProbabilityCutoff,com.dem.test.GeneUniverseSummary" %>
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
        if (request.getParameter("pcut") != null) sessionPcut = ProbabilityCutoff.parse(request.getParameter("pcut"), 0.1);
        sessionFdr = sessionPcut;
        if (request.getParameter("count") != null) sessionCutcount = Integer.parseInt(request.getParameter("count"));
        if (request.getParameter("top") != null) topcount = Integer.parseInt(request.getParameter("top"));
        if (request.getParameter("threshold") != null) thres = request.getParameter("threshold");

        if (!Arrays.asList("fdr", "bonferroni", "pvalue").contains(thres) || sessionCutcount < 0 || topcount < 1) {
            throw new IllegalArgumentException("Invalid result filter.");
        }
        if (thres.equals("bonferroni")) {
            sessionFdr = sessionPval = 2.0;
            sessionBenj = sessionPcut;
        }
        if (thres.equals("pvalue")) {
            sessionFdr = sessionBenj = 2.0;
            sessionPval = sessionPcut;
        }
    } catch (IllegalArgumentException e) {
        response.setStatus(400);
        out.println("<div class='alert alert-danger'>Invalid filters: probability must be finite and between 0 and 1; counts must be nonnegative.</div>");
        return;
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

<style>
  .result-universe-details > summary { display: flex; align-items: center; justify-content: space-between; gap: 1rem; cursor: pointer; list-style: none; }
  .result-universe-details > summary::-webkit-details-marker { display: none; }
  .result-universe-details > summary:focus-visible { outline: 2px solid #0d6efd; outline-offset: 4px; }
  .universe-summary-text { min-width: 0; }
  .universe-toggle { display: inline-flex; align-items: center; gap: 0.4rem; flex-shrink: 0; font-size: 0.85rem; }
  .universe-chevron { display: inline-block; transition: transform 0.15s ease; }
  .result-universe-details[open] .universe-chevron { transform: rotate(180deg); }
  .universe-hide-label, .result-universe-details[open] .universe-show-label { display: none; }
  .result-universe-details[open] .universe-hide-label { display: inline; }
  .universe-counts { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 0.35rem 1rem; }
  .universe-counts dt, .universe-counts dd { margin: 0; }
  @media (max-width: 575.98px) { .universe-toggle-label { display: none; } }
  @media (prefers-reduced-motion: reduce) { .universe-chevron { transition: none; } }
</style>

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
            <input type="number" step="any" inputmode="decimal" class="form-control form-control-sm" name="pcut" value="${pcut}" min="0" max="1">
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

        <% GeneUniverseSummary universeSummary = rt.getUniverseSummary();
           if (universeSummary != null) request.setAttribute("universeSummary", universeSummary); %>
        <!-- ====================== Download and Results Table Block ===================== -->
        <form action="Download.do" method="POST" id="downloadForm" class="mb-4 p-3 border rounded bg-light">
          <input type="hidden" name="count" value="${cutcount}" />
          <input type="hidden" name="pcut" value="${pcut}" />
          <input type="hidden" name="threshold" value="${threshold}" />
          <input type="hidden" name="top" value="${topcount}" />

          <p class="fw-bold mb-2" id="enrichmentUniverseHeading">
            <%= universeSummary != null && "custom".equals(universeSummary.getMode()) ? "Custom enrichment universe" : "Default enrichment universe" %>: <%= popsize %> unique identifiers represented in the loaded curated datasets
          </p>

          <div class="d-flex flex-wrap align-items-center gap-2 mb-3" id="resultExportOptions">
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
              <i class="bi bi-download me-1"></i> Download TSV
            </button>

            <button type="button" class="btn btn-primary btn-sm" id="runPCOA">
              <i class="bi bi-bar-chart-line"></i> Run PCoA
            </button>
          </div>

          <div class="table-responsive">
            <table class="table table-striped table-hover table-sm">
              <thead class="table-light">
                <tr>
                  <th><input type="checkbox" id="checkAll" checked></th>
                  <th class="text-nowrap">Set Name</th>
                  <th class="text-nowrap">Description</th>
                  <th class="text-nowrap">Reference</th>
                  <th class="text-nowrap">SetSize</th>
                  <th class="text-nowrap">Overlap</th>
                  <th class="text-nowrap">QuerySize</th>
                  <th class="text-nowrap">Background</th>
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
                      counts[i] >= resultCutcount && ProbabilityCutoff.passes(rt, i, thres, sessionPcut)) {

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

        <% if (universeSummary != null) { %>
        <details class="alert alert-info result-universe-details mb-0" id="universeStatistics">
          <summary>
            <span class="universe-summary-text">
              <strong class="d-block">Background mode: <c:out value="${universeSummary.mode}"/></strong>
              <span class="d-block small">Effective query: <%= testSize %> genes · Universe: <%= popsize %> identifiers · <c:out value="${universeSummary.annotationRelease}"/></span>
            </span>
            <span class="universe-toggle"><span class="universe-toggle-label"><span class="universe-show-label">Show statistics</span><span class="universe-hide-label">Hide statistics</span></span><span class="universe-chevron" aria-hidden="true">&#9662;</span></span>
          </summary>
          <div class="mt-3">
            <p>Universe identifiers occur in at least one loaded curated dataset. Annotation release: <c:out value="${universeSummary.annotationRelease}"/>.
              Annotation source: <span class="text-break"><c:out value="${universeSummary.annotationSource}"/></span>.
              Identifiers absent from that annotation are explicitly Unclassified.</p>
            <dl class="universe-counts"><% for (Map.Entry<String,Integer> summaryEntry : universeSummary.getCounts().entrySet()) { %>
              <dt><c:out value="<%= summaryEntry.getKey() %>"/></dt><dd><%= summaryEntry.getValue() %></dd>
            <% } %></dl>
            <table class="table table-sm"><thead><tr><th>Biotype</th><th>Identifiers</th></tr></thead><tbody>
              <c:forEach var="biotype" items="${universeSummary.biotypeCounts}"><tr><td><c:out value="${biotype.key}"/></td><td><c:out value="${biotype.value}"/></td></tr></c:forEach>
            </tbody></table>
            <div class="d-flex flex-wrap gap-3">
              <a href="UniverseDownload.do?kind=summary">Download universe summary TSV</a>
              <a href="UniverseDownload.do?kind=members">Download universe members TSV</a>
            </div>
          </div>
        </details>
        <% } %>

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
<div class="modal fade" id="geneModal" tabindex="-1" aria-labelledby="geneModalLabel" aria-hidden="true" data-summary-url="<%=request.getContextPath()%>/gene-summary.jsp">
  <div class="modal-dialog modal-xl">
    <div class="modal-content">
      <div class="modal-header bg-light">
        <h5 class="modal-title" id="geneModalLabel">Overlapping Genes</h5>
        <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
      </div>
      <div class="modal-body">
        <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-3">
          <span class="badge bg-primary" id="geneCountBadge">0 genes</span>
          <div class="d-flex align-items-center">
            <input type="search" id="geneSearch" class="form-control form-control-sm" placeholder="Gene ID or name..." aria-label="Search by gene ID or gene name">
            <button type="button" class="btn btn-sm btn-outline-secondary ms-2" id="clearSearch" aria-label="Clear gene search">
              <i class="bi bi-x-lg"></i>
            </button>
          </div>
        </div>

        <div class="table-responsive" style="max-height: 60vh;">
          <table class="table table-sm table-striped">
            <thead class="sticky-top bg-light">
              <tr><th class="text-nowrap">Gene ID</th><th class="text-nowrap">Gene Name</th><th>Biotype</th><th>Overview</th></tr>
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
<script src="js/gene-modal.js?v=20260929-gene-metadata"></script>



<script>
(function () {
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

  const downloadForm = document.getElementById('downloadForm');
  if (!downloadForm) return;

  // Use one field for selected rows for both Download TSV and Run PCoA.
  downloadForm.addEventListener('formdata', ({formData}) => {
    const selectedRows = formData.getAll('Setselect');
    if (selectedRows.length === 0) return;
    formData.delete('Setselect');
    formData.set('SetselectPacked', selectedRows.join(','));
  });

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
            const resultRows = downloadForm.querySelectorAll('.set-element');
            resultRows.forEach(cb => cb.checked = true);

            // -----------------------------------
            // 1. Request the TSV from Download.do
            // -----------------------------------
            const formDataForTSV = new URLSearchParams(new FormData(downloadForm));

            const tsvResponse = await fetch("Download.do", {
                method: "POST",
                body: formDataForTSV,
                credentials: "same-origin"
            });

            if (!tsvResponse.ok) {
                throw new Error("Download.do failed: " + tsvResponse.status);
            }
            if (tsvResponse.headers.get('X-WormExp-Exported-Rows') !== String(resultRows.length)) {
                throw new Error('The enrichment export did not include every selected result. Reload the results page and try again.');
            }

            const tsvBlob = await tsvResponse.blob();

            // -----------------------------------
            // 2. Submit TSV through the same-origin servlet
            // -----------------------------------
            const postForm = document.createElement("form");
            postForm.method = "POST";
            postForm.action = "ForwardToFlask";
            postForm.enctype = "multipart/form-data";
            postForm.target = "_blank";
            const fileInput = document.createElement("input");
            fileInput.type = "file";
            fileInput.name = "excel_file";
            const transfer = new DataTransfer();
            transfer.items.add(new File([tsvBlob], "ResultsTable.tsv", {type: "text/tab-separated-values"}));
            fileInput.files = transfer.files;
            postForm.appendChild(fileInput);
            postForm.hidden = true;
            document.body.appendChild(postForm);
            postForm.submit();
            postForm.remove();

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
  #geneModal table { min-width: 48rem; }
  #geneModal th, #geneListBody td { padding: 0.75rem; }
  #geneListBody td:first-child { width: 10rem; }
  #geneListBody td:nth-child(3) { white-space: nowrap; }
  #geneSearch { width: 16rem; max-width: 100%; }
</style>
