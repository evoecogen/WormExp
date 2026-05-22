/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  javax.servlet.ServletException
 *  javax.servlet.http.HttpServlet
 *  javax.servlet.http.HttpServletRequest
 *  javax.servlet.http.HttpServletResponse
 */
package com.demo.struts.actions;

import java.io.BufferedReader;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.stream.Collectors;
import javax.servlet.ServletException;
import javax.servlet.http.HttpServlet;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;

public class GeneSummaryServlet
extends HttpServlet {
    private final Map<String, String> symbol2wb = new ConcurrentHashMap<String, String>();
    private final Map<String, String> cosmid2wb = new ConcurrentHashMap<String, String>();
    private final Map<String, String> wb2wb = new ConcurrentHashMap<String, String>();
    private final ConcurrentHashMap<String, CacheVal> cache = new ConcurrentHashMap();
    private static final long CACHE_TTL_MS = 3600000L;
    private static final String MAPPING_PATH = "./WEB-INF/data/c_elegans.WS298.geneIDs.txt";
    private static final String ALLIANCE_BASE = "https://www.alliancegenome.org/api/gene/";

    public void init() throws ServletException {
        super.init();
        try {
            String string = this.getServletContext().getRealPath(MAPPING_PATH);
            if (string == null) {
                throw new FileNotFoundException("getRealPath returned null for ./WEB-INF/data/c_elegans.WS283.geneIDs.txt");
            }
            this.loadMapping(Paths.get(string, new String[0]));
            System.out.println("[GeneSummaryServlet] init(): loaded mapping from " + string + " (symbol2wb=" + this.symbol2wb.size() + ", cosmid2wb=" + this.cosmid2wb.size() + ")");
        }
        catch (IOException iOException) {
            System.err.println("[GeneSummaryServlet] WARN: mapping file problem: " + String.valueOf(iOException));
            System.err.println("[GeneSummaryServlet] WARN: continuing without local mapping; lookups may fail.");
        }
    }

    protected void doOptions(HttpServletRequest httpServletRequest, HttpServletResponse httpServletResponse) throws IOException {
        httpServletResponse.setHeader("Access-Control-Allow-Origin", "*");
        httpServletResponse.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");
        httpServletResponse.setHeader("Access-Control-Allow-Headers", "Content-Type");
        httpServletResponse.setStatus(204);
    }

    private static String norm(String string) {
        if (string == null) {
            return null;
        }
        if ((string = string.trim()).startsWith("WB:")) {
            string = string.substring(3);
        }
        while (string.endsWith("/")) {
            string = string.substring(0, string.length() - 1);
        }
        return string;
    }

    private void loadMapping(Path path) throws IOException {
        this.symbol2wb.clear();
        this.cosmid2wb.clear();
        this.wb2wb.clear();
        try (BufferedReader bufferedReader = Files.newBufferedReader(path, StandardCharsets.UTF_8);){
            String string;
            while ((string = bufferedReader.readLine()) != null) {
                String[] stringArray;
                if ((string = string.trim()).isEmpty() || string.startsWith("#") || (stringArray = string.split(",", -1)).length < 3) continue;
                String string2 = GeneSummaryServlet.norm(stringArray[0]);
                String string3 = GeneSummaryServlet.norm(stringArray[1]);
                String string4 = GeneSummaryServlet.norm(stringArray[2]);
                if (string2 == null || !string2.matches("WBGene\\d{8}")) continue;
                this.wb2wb.put(string2.toLowerCase(), string2);
                if (string3 != null && !string3.isEmpty()) {
                    this.symbol2wb.put(string3.toLowerCase(), string2);
                }
                if (string4 == null || string4.isEmpty()) continue;
                this.cosmid2wb.put(string4.toLowerCase(), string2);
            }
        }
    }

    private String resolveToWBGene(String string) {
        if (string == null) {
            return null;
        }
        if ((string = GeneSummaryServlet.norm(string)) == null || string.isEmpty()) {
            return null;
        }
        String string2 = string.toLowerCase();
        if (string2.matches("wbgene\\d{8}")) {
            return this.wb2wb.getOrDefault(string2, string);
        }
        String string3 = this.symbol2wb.get(string2);
        if (string3 != null) {
            return string3;
        }
        string3 = this.cosmid2wb.get(string2);
        if (string3 != null) {
            return string3;
        }
        return null;
    }

    private String cachedGet(String string) {
        CacheVal cacheVal = this.cache.get(string);
        if (cacheVal == null) {
            return null;
        }
        if (System.currentTimeMillis() > cacheVal.exp) {
            this.cache.remove(string);
            return null;
        }
        return cacheVal.val;
    }

    private void cachePut(String string, String string2) {
        this.cache.put(string, new CacheVal(string2, System.currentTimeMillis() + 3600000L));
    }

    protected void doGet(HttpServletRequest httpServletRequest, HttpServletResponse httpServletResponse) throws IOException {
        if ("__ping__".equals(httpServletRequest.getParameter("geneId"))) {
            httpServletResponse.setContentType("application/json");
            httpServletResponse.getWriter().write("{\"ok\":true}");
            return;
        }
        httpServletResponse.setHeader("Access-Control-Allow-Origin", "*");
        httpServletResponse.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");
        httpServletResponse.setHeader("Access-Control-Allow-Headers", "Content-Type");
        httpServletResponse.setCharacterEncoding("UTF-8");
        httpServletResponse.setContentType("application/json");
        String string = httpServletRequest.getParameter("geneId");
        if (string == null || string.trim().isEmpty()) {
            httpServletResponse.setStatus(400);
            httpServletResponse.getWriter().write("{\"error\":\"Missing geneId\"}");
            return;
        }
        String string2 = string.trim();
        String string3 = this.cachedGet(string2);
        if (string3 != null) {
            httpServletResponse.getWriter().write(string3);
            return;
        }
        String string4 = this.resolveToWBGene(string);
        if (string4 == null) {
            String string5 = "{\"gene\":\"" + GeneSummaryServlet.esc(string) + "\",\"resolved\":null,\"overview\":null,\"source\":\"none\"}";
            httpServletResponse.getWriter().write(string5);
            this.cachePut(string2, string5);
            return;
        }
        String string6 = ALLIANCE_BASE + URLEncoder.encode("WB:" + string4, "UTF-8");
        AllianceResult allianceResult = this.fetchAlliance(string6);
        String string7 = allianceResult.geneSynopsis != null ? allianceResult.geneSynopsis : (allianceResult.automatedGeneSynopsis != null ? allianceResult.automatedGeneSynopsis : null);
        String string8 = "https://www.wormbase.org/species/c_elegans/gene/" + string4;
        String string9 = "{\"gene\":\"" + GeneSummaryServlet.esc(string) + "\",\"resolved\":\"" + GeneSummaryServlet.esc(string4) + "\",\"overview\":" + (String)(string7 == null ? "null" : "\"" + GeneSummaryServlet.esc(string7) + "\"") + ",\"wormbaseUrl\":\"" + GeneSummaryServlet.esc(string8) + "\",\"allianceUrl\":\"" + GeneSummaryServlet.esc(string6) + "\"}";
        httpServletResponse.getWriter().write(string9);
        this.cachePut(string2, string9);
    }

    private static String esc(String string) {
        if (string == null) {
            return "";
        }
        return string.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", " ").replace("\r", " ");
    }

    /*
     * WARNING - Removed try catching itself - possible behaviour change.
     */
    private AllianceResult fetchAlliance(String string) throws IOException {
        HttpURLConnection httpURLConnection = null;
        InputStream inputStream = null;
        try {
            URL uRL = new URL(string);
            httpURLConnection = (HttpURLConnection)uRL.openConnection();
            httpURLConnection.setConnectTimeout(8000);
            httpURLConnection.setReadTimeout(12000);
            httpURLConnection.setRequestMethod("GET");
            httpURLConnection.setRequestProperty("Accept", "application/json");
            int n = httpURLConnection.getResponseCode();
            inputStream = n >= 200 && n < 300 ? httpURLConnection.getInputStream() : httpURLConnection.getErrorStream();
            String string2 = new BufferedReader(new InputStreamReader(inputStream, StandardCharsets.UTF_8)).lines().collect(Collectors.joining("\n"));
            AllianceResult allianceResult = new AllianceResult();
			allianceResult.geneSynopsis = GeneSummaryServlet.firstNonEmpty(
					GeneSummaryServlet.extractJsonStringByKey(string2, "geneSynopsis"),
					GeneSummaryServlet.extractRelatedNoteFreeText(
							string2,
							"MOD_provided_automated_gene_description"
					)
			);

			allianceResult.automatedGeneSynopsis = GeneSummaryServlet.firstNonEmpty(
					GeneSummaryServlet.extractJsonStringByKey(string2, "automatedGeneSynopsis"),
					GeneSummaryServlet.extractRelatedNoteFreeText(
							string2,
							"automated_gene_description"
					)
);
            AllianceResult allianceResult2 = allianceResult;
            return allianceResult2;
        }
        finally {
            if (inputStream != null) {
                try {
                    inputStream.close();
                }
                catch (Exception exception) {}
            }
            if (httpURLConnection != null) {
                httpURLConnection.disconnect();
            }
        }
    }

    private static String extractJsonString(String string, String string2) {
        String string3;
        int n = string.indexOf(string2);
        if (n < 0) {
            return null;
        }
        int n2 = n + string2.length();
        StringBuilder stringBuilder = new StringBuilder();
        boolean bl = false;
        for (int i = n2; i < string.length(); ++i) {
            char c = string.charAt(i);
            if (bl) {
                stringBuilder.append(c);
                bl = false;
                continue;
            }
            if (c == '\\') {
                bl = true;
                continue;
            }
            if (c == '\"') break;
            stringBuilder.append(c);
        }
        return (string3 = stringBuilder.toString().trim()).isEmpty() ? null : string3;
    }
	
	private static String firstNonEmpty(String... values) {
    if (values == null) return null;

    for (String v : values) {
        if (v != null && !v.trim().isEmpty() && !"null".equalsIgnoreCase(v.trim())) {
            return v.trim();
        }
    }

    return null;
	}

	private static String extractJsonStringByKey(String json, String key) {
		if (json == null || key == null) return null;

		String pattern =
				"\"" + java.util.regex.Pattern.quote(key) + "\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"";

		java.util.regex.Pattern p = java.util.regex.Pattern.compile(
				pattern,
				java.util.regex.Pattern.DOTALL
		);

		java.util.regex.Matcher m = p.matcher(json);

		if (m.find()) {
			return jsonUnescape(m.group(1));
		}

		return null;
	}

	private static String extractRelatedNoteFreeText(String json, String noteTypeName) {
		if (json == null || noteTypeName == null) return null;

		/*
		 * Looks for an object containing:
		 * "freeText":"..."
		 * and nearby:
		 * "name":"automated_gene_description"
		 * or "name":"MOD_provided_automated_gene_description"
		 */
		String pattern =
				"\\{[^\\{\\}]*\"freeText\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\""
				+ "[^\\{\\}]*\"noteType\"\\s*:\\s*\\{[^\\{\\}]*\"name\"\\s*:\\s*\""
				+ java.util.regex.Pattern.quote(noteTypeName)
				+ "\"[^\\{\\}]*\\}[^\\{\\}]*\\}";

		java.util.regex.Pattern p = java.util.regex.Pattern.compile(
				pattern,
				java.util.regex.Pattern.DOTALL
		);

		java.util.regex.Matcher m = p.matcher(json);

		if (m.find()) {
			return jsonUnescape(m.group(1));
		}

		/*
		 * Fallback for reversed order, in case Alliance changes object order:
		 * "noteType":{"name":"..."} before "freeText":"..."
		 */
		String pattern2 =
				"\\{[^\\{\\}]*\"noteType\"\\s*:\\s*\\{[^\\{\\}]*\"name\"\\s*:\\s*\""
				+ java.util.regex.Pattern.quote(noteTypeName)
				+ "\"[^\\{\\}]*\\}[^\\{\\}]*\"freeText\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\""
				+ "[^\\{\\}]*\\}";

		java.util.regex.Pattern p2 = java.util.regex.Pattern.compile(
				pattern2,
				java.util.regex.Pattern.DOTALL
		);

		java.util.regex.Matcher m2 = p2.matcher(json);

		if (m2.find()) {
			return jsonUnescape(m2.group(1));
		}

		return null;
	}

	private static String jsonUnescape(String s) {
		if (s == null) return null;

		return s
				.replace("\\\"", "\"")
				.replace("\\n", " ")
				.replace("\\r", " ")
				.replace("\\t", " ")
				.replace("\\/", "/")
				.replace("\\\\", "\\");
	}

    private static class CacheVal {
        final String val;
        final long exp;

        CacheVal(String string, long l) {
            this.val = string;
            this.exp = l;
        }
    }

    private static class AllianceResult {
        String geneSynopsis;
        String automatedGeneSynopsis;

        private AllianceResult() {
        }
    }
}
