package com.dem.test;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.PushbackReader;
import java.io.Reader;
import java.util.ArrayList;
import java.util.List;

/** Shared UTF-8 token normalization and strict quoted CSV reader. */
public final class IdentifierText {
    private IdentifierText() {}

    public static String normalize(String value) {
        if (value == null) return "";
        String result = value.trim();
        while (result.startsWith("\uFEFF")) result = result.substring(1).trim();
        if (result.length() >= 2 && result.startsWith("\"") && result.endsWith("\"")) {
            result = result.substring(1, result.length() - 1).replace("\"\"", "\"").trim();
        }
        while (result.startsWith("\uFEFF")) result = result.substring(1).trim();
        return result;
    }

    /** RFC 4180 fields, including escaped quotes and embedded newlines. */
    public static List<List<String>> readCsv(Reader source) throws IOException {
        PushbackReader reader = new PushbackReader(source, 1);
        List<List<String>> rows = new ArrayList<>();
        List<String> row = new ArrayList<>();
        StringBuilder field = new StringBuilder();
        boolean quoted = false, closedQuote = false, atStart = true;
        int code;
        while ((code = reader.read()) != -1) {
            char c = (char) code;
            if (atStart && c == '\uFEFF') continue;
            atStart = false;
            if (quoted) {
                if (c == '"') {
                    int next = reader.read();
                    if (next == '"') field.append('"');
                    else {
                        quoted = false;
                        closedQuote = true;
                        if (next != -1) reader.unread(next);
                    }
                } else field.append(c);
            } else if (c == ',' || c == '\n' || c == '\r') {
                row.add(field.toString());
                field.setLength(0);
                closedQuote = false;
                if (c != ',') {
                    if (c == '\r') {
                        int next = reader.read();
                        if (next != '\n' && next != -1) reader.unread(next);
                    }
                    rows.add(row);
                    row = new ArrayList<>();
                }
            } else if (closedQuote) {
                if (!Character.isWhitespace(c)) throw new IOException("Unexpected text after closing CSV quote.");
            } else if (c == '"') {
                if (!field.toString().trim().isEmpty()) throw new IOException("Quote inside unquoted CSV field.");
                field.setLength(0);
                quoted = true;
            } else field.append(c);
        }
        if (quoted) throw new IOException("Unclosed CSV quote.");
        if (field.length() > 0 || closedQuote || !row.isEmpty()) {
            row.add(field.toString());
            rows.add(row);
        }
        return rows;
    }

    /** Gene uploads accept comma, tab, space, and newline separators. */
    public static ArrayList<String> readGeneList(Reader source, int maxIdentifiers) throws IOException {
        ArrayList<String> result = new ArrayList<>();
        BufferedReader reader = source instanceof BufferedReader ? (BufferedReader) source : new BufferedReader(source);
        String line;
        boolean firstToken = true;
        while ((line = reader.readLine()) != null) {
            org.apache.commons.lang.text.StrTokenizer tokens = new org.apache.commons.lang.text.StrTokenizer(
                line.replaceFirst("^\\s*\uFEFF", ""), org.apache.commons.lang.text.StrMatcher.charSetMatcher(", \t"),
                org.apache.commons.lang.text.StrMatcher.doubleQuoteMatcher());
            while (tokens.hasNext()) {
                String token = normalize(tokens.nextToken());
                if (token.indexOf('\0') >= 0) throw new IOException("NUL bytes are not valid in gene identifiers.");
                if (token.isEmpty()) continue;
                if (firstToken && (token.equals("gene") || token.equals("gene_id") || token.equals("wormbase_id"))) {
                    firstToken = false;
                    continue;
                }
                firstToken = false;
                result.add(token);
                if (result.size() > maxIdentifiers) throw new IOException("Too many IDs (maximum " + maxIdentifiers + ").");
            }
        }
        return result;
    }
}
