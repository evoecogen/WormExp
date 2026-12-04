package com.demo.struts.actions;

import com.dem.test.GeneUniverseSummary;
import com.dem.test.ResultTable;
import java.util.Map;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import org.apache.struts.action.*;

/** Serves the exact effective universe for this session, without filesystem paths. */
public class UniverseDownloadAction extends Action {
    @Override
    public ActionForward execute(ActionMapping mapping, ActionForm form, HttpServletRequest request,
                                 HttpServletResponse response) throws Exception {
        Map<String, ResultTable> results = (Map<String, ResultTable>) request.getSession().getAttribute("ResultsTable");
        GeneUniverseSummary summary = results == null || results.get("org") == null ? null : results.get("org").getUniverseSummary();
        if (summary == null) { response.sendError(404, "Universe summary is unavailable; rerun enrichment."); return null; }
        String kind = request.getParameter("kind");
        if (!"members".equals(kind) && !"summary".equals(kind)) {
            response.sendError(400, "Choose members or summary."); return null;
        }
        response.setCharacterEncoding("UTF-8");
        response.setContentType("text/tab-separated-values; charset=UTF-8");
        response.setHeader("Content-Disposition", "attachment; filename=\"gene_universe_" + kind + ".tsv\"");
        response.getWriter().write("members".equals(kind) ? summary.getMembersTsv() : summary.getSummaryTsv());
        return null;
    }
}
