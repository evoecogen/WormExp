<%@ page language="java" import="java.util.*" pageEncoding="UTF-8"%>
<%@ page import="com.dem.test.ResultTable" %>
<%@ page import="java.lang.*" %>
<!DOCTYPE html>
<html>
<head>
    <title>Search Table</title>
    <link rel="stylesheet" href="styles.css">
</head>
<body>
<%
   if(request.getSession().getAttribute("searcherror") != null) {
%>
      <p class="error">Error: <%= request.getSession().getAttribute("searcherror") %></p>
<%
      request.getSession().removeAttribute("searcherror");
   } else if(request.getSession().getAttribute("SearchTable") == null) {
      if(request.getSession().getAttribute("searchtablenull") != null) {
%>
        <p class="error">There is no result! Please check the key words and input gene ids!</p>
<%
        request.getSession().removeAttribute("searchtablenull");
      } else {
%>
        <p class="error">There is no result! It might be deleted due to a long time or wrong keywords! Please upload list and run the search again!</p>
<%
      }
   } else {
      ResultTable rt = (ResultTable)request.getSession().getAttribute("SearchTable");
      Boolean vterm = rt.getVterms();
      if(vterm) {
        ArrayList<String> colnames = rt.getColnames();
        Integer[] counts = rt.getCounts();
        int setsize = colnames.size();
%>
        <form action="Download.do" method="POST">
        <table id="tabbody">
          <tr>
            <td colspan="1">Total of Dataset: <%= setsize %></td>
            <td colspan="1"><input id="idselect" name="input" type="submit" value="DownloadSet"/></td>
          </tr>
          <tr class="title">
            <td><input type="checkbox" id="checkAll" checked> SetID(select/unselect all)</td>
            <td>Setsize</td>
          </tr>
<%
        for (int j = 0; j < setsize; ++j) {
%>
          <tr class="<%= (j % 2 == 0) ? "even" : "odd" %>">
            <td>
              <input type="checkbox" name="Setselect" class="set-element" value="<%= colnames.get(j) %>" checked>
              <%= colnames.get(j) %>
            </td>
            <td><%= counts[j] %></td>
          </tr>
<%
        }
%>
        </table>
        </form>
<%
      } else {
        ArrayList<String> colnames = rt.getColnames();
        ArrayList<String> rownames = rt.getRownames();
        Integer[][] indicators = rt.getIndicator();
        int setsize = colnames.size(), gsize = rownames.size();
        int pcol = setsize > 6 ? 6 : setsize, prow = gsize > 100 ? 100 : gsize;
%>
        <table id="tabbody">
          <tr>
            <td colspan="6">Total of Dataset: <%= setsize %></td>
            <td colspan="3"><a href="Download.do?input=search">Download this table...</a></td>
          </tr>
          <tr class="title">
            <td>GeneID</td>
<%
        for(int i = 0; i < pcol; i++) {
%>
            <td><%= colnames.get(i) %></td>
<%
        }
        if(pcol != setsize) {
%>
            <td>More in file...</td>
<%
        }
%>
          </tr>
<%
        for (int j = 0; j < prow; ++j) {
%>
          <tr class="<%= (j % 2 == 0) ? "even" : "odd" %>">
            <td><%= rownames.get(j) %></td>
<%
          for(int i = 0; i < pcol; i++) {
%>
            <td><%= indicators[j][i] %></td>
<%
          }
          if(pcol != setsize) {
%>
            <td>...</td>
<%
          }
%>
          </tr>
<%
        }
        if(gsize != prow) {
%>
          <tr>
            <td>More in file...</td>
<%
          for(int i = 0; i < pcol; i++) {
%>
            <td>...</td>
<%
          }
          if(pcol != setsize) {
%>
            <td>...</td>
<%
          }
%>
          </tr>
<%
        }
%>
        </table>
<%
      }
   }
%>
<!-- JavaScript references go here, at the end of body -->
<script src="js/jquery-3.6.0.min.js"></script>
<script src="js/searchtable.js"></script>
</body>
</html>