package com.dem.test;

import com.dem.stat.pAdjustMethod;
import com.demo.struts.actions.DownloadAction;
import com.demo.struts.actions.UniverseDownloadAction;
import com.demo.struts.actions.UploadAction;
import com.demo.util.UploadedGeneDetails;
import com.demo.struts.forms.UploadForm;
import com.demo.util.TimeLimit;
import org.apache.struts.action.ActionMapping;
import java.io.*;
import java.lang.reflect.Proxy;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.rmi.server.UnicastRemoteObject;
import java.util.*;
import java.util.concurrent.*;
import javax.servlet.http.*;

/** Dependency-free regression harness; throws on the first failed acceptance invariant. */
public final class BackendRegressionTests {
    private static int checks;
    private static void check(boolean condition, String message) {
        checks++;
        if (!condition) throw new AssertionError(message);
    }
    private static String id(int index) { return String.format(Locale.ROOT, "WBGene%08d", index); }

    private static Path fixture(Path root, boolean duplicates) throws Exception {
        return fixture(root, duplicates, 160);
    }

    private static Path fixture(Path root, boolean duplicates, int termCount) throws Exception {
        Path dir = Files.createTempDirectory(root, duplicates ? "duplicate_" : "clean_");
        StringBuilder ids = new StringBuilder("\uFEFF"), terms = new StringBuilder("\uFEFF"), refs = new StringBuilder("\uFEFF");
        for (int i = 0; i < 300; i++) ids.append(id(i)).append(',').append(i == 0 ? "\"symbol,zero\"" : "symbol-" + i).append(',').append("seq-" + i).append('\n');
        for (int i = 0; i < termCount; i++) {
            terms.append(id(i % 160)).append("\tTerm").append(i).append('\n');
            terms.append(id(i % 160 + 1)).append("\tTerm").append(i).append('\n');
            refs.append("Term").append(i).append("\tWBPaper1\tDéveloppement α\n");
        }
        for (int i = 0; i < 299; i++) terms.append(id(i)).append("\tLargeTerm\n");
        if (duplicates) for (int i = 0; i < 10; i++) terms.append(id(i)).append("\tTerm").append(i).append('\n');
        terms.append("unknown\tTerm0\nmalformed\n");
        Files.writeString(dir.resolve("ids.csv"), ids, StandardCharsets.UTF_8);
        Files.writeString(dir.resolve("terms.tsv"), terms, StandardCharsets.UTF_8);
        Files.writeString(dir.resolve("refs.tsv"), refs, StandardCharsets.UTF_8);
        Files.writeString(dir.resolve("dat.properties"), "idfile=ids.csv\nreffile=refs.tsv\ndataset.1.id=fixture\ndataset.1.path=terms.tsv\nannotation.release=fixture-release\n", StandardCharsets.UTF_8);
        return dir;
    }

    private static ArrayList<String> range(int start, int end) {
        ArrayList<String> genes = new ArrayList<>();
        for (int i = start; i < end; i++) genes.add(id(i));
        return genes;
    }
    private static ResultTable analyse(Hi hi, List<String> genes, List<String> background) throws Exception {
        return hi.analysis(hi.check(genes), new String[]{"fixture"}, background).get("org");
    }
    private static int[] rows(ResultTable table) {
        int[] rows = new int[table.getIndex().length];
        for (int i = 0; i < rows.length; i++) rows[i] = i;
        return rows;
    }
    private static String snapshot(ResultTable table) { return ResultTsv.render(table, rows(table), true, true, true); }

    private static void partitions(ResultTable table, Set<String> effectiveQuery, Set<String> universe) {
        check(table.getTestSize() == effectiveQuery.size(), "Effective sample size");
        check(table.getPopsize() == universe.size(), "Effective population size");
        check(table.getTestSize() <= table.getPopsize(), "Sample bounded by population");
        for (int i = 0; i < table.getSetsize(); i++) {
            Set<String> overlap = new HashSet<>(table.getOverlapID()[i]);
            Set<String> onlyInput = new HashSet<>(table.getuID1()[i]);
            Set<String> onlyTerm = new HashSet<>(table.getuID2()[i]);
            check(overlap.size() == table.getCounts()[i], "Overlap count deduplicated");
            check(effectiveQuery.containsAll(overlap), "Overlap belongs to query");
            check(universe.containsAll(onlyTerm), "Term genes belong to background");
            check(Collections.disjoint(overlap, onlyInput) && Collections.disjoint(overlap, onlyTerm), "Disjoint partitions");
            Set<String> reconstructed = new HashSet<>(overlap);
            reconstructed.addAll(onlyInput);
            check(reconstructed.equals(effectiveQuery), "Overlap + unique input reconstructs effective query");
            check(overlap.size() + onlyTerm.size() == table.getSizeofSet()[i], "Overlap + unique term equals term size");
        }
    }

    private static void parsers() throws Exception {
        for (String text : Arrays.asList("WBGene00000001\nWBGene00000002", "\uFEFFWBGene00000001\r\nWBGene00000002", "WBGene00000001,WBGene00000002", "\uFEFF\"WBGene00000001\",\"WBGene00000002\"", "\nWBGene00000001\nWBGene00000002", "gene_id\nWBGene00000001\nWBGene00000002")) {
            check(IdentifierText.readGeneList(new StringReader(text), 30000).equals(Arrays.asList("WBGene00000001", "WBGene00000002")), "BOM/header/no-header upload preservation");
        }
        List<List<String>> csv = IdentifierText.readCsv(new StringReader("\uFEFFid,\"symbol, name\",\"escaped \"\"quote\"\"\"\r\nsecond,\"two\nlines\",\n"));
        check(csv.get(0).get(1).equals("symbol, name"), "CSV embedded comma");
        check(csv.get(0).get(2).equals("escaped \"quote\""), "CSV escaped quote");
        check(csv.get(1).get(1).equals("two\nlines"), "CSV multiline field");
        check(csv.get(1).size() == 3, "CSV trailing empty field");
        try { IdentifierText.readCsv(new StringReader("\"unfinished")); throw new AssertionError("Invalid CSV accepted"); }
        catch (IOException expected) { checks++; }
        check(IdentifierText.normalize(" \uFEFF\"aAp-1\"\r ").equals("aAp-1"), "Identifier normalization preserves case");
    }

    private static void probabilities() {
        int[][] inputs = {{100,20,10,3},{32813,100,500,40},{500000,3000,2000,80},{200,20,20,20},{100,20,10,0},{1000,990,100,100}};
        double[] reference = {0.3187799361823112,2.569664883198749e-46,3.1377191405989364e-39,6.197369659445108e-28,1.0,0.34692771479200607};
        for (int i = 0; i < inputs.length; i++) {
            int[] v = inputs[i];
            double actual = Hi.enrichmentTail(v[0],v[1],v[2],v[3]);
            check(Math.abs(actual - reference[i]) <= reference[i] * 1e-8, "SciPy survival-tail reference " + i + ": " + actual);
        }
        for (String value : Arrays.asList("0", "1e-10", "0.0000000001", "0.0001", "0.1", "1", "0,001")) {
            check(ProbabilityCutoff.parse(value, 0.1) >= 0, "Valid probability cutoff: " + value);
        }
        for (String value : Arrays.asList("-0.1", "1.1", "NaN", "Infinity", "abc")) {
            try { ProbabilityCutoff.parse(value, 0.1); throw new AssertionError("Invalid cutoff accepted: " + value); }
            catch (IllegalArgumentException expected) { checks++; }
        }
        ResultTable table = new ResultTable();
        table.setBH(new Double[]{1e-12}); table.setBonferroni(new Double[]{1e-12}); table.setPvalue(new Double[]{1e-6});
        check(ProbabilityCutoff.passes(table, 0, "fdr", 1e-10), "Stringent FDR cutoff");
        check(ProbabilityCutoff.passes(table, 0, "bonferroni", 1e-10), "Stringent Bonferroni cutoff");
        check(ProbabilityCutoff.passes(table, 0, "pvalue", 1e-4), "Raw p-value cutoff");
        check(new pAdjustMethod(new Double[]{0.01,0.04}, new String("BH")).getAdjPvalue()[0] == 0.02, "Adjustment method string equality");
    }

    public static final class HttpMocks {
        public final Map<String,Object> attributes = new HashMap<>();
        public final Map<String,String[]> parameters = new HashMap<>();
        public final Map<String,String> headers = new HashMap<>();
        public final StringWriter body = new StringWriter();
        public int status = 200;
        public String contentType, encoding;
        public Part part;
        public javax.servlet.ServletContext servletContext;
        public final HttpSession session = (HttpSession) Proxy.newProxyInstance(BackendRegressionTests.class.getClassLoader(), new Class[]{HttpSession.class}, (proxy, method, args) -> {
            if (method.getName().equals("getAttribute")) return attributes.get(args[0]);
            if (method.getName().equals("setAttribute")) { attributes.put((String)args[0], args[1]); return null; }
            if (method.getName().equals("removeAttribute")) { attributes.remove(args[0]); return null; }
            return defaultValue(method.getReturnType());
        });
        public final HttpServletRequest request = (HttpServletRequest) Proxy.newProxyInstance(BackendRegressionTests.class.getClassLoader(), new Class[]{HttpServletRequest.class}, (proxy, method, args) -> {
            switch (method.getName()) {
                case "getSession": return session;
                case "getParameterValues": return parameters.get(args[0]);
                case "getParameter": String[] value = parameters.get(args[0]); return value == null ? null : value[0];
                case "getContextPath": return "/wormexp";
                case "getQueryString": return "run_id=abc&network_frac_per_cluster=0.35";
                case "getPart": return part;
                case "getServletContext": return servletContext;
                default: return defaultValue(method.getReturnType());
            }
        });
        public final HttpServletResponse response = (HttpServletResponse) Proxy.newProxyInstance(BackendRegressionTests.class.getClassLoader(), new Class[]{HttpServletResponse.class}, (proxy, method, args) -> {
            switch (method.getName()) {
                case "getWriter": return new PrintWriter(body);
                case "setContentType": contentType = (String)args[0]; return null;
                case "setCharacterEncoding": encoding = (String)args[0]; return null;
                case "setHeader": headers.put((String)args[0],(String)args[1]); return null;
                case "setStatus": case "sendError": status = (Integer)args[0]; return null;
                default: return defaultValue(method.getReturnType());
            }
        });
    }
    private static Object defaultValue(Class<?> type) { return type == boolean.class ? false : type == int.class ? 0 : type == long.class ? 0L : null; }

    private static void downloads(ResultTable table) throws Exception {
        String ids = "6239," + id(0) + ",,seq-0,Live,gene\n"
            + "6239," + id(1) + ",aap-1,seq-1,Live,gene\n";
        String biotypes = "GeneID\tBiotype\tChromosome\tAnnotationRelease\n";
        Map<String,Object> annotationCache = new HashMap<>();
        javax.servlet.ServletContext context = (javax.servlet.ServletContext) Proxy.newProxyInstance(
            BackendRegressionTests.class.getClassLoader(), new Class[]{javax.servlet.ServletContext.class},
            (proxy, method, args) -> {
                switch (method.getName()) {
                    case "getAttribute": return annotationCache.get(args[0]);
                    case "setAttribute": annotationCache.put((String)args[0], args[1]); return null;
                    case "getResourceAsStream": return new ByteArrayInputStream(
                        (((String)args[0]).endsWith(".csv") ? ids : biotypes).getBytes(StandardCharsets.UTF_8));
                    default: return null;
                }
            });
        UploadedGeneDetails annotations = UploadedGeneDetails.read(new StringReader(ids), new StringReader(biotypes));
        HttpMocks mock = new HttpMocks();
        mock.servletContext = context;
        Map<String,ResultTable> results = new LinkedHashMap<>(); results.put("org", table);
        mock.attributes.put("ResultsTable", results);
        mock.parameters.put("input", new String[]{"Download"});
        mock.parameters.put("Setselect", Arrays.stream(rows(table)).mapToObj(Integer::toString).toArray(String[]::new));
        mock.parameters.put("IDselect", new String[]{"overlapped","uid1","uid2"});
        new DownloadAction().execute(null,null,mock.request,mock.response);
        check(mock.contentType.equals("text/tab-separated-values; charset=UTF-8"), "TSV HTTP MIME");
        check(mock.headers.get("Content-Disposition").equals("attachment; filename=\"ResultsTable.tsv\""), "TSV HTTP filename");
        check(mock.encoding.equals("UTF-8") && mock.body.toString().contains("Développement α"), "Unicode HTTP body");
        check(mock.body.toString().equals(ResultTsv.renderWithSymbols(table, rows(table), true, true, true,
            annotations::geneSymbol)), "Complete HTTP body includes symbols without changing analytical values");
        check(mock.body.toString().startsWith("Description\tTerm\tCounts\tListSize\tPopHit\tPopSize\tPvalue\tBonferroni\tFDR\tOverlappedID\tOverlappedID_symbols\tuniqueIDofInput\t"),
            "Symbol column follows overlap IDs in the TSV");
        check(mock.body.toString().contains(id(0) + ";" + id(1) + "\t" + id(0) + ";aap-1\t"),
            "Symbols retain ID order and missing symbols fall back to IDs");
        HttpMocks defaultOptions = new HttpMocks();
        defaultOptions.servletContext = context;
        defaultOptions.attributes.put("ResultsTable", results);
        defaultOptions.parameters.put("input", new String[]{"Download"});
        defaultOptions.parameters.put("Setselect", new String[]{"0"});
        defaultOptions.parameters.put("IDselect", new String[]{"overlapped"});
        new DownloadAction().execute(null,null,defaultOptions.request,defaultOptions.response);
        check(defaultOptions.body.toString().startsWith("Description\tTerm\tCounts\tListSize\tPopHit\tPopSize\tPvalue\tBonferroni\tFDR\tOverlappedID\tOverlappedID_symbols\tRefs\n"),
            "Default download includes overlap IDs and symbols");
        mock.parameters.put("Setselect", new String[]{"-1"});
        mock.status = 200;
        new DownloadAction().execute(null,null,mock.request,mock.response);
        check(mock.status == 400, "Invalid download row rejected");
        mock.parameters.put("kind", new String[]{"summary"});
        new UniverseDownloadAction().execute(null,null,mock.request,mock.response);
        check(mock.headers.get("Content-Disposition").contains("gene_universe_summary.tsv"), "Universe summary downloadable");
    }

    private static void largePackedDownload(Path root) throws Exception {
        Hi fixtureService = new Hi("large-download", fixture(root, false, 1500).resolve("dat.properties"));
        try {
            ResultTable table = analyse(fixtureService, range(0, 162), null);
            int[] selected = rows(table);
            check(selected.length == 1501, "Large download fixture contains more than 1000 distinct rows");
            HttpMocks mock = new HttpMocks();
            UploadedGeneDetails annotations = UploadedGeneDetails.read(new StringReader(""), null);
            mock.servletContext = (javax.servlet.ServletContext) Proxy.newProxyInstance(
                BackendRegressionTests.class.getClassLoader(), new Class[]{javax.servlet.ServletContext.class},
                (proxy, method, args) -> "getAttribute".equals(method.getName()) ? annotations : null);
            mock.attributes.put("ResultsTable", new LinkedHashMap<>(Map.of("org", table)));
            mock.parameters.put("input", new String[]{"Download"});
            mock.parameters.put("IDselect", new String[]{"overlapped", "uid1", "uid2"});
            String packed = Arrays.stream(selected).mapToObj(Integer::toString)
                .collect(java.util.stream.Collectors.joining(","));
            mock.parameters.put("SetselectPacked", new String[]{packed});
            new DownloadAction().execute(null, null, mock.request, mock.response);
            check(mock.status == 200 && "1501".equals(mock.headers.get("X-WormExp-Exported-Rows")),
                "A single form field exports every row including those beyond the servlet parameter limit");
            check(mock.body.toString().equals(ResultTsv.renderWithSymbols(table, selected, true, true, true, gene -> gene)),
                "Packed export preserves row order and all three gene lists");

            mock.parameters.put("SetselectPacked", new String[]{"0,"});
            new DownloadAction().execute(null, null, mock.request, mock.response);
            check(mock.status == 400, "Malformed packed row selection is rejected");
        } finally {
            UnicastRemoteObject.unexportObject(fixtureService, true);
        }
    }

    private static void uploads(Hi hi) throws Exception {
        UploadedGeneDetails annotations = UploadedGeneDetails.read(new StringReader(
            "6239," + id(0) + ",symbol-0,seq-0,Live,protein_coding_gene\n"
            + "6239," + id(1) + ",symbol-1,seq-1,Live,protein_coding_gene\n"), null);
        UploadAction action = new UploadAction() {
            @Override protected WEInterface enrichmentService() { return hi; }
            @Override protected UploadedGeneDetails identifierAnnotations(javax.servlet.http.HttpServletRequest request) { return annotations; }
        };
        for (String input : Arrays.asList(id(0) + "\n" + id(1), "\uFEFFgene_id\r\n\"" + id(0) + "\",\"" + id(1) + "\"")) {
            HttpMocks mock = new HttpMocks();
            UploadForm form = new UploadForm(); form.setType("1"); form.setText(input);
            try {
                ActionMapping mapping = new ActionMapping() {
                    @Override public org.apache.struts.action.ActionForward findForward(String name) {
                        return new org.apache.struts.action.ActionForward("/table.jsp");
                    }
                };
                action.execute(mapping, form, mock.request, mock.response);
                check(!mock.attributes.containsKey("uploadingerror"), "HTTP upload accepted");
                List<?> checked = (List<?>) mock.attributes.get("TestList");
                check(((List<?>) checked.get(0)).size() == 2, "HTTP upload preserves first gene with or without header");
                check(mock.attributes.get("TestListSubmittedCount").equals(2), "HTTP upload metadata");
                check(!((com.demo.util.UploadIdentifierAudit) mock.attributes.get("TestListAudit")).isBlocking(), "Clean upload passes identifier audit");
            } finally {
                TimeLimit timer = (TimeLimit) mock.attributes.get("TestListtimer");
                if (timer != null) timer.timer.cancel();
            }
        }
    }

    public static void main(String[] args) throws Exception {
        Path project = Paths.get(args[0]).toAbsolutePath();
        Path root = project.resolve("build/test-fixtures"); Files.createDirectories(root);
        Hi clean = null, duplicate = null;
        try {
            parsers(); probabilities();
            Path cleanFixture = fixture(root, false);
            clean = new Hi("clean-fixture", cleanFixture.resolve("dat.properties"));
            uploads(clean);
            duplicate = new Hi("duplicate-fixture", fixture(root, true).resolve("dat.properties"));
            check(clean.getDefaultUniverse().size() == 299, "Default universe is curated union, excluding recognised unused ID");
            check(clean.check(Arrays.asList("\uFEFF\"" + id(0) + "\"", "symbol,zero")).get(0).size() == 1, "BOM backend ID and aliases deduplicate");
            check(clean.search("LargeTerm").getSetname().length == 299, "Search handles >127 genes");
            ArrayList<String> queryA = range(0,150), queryB = range(170,220);
            queryA.add(id(299));
            ResultTable a = analyse(clean, queryA, null);
            String original = snapshot(a);
            analyse(clean, queryB, null);
            check(original.equals(snapshot(analyse(clean,queryA,null))), "Sequential A/B/A isolation");
            check(original.equals(snapshot(analyse(duplicate,queryA,null))), "Duplicate rows do not alter counts or probabilities");
            partitions(a,new HashSet<>(range(0,150)),clean.getDefaultUniverse());
            check(a.getSetsize() > 127 && a.getTestSize() > 127, "More than 127 terms and query genes");
            check(a.getUniverseSummary().getCounts().get("Query genes outside background") == 1, "Recognised unused query ID excluded and reported");
            ArrayList<String> background = range(0,70); background.add(id(299)); background.add("unknown"); background.add(id(0));
            ResultTable custom = analyse(clean,queryA,background);
            partitions(custom,new HashSet<>(range(0,70)),new HashSet<>(range(0,70)));
            check(custom.getUniverseSummary().getMode().equals("custom"), "Custom background metadata");
            check(custom.getUniverseSummary().getCounts().get("Query genes outside background") == 81, "Outside-background queries reported");
            check(custom.getUniverseSummary().getCounts().get("Excluded/unknown identifiers") == 2, "Unknown and unrepresented background excluded");
            try { analyse(clean,range(200,210),background); throw new AssertionError("Empty effective query accepted"); }
            catch (java.rmi.RemoteException expected) { checks++; }
            Set<String> memberIds = new HashSet<>();
            for (String row : a.getUniverseSummary().getMembersTsv().split("\n")) if (!row.startsWith("GeneID")) check(memberIds.add(row.split("\t")[0]), "Unique universe member row");
            check(memberIds.size() == a.getPopsize(), "Universe member count equals population");
            check(a.getUniverseSummary().getSummaryTsv().contains("Unclassified\t299\t100.000000"), "Unclassified summary sums exactly to population");
            check(duplicate.getLoadDiagnostics().values().contains(10L), "Duplicate startup diagnostics");
            final Hi concurrent = clean;
            String bSnapshot = snapshot(analyse(clean,queryB,null));
            ExecutorService workers = Executors.newFixedThreadPool(4);
            try {
                List<Future<String>> runs = new ArrayList<>();
                for (int i = 0; i < 20; i++) { final boolean isA = i % 2 == 0; runs.add(workers.submit(() -> snapshot(analyse(concurrent,isA ? queryA : queryB,null)))); }
                for (int i = 0; i < runs.size(); i++) check(runs.get(i).get().equals(i % 2 == 0 ? original : bSnapshot), "Concurrent request isolation");
            } finally { workers.shutdownNow(); }
            downloads(a);
            largePackedDownload(root);
            Files.writeString(project.resolve("build/backend_results.tsv"), original, StandardCharsets.UTF_8);
            ProxyRegressionTests.run();
            UploadedGeneDetailsTests.run(project);
            UploadIdentifierAuditTests.run(project);
            GeneSummaryTests.run();
            System.out.println("PASS: " + checks + " backend acceptance checks; isolation, universes, parsers, tails, HTTP TSV, and proxy.");
        } finally {
            if (clean != null) UnicastRemoteObject.unexportObject(clean,true);
            if (duplicate != null) UnicastRemoteObject.unexportObject(duplicate,true);
        }
    }
}
