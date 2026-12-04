/*     */ package com.dem.test;
/*     */ 
/*     */ import com.dem.stat.pAdjustMethod;
/*     */ import java.util.ArrayList;
/*     */ import java.util.Arrays;
/*     */ import java.util.LinkedHashMap;
/*     */ 
/*     */ 
/*     */ public class test
/*     */ {
/*     */   public static void main(String[] paramArrayOfString) throws Exception {
/*  12 */     System.out.println("Initializing...");
/*  13 */     Hi hi = new Hi("test");
/*     */ 
/*     */     
/*  16 */     ArrayList<?> arrayList1 = new ArrayList(Arrays.asList((Object[])new String[] { "WBGene00000140", "WBGene00006351", "WBGene00003163", "WBGene00000214", "WBGene00002069", "WBGene00001397", "WBGene00001399", "WBGene00001564", "WBGene00001387", "WBGene00000216" }));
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
/*     */     
/*  28 */     ArrayList<?> arrayList2 = new ArrayList(arrayList1);
/*     */     
/*  30 */     ArrayList<ArrayList<?>> arrayList = new ArrayList();
/*  31 */     arrayList.add(arrayList1);
/*  32 */     arrayList.add(arrayList2);
/*     */     
/*  34 */     LinkedHashMap<String, ResultTable> linkedHashMap = hi.analysis((ArrayList)arrayList, null, null);
/*     */ 
/*     */     
/*  37 */     System.out.println("Result keys: " + String.valueOf(linkedHashMap.keySet()));
/*     */ 
/*     */     
/*  40 */     ResultTable resultTable = null;
/*  41 */     if (linkedHashMap.containsKey("org")) {
/*  42 */       resultTable = linkedHashMap.get("org");
/*  43 */     } else if (!linkedHashMap.isEmpty()) {
/*  44 */       String str = linkedHashMap.keySet().iterator().next();
/*  45 */       System.out.println("Key 'org' not found, using first key: " + str);
/*  46 */       resultTable = linkedHashMap.get(str);
/*     */     } else {
/*  48 */       System.out.println("No results found in analysis.");
/*     */       
/*     */       return;
/*     */     } 
/*  52 */     if (resultTable == null) {
/*  53 */       System.out.println("ResultTable is null. Exiting.");
/*     */       
/*     */       return;
/*     */     } 
/*  57 */     String[] arrayOfString1 = resultTable.getSetname();
/*  58 */     String[] arrayOfString2 = resultTable.getDescription();
/*  59 */     Integer[] arrayOfInteger1 = resultTable.getSizeofSet();
/*  60 */     Integer[] arrayOfInteger2 = resultTable.getCounts();
/*  61 */     Double[] arrayOfDouble1 = resultTable.getPvalue();
/*     */ 
/*     */     
/*  64 */     System.out.println("setNames length: " + String.valueOf((arrayOfString1 == null) ? "null" : Integer.valueOf(arrayOfString1.length)));
/*  65 */     System.out.println("descriptions length: " + String.valueOf((arrayOfString2 == null) ? "null" : Integer.valueOf(arrayOfString2.length)));
/*  66 */     System.out.println("setSizes length: " + String.valueOf((arrayOfInteger1 == null) ? "null" : Integer.valueOf(arrayOfInteger1.length)));
/*  67 */     System.out.println("overlaps length: " + String.valueOf((arrayOfInteger2 == null) ? "null" : Integer.valueOf(arrayOfInteger2.length)));
/*  68 */     System.out.println("pvalues length: " + String.valueOf((arrayOfDouble1 == null) ? "null" : Integer.valueOf(arrayOfDouble1.length)));
/*     */ 
/*     */     
/*  71 */     System.out.println("setNames: " + Arrays.toString((Object[])arrayOfString1));
/*  72 */     System.out.println("descriptions: " + Arrays.toString((Object[])arrayOfString2));
/*  73 */     System.out.println("setSizes: " + Arrays.toString((Object[])arrayOfInteger1));
/*  74 */     System.out.println("overlaps: " + Arrays.toString((Object[])arrayOfInteger2));
/*  75 */     System.out.println("pvalues: " + Arrays.toString((Object[])arrayOfDouble1));
/*     */ 
/*     */     
/*  78 */     if (arrayOfString1 == null || arrayOfString1.length == 0) {
/*  79 */       System.out.println("No set names found. No data to display.");
/*     */ 
/*     */       
/*     */       return;
/*     */     } 
/*     */     
/*  85 */     pAdjustMethod pAdjustMethod1 = new pAdjustMethod(arrayOfDouble1, "BH");
/*  86 */     Double[] arrayOfDouble2 = pAdjustMethod1.getAdjPvalue();
/*     */ 
/*     */     
/*  89 */     pAdjustMethod pAdjustMethod2 = new pAdjustMethod(arrayOfDouble1, "Bonferroni");
/*  90 */     Double[] arrayOfDouble3 = pAdjustMethod2.getAdjPvalue();
/*     */ 
/*     */     
/*  93 */     System.out.println("Set Name\tDescription\tSet Size\tOverlap\tP-value\tBonferroni\tFDR (BH)");
/*  94 */     System.out.println("--------------------------------------------------------------------------");
/*     */     
/*  96 */     int i = arrayOfString1.length;
/*  97 */     for (byte b = 0; b < i; b++) {
/*  98 */       String str1 = arrayOfString1[b];
/*  99 */       String str2 = (arrayOfString2 != null && b < arrayOfString2.length) ? arrayOfString2[b] : "";
/* 100 */       String str3 = (arrayOfInteger1 != null && b < arrayOfInteger1.length) ? arrayOfInteger1[b].toString() : "";
/* 101 */       String str4 = (arrayOfInteger2 != null && b < arrayOfInteger2.length) ? arrayOfInteger2[b].toString() : "";
/* 102 */       String str5 = (arrayOfDouble1 != null && b < arrayOfDouble1.length) ? arrayOfDouble1[b].toString() : "";
/* 103 */       String str6 = (arrayOfDouble3 != null && b < arrayOfDouble3.length) ? arrayOfDouble3[b].toString() : "";
/* 104 */       String str7 = (arrayOfDouble2 != null && b < arrayOfDouble2.length) ? arrayOfDouble2[b].toString() : "";
/* 105 */       System.out.println(str1 + "\t" + str1 + "\t" + str2 + "\t" + str3 + "\t" + str4 + "\t" + str5 + "\t" + str6);
/*     */     } 
/*     */   }
/*     */ }


/* Location:              [original local path omitted]
 * Java compiler version: 11 (55.0)
 * JD-Core Version:       1.1.3
 */