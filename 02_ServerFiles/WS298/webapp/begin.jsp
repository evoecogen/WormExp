<%@ page contentType="text/html; charset=UTF-8" pageEncoding="UTF-8" %>
<%@ page import="java.util.*" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/fmt" prefix="fmt" %>
<%@ taglib uri="/WEB-INF/struts-html.tld" prefix="html" %>
<%@ taglib uri="/WEB-INF/struts-tiles.tld" prefix="tiles" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/functions" prefix="fn" %>
<%@ taglib tagdir="/WEB-INF/tags" prefix="im" %>
<%@ taglib uri="/WEB-INF/functions.tld" prefix="imf" %>
<% String ctx = request.getContextPath(); %>

    <!-- Custom CSS -->
    <style>
        <!--
        .container-custom { max-width: 50%; padding: 0 15px; margin: 0 auto; }
        .card { margin-bottom: 1.0rem; border: 1px solid #dee2e6; border-radius: 0.5rem; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
        .error-alert { font-weight: 500; font-size: 1rem; padding: 1.25rem 1.5rem; border-radius: 0.375rem; position: relative; }
        .error-alert .btn-close { position: absolute; top: 1.25rem; right: 1.25rem; }
        .logs { padding: 1.5rem; }
        .logs h4 { font-size: 1.5rem; font-weight: 600; color: #343a40; margin-bottom: 1rem; }
        .logs ul li { font-size: 1rem; margin-bottom: 0.75rem; color: #495057; }
        .form-label { font-weight: 500; color: #343a40; }
        -->

        .container-custom { 
            max-width: 60%; /* Increased from 50% for better content flow */
            padding: 0 15px; 
            margin: 0 auto; 
        }
        .card { 
            margin-bottom: 0.75rem; /* Reduced from 1.0rem */
            border: 1px solid #dee2e6; 
            border-radius: 0.5rem; 
            box-shadow: 0 1px 3px rgba(0,0,0,0.05); /* Softer shadow */
        }
        .error-alert { 
            font-weight: 500; 
            font-size: 0.9rem; /* Slightly smaller */
            padding: 1rem 1.25rem; /* Reduced padding */
            border-radius: 0.375rem; 
            position: relative; 
        }
        .error-alert .btn-close { 
            position: absolute; 
            top: 1rem; /* Adjusted position */
            right: 1rem; /* Adjusted position */
        }
        .logs { 
            padding: 1rem; /* Reduced from 1.5rem */
        }
        .logs h4 { 
            font-size: 1.25rem; /* Reduced from 1.5rem */
            font-weight: 600; 
            color: #343a40; 
            margin-bottom: 0.75rem; /* Reduced from 1rem */
        }
        .logs ul li { 
            font-size: 0.9rem; /* Reduced from 1rem */
            margin-bottom: 0.5rem; /* Reduced from 0.75rem */
            color: #495057; 
        }
        .form-label { 
            font-weight: 500; 
            color: #343a40; 
            font-size: 0.9rem; /* Added for consistency */
            margin-bottom: 0.25rem; /* Added for better spacing */
        }

        /* Upload Button */
        .btn-upload {
            background-color: #0d6efd;
            border-color: #0d6efd;
            padding: 0.5rem 1rem; /* Reduced from 0.65rem 1.25rem */
            font-size: 0.9rem; /* Reduced from 1rem */
            border-radius: 0.375rem;
            min-width: 80px; /* Reduced from 100px */
        }
        .btn-upload:hover {
            background-color: #0b5ed7;
            border-color: #0a58ca;
        }
        /* Analyse Button */
        .btn-analyse {
            background-color: #20c997;
            border-color: #20c997;
            padding: 0.5rem 1rem; /* Reduced from 0.65rem 1.25rem */
            font-size: 0.9rem; /* Reduced from 1rem */
            border-radius: 0.375rem;
            min-width: 80px; /* Reduced from 100px */
        }
        .btn-analyse:hover {
            background-color: #198754;
            border-color: #198754;
        }
        <!--
        .table th { background-color: #f8f9fa; font-weight: 500; }
        header { background-color: #f8f9fa; padding: 1.5rem; border-radius: 0.5rem; margin-bottom: 1.1rem; box-shadow: 0 2px 4px rgba(0,0,0,0.05); border-bottom: 2px solid #dee2e6; }
        header p { font-size: 1.2rem; font-weight: 100; color: #343a40; margin: 0; max-width: 100%; }
        header a { font-size: 1.1rem; font-weight: 80; color: #0d6efd; }
        .inline-header { display: flex; align-items: center; gap: 1.5rem; margin-bottom: 1.1rem; }
        .inline-header h3 { margin: 0; font-size: 1.5rem; font-weight: 500; color: #343a40; }
        .inline-header p { margin: 0; font-size: 1rem; color: #6c757d; }
        .upload-help { font-size: 0.95rem; color: #6c757d; margin-bottom: 1rem; margin-left: 1rem; max-width: 80%; }
        .card-body { padding: 2rem; }
        -->
        .table th { 
            background-color: #f8f9fa; 
            font-weight: 500; 
            font-size: 0.9rem; /* Reduced from default */
            padding: 0.5rem; /* Reduced padding */
        }

        header { 
            background-color: #f8f9fa; /* Changed back to solid background */
            padding: 1rem; /* Reduced from 1.5rem */
            margin-bottom: 1rem; 
            border-bottom: 1px solid #e9ecef; /* Lighter, thinner border */
            box-shadow: 0 2px 4px rgba(0,0,0,0.05); /* Put shadow */
            border-radius: 0.5; /* Rounded corners */
        }

        header p { 
            font-size: 1rem; /* Reduced from 1.2rem */
            font-weight: 400; /* Normal weight instead of thin */
            color: #495057; /* Slightly darker than before */
            margin: 0; 
            max-width: 100%; 
        }

        header a { 
            font-size: 1rem; /* Reduced from 1.1rem */
            font-weight: 400; /* Normal weight */
            color: #0d6efd; 
        }

        .inline-header {
            display: flex;
            align-items: flex-start; /* Align items to top */
            gap: 0.75rem; /* Reduced from 1.5rem */
            margin-bottom: 0.75rem;
        }

        .inline-header h3 { 
            margin: 0; 
            font-size: 1.25rem; /* Reduced from 1.5rem */
            font-weight: 500; 
            color: #343a40; 
        }

        .inline-header p {
            margin: 0.25rem 0 0 0.1rem; /* top right bottom left */
            font-size: 0.9rem;
            color: #6c757d;
            line-height: 1.4; /* Tighter line spacing */
        }

        .upload-help {
            font-size: 0.85rem;
            color: #6c757d;
            margin: 0.5rem 0 0.65rem 0.6rem; /* top right bottom left */
            max-width: 80%;
}

        .card-body { 
            padding: 1rem; /* Reduced from 2rem */
        }

        /* Placeholder text styling */
        #pasteInput::placeholder {
            font-size: 0.85rem; /* Smaller than regular text */
            font-weight: 300;    /* Lighter weight */
            color: #6c757d;      /* Gray color */
            opacity: 1;          /* Ensure full visibility */
        }

        /* Regular text in textarea (when user types) */
        #pasteInput {
            font-size: 0.9rem;
            font-weight: normal;
            font-style: normal; /* Overrides the italic style */
            min-height: 14rem;
            resize: vertical;
        }
        .details-cue { display: inline-block; margin-right: 0.2rem; animation: details-nudge 2.4s ease-in-out 3; }
        @keyframes details-nudge {
            0%, 50%, 100% { transform: translateY(0); }
            25% { transform: translateY(-5px); }
        }
        @media (prefers-reduced-motion: reduce) { .details-cue { animation: none; } }
    </style>
<div class="container-custom">
    <!-- Header -->
    <div class="row justify-content-center">
        <div class="col-md-10 offset-md-1">
            <header>
                <p>
                    <c:out value="${WE_PROPERTIES['we.header.description']}" escapeXml="false" />
                    Need help? <a href="<%= ctx %>/assets/Supplement_WormExp_20261125.pdf" id="manualLink" class="link-primary" target="_blank" rel="noopener">See the manual...</a>
                </p>
            </header>
        </div>
    </div>

    <!-- Main Content -->
    <div class="row justify-content-center">
        <div class="col-md-10 offset-md-1">
            <div class="card">
                <div class="card-body">
                    <div class="inline-header">
                        <img src="img/upload.png" alt="Upload" style="width: 50px;">
                        <div style="margin-left: 0.5rem;"> <!-- Added left margin to the text container -->
                            <h3 class="card-title"><c:out value="${WE_PROPERTIES['we.thirdBox.visitedTitle']}" /></h3>
                            <p style="margin-top: 0.25rem; margin-left: 0.1rem;">
                                <c:out value="${WE_PROPERTIES['we.thirdBox.description']}" escapeXml="false" />
                            </p>
                        </div>
                    </div>
                    <html:form action="/uploadAction" method="post" enctype="multipart/form-data" styleId="uploadForm">
                        <div class="upload-help">
                            <ul>
                                <li>Enter one gene per line, separated by a comma, space, tab or new line.</li>
                                <li>Possible input: WormBase ID, sequence name, gene name or mixed.</li>
                            </ul>
                        </div>
                        <div class="mb-3">
                            <label for="pasteInput" class="form-label"><fmt:message key="upload.text"/></label>
                            <textarea id="pasteInput" name="text" rows="12" class="form-control"
                                      placeholder="e.g. WBGene00000001&#10;WBGene00000002"
                                      style="font-style: italic;"></textarea>
                        </div>
                        <div class="mb-3">
                            <label for="fileInput" class="form-label"><fmt:message key="upload.file"/></label>
                            <html:file styleId="fileInput" property="file" styleClass="form-control"/>
                        </div>
                        <div class="mb-3">
                            <label for="typeSelect" class="form-label"><fmt:message key="upload.type"/></label>
                            <html:select property="type" styleId="typeSelect" styleClass="form-select">
                                <html:options collection="weinputtabs" property="value" labelProperty="label"/>
                            </html:select>
                        </div>
                        <!-- Upload Button Aligned -->
                        <div class="row mb-4">
                            <div class="col-md-6">
                                <button id="uploadButton" name="searchSubmit" type="submit" 
                                    class="btn btn-upload shadow-sm" 
                                    data-bs-toggle="tooltip" data-bs-placement="top" 
                                    title="Click to upload your data">
                                    <i class="bi bi-upload me-2"></i> Upload
                                </button>
                            </div>
                        </div>
                        <!-- Stats Table -->
                        <table class="table table-sm" id="resheader">
                            <thead>
                                <tr>
                                    <th colspan="3">Uploading statistics:</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr>
                                    <td>Validate ID:</td>
                                    <td>
                                        <c:choose>
                                            <c:when test="${!empty TestList}">
                                                <c:out value="${fn:length(TestList[0])}"/>
                                            </c:when>
                                            <c:otherwise></c:otherwise>
                                        </c:choose>
                                    </td>
                                    <c:if test="${!empty TestList}">
                                        <td><a href="${pageContext.request.contextPath}/details.jsp" id="seeDetailsLink" class="link-primary" target="_blank" rel="noopener" title="Check recognised and unknown genes, names, status and biotypes"><span class="details-cue" aria-hidden="true">&#128205;</span>See details</a></td>
                                    </c:if>
                                </tr>
                                <tr>
                                    <td>Unknown ID:</td>
                                    <td>
                                        <c:choose>
                                            <c:when test="${!empty TestList}">
                                                <c:out value="${fn:length(TestList[2])}"/>
                                            </c:when>
                                            <c:otherwise></c:otherwise>
                                        </c:choose>
                                    </td>
                                    <c:if test="${!empty TestList}">
                                        <td><c:if test="${fn:length(TestList[2]) > 0}"><a href="${pageContext.request.contextPath}/details.jsp#unknown" class="link-primary" target="_blank" rel="noopener">See details</a> · </c:if><a href="${pageContext.request.contextPath}/Remove.do?input=testid" class="link-primary">Delete</a></td>
                                    </c:if>
                                </tr>
                                <tr>
                                    <td>Background:</td>
                                    <td>
                                        <c:choose>
                                            <c:when test="${!empty Background}">
                                                <c:out value="${fn:length(Background[0])}"/>
                                            </c:when>
                                            <c:otherwise>Default</c:otherwise>
                                        </c:choose>
                                    </td>
                                    <c:if test="${!empty Background}">
                                        <td><a href="${pageContext.request.contextPath}/Remove.do?input=background" class="link-primary">Reset</a></td>
                                    </c:if>
                                </tr>
                            </tbody>
                        </table>
                    </html:form>
                    <!-- Analyse Form -->
                    <html:form method="post" action="/AnalysisAction" styleId="analysisForm">
                        <div class="row mt-4 mb-4">
                            <div class="col-md-6">
                                <c:choose>
                                    <c:when test="${(not empty TestListAudit and TestListAudit.blocking) or (not empty BackgroundAudit and BackgroundAudit.blocking)}">
                                        <button id="analyseButton" type="submit" class="btn btn-analyse shadow-sm" disabled title="Resolve conflicting or ambiguous identifiers before analysis">
                                            <i class="bi bi-graph-up-arrow me-2"></i> Analyse
                                        </button>
                                    </c:when>
                                    <c:otherwise>
                                        <button id="analyseButton" type="submit" class="btn btn-analyse shadow-sm" title="Run the analysis">
                                            <i class="bi bi-graph-up-arrow me-2"></i> Analyse
                                        </button>
                                    </c:otherwise>
                                </c:choose>
                            </div>
                        </div>
                    </html:form>
                </div>
            </div>
        </div>
    </div>

    <!-- Error Messages -->
    <div class="row justify-content-center">
        <div class="col-md-10 offset-md-1">
            <c:if test="${not empty TestList and not empty TestListAudit and TestListAudit.totalIssueCount > 0}">
                <div class="alert alert-warning error-alert" role="alert" id="identifierWarning">
                    <strong>Review uploaded query identifiers.</strong>
                    Conflicting lines: <c:out value="${TestListAudit.conflictCount}"/>;
                    ambiguous identifiers: <c:out value="${TestListAudit.ambiguousCount}"/>;
                    unmatched identifiers: <c:out value="${TestListAudit.unmatchedCount}"/>.
                    <c:if test="${TestListAudit.blocking}">Analysis is paused until conflicting or ambiguous entries are corrected and the list is uploaded again.</c:if>
                    <a href="${pageContext.request.contextPath}/details.jsp#identifier-review">See details</a>.
                    <c:if test="${TestListAudit.unmatchedCount > 0}">
                        For older-release names, look them up in <a href="https://www.alliancegenome.org/agr_simplemine.cgi" target="_blank" rel="noopener noreferrer">Alliance SimpleMine</a>, verify the current WormBase ID, then re-upload. Historical conversion is not automatic.
                    </c:if>
                </div>
            </c:if>
            <c:if test="${not empty Background and not empty BackgroundAudit and BackgroundAudit.totalIssueCount > 0}">
                <div class="alert alert-warning error-alert" role="alert">
                    <strong>Review background identifiers.</strong>
                    Conflicting lines: <c:out value="${BackgroundAudit.conflictCount}"/>;
                    ambiguous identifiers: <c:out value="${BackgroundAudit.ambiguousCount}"/>;
                    unmatched identifiers: <c:out value="${BackgroundAudit.unmatchedCount}"/>.
                    <c:if test="${BackgroundAudit.blocking}">Analysis is paused until the background list is corrected and uploaded again.</c:if>
                    <c:if test="${BackgroundAudit.unmatchedCount > 0}">Check older-release names in <a href="https://www.alliancegenome.org/agr_simplemine.cgi" target="_blank" rel="noopener noreferrer">Alliance SimpleMine</a> and confirm the current WormBase IDs.</c:if>
                </div>
            </c:if>
            <c:choose>
                <c:when test="${!empty uploadingerror}">
                    <div class="alert alert-danger error-alert alert-dismissible fade show" role="alert">
                        <strong>Error:</strong> <c:out value="${uploadingerror}"/>
                        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
                        <% request.getSession().removeAttribute("uploadingerror"); %>
                    </div>
                </c:when>
                <c:when test="${!empty listerror}">
                    <div class="alert alert-danger error-alert alert-dismissible fade show" role="alert">
                        <strong>Error:</strong> <c:out value="${listerror}"/>
                        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
                        <% request.getSession().removeAttribute("listerror"); %>
                    </div>
                </c:when>
                <c:when test="${!empty removeerror}">
                    <div class="alert alert-danger error-alert alert-dismissible fade show" role="alert">
                        <strong>Error:</strong> <c:out value="${removeerror}"/>
                        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
                        <% request.getSession().removeAttribute("removeerror"); %>
                    </div>
                </c:when>
                <c:when test="${!empty downloadingingerror}">
                    <div class="alert alert-danger error-alert alert-dismissible fade show" role="alert">
                        <strong>Error:</strong> <c:out value="${downloadingingerror}"/>
                        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
                        <% request.getSession().removeAttribute("downloadingingerror"); %>
                    </div>
                </c:when>
                <c:when test="${!empty searcherror}">
                    <div class="alert alert-danger error-alert alert-dismissible fade show" role="alert">
                        <strong>Error:</strong> <c:out value="${searcherror}"/>
                        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
                        <% request.getSession().removeAttribute("searcherror"); %>
                    </div>
                </c:when>
                <c:otherwise>
                    <div class="alert alert-warning error-alert alert-dismissible fade show" role="alert">
                        All uploaded data and generated results are deleted after 30 minutes due to limited memory.
                        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
                    </div>
                </c:otherwise>
            </c:choose>
        </div>
    </div>
</div>

<!-- Scripts -->
<script src="js/jquery-3.6.0.min.js"></script>
<script src="js/begin.js?v=20260929-gene-details"></script>
<script>
window.APP_BASE = '<%= request.getContextPath() %>';

document.getElementById('uploadForm').addEventListener('submit', function() {
    const btn = document.getElementById('uploadButton');
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span> Uploading...`;
});

document.getElementById('analysisForm').addEventListener('submit', function() {
    const btn = document.getElementById('analyseButton');
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span> Analysing...`;
});

// ✅ Initialize all tooltips with fade animation
document.addEventListener('DOMContentLoaded', function () {
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.forEach(function (tooltipTriggerEl) {
        new bootstrap.Tooltip(tooltipTriggerEl, {
            animation: true // smooth fade
        });
    });
});

</script>
<!-- Bootstrap 5.3 JS 
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
-->
