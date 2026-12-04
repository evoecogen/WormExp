<%@ page language="java" import="java.util.*" pageEncoding="UTF-8"%>
<%@ page import="com.dem.test.ResultTable" %>
<%@ taglib uri="/WEB-INF/struts-html.tld" prefix="html" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>
<%
    int topcount = 10, restsize = 0;
    double pcut = 0.2;
    if(request.getParameter("escore") != null) pcut = Double.parseDouble(request.getParameter("escore"));
    if(request.getParameter("top") != null) topcount = Integer.parseInt(request.getParameter("top"));
    request.setAttribute("topcount", topcount);
    request.setAttribute("pcut", pcut);
    String[] tfsetname = null, tfreflink = null;
    Integer[] tfcounts = null, tfinds = null;
    Double[] tfbh = null;
    String[] pns = {"Positive", "Negative"};
    LinkedHashMap<String, ResultTable> rtc = null;
    ResultTable clustab = null, rts = null;
    if(request.getSession().getAttribute("ResultsTable") != null) {
        rtc = (LinkedHashMap<String, ResultTable>)request.getSession().getAttribute("ResultsTable");
        clustab = (ResultTable) request.getSession().getServletContext().getAttribute("clustabs");
        rts = rtc.get("tfs");
        if(rts != null) {
            tfsetname = rts.getSetname();
            tfreflink = rts.getRefs();
            tfcounts = rts.getCounts();
            tfinds = rts.getIndex();
            tfbh = rts.getBH();
            restsize = tfbh.length;
        }
    }
    // Build the Cytoscape XML string
    StringBuilder varMC = new StringBuilder();
    varMC.append("<graphml><key id=\"label\" for=\"all\" attr.name=\"label\" attr.type=\"string\"/>")
         .append("<key id=\"weight\" for=\"node\" attr.name=\"weight\" attr.type=\"double\"/>")
         .append("<key id=\"d1\" for=\"node\" attr.name=\"shape\" attr.type=\"string\"/>")
         .append("<key id=\"d0\" for=\"all\" attr.name=\"color\" attr.type=\"string\"/>")
         .append("<graph edgedefault=\"directed\">")
         .append("<node id=\"1\"><data key=\"label\">Input</data><data key=\"weight\">2.5</data><data key=\"d0\">3</data><data key=\"d1\">2</data></node>");
    StringBuilder nod = new StringBuilder(), edg = new StringBuilder();
    if (tfbh != null) {
        for(int j = 0; j < restsize; j++) {
            if(Math.abs(tfbh[j]) < pcut) continue;
            String stats = tfreflink[j];
            String signf = stats.equals("") ? "2" : "1";
            nod.append("<node id=\"").append(j+2).append("\">")
               .append("<data key=\"label\">").append(tfsetname[j]).append("</data>")
               .append("<data key=\"weight\">1</data>")
               .append("<data key=\"d0\">").append(signf).append("</data>")
               .append("<data key=\"d1\">1</data>")
               .append("</node>");
            signf = (tfcounts[j] == 1) ? "2" : "1";
            edg.append("<edge source=\"1\" target=\"").append(j+2).append("\">")
               .append("<data key=\"d0\">").append(signf).append("</data>")
               .append("</edge>");
        }
    }
    varMC.append(nod).append(edg).append("</graph></graphml>");
    // Escape for JS
    String cytoscapeXml = varMC.toString().replace("\"", "\\\"").replace("\n", "");
%>
<!DOCTYPE html>
<html>
<head>
    <title>Cytoscape TFs</title>
    <link rel="stylesheet" href="css/tfstable.css">
    <!-- Use only one jQuery version -->
    <script src="js/jquery-3.6.0.min.js"></script>
    <script src="js/min/json2.min.js"></script>
    <script src="js/min/AC_OETags.min.js"></script>
    <script src="js/min/cytoscapeweb.min.js"></script>
    <script>
        // Pass the XML data to JS as a global variable
        window.cytoscapeXml = "<%= cytoscapeXml %>";
    </script>
    <script src="js/tfstable-vis.js"></script>
    <script src="js/tfstable-checkbox.js"></script>
</head>
<body>
<form id="headerform" action="TFsTable.do" method="get">
<table id="resheader">
<tr>
     <td><label>Top</label> </td>
     <td><input class='options' type='text' name="top" value="${topcount}" /></td>
     <td><label>EnrichScore</label> </td>
     <td><input class='options' type='text' name="escore" value="${pcut}" /></td>
     <td><input type="submit" value="Refresh the results"/> will update the result as below!</td>
</tr>
</table>
</form>
<%
    if(rts != null) {
%>
<div id="cytoscap">
    <div id="tablef">
        <form action='Download.do' method='POST'>
        <table id="tabbody">
            <tr>
                <td colspan=2>Top of enriched TFs: <%= topcount %></td>
                <td colspan=2><input id='idselect' name='input'  type='submit' value='DownloadTFs'/></td>
            </tr>
            <tr class="title">
                <td>TF name</td>
                <td>Regulation</td>
                <td>Realdata</td>
                <td>EnrichScore</td>
            </tr>
<%
        int bufcount = 0;
        for (int i = 0; i < tfsetname.length; ++i) {
            if(Math.abs(tfbh[i]) > pcut) {
                bufcount++;
%>
            <tr class="<%= (bufcount % 2 == 0) ? "even" : "odd" %>">
                <td><%= tfsetname[i] %></td>
                <td><%= pns[tfcounts[i]] %></td>
                <td><%= tfreflink[i] %></td>
                <td><%= String.format("%.2g", tfbh[i]) %></td>
            </tr>
<%
                if(bufcount > topcount) break;
            }
        }
%>
            <tr>
                <td colspan=4>
                    <form target='_blank' action='ShowCluster.do' method='POST'>
                        <input id='idselect' name='input'  type='submit' value='Showdetails'/>
                    </form>
                </td>
            </tr>
            <tr class="title">
                <td><input type='checkbox' id='checkAll' checked>Cluster</td>
                <td>TF family</td>
                <td>TF in Worm</td>
                <td>Ref function</td>
            </tr>
<%
        String[] ccate = clustab.getCategory();
        String[] cnam = clustab.getSetname();
        String[] cfunc = clustab.getRefs();
        for (int j = 0; j < tfinds.length; ++j) {
            int i = tfinds[j];
            String clinks = "ShowCluster.do?Clusselect=" + Integer.toString(i);
%>
            <tr class="<%= (j % 2 == 0) ? "even" : "odd" %>">
                <td>
                    <input type='checkbox' name='Clusselect' class='set-element' value='<%= i %>' checked>
                    <a href="<%= clinks %>" target="_blank">C<%= (i+1) %></a>
                </td>
                <td><%= cnam[i] %></td>
                <td><%= ccate[i] %></td>
                <td><%= cfunc[i] %></td>
            </tr>
<%
        }
%>
        </table>
        </form>
    </div>
    <div id="cytoscapeweb"></div>
</div>
<%
    }
%>
</body>
</html>