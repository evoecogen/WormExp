package com.demo.util;

import com.dem.test.IdentifierText;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.Reader;
import java.io.Serializable;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/** Pre-analysis checks against the same WS298 identifiers shown in upload details. */
public final class UploadIdentifierAudit implements Serializable {
    private static final long serialVersionUID = 1L;
    private static final int MAX_VISIBLE_ISSUES = 50;

    private final List<Issue> issues = new ArrayList<>();
    private final List<String> safeIdentifiers = new ArrayList<>();
    private final List<String> ambiguousIdentifiers = new ArrayList<>();
    private int conflictCount, ambiguousCount, unmatchedCount;

    private UploadIdentifierAudit() { }

    /** Preserve submitted lines while accepting the upload's existing separators. */
    public static List<List<String>> readGeneRows(Reader source, int maxIdentifiers) throws IOException {
        List<List<String>> rows = new ArrayList<>();
        BufferedReader reader = source instanceof BufferedReader ? (BufferedReader) source : new BufferedReader(source);
        String line;
        boolean firstToken = true;
        int identifierCount = 0;
        while ((line = reader.readLine()) != null) {
            List<String> row = new ArrayList<>();
            org.apache.commons.lang.text.StrTokenizer tokens = new org.apache.commons.lang.text.StrTokenizer(
                line.replaceFirst("^\\s*\uFEFF", ""), org.apache.commons.lang.text.StrMatcher.charSetMatcher(", \t"),
                org.apache.commons.lang.text.StrMatcher.doubleQuoteMatcher());
            while (tokens.hasNext()) {
                String token = IdentifierText.normalize(tokens.nextToken());
                if (token.indexOf('\0') >= 0) throw new IOException("NUL bytes are not valid in gene identifiers.");
                if (token.isEmpty()) continue;
                if (firstToken && (token.equals("gene") || token.equals("gene_id") || token.equals("wormbase_id"))) {
                    firstToken = false;
                    continue;
                }
                firstToken = false;
                row.add(token);
                if (++identifierCount > maxIdentifiers) throw new IOException("Too many IDs (maximum " + maxIdentifiers + ").");
            }
            rows.add(row);
        }
        return rows;
    }

    public static UploadIdentifierAudit inspect(List<List<String>> rows, UploadedGeneDetails annotations) {
        if (rows == null || annotations == null) throw new IllegalArgumentException("Rows and WS298 annotations are required.");
        UploadIdentifierAudit audit = new UploadIdentifierAudit();
        int lineNumber = 0;
        for (List<String> row : rows) {
            lineNumber++;
            Set<String> resolvedIds = new LinkedHashSet<>();
            Set<String> identifierKinds = new LinkedHashSet<>();
            boolean ambiguousRow = false;
            for (String token : row) {
                Set<String> candidates = annotations.candidateGeneIds(token);
                if (candidates.size() > 1) {
                    audit.ambiguousCount++;
                    ambiguousRow = true;
                    audit.ambiguousIdentifiers.add(token);
                    audit.addIssue(new Issue(lineNumber, "Ambiguous", true,
                        "'" + token + "' matches multiple WS298 genes: " + String.join(", ", candidates)
                        + ". Replace it with the intended WormBase ID."));
                } else {
                    audit.safeIdentifiers.add(token);
                    if (candidates.isEmpty()) {
                        audit.unmatchedCount++;
                        audit.addIssue(new Issue(lineNumber, "Unmatched", false,
                            "'" + token + "' is not in the WS298 identifier mapping. Check the source release and confirm its current WormBase ID."));
                    } else {
                        resolvedIds.add(candidates.iterator().next());
                        identifierKinds.add(annotations.identifierKind(token));
                    }
                }
            }
            // A flat list of multiple IDs or multiple names stays valid. Mixed
            // identifier types on one line imply aliases for one gene.
            if (!ambiguousRow && identifierKinds.size() > 1 && resolvedIds.size() > 1) {
                audit.conflictCount++;
                List<String> examples = new ArrayList<>(resolvedIds);
                String exampleIds = String.join(", ", examples.subList(0, Math.min(3, examples.size())));
                if (examples.size() > 3) exampleIds += ", ...";
                audit.addIssue(new Issue(lineNumber, "Conflict", true,
                    "Identifiers on this line resolve to different WS298 genes ("
                    + exampleIds + "). Put separate genes on separate lines or correct the mismatched identifiers."));
            }
        }
        return audit;
    }

    private void addIssue(Issue issue) {
        if (issues.size() < MAX_VISIBLE_ISSUES) issues.add(issue);
    }

    public List<Issue> getIssues() { return Collections.unmodifiableList(issues); }
    public List<String> getSafeIdentifiers() { return Collections.unmodifiableList(safeIdentifiers); }
    public List<String> getAmbiguousIdentifiers() { return Collections.unmodifiableList(ambiguousIdentifiers); }
    public int getConflictCount() { return conflictCount; }
    public int getAmbiguousCount() { return ambiguousCount; }
    public int getUnmatchedCount() { return unmatchedCount; }
    public int getTotalIssueCount() { return conflictCount + ambiguousCount + unmatchedCount; }
    public int getHiddenIssueCount() { return getTotalIssueCount() - issues.size(); }
    public boolean isBlocking() { return conflictCount > 0 || ambiguousCount > 0; }

    public static final class Issue implements Serializable {
        private static final long serialVersionUID = 1L;
        private final int lineNumber;
        private final String kind, message;
        private final boolean blocking;

        private Issue(int lineNumber, String kind, boolean blocking, String message) {
            this.lineNumber = lineNumber;
            this.kind = kind;
            this.blocking = blocking;
            this.message = message;
        }
        public int getLineNumber() { return lineNumber; }
        public String getKind() { return kind; }
        public String getMessage() { return message; }
        public boolean isBlocking() { return blocking; }
    }
}
