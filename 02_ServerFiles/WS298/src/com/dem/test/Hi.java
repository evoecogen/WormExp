/*     */ package com.dem.test;
/*     */ 
/*     */ import com.dem.stat.FisherR;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.Files;
import java.util.Collections;
import java.util.Map;
import java.util.LinkedHashSet;
import java.util.logging.Logger;
/*     */ import com.dem.stat.pAdjustMethod;
/*     */ import java.io.BufferedReader;
/*     */ import java.io.FileInputStream;
/*     */ import java.io.IOException;
/*     */ import java.io.InputStreamReader;
/*     */ import java.rmi.RemoteException;
/*     */ import java.rmi.server.UnicastRemoteObject;
/*     */ import java.util.ArrayList;
/*     */ import java.util.Arrays;
/*     */ import java.util.HashMap;
/*     */ import java.util.HashSet;
/*     */ import java.util.LinkedHashMap;
/*     */ import java.util.List;
/*     */ import java.util.Properties;
/*     */ import java.util.Set;
/*     */ import org.apache.commons.math3.distribution.HypergeometricDistribution;
/*     */ 
/*     */ public class Hi extends UnicastRemoteObject implements WEInterface {
/*  22 */   private final Set<String> showid = new HashSet<>();
/*  23 */   private final LinkedHashMap<String, HashMap<String, Object>> datastat = new LinkedHashMap<>();
/*     */ 
/*     */   
/*  26 */   private final LinkedHashMap<String, String[]> wid = (LinkedHashMap)new LinkedHashMap<>();
/*  27 */   private final LinkedHashMap<String, String[]> seq2w = (LinkedHashMap)new LinkedHashMap<>();
/*  28 */   private final LinkedHashMap<String, String[]> sym2w = (LinkedHashMap)new LinkedHashMap<>();
/*     */ 
/*     */   
/*  31 */   private final LinkedHashMap<String, Integer> dbuf = new LinkedHashMap<>();
/*  32 */   private final List<List<Integer>> ddata = new ArrayList<>();
/*     */ 
/*     */   
/*  35 */   private final List<Set<String>> setindexdata = new ArrayList<>();
/*     */ 
/*     */   
/*  38 */   private final LinkedHashMap<String, Integer> setbuf = new LinkedHashMap<>();
/*  39 */   private final List<Set<Integer>> setdata = new ArrayList<>();
/*     */ 
/*     */   
/*  42 */   private final LinkedHashMap<String, Integer> nbuf = new LinkedHashMap<>();
/*  43 */   private final List<Integer> ndata = new ArrayList<>();
/*     */ 
/*     */   
/*     */   private String idfile;
/*     */   
/*     */   private String reffile;
/*     */   
/*  50 */   private final LinkedHashMap<String, String> datfile = new LinkedHashMap<>();
/*     */ 
/*     */   
/*  53 */   private final LinkedHashMap<String, String> description = new LinkedHashMap<>();
/*  54 */   private final LinkedHashMap<String, String> reference = new LinkedHashMap<>();
/*     */   
/*     */   private int indw;
/*     */   
/*     */   private int inds;
/*     */ 
/*     */   
    private static final Logger LOG = Logger.getLogger(Hi.class.getName());
    private final Path propertiesPath;
    private String annotationRelease;
    private String annotationSource;
    private String databaseVersion;
    private final Map<String, String[]> annotations = new LinkedHashMap<>();
    private final Map<String, Long> loadDiagnostics = new LinkedHashMap<>();

    public Hi(String name) throws RemoteException {
        this(name, Paths.get(System.getProperty("wormexp.properties", "dat.properties")));
    }

    public Hi(String name, Path propertiesPath) throws RemoteException {
        this.propertiesPath = propertiesPath.toAbsolutePath().normalize();
        try {
            loading();
            for (int i = 0; i < setindexdata.size(); i++) {
                setindexdata.set(i, Collections.unmodifiableSet(setindexdata.get(i)));
            }
            LOG.info(name + " initialized; properties=" + this.propertiesPath
                + "; universe=" + dbuf.size() + "; loading=" + loadDiagnostics);
        } catch (IOException | RuntimeException failure) {
            java.rmi.server.UnicastRemoteObject.unexportObject(this, true);
            throw new RemoteException("Failed to load WormExp data: " + failure.getMessage(), failure);
        }
    }

/*     */   public ResultTable search(String paramString) throws RemoteException {
/*  79 */     if (!this.nbuf.containsKey(paramString)) return null;
/*     */     
/*  81 */     int i = ((Integer)this.nbuf.get(paramString)).intValue();
/*  82 */     Set<String> linkedHashMap = this.setindexdata.get(i);
/*     */     
/*  84 */     String[] arrayOfString1 = new String[linkedHashMap.size()];
/*  85 */     String[] arrayOfString2 = new String[linkedHashMap.size()];
/*  86 */     int b = 0;
/*     */     
/*  88 */     for (String str : linkedHashMap) {
/*  89 */       arrayOfString1[b] = str;
/*  90 */       String[] arrayOfString = this.wid.get(str);
/*  91 */       if (arrayOfString != null) {
/*  92 */         if (arrayOfString.length > 1 && arrayOfString[1] != null && !arrayOfString[1].isEmpty()) {
/*  93 */           arrayOfString2[b] = arrayOfString[1];
/*  94 */         } else if (arrayOfString.length > 2 && arrayOfString[2] != null && !arrayOfString[2].isEmpty()) {
/*  95 */           arrayOfString2[b] = arrayOfString[2];
/*     */         } else {
/*  97 */           arrayOfString2[b] = str;
/*     */         } 
/*     */       } else {
/* 100 */         arrayOfString2[b] = str;
/*     */       } 
/* 102 */       b++;
/*     */     } 
/*     */     
/* 105 */     ResultTable resultTable = new ResultTable();
/* 106 */     resultTable.setSingleref(this.reference.get(paramString));
/* 107 */     resultTable.setSetname(arrayOfString1);
/* 108 */     resultTable.setRefs(arrayOfString2);
/* 109 */     return resultTable;
/*     */   }
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */   
/*     */   public ResultTable search(ArrayList<String> paramArrayList, ArrayList<ArrayList<String>> paramArrayList1, Boolean paramBoolean) throws RemoteException {
/* 120 */     if (paramArrayList == null) throw new NullPointerException("keywords cannot be null");
/*     */     
/* 122 */     int i = this.ndata.size();
/* 123 */     Boolean[] arrayOfBoolean = new Boolean[i];
/* 124 */     Arrays.fill((Object[])arrayOfBoolean, Boolean.FALSE);
/*     */ 
/*     */     
/* 127 */     String[] arrayOfString = (String[])this.nbuf.keySet().toArray((Object[])new String[0]);
/*     */ 
/*     */     
/* 130 */     for (String str : paramArrayList) {
/* 131 */       if (this.nbuf.containsKey(str)) {
/* 132 */         arrayOfBoolean[((Integer)this.nbuf.get(str)).intValue()] = Boolean.TRUE; continue;
/*     */       } 
/* 134 */       for (String str1 : arrayOfString) {
/* 135 */         if (str1.toLowerCase().contains(str.toLowerCase())) {
/* 136 */           arrayOfBoolean[((Integer)this.nbuf.get(str1)).intValue()] = Boolean.TRUE;
/*     */         }
/*     */       } 
/*     */     } 
/*     */ 
/*     */ 
/*     */     
/* 143 */     ArrayList<String> arrayList1 = new ArrayList();
/* 144 */     Integer[] arrayOfInteger = new Integer[i];
/* 145 */     int b1 = 0;
/* 146 */     for (int b2 = 0; b2 < i; b2++) {
/* 147 */       if (arrayOfBoolean[b2].booleanValue()) {
/* 148 */         arrayList1.add(arrayOfString[b2]);
/* 149 */         arrayOfInteger[b2] = Integer.valueOf(b1++);
/*     */       } 
/*     */     } 
/*     */     
/* 153 */     ResultTable resultTable = new ResultTable();
/* 154 */     resultTable.setVterms(paramBoolean);
/*     */     
/* 156 */     if (Boolean.TRUE.equals(paramBoolean)) {
/* 157 */       int m = arrayList1.size();
/* 158 */       if (m == 0) return null; 
/* 159 */       Integer[] arrayOfInteger2 = new Integer[m];
/* 160 */       int b = 0;
/* 161 */       for (String str : arrayList1) {
/* 162 */         arrayOfInteger2[b++] = this.ndata.get(((Integer)this.nbuf.get(str)).intValue());
/*     */       }
/* 164 */       resultTable.setCounts(arrayOfInteger2);
/* 165 */       resultTable.setColnames(arrayList1);
/* 166 */       return resultTable;
/*     */     } 
/*     */ 
/*     */     
/* 170 */     if (paramArrayList1 == null || ((ArrayList)paramArrayList1.get(0)).isEmpty()) {
/* 171 */       throw new NullPointerException("gene list cannot be null");
/*     */     }
/* 173 */     ArrayList<String> arrayList = paramArrayList1.get(0);
/* 174 */     ArrayList<String> arrayList2 = paramArrayList1.get(1);
/* 175 */     int j = arrayList.size();
/* 176 */     int k = arrayList1.size();
/* 177 */     if (k == 0) return null;
/*     */     
/* 179 */     Integer[][] arrayOfInteger1 = new Integer[j][k]; int b3;
/* 180 */     for (b3 = 0; b3 < j; ) { Arrays.fill((Object[])arrayOfInteger1[b3], Integer.valueOf(0)); b3++; }
/*     */     
/* 182 */     b3 = 0;
/* 183 */     for (String str : arrayList) {
/* 184 */       if (this.dbuf.containsKey(str)) {
/* 185 */         int m = ((Integer)this.dbuf.get(str)).intValue();
/* 186 */         for (Integer integer : this.ddata.get(m)) {
/* 187 */           if (arrayOfBoolean[integer.intValue()].booleanValue() && arrayOfInteger[integer.intValue()] != null) {
/* 188 */             arrayOfInteger1[b3][arrayOfInteger[integer.intValue()].intValue()] = Integer.valueOf(1);
/*     */           }
/*     */         } 
/*     */       } 
/* 192 */       b3++;
/*     */     } 
/*     */     
/* 195 */     resultTable.setIndicators(arrayOfInteger1);
/* 196 */     resultTable.setRownames(arrayList2);
/* 197 */     resultTable.setColnames(arrayList1);
/* 198 */     return resultTable;
/*     */   }
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */   
    public LinkedHashMap<String, ResultTable> analysis(ArrayList<ArrayList<String>> checked,
            String[] datasets, List<String> background) throws RemoteException {
        if (checked == null || checked.isEmpty()) throw new RemoteException("No query gene list supplied.");
        Set<String> recognisedQuery = new LinkedHashSet<>(check(checked.get(0)).get(0));
        Set<String> recognisedBackground = background == null ? new LinkedHashSet<>(dbuf.keySet())
            : new LinkedHashSet<>(check(background).get(0));
        Set<String> universe = new LinkedHashSet<>(recognisedBackground);
        universe.retainAll(dbuf.keySet());
        Set<String> query = new LinkedHashSet<>(recognisedQuery);
        query.retainAll(universe);
        if (universe.isEmpty()) throw new RemoteException("No supplied background identifiers are represented in the loaded datasets.");
        if (query.isEmpty()) throw new RemoteException("No effective query genes remain after intersection with the enrichment background.");
        int n = ndata.size();
        Integer[] overlaps = new Integer[n], termSizes = new Integer[n];
        ArrayList[] overlapGenes = new ArrayList[n], inputOnly = new ArrayList[n], termOnly = new ArrayList[n];
        List<Integer> hits = new ArrayList<>();
        for (int index = 0; index < n; index++) {
            Set<String> term = new LinkedHashSet<>(setindexdata.get(index));
            term.retainAll(universe);
            Set<String> overlap = new LinkedHashSet<>(term);
            overlap.retainAll(query);
            Set<String> uniqueInput = new LinkedHashSet<>(query);
            uniqueInput.removeAll(term);
            term.removeAll(query);
            overlapGenes[index] = new ArrayList<>(overlap);
            inputOnly[index] = new ArrayList<>(uniqueInput);
            termOnly[index] = new ArrayList<>(term);
            overlaps[index] = overlap.size();
            termSizes[index] = overlap.size() + term.size();
            if (!overlap.isEmpty()) hits.add(index);
        }
        ResultTable result = getResults(datasets, query.size(), universe.size(), overlaps,
            overlapGenes, inputOnly, termOnly, nbuf.keySet().toArray(new String[0]), termSizes, hits);
        Map<String, Integer> counts = new LinkedHashMap<>();
        counts.put("Submitted query size", checked.get(0).size() + (checked.size() > 2 ? checked.get(2).size() : 0));
        counts.put("Recognised query size", recognisedQuery.size());
        counts.put("Query genes outside background", recognisedQuery.size() - query.size());
        counts.put("Effective query size used for testing", query.size());
        counts.put("Submitted background identifiers", background == null ? 0 : background.size());
        counts.put("Unique submitted background identifiers", background == null ? 0 : normalizedUnique(background).size());
        counts.put("Recognised identifiers", recognisedBackground.size());
        counts.put("Identifiers represented in loaded datasets", universe.size());
        counts.put("Excluded/unknown identifiers", background == null ? 0 : normalizedUnique(background).size() - universe.size());
        counts.put("Effective hypergeometric universe", universe.size());
        result.setUniverseSummary(buildUniverseSummary(background == null ? "default" : "custom", universe, counts));
        LinkedHashMap<String, ResultTable> results = new LinkedHashMap<>();
        results.put("org", result);
        return results;
    }

    private static Set<String> normalizedUnique(List<String> identifiers) {
        Set<String> unique = new LinkedHashSet<>();
        for (String identifier : identifiers) {
            String normalized = IdentifierText.normalize(identifier);
            if (!normalized.isEmpty()) unique.add(normalized);
        }
        return unique;
    }

/*     */   private ResultTable getResults(String[] paramArrayOfString1, int paramInt1, int paramInt2, Integer[] paramArrayOfInteger1, ArrayList[] paramArrayOfArrayList1, ArrayList[] paramArrayOfArrayList2, ArrayList[] paramArrayOfArrayList3, String[] paramArrayOfString2, Integer[] paramArrayOfInteger2, List<Integer> paramList) {
/* 338 */     ResultTable resultTable = new ResultTable();
/* 339 */     FisherR fisherR = new FisherR();
/*     */     
/* 341 */     int i = paramList.size();
/*     */     
/* 343 */     Integer[] arrayOfInteger1 = new Integer[i];
/* 344 */     Double[] arrayOfDouble = new Double[i];
/* 345 */     ArrayList[] arrayOfArrayList1 = new ArrayList[i];
/* 346 */     ArrayList[] arrayOfArrayList2 = new ArrayList[i];
/* 347 */     ArrayList[] arrayOfArrayList3 = new ArrayList[i];
/* 348 */     String[] arrayOfString1 = new String[i];
/* 349 */     Integer[] arrayOfInteger2 = new Integer[i];
/* 350 */     String[] arrayOfString2 = new String[i];
/* 351 */     String[] arrayOfString3 = new String[i];
/*     */     
/* 353 */     LOG.fine("Returning " + i + " sets with overlap > 0.");
/*     */     
/* 355 */     for (int b = 0; b < i; b++) {
/* 356 */       int j = ((Integer)paramList.get(b)).intValue();
/* 357 */       String str = paramArrayOfString2[j];
/* 358 */       int bool1 = (paramArrayOfInteger1[j] != null) ? paramArrayOfInteger1[j].intValue() : 0;
/* 359 */       int bool2 = (paramArrayOfInteger2 != null && paramArrayOfInteger2.length > j && paramArrayOfInteger2[j] != null) ? paramArrayOfInteger2[j].intValue() : 0;
/*     */       
/* 361 */
/*     */ 
/*     */       
/* 364 */       arrayOfInteger1[b] = Integer.valueOf(bool1);
/* 365 */       arrayOfArrayList1[b] = paramArrayOfArrayList1[j];
/* 366 */       arrayOfArrayList2[b] = paramArrayOfArrayList2[j];
/* 367 */       arrayOfArrayList3[b] = paramArrayOfArrayList3[j];
/* 368 */       arrayOfString1[b] = str;
/* 369 */       arrayOfInteger2[b] = Integer.valueOf(bool2);
/*     */ 
/*     */       
        double probability = enrichmentTail(paramInt2, bool2, paramInt1, bool1);
        arrayOfDouble[b] = probability;
        if (probability == 0.0 && bool1 <= Math.min(bool2, paramInt1)) {
            LOG.warning("Hypergeometric probability underflow: term=" + str + "; population="
                + paramInt2 + "; term=" + bool2 + "; query=" + paramInt1 + "; overlap=" + bool1);
        }

/* 383 */       arrayOfString2[b] = this.reference.getOrDefault(str, "");
/* 384 */       arrayOfString3[b] = this.description.getOrDefault(str, "");
/*     */     } 
/*     */ 
/*     */     
/* 388 */     pAdjustMethod pAdjustMethod1 = new pAdjustMethod(arrayOfDouble, "Bonferroni");
/* 389 */     pAdjustMethod pAdjustMethod2 = new pAdjustMethod(arrayOfDouble);
/*     */ 
/*     */     
/* 392 */     resultTable.setCounts(arrayOfInteger1);
/* 393 */     resultTable.setOverlapID(arrayOfArrayList1);
/* 394 */     resultTable.setuID1(arrayOfArrayList2);
/* 395 */     resultTable.setuID2(arrayOfArrayList3);
/* 396 */     resultTable.setPvalue(arrayOfDouble);
/* 397 */     resultTable.setBonferroni(pAdjustMethod1.getAdjPvalue());
/* 398 */     resultTable.setBH(pAdjustMethod2.getAdjPvalue());
/* 399 */     resultTable.setIndex(pAdjustMethod1.getIndex());
/* 400 */     resultTable.setSetname(arrayOfString1);
/* 401 */     resultTable.setSizeofSet(arrayOfInteger2);
/* 402 */     resultTable.setRefs(arrayOfString2);
/* 403 */     resultTable.setDescription(arrayOfString3);
/* 404 */     resultTable.setTestSize(paramInt1);
/* 405 */     resultTable.setPopsize(paramInt2);
/* 406 */     resultTable.setSetsize(i);
/*     */     
/* 408 */     return resultTable;
/*     */   }
/*     */ 
/*     */ 
/*     */   
    /** Inclusive upper tail P(X >= overlap); never subtract a CDF from one. */
    public static double enrichmentTail(int population, int termSize, int querySize, int overlap) {
        if (population <= 0 || termSize < 0 || termSize > population || querySize < 0
                || querySize > population || overlap < 0 || overlap > Math.min(termSize, querySize)) {
            throw new IllegalArgumentException("Invalid hypergeometric parameters.");
        }
        double probability = new HypergeometricDistribution(population, termSize, querySize)
            .upperCumulativeProbability(overlap);
        if (!Double.isFinite(probability) || probability < 0 || probability > 1.00000000001) {
            throw new IllegalStateException("Invalid hypergeometric probability: " + probability);
        }
        return Math.min(1.0, probability);
    }

/*     */   public ArrayList<ArrayList<String>> check(List<String> paramList) throws RemoteException {
/* 414 */     HashSet<String> hashSet = new HashSet();
/* 415 */     ArrayList<ArrayList<String>> arrayList = new ArrayList();
/* 416 */     arrayList.add(new ArrayList());
/* 417 */     arrayList.add(new ArrayList());
/* 418 */     arrayList.add(new ArrayList());
/*     */     
/* 420 */     for (String rawIdentifier : paramList) {
        String str = IdentifierText.normalize(rawIdentifier);
        if (str.isEmpty()) continue;
/* 421 */       if (this.wid.containsKey(str)) {
/* 422 */         if (hashSet.add(str)) {
/* 423 */           ((ArrayList<String>)arrayList.get(0)).add(str);
/* 424 */           ((ArrayList<String>)arrayList.get(1)).add(str);
/*     */         }  continue;
/* 426 */       }  if (this.seq2w.containsKey(str)) {
/* 427 */         String str1 = ((String[])this.seq2w.get(str))[0];
/* 428 */         if (hashSet.add(str1)) {
/* 429 */           ((ArrayList<String>)arrayList.get(0)).add(str1);
/* 430 */           ((ArrayList<String>)arrayList.get(1)).add(str);
/*     */         }  continue;
/* 432 */       }  if (this.sym2w.containsKey(str)) {
/* 433 */         String str1 = ((String[])this.sym2w.get(str))[0];
/* 434 */         if (hashSet.add(str1)) {
/* 435 */           ((ArrayList<String>)arrayList.get(0)).add(str1);
/* 436 */           ((ArrayList<String>)arrayList.get(1)).add(str);
/*     */         }  continue;
/*     */       } 
/* 439 */       ((ArrayList<String>)arrayList.get(2)).add(str);
/*     */     } 
/*     */     
/* 442 */     return arrayList;
/*     */   }
/*     */ 
/*     */ 
/*     */   
/*     */   private void loading() throws IOException {
/* 448 */     loadingProperties();
/* 449 */     System.out.print("Loading ID...");
/* 450 */     loadingID();
/* 451 */     System.out.println("done");
/* 452 */     System.out.print("Loading datasets...");
/* 453 */     loadingDataset();
/* 454 */     loadingReference();
/* 455 */     System.out.println("done");
/*     */   }
/*     */   
/*     */   private void loadingProperties() throws IOException {
/* 459 */     Properties properties1 = new Properties();
/* 460 */     FileInputStream fileInputStream = new FileInputStream(propertiesPath.toFile());
/* 461 */     try { properties1.load(fileInputStream);
/* 462 */       fileInputStream.close(); } catch (Throwable throwable) { try { fileInputStream.close(); } catch (Throwable throwable1) { throwable.addSuppressed(throwable1); }  throw throwable; }
/* 463 */      this.idfile = resolveDataPath(properties1.getProperty("idfile"));
        this.annotationRelease = properties1.getProperty("annotation.release", "Unspecified");
        this.annotationSource = properties1.getProperty("annotation.source.url", "Unspecified");
        this.databaseVersion = properties1.getProperty("database.version", "Unspecified");
        String annotationFile = properties1.getProperty("annotation.file");
        if (annotationFile != null) loadAnnotations(resolveDataPath(annotationFile));
/* 464 */     this.reffile = resolveDataPath(properties1.getProperty("reffile"));
/* 465 */     if (this.idfile == null) throw new NullPointerException("Missing 'idfile' in dat.properties"); 
/* 466 */     if (this.reffile == null) throw new NullPointerException("Missing 'reffile' in dat.properties");
/*     */     
/* 468 */     Properties properties2 = getPropertiesStartingWith("dataset", properties1);
/* 469 */     Properties properties3 = stripStart("dataset", properties2);
/*     */     
/* 471 */     int b = 1;
/* 472 */     while (properties3.containsKey("" + b + ".id")) {
/* 473 */       String str1 = properties3.getProperty("" + b + ".id");
/* 474 */       String str2 = properties3.getProperty("" + b + ".path");
/* 475 */       String str3 = properties3.getProperty("" + b + ".category");
/* 476 */       String str4 = properties3.getProperty("" + b + ".description");
/*     */       
/* 478 */       this.datfile.put(str1, resolveDataPath(str2));
/* 479 */       this.showid.add(str1);
/*     */       
/* 481 */       LinkedHashMap<String, Object> linkedHashMap = new LinkedHashMap<>();
/* 482 */       linkedHashMap.put("identifier", str1);
/* 483 */       linkedHashMap.put("name", str3);
/* 484 */       linkedHashMap.put("description", str4);
/* 485 */       this.datastat.put(String.valueOf(b), linkedHashMap);
/* 486 */       b++;
/*     */     } 
/* 488 */     if (this.datfile.isEmpty()) throw new NullPointerException("No datasets found in dat.properties"); 
/*     */   }
/*     */   
    private String resolveDataPath(String value) throws IOException {
        if (value == null || value.trim().isEmpty()) throw new IOException("Missing data path in " + propertiesPath);
        Path path = Paths.get(value);
        return (path.isAbsolute() ? path : propertiesPath.getParent().resolve(path)).normalize().toString();
    }

    public Map<String, Long> getLoadDiagnostics() {
        return Collections.unmodifiableMap(new LinkedHashMap<>(loadDiagnostics));
    }

    public Set<String> getDefaultUniverse() {
        return Collections.unmodifiableSet(new LinkedHashSet<>(dbuf.keySet()));
    }

    public String getRuntimeDataPaths() {
        StringBuilder paths = new StringBuilder("Properties=" + propertiesPath + "\nWorkingDirectory="
            + Paths.get("").toAbsolutePath() + "\nIDMapping=" + idfile + "\nReferences=" + reffile
            + "\nAnnotationRelease=" + annotationRelease + "\nConfiguredDatasets=" + datfile.size() + "\n");
        datfile.forEach((name, path) -> paths.append("Dataset:").append(name).append('=').append(path).append('\n'));
        return paths.toString();
    }

    private void loadAnnotations(String filename) throws IOException {
        try (BufferedReader reader = Files.newBufferedReader(Paths.get(filename), StandardCharsets.UTF_8)) {
            String header = reader.readLine();
            if (header == null || !IdentifierText.normalize(header).equals("GeneID\tBiotype\tChromosome\tAnnotationRelease")) {
                throw new IOException("Annotation TSV requires GeneID, Biotype, Chromosome, AnnotationRelease columns in that order.");
            }
            String line;
            while ((line = reader.readLine()) != null) {
                String[] row = line.split("\t", -1);
                if (row.length != 4 || !row[3].equals(annotationRelease)) throw new IOException("Annotation release mismatch or malformed row.");
                String gene = IdentifierText.normalize(row[0]);
                if (annotations.putIfAbsent(gene, row) != null) throw new IOException("Duplicate annotation ID: " + gene);
            }
        }
    }

    private GeneUniverseSummary buildUniverseSummary(String mode, Set<String> universe, Map<String, Integer> counts) {
        StringBuilder members = new StringBuilder("GeneID\tDisplaySymbol\tSequenceName\tBiotype\tChromosome\tInDefaultUniverse\tNumberOfCuratedTerms\tSourceAnnotationRelease\tClassificationStatus\n");
        Map<String, Integer> biotypeCounts = new LinkedHashMap<>();
        for (String gene : universe) {
            String[] mapping = wid.get(gene), annotation = annotations.get(gene);
            String biotype = annotation == null || annotation[1].isEmpty() ? "Unclassified" : annotation[1];
            String status = biotype.equals("Unclassified") ? "Unclassified" : "Release-matched";
            biotypeCounts.merge(biotype, 1, Integer::sum);
            members.append(gene).append('\t').append(tsv(mapping.length > 1 ? mapping[1] : ""))
                .append('\t').append(tsv(mapping.length > 2 ? mapping[2] : ""))
                .append('\t').append(tsv(biotype)).append('\t').append(tsv(annotation == null ? "" : annotation[2]))
                .append("\ttrue\t").append(ddata.get(dbuf.get(gene)).size()).append('\t')
                .append(tsv(annotationRelease)).append('\t').append(status).append('\n');
        }
        StringBuilder summary = new StringBuilder("Biotype\tCount\tPercentageOfUniverse\tAnnotationRelease\tClassificationStatus\tDatabaseVersion\tWormBaseRelease\tAnnotationSource\tIdentifierType\tIncludedInUniverse\tNotes\n");
        for (Map.Entry<String, Integer> entry : biotypeCounts.entrySet()) {
            summary.append(tsv(entry.getKey())).append('\t').append(entry.getValue()).append('\t')
                .append(String.format(java.util.Locale.ROOT, "%.6f", 100.0 * entry.getValue() / universe.size()))
                .append('\t').append(tsv(annotationRelease)).append('\t')
                .append(entry.getKey().equals("Unclassified") ? "Unclassified" : "Release-matched")
                .append('\t').append(tsv(databaseVersion)).append('\t').append(tsv(annotationRelease))
                .append('\t').append(tsv(annotationSource)).append("\tWBGene\ttrue\tExact effective universe; missing annotation remains Unclassified\n");
        }
        return new GeneUniverseSummary(mode, annotationRelease, counts, members.toString(), summary.toString(), annotationSource, biotypeCounts);
    }

    private static String tsv(String value) {
        return value == null ? "" : value.replace('\t', ' ').replace('\r', ' ').replace('\n', ' ');
    }

/*     */   private static Properties getPropertiesStartingWith(String paramString, Properties paramProperties) {
/* 492 */     Properties properties = new Properties();
/* 493 */     for (String str : paramProperties.stringPropertyNames()) {
/* 494 */       if (str.startsWith(paramString)) properties.put(str, paramProperties.getProperty(str)); 
/*     */     } 
/* 496 */     return properties;
/*     */   }
/*     */   
/*     */   private static Properties stripStart(String paramString, Properties paramProperties) {
/* 500 */     Properties properties = new Properties();
/* 501 */     for (String str : paramProperties.stringPropertyNames()) {
/* 502 */       if (str.startsWith(paramString + ".")) {
/* 503 */         properties.put(str.substring(paramString.length() + 1), paramProperties.getProperty(str));
/*     */       }
/*     */     } 
/* 506 */     return properties;
/*     */   }
/*     */   
    private void loadingID() throws IOException {
        try (java.io.Reader reader = Files.newBufferedReader(Paths.get(idfile), StandardCharsets.UTF_8)) {
            for (List<String> row : IdentifierText.readCsv(reader)) {
                String[] fields = row.stream().map(IdentifierText::normalize).toArray(String[]::new);
                if (fields.length == 0 || fields[0].isEmpty()) continue;
                if (wid.putIfAbsent(fields[0], fields) != null) throw new IOException("Duplicate ID mapping: " + fields[0]);
                if (fields.length > 1 && !fields[1].isEmpty()) sym2w.put(fields[1], fields);
                if (fields.length > 2 && !fields[2].isEmpty()) seq2w.put(fields[2], fields);
            }
        }
    }
    private void loadingDataset() throws IOException { this.inds = 0;

/* 524 */     this.indw = 0;
/* 525 */     int b = 0;
/* 526 */     for (String str : this.datfile.keySet()) {
/* 527 */       this.setbuf.put(str, Integer.valueOf(b));
/* 528 */       this.setdata.add(new HashSet<>());
/* 529 */       loadingDataset(this.datfile.get(str), b);
/* 530 */       b++;
/*     */     }  }
/*     */ 
/*     */   
    private void loadingDataset(String filename, int datasetIndex) throws IOException {
        long rows = 0, valid = 0, duplicates = 0, unknown = 0, malformed = 0, uniquePairs = 0;
        try (BufferedReader reader = Files.newBufferedReader(Paths.get(filename), StandardCharsets.UTF_8)) {
            String line;
            while ((line = reader.readLine()) != null) {
                rows++;
                String[] fields = line.split("\t", -1);
                if (fields.length < 2) { malformed++; continue; }
                String gene = IdentifierText.normalize(fields[0]), term = IdentifierText.normalize(fields[1]);
                if (gene.isEmpty() || term.isEmpty()) { malformed++; continue; }
                if (!wid.containsKey(gene)) { unknown++; continue; }
                valid++;
                if (!nbuf.containsKey(term)) {
                    nbuf.put(term, inds++);
                    ndata.add(0);
                    setindexdata.add(new LinkedHashSet<>());
                }
                int termIndex = nbuf.get(term);
                setdata.get(datasetIndex).add(termIndex);
                if (!setindexdata.get(termIndex).add(gene)) { duplicates++; continue; }
                uniquePairs++;
                ndata.set(termIndex, setindexdata.get(termIndex).size());
                if (!dbuf.containsKey(gene)) {
                    dbuf.put(gene, indw++);
                    ddata.add(new ArrayList<>());
                }
                ddata.get(dbuf.get(gene)).add(termIndex);
            }
        }
        loadDiagnostics.put(filename + ": Dataset rows read", rows);
        loadDiagnostics.put(filename + ": Valid rows", valid);
        loadDiagnostics.put(filename + ": Unique gene-term pairs", uniquePairs);
        loadDiagnostics.put(filename + ": Duplicate gene-term pairs removed", duplicates);
        loadDiagnostics.put(filename + ": Unknown gene identifiers skipped", unknown);
        loadDiagnostics.put(filename + ": Malformed rows skipped", malformed);
    }
    private void loadingReference() throws IOException { BufferedReader bufferedReader = new BufferedReader(new InputStreamReader(new FileInputStream(this.reffile), StandardCharsets.UTF_8));
/*     */     try { String str;
/* 574 */       while ((str = bufferedReader.readLine()) != null) {
/*     */         
/* 576 */         String[] arrayOfString = str.split("\t", -1);
/* 577 */         if (arrayOfString.length < 2)
/* 578 */           continue;  String str1 = IdentifierText.normalize(arrayOfString[0]);
/* 579 */         String str2 = (arrayOfString[1] != null) ? arrayOfString[1].trim() : "";
/* 580 */         String str3 = (arrayOfString.length > 2 && arrayOfString[2] != null) ? arrayOfString[2].trim() : "";
/* 581 */         this.reference.put(str1, str2);
/* 582 */         this.description.put(str1, str3);
/*     */       } 
/* 584 */       bufferedReader.close(); }
/*     */     catch (Throwable throwable) { try { bufferedReader.close(); }
/*     */       catch (Throwable throwable1)
/*     */       { throwable.addSuppressed(throwable1); }
/*     */        throw throwable; }
/* 589 */      } public LinkedHashMap<String, HashMap<String, Object>> getDataStatistics() throws RemoteException { return this.datastat; }
/*     */ 
/*     */ }


/* Location:              [original local path omitted]
 * Java compiler version: 11 (55.0)
 * JD-Core Version:       1.1.3
 */
