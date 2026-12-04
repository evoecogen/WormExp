<%@ taglib uri="http://struts.apache.org/tags-tiles" prefix="tiles" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/fmt" prefix="fmt" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  
  <!-- Bootstrap 5 CSS -->
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <!-- Bootstrap Icons -->
  <link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.css" rel="stylesheet">
  
  <!-- Custom CSS (load after Bootstrap) -->
  <link rel="stylesheet" type="text/css" href="css/webapp.css"/>
  <link rel="stylesheet" type="text/css" href="css/begin.css"/>
  <link rel="stylesheet" href="css/table-enhancements.css">
  <style>
    .wormexp-main {
      flex: 1 0 auto;
      min-width: 0;
      padding-bottom: 1.5rem;
    }
    .wormexp-footer {
      flex-shrink: 0;
    }
  </style>
  
  <!-- JavaScript Libraries -->
  <script src="js/jquery-3.6.0.min.js"></script>
  <script src="js/imutils.js"></script>
  <script src="js/func.js"></script>
  
  <!-- Page Metadata -->
  <tiles:importAttribute name="pageName" scope="request"/>
  <fmt:message key="${pageName}.title" var="pageNameTitle"/>
  <meta name="keywords" content="C. elegans; Bioinformatics; Gene set enrichment" />
  <meta name="description" content="WormExp integrates many published data for C. elegans. You can run flexible queries, export results and analyse lists of data." />
  
  <title>
    <c:choose>
      <c:when test="${empty pageName}">
        <c:out value="${WE_PROPERTIES['project.title']}"/>
      </c:when>
      <c:otherwise>
        <c:out value="${WE_PROPERTIES['project.title']}: ${pageNameTitle}"/>
      </c:otherwise>
    </c:choose>
  </title>
  
  <link rel="shortcut icon" type="image/x-icon" href="favicon.ico"/>
</head>
<body class="d-flex flex-column min-vh-100">
  <!-- Header -->
  <tiles:insert attribute="header"/>
  
  <!-- Main Content -->
  <main class="wormexp-main">
    <tiles:insert attribute="body"/>
  </main>
  
  <!-- Footer -->
  <tiles:insert attribute="footer"/>
  
  <!-- Bootstrap JS Bundle with Popper -->
  <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
  
  <!-- Optional Development Script -->
  <!--
  <script>
  "undefined"==typeof CODE_LIVE&&(!function(e){
    var t={nonSecure:"54343",secure:"54344"},
        c={nonSecure:"http://",secure:"https://"},
        r={nonSecure:"127.0.0.1",secure:"gapdebug.local.genuitec.com"},
        n="https:"===window.location.protocol?"secure":"nonSecure";
    script=e.createElement("script"),
    script.type="text/javascript",
    script.async=!0,
    script.src=c[n]+r[n]+":"+t[n]+"/codelive-assets/bundle.js",
    e.getElementsByTagName("head")[0].appendChild(script)
  }(document),CODE_LIVE=!0);
  </script>
  -->
</body>
</html>
