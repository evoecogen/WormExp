package com.dem.test;

import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.rmi.server.UnicastRemoteObject;
import java.util.*;

/** Read-only analysis of configured data; writes only to the explicitly named output directory. */
public final class UniverseAudit {
    public static void main(String[] args) throws Exception {
        if (args.length != 2) throw new IllegalArgumentException("Usage: UniverseAudit propertiesPath outputDirectory");
        Hi hi = new Hi("universe-audit", Paths.get(args[0]));
        try {
            String gene = hi.getDefaultUniverse().iterator().next();
            ResultTable table = hi.analysis(hi.check(Collections.singletonList(gene)), null, null).get("org");
            GeneUniverseSummary summary = table.getUniverseSummary();
            Path output = Paths.get(args[1]).toAbsolutePath(); Files.createDirectories(output);
            Files.writeString(output.resolve("gene_universe_members.tsv"), summary.getMembersTsv(), StandardCharsets.UTF_8);
            Files.writeString(output.resolve("gene_universe_summary.tsv"), summary.getSummaryTsv(), StandardCharsets.UTF_8);
            Files.writeString(output.resolve("runtime-data-paths.txt"), hi.getRuntimeDataPaths(), StandardCharsets.UTF_8);
            System.out.println("Default enrichment universe=" + table.getPopsize() + "; output=" + output);
        } finally { UnicastRemoteObject.unexportObject(hi,true); }
    }
}
