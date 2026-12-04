package com.demo.util;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import javax.servlet.ServletContext;
import javax.servlet.http.*;

/** Shared gene endpoint, also exposed through a JSP for updates without an app restart. */
public final class GeneSummaryData {
    private static final String KEY = GeneSummaryData.class.getName();
    private static final String ALLIANCE = "https://www.alliancegenome.org/api/gene/WB:";
    private final UploadedGeneDetails annotations;
    private final Map<String, Cached> cache = new LinkedHashMap<String, Cached>(256, .75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<String, Cached> entry) { return size() > 2048; }
    };
    private static final class Cached {
        final Map<String, Object> value;
        final long expires;
        Cached(Map<String, Object> value, long ttl) { this.value = value; this.expires = System.currentTimeMillis() + ttl; }
    }
    private GeneSummaryData(UploadedGeneDetails annotations) { this.annotations = annotations; }
    private static GeneSummaryData forApplication(ServletContext context) throws IOException {
        synchronized (context) {
            Object existing = context.getAttribute(KEY);
            if (existing instanceof GeneSummaryData) return (GeneSummaryData) existing;
            GeneSummaryData service = new GeneSummaryData(UploadedGeneDetails.forApplication(context));
            context.setAttribute(KEY, service);
            return service;
        }
    }

    public static void respond(ServletContext context, HttpServletRequest request, HttpServletResponse response) throws IOException {
        response.setCharacterEncoding("UTF-8");
        response.setContentType("application/json; charset=UTF-8");
        response.setHeader("Cache-Control", "no-store");
        response.setHeader("X-Content-Type-Options", "nosniff");
        String[] ids = request.getParameterValues("geneId");
        if (ids == null || ids.length == 0 || ids.length > 500 || Arrays.stream(ids).anyMatch(id -> id == null || id.trim().isEmpty() || id.length() > 100)) {
            response.setStatus(400);
            response.getWriter().write(Json.write(Collections.singletonMap("error", "Supply 1 to 500 geneId values.")));
            return;
        }
        if (ids.length == 1 && "__ping__".equals(ids[0])) { response.getWriter().write("{\"ok\":true}"); return; }
        boolean metadataOnly = "1".equals(request.getParameter("metadataOnly"));
        if (!metadataOnly && ids.length != 1) {
            response.setStatus(400);
            response.getWriter().write("{\"error\":\"Overview requests accept one geneId.\"}");
            return;
        }
        try {
            GeneSummaryData service = forApplication(context);
            if (metadataOnly) {
                List<Map<String, Object>> rows = new ArrayList<>();
                for (String id : ids) rows.add(service.metadata(id));
                response.getWriter().write(Json.write(Collections.singletonMap("genes", rows)));
            } else response.getWriter().write(Json.write(service.summary(ids[0])));
        } catch (IOException failure) {
            context.log("Gene metadata unavailable", failure);
            response.setStatus(503);
            response.getWriter().write("{\"error\":\"Gene annotations are temporarily unavailable.\"}");
        }
    }

    private Map<String, Object> metadata(String original) {
        String token = original.trim().replaceFirst("(?i)^WB:", "");
        if (token.matches("(?i)WBGene[0-9]{8}")) token = "WBGene" + token.substring(6);
        List<String> list = Collections.singletonList(token);
        UploadedGeneDetails.Row row = annotations.rows(Arrays.asList(list, list, Collections.emptyList()), true).get(0);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("gene", original);
        result.put("resolved", row.getGeneId().isEmpty() ? null : row.getGeneId());
        result.put("geneName", row.getGeneName().isEmpty() ? null : row.getGeneName());
        result.put("biotype", row.getBiotype());
        result.put("status", row.getStatus());
        result.put("annotationRelease", "WS298");
        result.put("overview", null);
        result.put("overviewStatus", "not_requested");
        if (!row.getGeneId().isEmpty()) result.put("wormbaseUrl", "https://www.wormbase.org/species/c_elegans/gene/" + row.getGeneId());
        return result;
    }

    private Map<String, Object> summary(String original) {
        Map<String, Object> result = metadata(original);
        String wb = (String) result.get("resolved");
        if (wb == null) { result.put("overviewStatus", "not_available"); return result; }
        Cached found;
        synchronized (cache) { found = cache.get(wb); }
        if (found == null || found.expires < System.currentTimeMillis()) {
            Map<String, Object> description = new LinkedHashMap<>();
            long ttl = 3600000L;
            try { description.putAll(parseAlliance(fetchAlliance(ALLIANCE + wb), wb)); }
            catch (IOException | IllegalArgumentException failure) {
                description.put("overview", null);
                description.put("overviewStatus", "unavailable");
                ttl = 30000L;
            }
            found = new Cached(description, ttl);
            synchronized (cache) { cache.put(wb, found); }
        }
        result.putAll(found.value);
        result.put("allianceUrl", ALLIANCE + wb);
        return result;
    }

    /** Match the current nested API schema, with legacy-schema compatibility. */
    public static Map<String, Object> parseAlliance(String body, String wb) throws IOException {
        Object parsed = Json.parse(body);
        if (!(parsed instanceof Map)) throw new IOException("Invalid Alliance response.");
        Map<?, ?> root = (Map<?, ?>) parsed;
        Map<?, ?> gene = root.get("gene") instanceof Map ? (Map<?, ?>) root.get("gene") : root;
        String returnedId = text(gene.get("primaryExternalId"));
        if (returnedId != null && !returnedId.equals("WB:" + wb)) throw new IOException("Mismatched Alliance gene.");
        String overview = null, source = null;
        Object notes = gene.get("relatedNotes");
        if (notes instanceof List) {
            for (String preferred : Arrays.asList("MOD_provided_gene_description", "MOD_provided_automated_gene_description", "automated_gene_description")) {
                for (Object item : (List<?>) notes) {
                    if (!(item instanceof Map)) continue;
                    Map<?, ?> note = (Map<?, ?>) item;
                    Object type = note.get("noteType");
                    if (type instanceof Map && preferred.equals(((Map<?, ?>) type).get("name"))) {
                        overview = text(note.get("freeText"));
                        if (overview != null) { source = preferred; break; }
                    }
                }
                if (overview != null) break;
            }
        }
        if (overview == null) {
            for (String field : Arrays.asList("geneSynopsis", "automatedGeneSynopsis")) {
                overview = text(gene.get(field));
                if (overview != null) { source = field; break; }
            }
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("overview", overview);
        result.put("overviewStatus", overview == null ? "not_available" : "available");
        result.put("overviewSource", source);
        return result;
    }
    private static String text(Object value) { return value instanceof String && !((String) value).trim().isEmpty() ? ((String) value).trim() : null; }

    private static String fetchAlliance(String address) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(address).openConnection();
        try {
            connection.setConnectTimeout(4000);
            connection.setReadTimeout(6000);
            connection.setRequestProperty("Accept", "application/json");
            int status = connection.getResponseCode();
            if (status == 404) return "{}";
            if (status < 200 || status >= 300) throw new IOException("Alliance HTTP " + status);
            try (Reader reader = new InputStreamReader(connection.getInputStream(), StandardCharsets.UTF_8)) {
                StringBuilder body = new StringBuilder();
                char[] buffer = new char[8192];
                int count;
                while ((count = reader.read(buffer)) != -1) {
                    if (body.length() + count > 1048576) throw new IOException("Alliance response exceeds limit.");
                    body.append(buffer, 0, count);
                }
                return body.toString();
            }
        } finally { connection.disconnect(); }
    }

    /** Strict, depth-limited JSON reader; avoids whitespace-sensitive string matching. */
    private static final class Json {
        final String input;
        int position;
        Json(String input) { this.input = input; }
        static Object parse(String input) throws IOException {
            Json json = new Json(input);
            Object result = json.value(0);
            json.space();
            if (json.position != input.length()) throw json.invalid();
            return result;
        }
        IOException invalid() { return new IOException("Invalid JSON at " + position); }
        void space() { while (position < input.length() && " \r\n\t".indexOf(input.charAt(position)) >= 0) position++; }
        boolean take(char wanted) { space(); if (position < input.length() && input.charAt(position) == wanted) { position++; return true; } return false; }
        Object value(int depth) throws IOException {
            space();
            if (depth > 64 || position >= input.length()) throw invalid();
            char first = input.charAt(position);
            if (first == '"') return string();
            if (take('{')) {
                Map<String, Object> map = new LinkedHashMap<>();
                if (take('}')) return map;
                do {
                    space(); String key = string();
                    if (!take(':')) throw invalid();
                    map.put(key, value(depth + 1));
                } while (take(','));
                if (!take('}')) throw invalid();
                return map;
            }
            if (take('[')) {
                List<Object> list = new ArrayList<>();
                if (take(']')) return list;
                do { list.add(value(depth + 1)); } while (take(','));
                if (!take(']')) throw invalid();
                return list;
            }
            for (String literal : Arrays.asList("null", "true", "false")) {
                if (input.startsWith(literal, position)) { position += literal.length(); return literal.equals("null") ? null : Boolean.valueOf(literal); }
            }
            int start = position;
            while (position < input.length() && "0123456789.eE+-".indexOf(input.charAt(position)) >= 0) position++;
            String number = input.substring(start, position);
            if (!number.matches("-?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][+-]?[0-9]+)?")) throw invalid();
            return number; // Numeric values are not used by the annotation reader.
        }
        String string() throws IOException {
            if (!take('"')) throw invalid();
            StringBuilder result = new StringBuilder();
            while (position < input.length()) {
                char c = input.charAt(position++);
                if (c == '"') return result.toString();
                if (c < 32) throw invalid();
                if (c == '\\') {
                    if (position >= input.length()) throw invalid();
                    char escape = input.charAt(position++);
                    switch (escape) {
                        case '"': case '\\': case '/': c = escape; break;
                        case 'b': c = '\b'; break;
                        case 'f': c = '\f'; break;
                        case 'n': c = '\n'; break;
                        case 'r': c = '\r'; break;
                        case 't': c = '\t'; break;
                        case 'u':
                            if (position + 4 > input.length()) throw invalid();
                            try { c = (char) Integer.parseInt(input.substring(position, position + 4), 16); }
                            catch (NumberFormatException error) { throw invalid(); }
                            position += 4; break;
                        default: throw invalid();
                    }
                }
                result.append(c);
            }
            throw invalid();
        }
        static String write(Object value) {
            if (value == null) return "null";
            if (value instanceof Boolean) return value.toString();
            if (value instanceof Map) {
                List<String> entries = new ArrayList<>();
                ((Map<?, ?>) value).forEach((key, item) -> entries.add(write(key.toString()) + ":" + write(item)));
                return "{" + String.join(",", entries) + "}";
            }
            if (value instanceof List) {
                List<String> entries = new ArrayList<>();
                for (Object item : (List<?>) value) entries.add(write(item));
                return "[" + String.join(",", entries) + "]";
            }
            StringBuilder result = new StringBuilder("\"");
            for (char c : value.toString().toCharArray()) {
                if (c == '\\' || c == '"') result.append('\\').append(c);
                else if (c < 32) result.append(String.format("\\u%04x", (int) c));
                else result.append(c);
            }
            return result.append('"').toString();
        }
    }
}
