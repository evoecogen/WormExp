package com.demo.struts.actions;

import com.dem.test.ResultTable;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpSession;
import org.apache.struts.action.Action;
import org.apache.struts.action.ActionForm;
import org.apache.struts.action.ActionForward;
import org.apache.struts.action.ActionMapping;
import java.util.LinkedHashMap;
import java.io.File;
import java.io.FileInputStream;
import java.io.ObjectInputStream;
import java.nio.file.Paths;

public class UpdateDatasetAction extends Action {

    @Override
    public ActionForward execute(ActionMapping mapping,
                                ActionForm form,
                                HttpServletRequest request,
                                HttpServletResponse response)
            throws Exception {

        HttpSession session = request.getSession();
        String datasetId = request.getParameter("datasetId");

        if (datasetId == null || datasetId.trim().isEmpty()) {
            session.setAttribute("listerror", "No dataset selected");
            response.setStatus(HttpServletResponse.SC_BAD_REQUEST);
            response.getWriter().write("No dataset selected");
            return null;
        }

        // Store datasetId in session (used elsewhere for caching)
        session.setAttribute("datasetId", datasetId);

        // Load or generate ResultTable for the selected dataset
        ResultTable resultTable = loadResultTable(datasetId);
        if (resultTable == null) {
            session.setAttribute("listerror", "Failed to load dataset: " + datasetId);
            response.setStatus(HttpServletResponse.SC_BAD_REQUEST);
            response.getWriter().write("Failed to load dataset: " + datasetId);
            return null;
        }

        // Update session map
        LinkedHashMap<String, ResultTable> rtc = (LinkedHashMap<String, ResultTable>) session.getAttribute("ResultsTable");
        if (rtc == null) {
            rtc = new LinkedHashMap<>();
        }
        rtc.put("org", resultTable);
        session.setAttribute("ResultsTable", rtc);

        getServlet().getServletContext().log("Updated ResultTable for datasetId=" + datasetId +
            ", rows=" + (resultTable.getIndex() != null ? resultTable.getIndex().length : 0));

        // Redirect to table.jsp (preserve original behavior)
        return new ActionForward("/table.jsp", true);
    }

    /**
     * Load a ResultTable for a given datasetId.
     * Behavior:
     *  - sanitize datasetId to avoid path traversal
     *  - look for WEB-INF/datasets/{safeId}.ser
     *  - deserialize and verify type
     *  - return null on any error (and log details)
     */
    private ResultTable loadResultTable(String datasetId) {
        if (datasetId == null) {
            getServlet().getServletContext().log("loadResultTable: null datasetId");
            return null;
        }

        // sanitize: only allow filename portion and safe chars
        String raw = Paths.get(datasetId).getFileName().toString();
        if (!raw.matches("[A-Za-z0-9._-]+")) {
            getServlet().getServletContext().log("loadResultTable: rejected datasetId (invalid characters): " + datasetId);
            return null;
        }
        String safeId = raw;

        String relPath = "/WEB-INF/datasets/" + safeId + ".ser";
        String realPath = getServlet().getServletContext().getRealPath(relPath);
        if (realPath == null) {
            getServlet().getServletContext().log("loadResultTable: getRealPath returned null for " + relPath);
            return null;
        }

        File file = new File(realPath);
        if (!file.exists() || !file.isFile()) {
            getServlet().getServletContext().log("loadResultTable: dataset file not found: " + realPath);
            return null;
        }

        try (FileInputStream fis = new FileInputStream(file);
             ObjectInputStream ois = new ObjectInputStream(fis)) {

            Object obj = ois.readObject();
            if (obj instanceof ResultTable) {
                ResultTable rt = (ResultTable) obj;
                getServlet().getServletContext().log("Loaded ResultTable for datasetId=" + safeId +
                    ", rows=" + (rt.getIndex() != null ? rt.getIndex().length : 0));
                return rt;
            } else {
                getServlet().getServletContext().log("loadResultTable: deserialized object is not a ResultTable for " + realPath +
                    " (class=" + (obj != null ? obj.getClass().getName() : "null") + ")");
                return null;
            }

        } catch (ClassNotFoundException cnf) {
            getServlet().getServletContext().log("loadResultTable: class not found while reading " + realPath + ": " + cnf.getMessage());
        } catch (Exception e) {
            getServlet().getServletContext().log("loadResultTable: error reading " + realPath + ": " + e.getMessage());
        }
        return null;
    }
}
