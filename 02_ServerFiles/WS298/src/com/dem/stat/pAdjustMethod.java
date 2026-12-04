/*     */ package com.dem.stat;
/*     */ 
/*     */ import java.util.Arrays;
/*     */ 
/*     */ public class pAdjustMethod
/*     */ {
/*     */   private Double[] p0;
/*     */   private Integer[] pindex;
/*     */   
/*     */   public pAdjustMethod(Double[] p, String method) {
/*  11 */     calIndex(p);
/*  12 */     if ("BH".equals(method)) {
/*  13 */       BH(p);
/*  14 */     } else if ("Bonferroni".equals(method)) {
/*     */       
/*  16 */       Bonferroni(p);
/*     */     } else {
/*     */       
/*  19 */       throw new IllegalArgumentException("Invalid p-value adjustment method.");
/*     */     } 
/*     */   }
/*     */   
/*     */   public pAdjustMethod(Double[] p) {
/*  24 */     this(p, "BH");
/*     */   }
/*     */   
/*     */   public class Pair implements Comparable<Pair> {
/*     */     public final int index;
/*     */     
/*     */     public Pair(int index, double value) {
/*  31 */       this.index = index;
/*  32 */       this.value = value;
/*     */     }
/*     */     
/*     */     public double value;
/*     */     
/*     */     public int compareTo(Pair other) {
/*  38 */       return 1 * Double.valueOf(this.value).compareTo(Double.valueOf(other.value));
/*     */     }
/*     */   }
/*     */   
/*     */   private void BH(Double[] p) {
/*  43 */     this.p0 = (Double[])p.clone();
/*  44 */     int n = p.length;
/*  45 */     Pair[] pbuf = new Pair[n];
/*     */     
/*  47 */     for (int k = 0; k < n; k++)
/*     */     {
/*  49 */       pbuf[k] = new Pair(k, p[k].doubleValue());
/*     */     }
/*  51 */     Arrays.sort((Object[])pbuf);
/*     */     
/*  53 */     double pmin = 1.0D;
/*     */     
/*  55 */     for (int i = n - 1; i >= 0; i--) {
/*     */       
/*  57 */       double corrected_p = (pbuf[i]).value * n / (i + 1);
/*     */       
/*  59 */       if (corrected_p < pmin) {
/*     */         
/*  61 */         pmin = corrected_p;
/*     */       }
/*     */       else {
/*     */         
/*  65 */         corrected_p = pmin;
/*     */       } 
/*     */ 
/*     */       
/*  69 */       this.p0[(pbuf[i]).index] = Double.valueOf((corrected_p < 1.0D) ? corrected_p : 1.0D);
/*     */     } 
/*     */   }
/*     */ 
/*     */ 
/*     */   
/*     */   private void calIndex(Double[] p) {
/*  76 */     int n = p.length;
/*  77 */     Pair[] pbuf = new Pair[n];
/*  78 */     this.pindex = new Integer[n]; int k;
/*  79 */     for (k = 0; k < n; k++)
/*     */     {
/*  81 */       pbuf[k] = new Pair(k, p[k].doubleValue());
/*     */     }
/*  83 */     Arrays.sort((Object[])pbuf);
/*  84 */     for (k = 0; k < n; k++)
/*     */     {
/*  86 */       this.pindex[k] = Integer.valueOf((pbuf[k]).index);
/*     */     }
/*     */   }
/*     */   
/*     */   private void Bonferroni(Double[] p) {
/*  91 */     this.p0 = (Double[])p.clone();
/*  92 */     int n = p.length;
/*  93 */     for (int i = 0; i < n; i++) {
/*  94 */       double pbuf = this.p0[i].doubleValue() * n;
/*  95 */       if (pbuf > 1.0D) pbuf = 1.0D; 
/*  96 */       this.p0[i] = Double.valueOf(pbuf);
/*     */     } 
/*     */   }
/*     */   
/*     */   public Double[] getAdjPvalue() {
/* 101 */     return this.p0;
/*     */   }
/*     */   
/*     */   public Integer[] getIndex() {
/* 105 */     return this.pindex;
/*     */   }
/*     */ }


/* Location:              [original local path omitted]
 * Java compiler version: 6 (50.0)
 * JD-Core Version:       1.1.3
 */