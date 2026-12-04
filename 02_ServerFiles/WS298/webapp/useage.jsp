<%@ page language="java" import="java.util.*" pageEncoding="utf-8"%>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/fmt" prefix="fmt" %>
<%@ taglib uri="/WEB-INF/struts-html.tld" prefix="html" %>
<%@ taglib uri="/WEB-INF/struts-tiles.tld" prefix="tiles" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/functions" prefix="fn" %>
<%@ taglib tagdir="/WEB-INF/tags" prefix="im"%>
<%@ taglib uri="/WEB-INF/functions.tld" prefix="imf" %>
<%
String path = request.getContextPath();
String basePath = request.getScheme()+"://"+request.getServerName()+":"+request.getServerPort()+path+"/";
%>
<!DOCTYPE HTML>
<html>
  <head>
    <base href="<%=basePath%>">
    <meta charset="UTF-8">
    <title>My JSP 'useage.jsp' starting page</title>
    <meta http-equiv="pragma" content="no-cache">
    <meta http-equiv="cache-control" content="no-cache">
    <meta http-equiv="expires" content="0">    
    <meta name="keywords" content="keyword1,keyword2,keyword3">
    <meta name="description" content="This is my page">
    <link rel="stylesheet" type="text/css" href="styles.css">
    <script src="js/jquery-3.6.0.min.js"></script>
    <script src="js/useage.js"></script>
    <!-- Pass dynamic placeholders to JS in a safe way -->
    <script>
      window.useagePlaceholder = "<c:out value='${WEB_PROPERTIES['begin.searchBox.example']}' />";
      window.useagePlaceholderTextarea = "e.g. <c:out value='${WEB_PROPERTIES['bag.example.identifiers']}' />";
    </script>
  </head>
  <body>
    This is my JSP page.<br>
    <div id="tab-content">
      <div id="try"></div>
      <!-- templates content -->
      <c:forEach var="item" items="${wetabs}">
        <div id="content${item.key}" class="content">
          <c:forEach var="row" items="${item.value}">
            <c:choose>
              <c:when test="${row.key == 'identifier'}">
                <c:set var="aspectTitle" value="${row.value}"/>
              </c:when>
              <c:when test="${row.key == 'description'}">
                <p><c:out value="${row.value}" />&nbsp;<a href="dataCategories.do">Read more</a></p><br/>
              </c:when>
              <c:when test="${row.key == 'name'}">
                <p>Query for <c:out value="${fn:toLowerCase(row.value)}" />:</p>
              </c:when>
              <c:when test="${row.key == 'templates'}">
                <ul>
                  <c:forEach var="template" items="${row.value}">
                    <li>
                      <a href="template.do?name=${template.name}&scope=global">
                        <c:out value="${fn:replace(template.title,'-->','&nbsp;<img src=&quot;images/icons/green-arrow-16.png&quot; style=&quot;vertical-align:bottom&quot;>&nbsp;')}" escapeXml="false" />
                      </a>
                    </li>
                  </c:forEach>
                </ul>
                <p class="more"><a href="templates.do?filter=${aspectTitle}">More queries</a></p>
              </c:when>
            </c:choose>
          </c:forEach>
        </div>
      </c:forEach>
    </div>
    <!-- The menu table should be present for the JS to work -->
    <table id="menu">
      <tr>
        <td><div id="span1">Tab 1</div></td>
        <td><div id="span2">Tab 2</div></td>
        <!-- Add more tabs as needed -->
      </tr>
    </table>
    <input id="actionsInput" type="text" />
    <textarea id="listInput"></textarea>
  </body>
</html>