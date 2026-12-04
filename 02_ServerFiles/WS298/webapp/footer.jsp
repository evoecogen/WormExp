<%@ page contentType="text/html; charset=UTF-8" pageEncoding="UTF-8" %>
<%@ taglib uri="/WEB-INF/struts-tiles.tld" prefix="tiles" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/fmt" prefix="fmt" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>

<!-- Modern Footer -->
<footer class="wormexp-footer container-md px-0 mx-auto py-3 border-top" style="max-width: 83.33333%;">
  <!-- Feedback Section -->
  <c:if test="${pageName != 'contact'}">
    <div class="text-center mb-3">
      <div class="d-inline-block p-2 bg-light rounded">
        <a href="mailto:hschulenburg@zoologie.uni-kiel.de" class="text-decoration-none">
          <h6 class="mb-1"><fmt:message key="feedback.title"/></h6>
        </a>
        <p class="small mb-0">
          Please cite
          <a href="http://bioinformatics.oxfordjournals.org/content/early/2015/11/11/bioinformatics.btv667.long" 
             target="_blank" class="text-decoration-none">
            <em>Yang et al. Bioinformatics, 2015: btv667</em>
          </a>
          if you use WormExp!
        </p>
      </div>
    </div>
  </c:if>

  <!-- Powered By Section -->
  <div class="text-center mb-3">
    <p class="small text-muted mb-2">Powered by</p>
    <div class="d-flex justify-content-center gap-4">
      <a href="http://intermine.org" target="_blank" title="InterMine">
        <img src="img/intermine-footer-logo.png" alt="InterMine logo" height="25" class="img-fluid">
      </a>
      <a href="https://www.wormbase.org/#012-34-5" target="_blank" title="WormBase">
        <img src="img/wormbase-image2.png" alt="WormBase logo" height="35" class="img-fluid">
      </a>
    </div>
  </div>

  <!-- Footer Links -->
  <div class="text-center pt-2 border-top">
    <div class="d-flex flex-column flex-md-row justify-content-center align-items-center gap-3">
      <!-- <span class="small text-primary">© WormExp 2025</span> -->
      <a href="mailto:hschulenburg@zoologie.uni-kiel.de" class="small text-decoration-none">Contact</a>
      <a href="http://www.intermine.org" target="_blank" class="small text-decoration-none">InterMine</a>
      <a href="http://www.uni-kiel.de/zoologie/evoecogen/" target="_blank" class="small text-decoration-none">EvoEcoGen</a>
    </div>
  </div>
</footer>

<style>
  .footer-links a, .text-primary {
    transition: color 0.2s ease;
    color: #0d6efd;
  }
  .footer-links a:hover, .text-primary:hover {
    color: #0b5ed7 !important;
    text-decoration: underline !important;
  }
</style>
