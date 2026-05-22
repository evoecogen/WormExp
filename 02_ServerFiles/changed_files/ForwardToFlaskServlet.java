package com.demo.struts.actions;

import javax.servlet.ServletException;
import javax.servlet.annotation.MultipartConfig;
import javax.servlet.http.*;
import javax.servlet.ServletOutputStream;
import javax.servlet.http.Part;

import java.io.*;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * ForwardToFlaskServlet
 * Sends TSV/XLS masqueraded as TSV to Flask and streams back the PCoA HTML.
 */
@MultipartConfig
public class ForwardToFlaskServlet extends HttpServlet {

    // ----------------------------------------------------------------------
    // Safe temp directory for Windows (avoids WSL /mnt/c permission failures)
    // ----------------------------------------------------------------------
    private File getSafeTempDir() {
        File dir = new File("C:\\Temp");
        if (!dir.exists()) {
            dir.mkdirs();
        }
        return dir;
    }

    // ----------------------------------------------------------------------
    // Extract filename from content-disposition (Servlet 3.0 compatible)
    // ----------------------------------------------------------------------
    private String extractFileName(Part part) {
        String cd = part.getHeader("content-disposition");
        if (cd == null) return null;
        for (String token : cd.split(";")) {
            token = token.trim();
            if (token.startsWith("filename")) {
                return token.substring(token.indexOf('=') + 1)
                             .trim()
                             .replace("\"", "");
            }
        }
        return null;
    }

    // ----------------------------------------------------------------------
    // POST handler
    // ----------------------------------------------------------------------
    @Override
    protected void doPost(HttpServletRequest request, HttpServletResponse response)
            throws ServletException, IOException {

        // Expect field name = "excel_file"
        Part filePart = request.getPart("excel_file");
        if (filePart == null) {
            response.sendError(400, "No file uploaded (missing field: excel_file).");
            return;
        }

        String fileName = extractFileName(filePart);
        if (fileName == null || fileName.trim().isEmpty()) {
            fileName = "upload.tsv";
        }

        // --------------------------------------------------------------
        // 1. Create safe temp file inside C:\Temp (Windows guaranteed)
        // --------------------------------------------------------------
        File safeDir = getSafeTempDir();
        File uploaded = File.createTempFile("incoming_", "_" + fileName, safeDir);

        try (InputStream in = filePart.getInputStream();
             FileOutputStream fos = new FileOutputStream(uploaded)) {

            byte[] buf = new byte[8192];
            int len;
            while ((len = in.read(buf)) != -1) {
                fos.write(buf, 0, len);
            }
        }

        // --------------------------------------------------------------
        // 2. Forward file to Flask as multipart/form-data
        //    Flask expects route:  http://127.0.0.1:5000/pcoa_network_page
        // --------------------------------------------------------------
        String flaskUrl = "http://127.0.0.1:5000/pcoa_network_page";

        String boundary = "----WORMEXP_BOUNDARY_" + System.currentTimeMillis();
        HttpURLConnection conn = (HttpURLConnection) new URL(flaskUrl).openConnection();

        conn.setDoOutput(true);
        conn.setRequestMethod("POST");
        conn.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);

        OutputStream os = conn.getOutputStream();
        PrintWriter writer = new PrintWriter(new OutputStreamWriter(os, "UTF-8"), true);

        // ---- multipart header ----
        writer.append("--").append(boundary).append("\r\n");
        writer.append("Content-Disposition: form-data; name=\"excel_file\"; filename=\"")
                .append(fileName).append("\"\r\n");
        writer.append("Content-Type: text/tab-separated-values\r\n\r\n");
        writer.flush();

        // Write file contents
        try (FileInputStream fis = new FileInputStream(uploaded)) {
            byte[] buffer = new byte[8192];
            int r;
            while ((r = fis.read(buffer)) != -1) {
                os.write(buffer, 0, r);
            }
            os.flush();
        }

        writer.append("\r\n").flush();
        writer.append("--").append(boundary).append("--").append("\r\n");
        writer.flush();
        writer.close();

        // --------------------------------------------------------------
        // 3. Read Flask response (HTML)
        // --------------------------------------------------------------
        int status = conn.getResponseCode();
        InputStream in = (status >= 200 && status < 300)
                ? conn.getInputStream()
                : conn.getErrorStream();

        if (in == null) {
            response.sendError(500, "Flask returned no response.");
            uploaded.delete();
            return;
        }

        // --------------------------------------------------------------
        // 4. Send HTML directly to browser (new tab)
        // --------------------------------------------------------------
        response.setContentType("text/html; charset=UTF-8");

        ServletOutputStream clientOut = response.getOutputStream();

        byte[] respBuf = new byte[8192];
        int x;
        while ((x = in.read(respBuf)) != -1) {
            clientOut.write(respBuf, 0, x);
        }
        clientOut.flush();

        // Cleanup
        in.close();
        uploaded.delete();
    }
}
