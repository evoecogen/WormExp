package com.demo.struts.actions;

import java.util.HashMap;
import java.util.LinkedHashMap;
import javax.servlet.ServletContext;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import org.apache.log4j.Logger;
import org.apache.struts.action.Action;
import org.apache.struts.action.ActionForm;
import org.apache.struts.action.ActionForward;
import org.apache.struts.action.ActionMapping;

public class IndexAction extends Action {
    private static final Logger LOG = Logger.getLogger(IndexAction.class);

    @Override
    public ActionForward execute(ActionMapping mapping, ActionForm form,
                                 HttpServletRequest request, HttpServletResponse response) throws Exception {

        LOG.debug("IndexAction: Executing...");
        ServletContext context = servlet.getServletContext();
        Object wetabsObject = context.getAttribute("wetabs");

        if (wetabsObject instanceof LinkedHashMap) {
            @SuppressWarnings("unchecked")
            LinkedHashMap<String, HashMap<String, Object>> wetabs = (LinkedHashMap<String, HashMap<String, Object>>) wetabsObject;
            LOG.debug("IndexAction: Received " + wetabs.size() + " datasets from ServletContext.");
            request.setAttribute("tabs", wetabs);
            LOG.debug("IndexAction: Forwarding " + wetabs.size() + " processed datasets to JSP with the attribute 'tabs'.");
        } else {
            LOG.warn("IndexAction: 'wetabs' attribute was not found or not of the correct type in ServletContext. The UI may be empty.");
            request.setAttribute("tabs", new LinkedHashMap<>());
        }

        return mapping.findForward("success");
    }
}