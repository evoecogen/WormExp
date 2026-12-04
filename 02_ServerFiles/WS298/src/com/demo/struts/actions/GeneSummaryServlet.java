package com.demo.struts.actions;

import com.demo.util.GeneSummaryData;
import java.io.IOException;
import javax.servlet.http.*;

/** Gene descriptions and release-matched names/biotypes for the overlap modal. */
public class GeneSummaryServlet extends HttpServlet {
    @Override protected void doGet(HttpServletRequest request, HttpServletResponse response) throws IOException {
        GeneSummaryData.respond(getServletContext(), request, response);
    }
    @Override protected void doPost(HttpServletRequest request, HttpServletResponse response) throws IOException {
        doGet(request, response);
    }
}
