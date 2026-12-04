package com.dem.test;

import java.util.List;
import java.util.function.Function;

/** Lossless UTF-8 TSV schema shared by the download action and analytical tests. */
public final class ResultTsv {
    private ResultTsv() {}
    public static String render(ResultTable table, int[] selected, boolean overlap, boolean inputOnly, boolean termOnly) {
        return render(table, selected, overlap, inputOnly, termOnly, null);
    }
    /** Add a display-only symbol column to the downloadable TSV. */
    public static String renderWithSymbols(ResultTable table, int[] selected, boolean overlap,
            boolean inputOnly, boolean termOnly, Function<String, String> geneSymbol) {
        if (geneSymbol == null) throw new IllegalArgumentException("Gene symbol lookup is required.");
        return render(table, selected, overlap, inputOnly, termOnly, geneSymbol);
    }
    private static String render(ResultTable table, int[] selected, boolean overlap,
            boolean inputOnly, boolean termOnly, Function<String, String> geneSymbol) {
        StringBuilder out = new StringBuilder("Description\tTerm\tCounts\tListSize\tPopHit\tPopSize\tPvalue\tBonferroni\tFDR\t");
        if (overlap) out.append("OverlappedID\t");
        if (geneSymbol != null) out.append("OverlappedID_symbols\t");
        if (inputOnly) out.append("uniqueIDofInput\t");
        if (termOnly) out.append("uniqueIDofCuratedset\t");
        out.append("Refs\n");
        for (int row : selected) {
            if (row < 0 || row >= table.getIndex().length) throw new IllegalArgumentException("Invalid selected result row.");
            int index = table.getIndex()[row];
            out.append(cell(table.getDescription()[index])).append('\t')
                .append(cell(table.getSetname()[index])).append('\t')
                .append(table.getCounts()[index]).append('\t').append(table.getTestSize()).append('\t')
                .append(table.getSizeofSet()[index]).append('\t').append(table.getPopsize()).append('\t')
                .append(table.getPvalue()[index]).append('\t').append(table.getBonferroni()[index]).append('\t')
                .append(table.getBH()[index]).append('\t');
            if (overlap) out.append(join(table.getOverlapID()[index])).append('\t');
            if (geneSymbol != null) out.append(joinSymbols(table.getOverlapID()[index], geneSymbol)).append('\t');
            if (inputOnly) out.append(join(table.getuID1()[index])).append('\t');
            if (termOnly) out.append(join(table.getuID2()[index])).append('\t');
            out.append(cell(table.getRefs()[index])).append('\n');
        }
        return out.toString();
    }
    private static String joinSymbols(List<String> genes, Function<String, String> geneSymbol) {
        if (genes == null) return "";
        java.util.ArrayList<String> symbols = new java.util.ArrayList<>(genes.size());
        for (String gene : genes) symbols.add(geneSymbol.apply(gene));
        return cell(String.join(";", symbols));
    }
    private static String join(List<String> genes) { return genes == null ? "" : cell(String.join(";", genes)); }
    private static String cell(String text) {
        if (text == null) return "";
        return text.indexOf('\t') >= 0 || text.indexOf('\n') >= 0 || text.indexOf('\r') >= 0 || text.indexOf('"') >= 0
            ? '"' + text.replace("\"", "\"\"") + '"' : text;
    }
}
