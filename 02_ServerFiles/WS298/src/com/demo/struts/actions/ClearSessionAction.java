package com.demo.struts.actions;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpSession;
import org.apache.struts.action.Action;
import org.apache.struts.action.ActionForm;
import org.apache.struts.action.ActionForward;
import org.apache.struts.action.ActionMapping;

/**
 * Remove only application-specific attributes from the session (ResultsTable etc.)
 * while preserving the HTTP session itself (so login/auth data remains intact).
 */
public class ClearSessionAction extends Action {

    // attributes to remove from session when clearing results
    private static final String[] ATTRS_TO_CLEAR = new String[] {
        "ResultsTable", "datasetId", "listerror", "info" // add any other keys you use
    };

    @Override
    public ActionForward execute(ActionMapping mapping,
                                ActionForm form,
                                HttpServletRequest request,
                                HttpServletResponse response)
            throws Exception {

        HttpSession session = request.getSession(false);
        if (session == null) {
            // Nothing to clear; redirect to the table page
            if (getServlet() != null) {
                getServlet().getServletContext().log("ClearSessionAction: no existing session to clear");
            }
            return new ActionForward("/table.jsp", true);
        }

        // Clear only known app attributes (safer than full invalidate)
        for (String attr : ATTRS_TO_CLEAR) {
            if (session.getAttribute(attr) != null) {
                session.removeAttribute(attr);
                if (getServlet() != null) {
                    getServlet().getServletContext().log("ClearSessionAction: cleared session attribute: " + attr);
                }
            }
        }

        // Optionally set a user-visible message (will be visible on next page)
        session.setAttribute("info", "Cached results and dataset selection cleared");

        // Redirect to table.jsp so user sees the cleared state
        return new ActionForward("/table.jsp", true);
    }
}
