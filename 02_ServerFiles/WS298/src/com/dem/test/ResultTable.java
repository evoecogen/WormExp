/*     */ package com.dem.test;
/*     */ 
/*     */ import java.io.Serializable;
/*     */ import java.util.ArrayList;
/*     */ 
/*     */ public class ResultTable
/*     */   implements Serializable
/*     */ {
/*     */   private static final long serialVersionUID = 1L;
    private GeneUniverseSummary universeSummary;
    public GeneUniverseSummary getUniverseSummary() { return universeSummary; }
    public void setUniverseSummary(GeneUniverseSummary summary) { this.universeSummary = summary; }
/*  10 */   private ArrayList<String>[] overlapID = null;
/*  11 */   private ArrayList<String>[] uID1 = null;
/*  12 */   private ArrayList<String>[] uID2 = null;
/*  13 */   private String[] description = null;
/*  14 */   private String[] setName = null;
/*  15 */   private Integer[] counts = null;
/*  16 */   private Integer[] nset = null;
/*     */   private int popsize;
/*  18 */   private Double[] pvalue = null; private int setsize;
/*  19 */   private Double[] bonferroni = null;
/*  20 */   private Double[] bh = null;
/*  21 */   private Integer[] index = null;
/*  22 */   private String[] ref = null;
/*  23 */   private String[] infos = null;
/*  24 */   private ArrayList<String> colnames = null;
/*  25 */   private ArrayList<String> rownames = null;
/*  26 */   private Integer[][] indicator = null;
/*  27 */   private int testsize = 0;
/*  28 */   private Boolean vterms = Boolean.valueOf(false);
/*  29 */   private String singleref = null;
/*     */   
/*     */   public void setRefs(String[] paramArrayOfString) {
/*  32 */     this.ref = paramArrayOfString;
/*     */   }
/*     */   
/*     */   public void setSingleref(String paramString) {
/*  36 */     this.singleref = paramString;
/*     */   }
/*     */   
/*     */   public String getSingleref() {
/*  40 */     return this.singleref;
/*     */   }
/*     */   
/*     */   public void setColnames(ArrayList<String> paramArrayList) {
/*  44 */     this.colnames = paramArrayList;
/*     */   }
/*     */   
/*     */   public void setVterms(Boolean paramBoolean) {
/*  48 */     this.vterms = paramBoolean;
/*     */   }
/*     */   
/*     */   public void setRownames(ArrayList<String> paramArrayList) {
/*  52 */     this.rownames = paramArrayList;
/*     */   }
/*     */   
/*     */   public void setIndicators(Integer[][] paramArrayOfInteger) {
/*  56 */     this.indicator = paramArrayOfInteger;
/*     */   }
/*     */   
/*     */   public String[] getInfos() {
/*  60 */     return this.infos;
/*     */   }
/*     */   
/*     */   public String[] getRefs() {
/*  64 */     return this.ref;
/*     */   }
/*     */   
/*     */   public ArrayList<String> getColnames() {
/*  68 */     return this.colnames;
/*     */   }
/*     */   
/*     */   public ArrayList<String> getRownames() {
/*  72 */     return this.rownames;
/*     */   }
/*     */   
/*     */   public Integer[][] getIndicator() {
/*  76 */     return this.indicator;
/*     */   }
/*     */   
/*     */   public void setTestSize(int paramInt) {
/*  80 */     this.testsize = paramInt;
/*     */   }
/*     */   
/*     */   public void setInfos(String[] paramArrayOfString) {
/*  84 */     this.infos = paramArrayOfString;
/*     */   }
/*     */   
/*     */   public void setOverlapID(ArrayList[] paramArrayOfArrayList) {
/*  88 */     this.overlapID = (ArrayList<String>[])paramArrayOfArrayList;
/*     */   }
/*  90 */   public void setDescription(String[] paramArrayOfString) { this.description = paramArrayOfString; } public String[] getDescription() {
/*  91 */     return this.description;
/*     */   } public void setuID1(ArrayList[] paramArrayOfArrayList) {
/*  93 */     this.uID1 = (ArrayList<String>[])paramArrayOfArrayList;
/*     */   }
/*     */   
/*     */   public void setuID2(ArrayList[] paramArrayOfArrayList) {
/*  97 */     this.uID2 = (ArrayList<String>[])paramArrayOfArrayList;
/*     */   }
/*     */   
/*     */   public void setSizeofSet(Integer[] paramArrayOfInteger) {
/* 101 */     this.nset = paramArrayOfInteger;
/*     */   }
/*     */   
/*     */   public void setSetname(String[] paramArrayOfString) {
/* 105 */     this.setName = paramArrayOfString;
/*     */   }
/*     */   
/*     */   public void setCounts(Integer[] paramArrayOfInteger) {
/* 109 */     this.counts = paramArrayOfInteger;
/*     */   }
/*     */   
/*     */   public void setPopsize(int paramInt) {
/* 113 */     this.popsize = paramInt;
/*     */   }
/*     */   
/*     */   public void setSetsize(int paramInt) {
/* 117 */     this.setsize = paramInt;
/*     */   }
/*     */   
/*     */   public void setPvalue(Double[] paramArrayOfDouble) {
/* 121 */     this.pvalue = paramArrayOfDouble;
/*     */   }
/*     */   
/*     */   public void setBonferroni(Double[] paramArrayOfDouble) {
/* 125 */     this.bonferroni = paramArrayOfDouble;
/*     */   }
/*     */   
/*     */   public void setBH(Double[] paramArrayOfDouble) {
/* 129 */     this.bh = paramArrayOfDouble;
/*     */   }
/*     */   
/*     */   public void setIndex(Integer[] paramArrayOfInteger) {
/* 133 */     this.index = paramArrayOfInteger;
/*     */   }
/*     */   
/*     */   public ArrayList<String>[] getOverlapID() {
/* 137 */     return this.overlapID;
/*     */   }
/*     */   
/*     */   public ArrayList<String>[] getuID1() {
/* 141 */     return this.uID1;
/*     */   }
/*     */   
/*     */   public ArrayList<String>[] getuID2() {
/* 145 */     return this.uID2;
/*     */   }
/*     */   
/*     */   public Integer[] getCounts() {
/* 149 */     return this.counts;
/*     */   }
/*     */   
/*     */   public int getPopsize() {
/* 153 */     return this.popsize;
/*     */   }
/*     */   
/*     */   public Boolean getVterms() {
/* 157 */     return this.vterms;
/*     */   }
/*     */   
/*     */   public int getSetsize() {
/* 161 */     return this.setsize;
/*     */   }
/*     */   
/*     */   public Double[] getPvalue() {
/* 165 */     return this.pvalue;
/*     */   }
/*     */   
/*     */   public Double[] getBonferroni() {
/* 169 */     return this.bonferroni;
/*     */   }
/*     */   
/*     */   public Double[] getBH() {
/* 173 */     return this.bh;
/*     */   }
/*     */   
/*     */   public String[] getSetname() {
/* 177 */     return this.setName;
/*     */   }
/*     */   
/*     */   public Integer[] getSizeofSet() {
/* 181 */     return this.nset;
/*     */   }
/*     */   
/*     */   public Integer[] getIndex() {
/* 185 */     return this.index;
/*     */   }
/*     */   
/*     */   public int getTestSize() {
/* 189 */     return this.testsize;
/*     */   }
/*     */ }


/* Location:              [original local path omitted]
 * Java compiler version: 11 (55.0)
 * JD-Core Version:       1.1.3
 */
