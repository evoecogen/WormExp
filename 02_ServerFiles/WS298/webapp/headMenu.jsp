<%@ page contentType="text/html; charset=UTF-8" pageEncoding="UTF-8" %>
<%@ taglib uri="/WEB-INF/struts-tiles.tld" prefix="tiles" %>
<%@ taglib uri="/WEB-INF/struts-html.tld" prefix="html" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/fmt" prefix="fmt" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/functions" prefix="fn" %>
<%@ taglib tagdir="/WEB-INF/tags" prefix="im"%>

<!-- Modernized Header Container -->
<div class="container-md px-0 mx-auto" style="max-width: 83.33333%;">
  <!-- Top Navigation Links (if any) -->
  <c:set value="${WEB_PROPERTIES['header.links']}" var="headerLinks"/>
  <c:if test="${fn:length(headerLinks) > 0}">
    <div class="d-flex justify-content-end mb-2">
      <div class="btn-group btn-group-sm">
        <c:forEach var="entry" items="${headerLinks}" varStatus="status">
          <c:set value="header.links.${entry}" var="linkProp"/>
          <c:choose>
            <c:when test="${!empty WEB_PROPERTIES[linkProp]}">
              <a href="${WEB_PROPERTIES[linkProp]}" class="btn btn-outline-secondary">${entry}</a>
            </c:when>
            <c:otherwise>
              <a href="${WEB_PROPERTIES['project.sitePrefix']}/${entry}.shtml" 
                 class="btn btn-outline-secondary">${entry}</a>
            </c:otherwise>
          </c:choose>
        </c:forEach>
      </div>
    </div>
  </c:if>

  <!-- Main Header Content -->
  <div class="d-flex flex-column py-3 border-bottom">
    
    <!-- Logo and Title Group -->
    <div class="d-flex align-items-center mb-2">
      <a href="<%= request.getContextPath() %>/index.do" class="text-decoration-none" rel="NOFOLLOW">
        <img src="model/images/logo.png" width="40" height="40" alt="Logo" class="me-2"/>
      </a>
      <div class="d-flex flex-column">
        <div class="d-flex align-items-baseline">
          <h1 class="h4 mb-0 me-2">
            <html:link page="/index.do" styleClass="text-dark text-decoration-none">
              <c:out value="${WEB_PROPERTIES['project.title']}" escapeXml="false"/>
            </html:link>
          </h1>
          <small class="text-muted fw-bold">
            <fmt:message key="header.version"/>
            <c:out value="${WEB_PROPERTIES['project.releaseVersion']}" escapeXml="false"/>
          </small>
        </div>
        <p class="small text-muted mb-0">
          <c:out value="${WEB_PROPERTIES['project.subTitle']}" escapeXml="false"/>
        </p>
      </div>
    </div>
    
    <!-- Main Navigation Menu -->
    <fmt:message key="${pageName}.tab" var="tab" />
    <div class="ps-4 mt-2">
      <a href="<%= request.getContextPath() %>/index.do" 
         class="nav-button d-inline-flex align-items-center ${tab == 'begin' ? 'active' : 'text-muted'}">
        <i class="bi bi-house-door me-2"></i>
        <fmt:message key="menu.begin"/>
      </a>
    </div>
  </div>
</div>

<style>
  .nav-button {
    background-color: #f8f9fa;
    border: 1px solid #dee2e6;
    border-radius: 0.375rem;
    padding: 0.375rem 0.75rem;
    transition: all 0.2s ease;
  }
  .nav-button:hover {
    background-color: #e9ecef;
    text-decoration: none;
  }
  .nav-button.active {
    background-color: #e9ecef;
    font-weight: 500;
  }
</style>