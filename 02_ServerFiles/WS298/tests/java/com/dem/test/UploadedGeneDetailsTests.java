package com.dem.test;

import com.demo.util.UploadedGeneDetails;
import com.demo.struts.actions.DownloadAction;
import java.io.*;
import java.lang.reflect.Proxy;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import javax.servlet.ServletContext;

public final class UploadedGeneDetailsTests {
    private static List<List<String>> checked(List<String> canonical, List<String> submitted, List<String> unknown) {
        return Arrays.asList(canonical, submitted, unknown);
    }
    public static void run(Path project) throws Exception {
        String csv = "6239,WBGene00000001,aap-1,Y110A7A.10,Live,protein_coding_gene\n"
            + "6239,WBGene00000021,abt-3,F55G11.9,Live,pseudogene\n"
            + "6239,WBGene00000052,,,Dead,gene\n"
            + "6239,WBGene00000053,,,Suppressed,gene\n"
            + "6239,WBGene00000054,shared,seq-a,Live,gene\n"
            + "6239,WBGene00000055,shared,seq-b,Live,ncRNA_gene\n";
        String types = "GeneID\tBiotype\tChromosome\tAnnotationRelease\nWBGene00000054\tlincRNA\tI\tWS298\n";
        UploadedGeneDetails data = UploadedGeneDetails.read(new StringReader(csv), new StringReader(types));
        Object upload = checked(Arrays.asList("WBGene00000001", "WBGene00000021"), Arrays.asList("aap-1", "F55G11.9"),
            Arrays.asList("WBGene00000052", "WBGene00000053", "WBGene99999999", "not-a-gene", "seq-a", "shared"));
        List<UploadedGeneDetails.Row> known = data.rows(upload, true), unknown = data.rows(upload, false);
        assert known.size() == 2 && known.get(0).getGeneId().equals("WBGene00000001");
        assert known.get(0).getGeneName().equals("aap-1") && known.get(0).getSubmittedId().equals("aap-1");
        assert known.get(0).getStatus().equals("Live") && known.get(0).getBiotype().equals("protein_coding");
        assert known.get(1).getBiotype().equals("pseudogene") && known.get(1).getSubmittedId().equals("F55G11.9");
        assert unknown.get(0).getStatus().equals("Dead") && unknown.get(0).getBiotype().equals("gene (unspecified)");
        assert unknown.get(1).getStatus().equals("Suppressed");
        assert unknown.get(2).getGeneId().equals("WBGene99999999") && unknown.get(2).getStatus().equals("Not available");
        assert unknown.get(3).getGeneId().isEmpty() && unknown.get(3).getSubmittedId().equals("not-a-gene");
        assert unknown.get(4).getGeneId().equals("WBGene00000054") && unknown.get(4).getBiotype().equals("lincRNA");
        assert unknown.get(5).getGeneId().isEmpty() : "Ambiguous aliases must not invent a WormBase ID";
        assert data.geneSymbol("WBGene00000001").equals("aap-1");
        assert data.geneSymbol("WBGene00000052").equals("WBGene00000052");
        assert data.geneSymbol("WBGene99999999").equals("WBGene99999999");
        assert data.rows(null, true).isEmpty();
        try {
            UploadedGeneDetails.read(new StringReader(csv), new StringReader(types.replace("WS298", "WS297")));
            throw new AssertionError("Mismatched annotation release accepted");
        } catch (IOException expected) { }
        Map<String,Object> cache = new HashMap<>();
        ServletContext context = (ServletContext)Proxy.newProxyInstance(UploadedGeneDetailsTests.class.getClassLoader(), new Class[]{ServletContext.class}, (object, method, arguments) -> {
            switch (method.getName()) {
                case "getAttribute": return cache.get(arguments[0]);
                case "setAttribute": cache.put((String)arguments[0], arguments[1]); return null;
                case "getResourceAsStream": return new ByteArrayInputStream(((String)arguments[0]).endsWith(".csv") ? csv.getBytes(StandardCharsets.UTF_8) : types.getBytes(StandardCharsets.UTF_8));
                default: return null;
            }
        });
        assert UploadedGeneDetails.forApplication(context) == UploadedGeneDetails.forApplication(context);
        for (String kind : Arrays.asList("rid", "wid")) {
            BackendRegressionTests.HttpMocks mock = new BackendRegressionTests.HttpMocks();
            mock.servletContext = context;
            mock.attributes.put("TestList", upload);
            mock.parameters.put("input", new String[]{kind});
            new DownloadAction().execute(null, null, mock.request, mock.response);
            assert mock.status == 200 && mock.contentType.startsWith("text/tab-separated-values");
            assert mock.headers.get("Content-Disposition").contains(kind.equals("rid") ? "known_genes_WS298.tsv" : "unknown_genes_WS298.tsv");
            assert mock.body.toString().startsWith("WormBaseID\tGeneName\tStatus\tBiotype\tSubmittedID\tNote\n");
            assert mock.body.toString().split("\n").length == (kind.equals("rid") ? 3 : 7);
        }
        BackendRegressionTests.HttpMocks expired = new BackendRegressionTests.HttpMocks();
        expired.parameters.put("input", new String[]{"rid"});
        new DownloadAction().execute(null, null, expired.request, expired.response);
        assert expired.status == 404;
        // Confirm exports contain all rows even though the page previews only 100.
        BackendRegressionTests.HttpMocks large = new BackendRegressionTests.HttpMocks();
        UploadedGeneDetails.download(large.response, data.rows(checked(Collections.nCopies(150, "WBGene00000001"),
            Collections.nCopies(150, "aap-1"), Collections.emptyList()), true), true);
        assert large.body.toString().split("\n").length == 151;
        try (Reader ids = Files.newBufferedReader(project.resolve("webapp/WEB-INF/data/WS298_gene_identifiers.csv"));
             Reader annotation = Files.newBufferedReader(project.resolve("webapp/WEB-INF/data/WS298_gene_biotypes.tsv"))) {
            UploadedGeneDetails real = UploadedGeneDetails.read(ids, annotation);
            assert real.getAnnotationCount() == 52110;
            List<String> identifiers;
            try (Reader manual = Files.newBufferedReader(project.resolve("tests/manual_upload/geneset.csv"))) {
                identifiers = IdentifierText.readGeneList(manual, 30000);
            }
            List<UploadedGeneDetails.Row> rows = real.rows(checked(identifiers, identifiers, Collections.emptyList()), true);
            assert rows.size() == 20 && rows.get(0).getGeneName().equals("aap-1");
            assert rows.stream().allMatch(row -> row.getStatus().equals("Live") && row.getBiotype().equals("protein_coding"));
        }
        System.out.println("PASS: gene-list names, aliases, status, biotypes, complete downloads, expiry, and 52,110 WS298 annotations.");
    }
}
