package com.demo.util;

import com.dem.test.IdentifierText;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import javax.servlet.ServletContext;
import javax.servlet.http.HttpServletResponse;

/** WS298 annotations for inspecting uploads; does not alter enrichment recognition. */
public final class UploadedGeneDetails {
    private static final String CACHE_KEY = UploadedGeneDetails.class.getName() + ".WS298";
    private static final String IDS_PATH = "/WEB-INF/data/WS298_gene_identifiers.csv";
    private static final String BIOTYPES_PATH = "/WEB-INF/data/WS298_gene_biotypes.tsv";
    private static final String MISSING = "Not available";
    private final Map<String, Gene> genes;
    private final Map<String, Gene> aliases;
    private final Map<String, Set<String>> aliasTargets;
    private final Set<String> sequenceNames;
    private final Set<String> geneNames;

    private UploadedGeneDetails(Map<String, Gene> genes, Map<String, Gene> aliases,
            Map<String, Set<String>> aliasTargets, Set<String> sequenceNames, Set<String> geneNames) {
        this.genes = Collections.unmodifiableMap(genes);
        this.aliases = Collections.unmodifiableMap(aliases);
        this.aliasTargets = Collections.unmodifiableMap(aliasTargets);
        this.sequenceNames = Collections.unmodifiableSet(sequenceNames);
        this.geneNames = Collections.unmodifiableSet(geneNames);
    }

    public static UploadedGeneDetails forApplication(ServletContext context) throws IOException {
        synchronized (context) {
            Object cached = context.getAttribute(CACHE_KEY);
            if (cached instanceof UploadedGeneDetails) return (UploadedGeneDetails) cached;
            InputStream ids = context.getResourceAsStream(IDS_PATH);
            if (ids == null) throw new FileNotFoundException("WS298 upload annotations are missing: " + IDS_PATH);
            try (Reader reader = new InputStreamReader(ids, StandardCharsets.UTF_8);
                 InputStream biotypes = context.getResourceAsStream(BIOTYPES_PATH);
                 Reader types = biotypes == null ? null : new InputStreamReader(biotypes, StandardCharsets.UTF_8)) {
                UploadedGeneDetails annotations = read(reader, types);
                context.setAttribute(CACHE_KEY, annotations);
                return annotations;
            }
        }
    }

    /** Separate reader entry point supports release-file validation and regression fixtures. */
    public static UploadedGeneDetails read(Reader csv, Reader biotypes) throws IOException {
        Map<String, String> fallbackTypes = new HashMap<>();
        if (biotypes != null) {
            BufferedReader reader = new BufferedReader(biotypes);
            String header = reader.readLine();
            if (!"GeneID\tBiotype\tChromosome\tAnnotationRelease".equals(header)) {
                throw new IOException("Invalid WS298 biotype annotation header.");
            }
            String line;
            while ((line = reader.readLine()) != null) {
                String[] fields = line.split("\t", -1);
                if (fields.length != 4 || !"WS298".equals(fields[3])) throw new IOException("Invalid WS298 biotype row.");
                fallbackTypes.put(fields[0], fields[1]);
            }
        }
        Map<String, Gene> records = new HashMap<>(), aliases = new HashMap<>();
        Map<String, Set<String>> targets = new HashMap<>();
        Set<String> sequenceNames = new HashSet<>(), geneNames = new HashSet<>();
        for (List<String> row : IdentifierText.readCsv(csv)) {
            if (row.size() != 6 || !"6239".equals(row.get(0)) || !row.get(1).matches("WBGene[0-9]{8}")) {
                throw new IOException("Invalid six-column C. elegans gene-ID annotation row.");
            }
            String type = row.get(5);
            if ("gene".equals(type) || type.isEmpty()) type = fallbackTypes.getOrDefault(row.get(1), "gene (unspecified)");
            else if (type.endsWith("_gene")) type = type.substring(0, type.length() - 5);
            Gene gene = new Gene(row.get(1), row.get(2), row.get(4), type);
            if (records.put(gene.id, gene) != null) throw new IOException("Duplicate WormBase identifier in WS298 annotations.");
            if (!row.get(2).isEmpty()) geneNames.add(row.get(2));
            if (!row.get(3).isEmpty()) sequenceNames.add(row.get(3));
            for (String alias : Arrays.asList(row.get(2), row.get(3))) {
                if (!alias.isEmpty()) targets.computeIfAbsent(alias, key -> new LinkedHashSet<>()).add(gene.id);
            }
        }
        Map<String, Set<String>> immutableTargets = new HashMap<>();
        for (Map.Entry<String, Set<String>> entry : targets.entrySet()) {
            Set<String> ids = Collections.unmodifiableSet(new LinkedHashSet<>(entry.getValue()));
            immutableTargets.put(entry.getKey(), ids);
            if (ids.size() == 1) aliases.put(entry.getKey(), records.get(ids.iterator().next()));
        }
        return new UploadedGeneDetails(records, aliases, immutableTargets, sequenceNames, geneNames);
    }

    public int getAnnotationCount() { return genes.size(); }

    /** Preserve the original identifier when WS298 has no gene symbol for it. */
    public String geneSymbol(String identifier) {
        Gene gene = genes.get(identifier);
        return gene == null || gene.name.isEmpty() ? identifier : gene.name;
    }

    /** All WS298 targets, including aliases reused by multiple genes. */
    public Set<String> candidateGeneIds(String rawIdentifier) {
        String identifier = IdentifierText.normalize(rawIdentifier);
        if (genes.containsKey(identifier)) return Collections.singleton(identifier);
        return aliasTargets.getOrDefault(identifier, Collections.emptySet());
    }

    public String identifierKind(String rawIdentifier) {
        String identifier = IdentifierText.normalize(rawIdentifier);
        if (identifier.matches("WBGene[0-9]{8}")) return "WormBase ID";
        if (sequenceNames.contains(identifier)) return "sequence name";
        if (geneNames.contains(identifier)) return "gene name";
        return "unmatched";
    }

    public List<Row> rows(Object checked, boolean known) {
        if (!(checked instanceof List) || ((List<?>) checked).size() < 3) return Collections.emptyList();
        List<?> lists = (List<?>) checked;
        List<?> identifiers = (List<?>) lists.get(known ? 0 : 2);
        List<?> submitted = known ? (List<?>) lists.get(1) : identifiers;
        List<Row> rows = new ArrayList<>(identifiers.size());
        for (int index = 0; index < identifiers.size(); index++) {
            String identifier = String.valueOf(identifiers.get(index));
            String original = index < submitted.size() ? String.valueOf(submitted.get(index)) : identifier;
            Gene gene = genes.get(identifier);
            if (gene == null) gene = aliases.get(identifier);
            String geneId = gene != null ? gene.id : (identifier.matches("WBGene[0-9]{8}") ? identifier : "");
            String note = known ? "Recognised by the enrichment ID mapping." : "Not recognised by the enrichment ID mapping.";
            if (gene != null && !known) note += " WS298 status: " + gene.status + ".";
            rows.add(new Row(geneId, gene == null ? "" : gene.name, gene == null ? MISSING : gene.status,
                gene == null ? MISSING : gene.biotype, original, note));
        }
        return rows;
    }

    public static void download(HttpServletResponse response, List<Row> rows, boolean known) throws IOException {
        response.setCharacterEncoding("UTF-8");
        response.setContentType("text/tab-separated-values; charset=UTF-8");
        response.setHeader("Cache-Control", "no-store");
        response.setHeader("Content-Disposition", "attachment; filename=\"" + (known ? "known" : "unknown") + "_genes_WS298.tsv\"");
        Writer writer = response.getWriter();
        writer.write("WormBaseID\tGeneName\tStatus\tBiotype\tSubmittedID\tNote\n");
        for (Row row : rows) {
            writer.write(String.join("\t", clean(row.geneId), clean(row.geneName), clean(row.status), clean(row.biotype), clean(row.submittedId), clean(row.note)));
            writer.write('\n');
        }
    }

    private static String clean(String value) { return value.replace('\t', ' ').replace('\r', ' ').replace('\n', ' '); }

    private static final class Gene {
        final String id, name, status, biotype;
        Gene(String id, String name, String status, String biotype) {
            this.id = id; this.name = name; this.status = status.isEmpty() ? MISSING : status; this.biotype = biotype;
        }
    }

    public static final class Row {
        private final String geneId, geneName, status, biotype, submittedId, note;
        Row(String geneId, String geneName, String status, String biotype, String submittedId, String note) {
            this.geneId = geneId; this.geneName = geneName; this.status = status;
            this.biotype = biotype; this.submittedId = submittedId; this.note = note;
        }
        public String getGeneId() { return geneId; }
        public String getGeneName() { return geneName; }
        public String getStatus() { return status; }
        public String getBiotype() { return biotype; }
        public String getSubmittedId() { return submittedId; }
        public String getNote() { return note; }
    }
}
