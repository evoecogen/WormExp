package com.dem.test;

import java.io.Serializable;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/** Immutable per-analysis summary, constructed by the universe builder in Hi. */
public final class GeneUniverseSummary implements Serializable {
    private static final long serialVersionUID = 1L;
    private final String mode;
    private final String annotationRelease;
    private final Map<String, Integer> counts;
    private final String membersTsv;
    private final String summaryTsv;
    private final String annotationSource;
    private final Map<String, Integer> biotypeCounts;

    public GeneUniverseSummary(String mode, String annotationRelease, Map<String, Integer> counts,
                               String membersTsv, String summaryTsv) {
        this(mode, annotationRelease, counts, membersTsv, summaryTsv, "Unspecified", Collections.emptyMap());
    }
    public GeneUniverseSummary(String mode, String annotationRelease, Map<String, Integer> counts,
                               String membersTsv, String summaryTsv, String annotationSource,
                               Map<String, Integer> biotypeCounts) {
        this.mode = mode;
        this.annotationRelease = annotationRelease;
        this.counts = Collections.unmodifiableMap(new LinkedHashMap<>(counts));
        this.membersTsv = membersTsv;
        this.summaryTsv = summaryTsv;
        this.annotationSource = annotationSource;
        this.biotypeCounts = Collections.unmodifiableMap(new LinkedHashMap<>(biotypeCounts));
    }
    public String getMode() { return mode; }
    public String getAnnotationRelease() { return annotationRelease; }
    public Map<String, Integer> getCounts() { return counts; }
    public String getMembersTsv() { return membersTsv; }
    public String getSummaryTsv() { return summaryTsv; }
    public String getAnnotationSource() { return annotationSource; }
    public Map<String, Integer> getBiotypeCounts() { return biotypeCounts; }
}
