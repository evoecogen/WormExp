<%@ page language="java" import="java.util.*" pageEncoding="UTF-8"%>
<%@ page import="com.dem.test.ResultTable" %>
<%@ page import="java.lang.*" %>
<%@ taglib uri="/WEB-INF/struts-html.tld" prefix="html" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>

<%
   ResultTable clustab = (ResultTable) request.getSession().getServletContext().getAttribute("clustabs");
   String[] input = request.getParameterValues("Clusselect");
   if (input == null) {
%>
     <p class="error">Error: Cluster ID is empty!</p>
<%
     request.getSession().removeAttribute("listerror");
   } else {
      Integer[] sts = clustab.getIndex();
      String[] setname = clustab.getSetname();
      String[] catename = clustab.getCategory();
      String[] reflink = clustab.getRefs();
      String[] infos = clustab.getInfos();
      Integer[] ends = clustab.getCounts();
%>
     <table id="tabbody">
       <tr class="title">
         <td>Cluster</td>
         <td>TF family</td>
         <td>TF in Worm</td>
         <td>Inferred function</td>
         <td>GO terms</td>
         <td colspan="5">Logos</td>
       </tr>
<%
      for (int j = 0; j < input.length; ++j) {
         int i = Integer.parseInt(input[j]);
%>
       <tr class="<%= (j % 2 == 0) ? "even" : "odd" %>">
         <td>C_<%= (i + 1) %></td>
         <td><%= setname[i] %></td>
         <td><%= catename[i] %></td>
         <td><%= reflink[i] %></td>
         <td><%= infos[i] %></td>
         <td colspan="5">
<%
         String[] lineVariables = setname[i].split("/");
         for (String s : lineVariables) {
            if (!"NA".equals(s)) {
%>
           <div class="limg">
             <img class="limg" src="logo/C<%= (i + 1) %>_<%= s %>.jpg" alt="<%= s %>" />
             <span><%= s %></span>
           </div>
<%
            }
         }
%>
         </td>
       </tr>
<%
      }
%>
     </table>
<%
   }
%>