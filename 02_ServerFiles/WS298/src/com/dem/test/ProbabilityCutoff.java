package com.dem.test;

public final class ProbabilityCutoff {
    private ProbabilityCutoff() {}

    public static double parse(String raw, double defaultValue) {
        double value;
        try { value = raw == null ? defaultValue : Double.parseDouble(raw.trim().replace(',', '.')); }
        catch (NumberFormatException error) { throw new IllegalArgumentException("Probability must be a number between 0 and 1."); }
        if (!Double.isFinite(value) || value < 0 || value > 1) {
            throw new IllegalArgumentException("Probability must be finite and between 0 and 1.");
        }
        return value;
    }

    public static boolean passes(ResultTable table, int row, String method, double cutoff) {
        double value;
        switch (method) {
            case "fdr": value = table.getBH()[row]; break;
            case "bonferroni": value = table.getBonferroni()[row]; break;
            case "pvalue": value = table.getPvalue()[row]; break;
            default: throw new IllegalArgumentException("Unknown probability threshold method.");
        }
        return Double.isFinite(value) && value <= cutoff;
    }
}
