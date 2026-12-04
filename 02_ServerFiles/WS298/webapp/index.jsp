<!-- <%@ page language="java" contentType="text/html; charset=UTF-8" pageEncoding="UTF-8"%>
<%
    String redirectURL = request.getContextPath() + "/index.do";
    response.sendRedirect(redirectURL);
%>
-->

<%@ page language="java" contentType="text/html; charset=UTF-8" pageEncoding="UTF-8"%>
<%@ taglib prefix="c" uri="http://java.sun.com/jsp/jstl/core" %>

<%
    // TEMPORARY TEST VALUE
    // If the session doesn't have RID yet, set a sample one so links appear
    if (session.getAttribute("rid") == null) {
        session.setAttribute("rid", "12345"); // Replace with real value later
    }
%>

<h1>Welcome to the Begin Page</h1>

<p>Debug RID value: <strong>${sessionScope.rid}</strong></p>

<c:if test="${not empty sessionScope.rid}">
  <c:url var="seeDetailsUrl" value="/ShowID.do">
    <c:param name="input" value="${sessionScope.rid}" />
  </c:url>
  <c:url var="saveFileUrl" value="/Download.do">
    <c:param name="input" value="${sessionScope.rid}" />
  </c:url>
  <c:url var="deleteUrl" value="/Remove.do">
    <c:param name="input" value="${sessionScope.rid}" />
  </c:url>

  <div class="card-footer">
    <a href="${seeDetailsUrl}">See details</a> |
    <a href="${saveFileUrl}">Save as a file</a> |
    <a href="${deleteUrl}" class="text-danger">Delete</a>
  </div>
</c:if>
