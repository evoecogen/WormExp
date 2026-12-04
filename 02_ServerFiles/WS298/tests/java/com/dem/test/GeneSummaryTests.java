package com.dem.test;

import com.demo.util.GeneSummaryData;
import java.io.*;
import java.lang.reflect.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import javax.servlet.ServletContext;

public final class GeneSummaryTests {
    public static void run() throws Exception {
        String id = "WBGene00000001";
        String notes = "{\"gene\": {\"primaryExternalId\": \"WB:" + id + "\", \"relatedNotes\": ["
            + "{\"freeText\":\"Automated\",\"noteType\":{\"name\":\"automated_gene_description\"}},"
            + "{\"noteType\":{\"name\":\"MOD_provided_gene_description\"},\"freeText\":\"Curated \\\"PI3K\\\"; \\u03b1\\nnext\\tline\\\\end\"}],"
            + "\"other\": [null,true,false,1,-1.2e+2,{\"unused\":\"ok\"}]}}";
        Map<String,Object> result = GeneSummaryData.parseAlliance(notes, id);
        assert result.get("overview").equals("Curated \"PI3K\"; \u03b1\nnext\tline\\end") : result;
        assert result.get("overviewSource").equals("MOD_provided_gene_description");
        assert result.get("overviewStatus").equals("available");
        result = GeneSummaryData.parseAlliance(notes.replace("MOD_provided_gene_description", "ignored"), id);
        assert result.get("overview").equals("Automated");
        result = GeneSummaryData.parseAlliance("{\"gene\":{\"relatedNotes\":[{\"freeText\":\"Fallback\",\"noteType\":{\"name\":\"MOD_provided_automated_gene_description\"}}]}}", id);
        assert result.get("overview").equals("Fallback");
        result = GeneSummaryData.parseAlliance("{\"geneSynopsis\": null, \"automatedGeneSynopsis\": \"Legacy\"}", id);
        assert result.get("overview").equals("Legacy");
        assert GeneSummaryData.parseAlliance("{}", id).get("overviewStatus").equals("not_available");
        for (String bad : Arrays.asList("{", "{\"geneSynopsis\":\"bad\\x\"}", "{\"geneSynopsis\":\"bad\\uZZZZ\"}", "{} trailing", "[]", "{\"gene\":{\"primaryExternalId\":\"WB:WBGene00000002\"}}", "[".repeat(66) + "0" + "]".repeat(66))) {
            try { GeneSummaryData.parseAlliance(bad, id); throw new AssertionError("Invalid JSON or wrong gene accepted: " + bad); }
            catch (IOException expected) { }
        }
        String csv = "6239,WBGene00000001,aap-1,Y110A7A.10,Live,protein_coding_gene\n"
            + "6239,WBGene00000021,abt-3,F55G11.9,Live,pseudogene\n";
        Map<String,Object> attributes = new HashMap<>();
        ServletContext context = (ServletContext) Proxy.newProxyInstance(GeneSummaryTests.class.getClassLoader(), new Class[]{ServletContext.class}, (object, method, arguments) -> {
            switch (method.getName()) {
                case "getAttribute": return attributes.get(arguments[0]);
                case "setAttribute": attributes.put((String)arguments[0], arguments[1]); return null;
                case "getResourceAsStream": return ((String)arguments[0]).endsWith(".csv") ? new ByteArrayInputStream(csv.getBytes(StandardCharsets.UTF_8)) : null;
                default: return null;
            }
        });
        BackendRegressionTests.HttpMocks mock = new BackendRegressionTests.HttpMocks();
        mock.parameters.put("geneId", new String[]{id, "aap-1", "F55G11.9", "wbgene00000001", "unmatched\"\t"});
        mock.parameters.put("metadataOnly", new String[]{"1"});
        GeneSummaryData.respond(context, mock.request, mock.response);
        String body = mock.body.toString();
        assert mock.status == 200 && mock.contentType.startsWith("application/json");
        assert body.contains("\"geneName\":\"aap-1\"") && body.contains("\"biotype\":\"protein_coding\"");
        assert body.contains("\"biotype\":\"pseudogene\"") && body.contains("\"overviewStatus\":\"not_requested\"");
        assert body.contains("unmatched\\\"\\u0009") && body.contains("\"resolved\":null");
        for (String[] ids : Arrays.asList(new String[0], new String[]{""}, new String[]{id, id}, Collections.nCopies(501, id).toArray(new String[0]))) {
            BackendRegressionTests.HttpMocks invalid = new BackendRegressionTests.HttpMocks();
            invalid.parameters.put("geneId", ids);
            GeneSummaryData.respond(context, invalid.request, invalid.response);
            assert invalid.status == 400;
        }
        System.out.println("PASS: current and legacy gene overview schemas, curated/automated fallback, Unicode, invalid JSON, and WS298 batch metadata.");
    }
}
