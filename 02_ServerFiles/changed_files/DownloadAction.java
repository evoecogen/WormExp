package com.demo.struts.actions;

import com.dem.test.ResultTable;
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

        // Set response headers for TSV masquerading as XLS
        response.setContentType("application/vnd.ms-excel");
        response.setHeader("Content-Disposition", "attachment; filename=ResultsTable.xls");

        ServletOutputStream sos = response.getOutputStream();
        PrintWriter out = new PrintWriter(sos);

        // Header
        out.print("Description\tTerm\tCounts\tListSize\tPopHit\tPopSize\tPvalue\tBonferroni\tFDR\t");

        if (includeOverlap) out.print("OverlappedID\t");
        if (includeUid1) out.print("uniqueIDofInput\t");
        if (includeUid2) out.print("uniqueIDofCuratedset\t");

        out.println("Refs");

        // Extract arrays
        Integer[] index = rt.getIndex();
        String[] setNames = rt.getSetname();
        String[] descriptions = rt.getDescription();
        @SuppressWarnings("unchecked")
        ArrayList<String>[] overlapIds = rt.getOverlapID();
        @SuppressWarnings("unchecked")
        ArrayList<String>[] uid1s = rt.getuID1();
        @SuppressWarnings("unchecked")
        ArrayList<String>[] uid2s = rt.getuID2();
        String[] refLinks = rt.getRefs();
        Integer[] counts = rt.getCounts();
        Integer[] setSizes = rt.getSizeofSet();
        int popSize = rt.getPopsize();
        int testSize = rt.getTestSize();
        Double[] pval = rt.getPvalue();
        Double[] bon = rt.getBonferroni();
        Double[] fdr = rt.getBH();

        // Write rows
        for (String rowIndex : selectedRows) {
            try {
                int idx = Integer.parseInt(rowIndex);
                int dataIdx = index[idx];

                out.print(s(descriptions[dataIdx]) + "\t");
                out.print(s(setNames[dataIdx]) + "\t");
                out.print(i(counts[dataIdx]) + "\t");
                out.print(testSize + "\t");
                out.print(i(setSizes[dataIdx]) + "\t");
                out.print(popSize + "\t");
                out.print(d(pval[dataIdx]) + "\t");
                out.print(d(bon[dataIdx]) + "\t");
                out.print(d(fdr[dataIdx]) + "\t");

                if (includeOverlap) out.print(join(overlapIds[dataIdx]) + "\t");
                if (includeUid1) out.print(join(uid1s[dataIdx]) + "\t");
                if (includeUid2) out.print(join(uid2s[dataIdx]) + "\t");

                out.println(s(refLinks[dataIdx]));

            } catch (Exception ignored) {}
        }

        out.flush();
        out.close();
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
