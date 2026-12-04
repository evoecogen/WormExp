<%@ page contentType="text/html; charset=UTF-8" pageEncoding="UTF-8" %>
<%@ taglib uri="/WEB-INF/struts-tiles.tld" prefix="tiles" %>
<%@ taglib uri="/WEB-INF/struts-html.tld" prefix="html" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/fmt" prefix="fmt" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/functions" prefix="fn" %>
<%@ taglib tagdir="/WEB-INF/tags" prefix="im"%>
<html:xhtml/>
<tiles:importAttribute name="fixedLayout" ignore="true" />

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
  .header-wrapper {
    display: flex;
    justify-content: center; /* Centers the container */
  }
  .header-content {
    max-width: 83.33333%;
    margin-left: 0.25rem; /* Pushes content right within centered container */
  }
</style>

<!-- Centered wrapper -->
<div class="header-wrapper">
  <!-- Header container with right push -->
  <div class="header-content">
    <!-- Main Header Content -->
    <div class="d-flex flex-column py-3 border-bottom">
      
      <!-- Logo and Title Group - Left aligned -->
      <!-- Logo and Title Group - Left aligned -->
        <div class="d-flex align-items-center mb-2">
          <a href="<%= request.getContextPath() %>/index.do" class="text-decoration-none" rel="NOFOLLOW">
            <img src="img/logo.png" width="40" height="40" alt="Logo" class="me-2"/>
          </a>
          <div class="d-flex flex-column">
            <div class="d-flex align-items-baseline">
            <h1 class="h4 mb-0 me-2">
              <html:link page="/index.do" styleClass="text-dark text-decoration-none">
                <c:out value="${WE_PROPERTIES['project.title']}" escapeXml="false"/>
              </html:link>
            </h1>
              <small class="text-muted fw-bold">
                <fmt:message key="header.version"/>
                <c:out value="${WE_PROPERTIES['project.ver']}" escapeXml="false"/>
              </small>
            </div>
            <p class="small text-muted mb-0">
              <c:out value="${WE_PROPERTIES['project.subTitle']}" escapeXml="false"/>
            </p>
          </div>
        </div>

        <!-- Enhanced Navigation Menu - Left aligned -->
        <fmt:message key="${pageName}.tab" var="tab" />
        <div class="mt-2" style="padding-left: 0.5rem;">
          <a href="<%= request.getContextPath() %>/index.do" class="nav-button d-inline-flex align-items-center ${tab == 'begin' ? 'active' : 'text-muted'}">
            <i class="bi bi-house-door me-2"></i>
            <fmt:message key="menu.begin"/>
          </a>
        </div>
    </div>
  </div>
</div>