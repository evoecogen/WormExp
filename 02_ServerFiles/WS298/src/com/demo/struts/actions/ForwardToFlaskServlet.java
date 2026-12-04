package com.demo.struts.actions;

import javax.servlet.ServletException;
import javax.servlet.annotation.MultipartConfig;
import javax.servlet.http.*;
import java.io.*;
import java.net.HttpURLConnection;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Same-origin proxy for initial uploads, cached reruns, and upload redirects. */
@MultipartConfig(maxFileSize = 524288000L, maxRequestSize = 525336576L)
public class ForwardToFlaskServlet extends HttpServlet {
    private static final int RESPONSE_BUFFER_SIZE = 8192;
    private static final Pattern PUBLIC_ROUTE = Pattern.compile("([\"'])(/pcoa_network_page|/pcoa)(?=[?\"'])");
    // Retain enough characters for a route and its lookahead across reads.
    private static final int ROUTE_TAIL_SIZE = "/pcoa_network_page".length() + 2;
    protected String serviceUrl() throws ServletException {
        String configured = System.getenv("PCOA_SERVICE_URL");
        if (configured == null || configured.trim().isEmpty()) configured = getServletContext().getInitParameter("pcoaServiceUrl");
        if (configured == null || configured.trim().isEmpty()) throw new ServletException("Configure PCOA_SERVICE_URL or pcoaServiceUrl.");
        URI uri = URI.create(configured.trim());
        if (!("http".equals(uri.getScheme()) || "https".equals(uri.getScheme())) || uri.getHost() == null
                || uri.getRawQuery() != null || uri.getFragment() != null || uri.getUserInfo() != null) {
            throw new ServletException("Invalid PCoA service URL configuration.");
        }
        return configured.trim();
    }

    @Override
    protected void doGet(HttpServletRequest request, HttpServletResponse response) throws ServletException, IOException {
        forward(request, response, false);
    }
    @Override
    protected void doPost(HttpServletRequest request, HttpServletResponse response) throws ServletException, IOException {
        forward(request, response, true);
    }

    private void forward(HttpServletRequest request, HttpServletResponse response, boolean upload) throws ServletException, IOException {
        Part part = upload ? request.getPart("excel_file") : null;
        HttpURLConnection connection = null;
        try {
            if (upload && (part == null || part.getSize() == 0)) { response.sendError(400, "No enrichment file uploaded (excel_file)."); return; }
            if (part != null && part.getSize() > 524288000L) { response.sendError(413, "PCoA upload exceeds the proxy limit."); return; }
            String endpoint = serviceUrl();
            String query = request.getQueryString();
            connection = (HttpURLConnection) URI.create(endpoint + (query == null ? "" : "?" + query)).toURL().openConnection();
            connection.setConnectTimeout(10000);
            connection.setReadTimeout(30 * 60 * 1000);
            connection.setInstanceFollowRedirects(false);
            connection.setRequestProperty("Accept-Encoding", "identity");
            connection.setRequestMethod(upload ? "POST" : "GET");
            if (upload) {
                String boundary = "WormExp_" + UUID.randomUUID();
                connection.setDoOutput(true);
                connection.setChunkedStreamingMode(8192);
                connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
                try (OutputStream output = connection.getOutputStream(); InputStream input = part.getInputStream()) {
                    String filename = safeFilename(part.getSubmittedFileName());
                    String header = "--" + boundary + "\r\nContent-Disposition: form-data; name=\"excel_file\"; filename=\"" + filename
                        + "\"\r\nContent-Type: application/octet-stream\r\n\r\n";
                    output.write(header.getBytes(StandardCharsets.UTF_8));
                    input.transferTo(output);
                    output.write(("\r\n--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8));
                }
            }
            int status = connection.getResponseCode();
            response.setStatus(status);
            response.setCharacterEncoding("UTF-8");
            response.setHeader("Cache-Control", "no-store");
            String location = connection.getHeaderField("Location");
            if (status >= 300 && status < 400 && location != null) {
                URI redirect = URI.create(endpoint).resolve(location), configured = URI.create(endpoint);
                if (!configured.getAuthority().equals(redirect.getAuthority())
                        || !("/pcoa_network_page".equals(redirect.getPath()) || "/pcoa".equals(redirect.getPath()))) {
                    response.sendError(502, "Unexpected PCoA service redirect."); return;
                }
                response.setHeader("Location", request.getContextPath() + "/pcoa_network_page"
                    + (redirect.getRawQuery() == null ? "" : "?" + redirect.getRawQuery()));
                return;
            }
            InputStream stream = status < 400 ? connection.getInputStream() : connection.getErrorStream();
            if (stream == null) { response.sendError(502, "PCoA service returned no response."); return; }
            response.setContentType("text/html; charset=UTF-8");
            try (Reader reader = new InputStreamReader(stream, StandardCharsets.UTF_8)) {
                PrintWriter writer = response.getWriter();
                streamHtml(reader, writer, request.getContextPath());
                writer.flush();
            }
        } catch (IOException failure) {
            getServletContext().log("PCoA forwarding failed.", failure);
            if (!response.isCommitted()) response.sendError(502, "The PCoA service could not be reached.");
        } finally {
            if (connection != null) connection.disconnect();
            if (part != null) part.delete();
        }
    }

    /** Rewrite public routes with bounded memory, including split route tokens. */
    protected static void streamHtml(Reader reader, Writer writer, String contextPath) throws IOException {
        char[] buffer = new char[RESPONSE_BUFFER_SIZE];
        StringBuilder pending = new StringBuilder(RESPONSE_BUFFER_SIZE + ROUTE_TAIL_SIZE);
        int count;
        do {
            count = reader.read(buffer);
            if (count > 0) pending.append(buffer, 0, count);
            int limit = count == -1 ? pending.length() : Math.max(0, pending.length() - ROUTE_TAIL_SIZE);
            Matcher routes = PUBLIC_ROUTE.matcher(pending);
            int written = 0;
            while (routes.find() && routes.start() < limit) {
                writer.write(pending.substring(written, routes.start()));
                writer.write(routes.group(1));
                writer.write(contextPath);
                writer.write(routes.group(2));
                written = routes.end();
                limit = Math.max(limit, written);
            }
            writer.write(pending.substring(written, limit));
            pending.delete(0, limit);
            // Stop reading upstream if the browser has disconnected. Servlet
            // PrintWriters report output failures through checkError().
            if (writer instanceof PrintWriter && ((PrintWriter) writer).checkError()) {
                throw new IOException("Client disconnected while receiving PCoA results.");
            }
        } while (count != -1);
    }

    private static String safeFilename(String raw) {
        if (raw == null) return "ResultsTable.tsv";
        String basename = raw.replace('\\', '/');
        basename = basename.substring(basename.lastIndexOf('/') + 1).replaceAll("[\r\n\"\\\\]", "_");
        return basename.isEmpty() ? "ResultsTable.tsv" : basename;
    }
}
