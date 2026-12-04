package com.dem.test;

import java.rmi.server.UnicastRemoteObject;
import java.util.*;

/** Runs against both preserved and repaired classes without requiring new APIs. */
public final class BaselineCharacterization {
    private static List<String> query(int start, int end) {
        List<String> result = new ArrayList<>();
        for (int i = start; i < end; i++) result.add(String.format(Locale.ROOT,"WBGene%08d",i));
        return result;
    }
    private static String snapshot(ResultTable table) {
        return Arrays.toString(table.getCounts()) + Arrays.toString(table.getuID1())
            + Arrays.toString(table.getuID2()) + Arrays.toString(table.getPvalue());
    }
    public static void main(String[] args) throws Exception {
        Hi hi = new Hi("baseline-characterization");
        try {
            String first = snapshot(hi.analysis(hi.check(query(0,30)),null,null).get("org"));
            hi.analysis(hi.check(query(170,200)),null,null);
            String repeated = snapshot(hi.analysis(hi.check(query(0,30)),null,null).get("org"));
            boolean stable = first.equals(repeated);
            System.out.println("Sequential A/B/A identical=" + stable);
            if (args.length > 0 && stable != Boolean.parseBoolean(args[0])) {
                throw new AssertionError("Characterization differs from expected result");
            }
        } finally { UnicastRemoteObject.unexportObject(hi,true); }
    }
}
