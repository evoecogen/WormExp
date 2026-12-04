package com.dem.test;

import com.demo.struts.actions.AnalysisAction;
import com.demo.util.UploadIdentifierAudit;
import com.demo.util.UploadedGeneDetails;
import java.io.StringReader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import org.apache.struts.action.ActionForward;

public final class UploadIdentifierAuditTests {
    private static UploadedGeneDetails fixture() throws Exception {
        return UploadedGeneDetails.read(new StringReader(
            "6239,WBGene00000001,aap-1,Y110A7A.10,Live,protein_coding_gene\n"
            + "6239,WBGene00000002,aat-1,F27C8.1,Live,protein_coding_gene\n"
            + "6239,WBGene00000003,aat-2,F07C3.7,Live,protein_coding_gene\n"
            + "6239,WBGene00000945,dec-7,,Dead,gene\n"
            + "6239,WBGene00010540,dec-7,K03H1.5,Live,protein_coding_gene\n"), null);
    }

    private static UploadIdentifierAudit inspect(String text, UploadedGeneDetails annotations) throws Exception {
        return UploadIdentifierAudit.inspect(UploadIdentifierAudit.readGeneRows(new StringReader(text), 30000), annotations);
    }

    public static void run(Path project) throws Exception {
        UploadedGeneDetails annotations = fixture();
        UploadIdentifierAudit consistent = inspect("WBGene00000001,aap-1\nWBGene00000002,F27C8.1\n", annotations);
        assert !consistent.isBlocking() && consistent.getTotalIssueCount() == 0;
        assert consistent.getSafeIdentifiers().size() == 4;

        UploadIdentifierAudit conflict = inspect("WBGene00000001,aat-1\n", annotations);
        assert conflict.isBlocking() && conflict.getConflictCount() == 1;
        assert conflict.getIssues().get(0).getLineNumber() == 1;
        assert conflict.getIssues().get(0).getMessage().contains("WBGene00000002");

        UploadIdentifierAudit ambiguous = inspect("\nWBGene00000945,dec-7\n", annotations);
        assert ambiguous.isBlocking() && ambiguous.getAmbiguousCount() == 1;
        assert ambiguous.getIssues().get(0).getLineNumber() == 2;
        assert ambiguous.getIssues().get(0).getMessage().contains("WBGene00010540");
        assert ambiguous.getSafeIdentifiers().equals(Collections.singletonList("WBGene00000945"));
        assert ambiguous.getAmbiguousIdentifiers().equals(Collections.singletonList("dec-7"));

        UploadIdentifierAudit flat = inspect("WBGene00000001,WBGene00000002\naap-1 aat-1\n", annotations);
        assert !flat.isBlocking() && flat.getTotalIssueCount() == 0;
        UploadIdentifierAudit unmatched = inspect("WBGene99999999\nOLD_ALIAS_TEST_ONLY\n", annotations);
        assert !unmatched.isBlocking() && unmatched.getUnmatchedCount() == 2;

        BackendRegressionTests.HttpMocks mock = new BackendRegressionTests.HttpMocks();
        mock.attributes.put("TestList", new ArrayList<>(Arrays.asList(
            new ArrayList<>(Collections.singletonList("WBGene00000001")),
            new ArrayList<>(Collections.singletonList("WBGene00000001")), new ArrayList<String>())));
        mock.attributes.put("TestListAudit", conflict);
        ActionForward blocked = new AnalysisAction().execute(null, null, mock.request, mock.response);
        assert "/index.do".equals(blocked.getPath()) && !mock.attributes.containsKey("ResultsTable");

        try (java.io.Reader ids = Files.newBufferedReader(project.resolve("webapp/WEB-INF/data/WS298_gene_identifiers.csv"));
             java.io.Reader biotypes = Files.newBufferedReader(project.resolve("webapp/WEB-INF/data/WS298_gene_biotypes.tsv"))) {
            UploadedGeneDetails real = UploadedGeneDetails.read(ids, biotypes);
            assert real.candidateGeneIds("dec-7").containsAll(Arrays.asList("WBGene00000945", "WBGene00010540"));
            assert inspect("WBGene00000945,dec-7\n", real).getAmbiguousCount() == 1;
        }
        System.out.println("PASS: WS298 upload conflicts, ambiguous names, unmatched entries and analysis gate.");
    }
}
