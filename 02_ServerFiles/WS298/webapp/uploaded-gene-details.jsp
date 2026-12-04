<%@ page contentType="text/html; charset=UTF-8" pageEncoding="UTF-8" %>
<%@ page import="com.demo.util.UploadedGeneDetails,java.util.List,java.util.Collections" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>
<%
    response.setHeader("Cache-Control", "no-store");
    boolean detailsFragment = Boolean.TRUE.equals(request.getAttribute("geneDetailsFragment"));
    Object checkedGenes = session.getAttribute("TestList");
    String downloadKind = request.getParameter("download");
    if (downloadKind != null && !"known".equals(downloadKind) && !"unknown".equals(downloadKind)) {
        response.sendError(400, "Choose a known or unknown gene list.");
        return;
    }
    if (checkedGenes == null && downloadKind != null) {
        response.sendError(404, "The uploaded gene list has expired. Upload it again.");
        return;
    }
    List<UploadedGeneDetails.Row> knownGenes = Collections.emptyList(), unknownGenes = Collections.emptyList();
    if (checkedGenes != null) {
        try {
            UploadedGeneDetails annotations = UploadedGeneDetails.forApplication(application);
            knownGenes = annotations.rows(checkedGenes, true);
            unknownGenes = annotations.rows(checkedGenes, false);
        } catch (java.io.IOException failure) {
            application.log("Could not load WS298 uploaded-gene annotations.", failure);
            if (downloadKind != null) {
                response.sendError(503, "WS298 gene annotations could not be loaded. Please contact the server administrator.");
                return;
            }
            request.setAttribute("annotationError", "WS298 gene annotations could not be loaded. Please contact the server administrator.");
        }
    }
    if (downloadKind != null) {
        boolean known = "known".equals(downloadKind);
        out.clearBuffer();
        UploadedGeneDetails.download(response, known ? knownGenes : unknownGenes, known);
        return;
    }
    request.setAttribute("knownGenes", knownGenes);
    request.setAttribute("unknownGenes", unknownGenes);
%>
<% if (!detailsFragment) { %>
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Uploaded gene details — WormExp</title>
<% } %>
  <style>
    .uploaded-gene-details, .uploaded-gene-details * { box-sizing: border-box; }
    <% if (!detailsFragment) { %>
    body { margin: 0; background: #f8f9fa; color: #343a40; font: 0.95rem/1.5 Arial, sans-serif; }
    <% } %>
    .uploaded-gene-details { max-width: 1100px; margin: 2rem auto; padding: 0 1rem; }
    .uploaded-gene-details h1 { font-size: 1.6rem; margin: 1rem 0 0.5rem; }
    .uploaded-gene-details h2 { font-size: 1.2rem; margin: 0; }
    .uploaded-gene-details a { color: #0d6efd; text-decoration: none; }
    .uploaded-gene-details a:hover { text-decoration: underline; }
    .gene-list { background: white; border: 1px solid #dee2e6; border-radius: 0.5rem; margin: 1.25rem 0; padding: 1rem; }
    .list-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.75rem; margin-bottom: 1rem; }
    .download { display: inline-block; border: 1px solid #0d6efd; border-radius: 0.375rem; padding: 0.35rem 0.65rem; }
    .table-scroll { overflow-x: auto; }
    .uploaded-gene-details table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
    .uploaded-gene-details th, .uploaded-gene-details td { padding: 0.5rem 0.65rem; text-align: left; border-bottom: 1px solid #dee2e6; vertical-align: top; }
    .uploaded-gene-details th { background: #f8f9fa; white-space: nowrap; }
    .uploaded-gene-details td:first-child { white-space: nowrap; font-family: monospace; }
    .submitted { overflow-wrap: anywhere; min-width: 8rem; }
    .status-dead, .status-suppressed { color: #842029; font-weight: bold; }
    .status-live { color: #146c43; }
    .notice { padding: 0.75rem 1rem; background: #fff3cd; border: 1px solid #ffecb5; border-radius: 0.375rem; }
    .hint { color: #6c757d; font-size: 0.85rem; }
  </style>
<% if (!detailsFragment) { %>
</head>
<body>
<% } %>
<div class="uploaded-gene-details">
  <a href="${pageContext.request.contextPath}/index.do">← Back to WormExp</a>
  <h1>Uploaded gene details</h1>
  <p>Gene names, status and biotypes use WS298 annotations. Known and unknown refer to recognition by the enrichment ID mapping; a gene can have a WS298 annotation and still be unknown to that mapping.</p>
  <c:if test="${not empty TestList and not empty TestListAudit and TestListAudit.totalIssueCount > 0}">
    <section class="notice" id="identifier-review" aria-label="Identifier review warning">
      <strong>Review uploaded identifiers before analysis.</strong>
      <p>Conflicting lines: <c:out value="${TestListAudit.conflictCount}"/>;
         ambiguous identifiers: <c:out value="${TestListAudit.ambiguousCount}"/>;
         unmatched identifiers: <c:out value="${TestListAudit.unmatchedCount}"/>.</p>
      <c:if test="${TestListAudit.blocking}"><p>Analysis is paused. Correct the conflicting or ambiguous entries and upload the list again.</p></c:if>
      <ul>
        <c:forEach var="issue" items="${TestListAudit.issues}">
          <li><strong><c:out value="${issue.kind}"/> on line <c:out value="${issue.lineNumber}"/>:</strong> <c:out value="${issue.message}"/></li>
        </c:forEach>
      </ul>
      <c:if test="${TestListAudit.hiddenIssueCount > 0}"><p>And <c:out value="${TestListAudit.hiddenIssueCount}"/> more entries; review the uploaded list and the complete unknown-list download below.</p></c:if>
      <c:if test="${TestListAudit.unmatchedCount > 0}"><p>For names from older releases, check <a href="https://www.alliancegenome.org/agr_simplemine.cgi" target="_blank" rel="noopener noreferrer">Alliance SimpleMine</a>, confirm the current WormBase ID, and re-upload. Historical conversion is not automatic.</p></c:if>
    </section>
  </c:if>
  <c:choose>
    <c:when test="${empty TestList}">
      <p class="notice">There is no uploaded gene list, or the list has expired. Please upload it again.</p>
    </c:when>
    <c:when test="${not empty annotationError}">
      <p class="notice"><c:out value="${annotationError}"/></p>
    </c:when>
    <c:otherwise>
      <c:forEach var="kind" items="${['known','unknown']}">
        <c:set var="geneRows" value="${kind == 'known' ? knownGenes : unknownGenes}"/>
        <section class="gene-list" id="${kind}">
          <div class="list-heading">
            <h2>${kind == 'known' ? 'Known' : 'Unknown'} list: <c:out value="${geneRows.size()}"/></h2>
            <c:if test="${not empty geneRows}">
              <a class="download" href="${pageContext.request.contextPath}/details.jsp?download=${kind}">Save as a file…</a>
            </c:if>
          </div>
          <c:choose>
            <c:when test="${empty geneRows}"><p>No ${kind} identifiers in this upload.</p></c:when>
            <c:otherwise>
              <div class="table-scroll">
                <table>
                  <thead><tr><th scope="col">WormBase ID</th><th scope="col">Gene name</th><th scope="col">Status</th><th scope="col">Biotype</th><th scope="col">Submitted ID</th></tr></thead>
                  <tbody>
                    <c:forEach var="gene" items="${geneRows}" begin="0" end="99">
                      <tr title="<c:out value='${gene.note}'/>">
                        <td><c:out value="${empty gene.geneId ? '—' : gene.geneId}"/></td>
                        <td><c:out value="${empty gene.geneName ? '—' : gene.geneName}"/></td>
                        <td class="${gene.status == 'Dead' ? 'status-dead' : gene.status == 'Suppressed' ? 'status-suppressed' : gene.status == 'Live' ? 'status-live' : ''}"><c:out value="${gene.status}"/></td>
                        <td><c:out value="${gene.biotype}"/></td>
                        <td class="submitted"><c:out value="${gene.submittedId}"/></td>
                      </tr>
                    </c:forEach>
                  </tbody>
                </table>
              </div>
              <c:if test="${geneRows.size() > 100}"><p class="hint">Showing the first 100 identifiers. The downloaded TSV includes the complete list.</p></c:if>
            </c:otherwise>
          </c:choose>
        </section>
      </c:forEach>
      <p class="hint">A dash means no ID or gene name is available. “Not available” and “gene (unspecified)” indicate missing or nonspecific annotations. Live, Dead and Suppressed are WormBase status values, separate from biotype.</p>
    </c:otherwise>
  </c:choose>
</div>
<% if (!detailsFragment) { %>
</body>
</html>
<% } %>
