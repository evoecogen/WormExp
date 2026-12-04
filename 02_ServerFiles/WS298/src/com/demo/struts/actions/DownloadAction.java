package com.demo.struts.actions;

import com.dem.test.ResultTable;
import com.dem.test.ResultTsv;
import com.demo.util.UploadedGeneDetails;
import org.apache.struts.action.Action;
import org.apache.struts.action.ActionForm;
import org.apache.struts.action.ActionForward;
import org.apache.struts.action.ActionMapping;

import javax.servlet.ServletOutputStream;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpSession;
import java.io.PrintWriter;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Locale;

public class DownloadAction extends Action {

    @Override
    public ActionForward execute(ActionMapping mapping,
                                 ActionForm form,
                                 HttpServletRequest request,
                                 HttpServletResponse response)
            throws Exception {

        HttpSession session = request.getSession();
        String datasetId = request.getParameter("datasetId");
        String[] input = request.getParameterValues("input");
        if (input != null && input.length == 1 && ("rid".equals(input[0]) || "wid".equals(input[0]))) {
            Object checked = session.getAttribute("TestList");
            if (checked == null) { response.sendError(404, "The uploaded gene list has expired. Upload it again."); return null; }
            boolean known = "rid".equals(input[0]);
            UploadedGeneDetails annotations = UploadedGeneDetails.forApplication(request.getServletContext());
            UploadedGeneDetails.download(response, annotations.rows(checked, known), known);
            return null;
        }

        if ((input == null || input.length == 0 || !"Download".equals(input[0])) &&
            (datasetId == null || datasetId.trim().isEmpty())) {

            session.setAttribute("listerror", "Error: No dataset selected.");
            return new ActionForward("/ResTable.do", true);
        }

        if (datasetId != null && !datasetId.trim().isEmpty()) {
            refreshResultTable(session, datasetId);
        }

        @SuppressWarnings("unchecked")
        LinkedHashMap<String, ResultTable> rtc =
                (LinkedHashMap<String, ResultTable>) session.getAttribute("ResultsTable");

        if (rtc == null || rtc.get("org") == null) {
            session.setAttribute("listerror", "No results available.");
            return new ActionForward("/ResTable.do", true);
        }

        ResultTable rt = rtc.get("org");

        String[] selectedRows = request.getParameterValues("Setselect");
        String[] packedRows = request.getParameterValues("SetselectPacked");
        if (packedRows != null) {
            if (packedRows.length != 1 || selectedRows != null) {
                response.sendError(400, "Invalid result row selection.");
                return null;
            }
            // A single field avoids the servlet container's form parameter limit.
            selectedRows = packedRows[0].split(",", -1);
        }
        if (selectedRows == null || selectedRows.length == 0) {
            session.setAttribute("listerror", "No items selected.");
            return new ActionForward("/ResTable.do", true);
        }

        String[] ids = request.getParameterValues("IDselect");
        boolean includeOverlap = false, includeUid1 = false, includeUid2 = false;

        if (ids != null) {
            for (String id : ids) {
                if ("overlapped".equals(id)) includeOverlap = true;
                if ("uid1".equals(id)) includeUid1 = true;
                if ("uid2".equals(id)) includeUid2 = true;
            }
        }

        String body;
        try {
            int[] rows = Arrays.stream(selectedRows).mapToInt(Integer::parseInt).toArray();
            UploadedGeneDetails annotations = UploadedGeneDetails.forApplication(request.getServletContext());
            body = ResultTsv.renderWithSymbols(rt, rows, includeOverlap, includeUid1, includeUid2,
                annotations::geneSymbol);
        } catch (IllegalArgumentException error) {
            response.sendError(400, "Invalid selected result row.");
            return null;
        }
        response.setCharacterEncoding("UTF-8");
        response.setContentType("text/tab-separated-values; charset=UTF-8");
        response.setHeader("Content-Disposition", "attachment; filename=\"ResultsTable.tsv\"");
        response.setHeader("X-WormExp-Exported-Rows", Integer.toString(selectedRows.length));
        response.getWriter().write(body);
        return null;
    }

    private void refreshResultTable(HttpSession session, String datasetId) {
        // your existing implementation
    }

    private String s(Object v) { return v == null ? "" : v.toString(); }
    private int i(Integer v) { return v == null ? 0 : v; }
    private String d(Double v) { return v == null ? "" : String.format(Locale.US, "%.4g", v); }
    private String join(ArrayList<String> list) {
        return (list == null || list.isEmpty()) ? "" : String.join(";", list);
    }
}
