/*     */ package com.dem.stat;
/*     */ 
/*     */ public class FisherR {
/*     */   static final double M_LN_2PI = 1.8378770664093456D;
/*     */   static final double pi = 3.141592653589793D;
/*     */   static final double sqrtpi = 1.772453850905516D;
/*     */   static final double M_LN_SQRT_2PI = 0.9189385332046728D;
/*     */   static final double M_LN_SQRT_PId2 = 0.22579135264472744D;
/*     */   static final double DBL_EPSILON = 2.2204E-16D;
/*     */   static final double M_LN2 = 0.6931471805599453D;
/*     */   
/*     */   public double pdhyper(double paramDouble1, double paramDouble2, double paramDouble3, double paramDouble4, boolean paramBoolean) {
/*  13 */     double d1 = 0.0D;
/*  14 */     double d2 = 1.0D;
/*     */     
/*  16 */     while (paramDouble1 > 0.0D && d2 >= 2.2204E-16D * d1) {
/*  17 */       d2 *= paramDouble1 * (paramDouble3 - paramDouble4 + paramDouble1) / (paramDouble4 + 1.0D - paramDouble1) / (paramDouble2 + 1.0D - paramDouble1);
/*  18 */       d1 += d2;
/*  19 */       paramDouble1--;
/*     */     } 
/*     */     
/*  22 */     double d3 = d1;
/*  23 */     return paramBoolean ? Math.log1p(d3) : (1.0D + d3);
/*     */   }
/*     */   
/*     */   public double phyper(int paramInt1, int paramInt2, int paramInt3, int paramInt4, boolean paramBoolean1, boolean paramBoolean2) {
/*  27 */     paramInt1 = (int)Math.floor(paramInt1 + 1.0E-7D);
/*     */     
/*  29 */     if (paramInt2 < 0 || paramInt3 < 0 || Double.isInfinite((paramInt2 + paramInt3)) || paramInt4 < 0 || paramInt4 > paramInt2 + paramInt3) return Double.NaN; 
/*  30 */     if (paramInt1 * (paramInt2 + paramInt3) > paramInt4 * paramInt2) {
/*  31 */       int i = paramInt3;
/*  32 */       paramInt3 = paramInt2;
/*  33 */       paramInt2 = i;
/*  34 */       paramInt1 = paramInt4 - paramInt1 - 1;
/*  35 */       paramBoolean1 = !paramBoolean1;
/*     */     } 
/*     */     
/*  38 */     if (paramInt1 < 0)
/*  39 */       return paramBoolean1 ? R_D_0(paramBoolean2) : R_D_1(paramBoolean2); 
/*  40 */     if (paramInt1 >= paramInt2 || paramInt1 >= paramInt4) {
/*  41 */       return paramBoolean1 ? R_D_1(paramBoolean2) : R_D_0(paramBoolean2);
/*     */     }
/*  43 */     double d1 = dhyper(paramInt1, paramInt2, paramInt3, paramInt4, paramBoolean2);
/*  44 */     double d2 = pdhyper(paramInt1, paramInt2, paramInt3, paramInt4, paramBoolean2);
/*  45 */     double d3 = d1 * d2, d4 = paramBoolean1 ? d3 : (0.5D - d3 + 0.5D);
/*  46 */     return paramBoolean2 ? R_DT_Log(d1 + d2, paramBoolean1, paramBoolean2) : d4;
/*     */   }
/*     */   
/*     */   private double R_DT_Log(double paramDouble, boolean paramBoolean1, boolean paramBoolean2) {
/*  50 */     double d1 = paramBoolean2 ? paramDouble : Math.log(paramDouble);
/*  51 */     double d2 = (paramDouble > -0.6931471805599453D) ? Math.log(-Math.expm1(paramDouble)) : Math.log1p(-Math.exp(paramDouble));
/*  52 */     double d3 = paramBoolean2 ? d2 : Math.log1p(-paramDouble);
/*  53 */     return paramBoolean1 ? d1 : d3;
/*     */   }
/*     */   
/*     */   public double dhyper(int paramInt1, int paramInt2, int paramInt3, int paramInt4, boolean paramBoolean) {
/*  57 */     if (paramInt4 > paramInt2 + paramInt3) throw new IllegalArgumentException("Invalid distribution parameter."); 
/*  58 */     if (paramInt1 < 0) return 0.0D; 
/*  59 */     if (paramInt4 < paramInt1 || paramInt2 < paramInt1 || paramInt4 - paramInt1 > paramInt3) return 0.0D; 
/*  60 */     if (paramInt4 == 0) return (paramInt1 == 0) ? 1.0D : 0.0D;
/*     */     
/*  62 */     double d1 = (paramInt4 / (paramInt2 + paramInt3));
/*  63 */     double d2 = ((paramInt2 + paramInt3 - paramInt4) / (paramInt2 + paramInt3));
/*     */     
/*  65 */     double d3 = dbinom_raw(paramInt1, paramInt2, d1, d2, paramBoolean);
/*  66 */     double d4 = dbinom_raw((paramInt4 - paramInt1), paramInt3, d1, d2, paramBoolean);
/*  67 */     double d5 = dbinom_raw(paramInt4, (paramInt2 + paramInt3), d1, d2, paramBoolean);
/*     */     
/*  69 */     return paramBoolean ? (d3 + d4 - d5) : (d3 * d4 / d5);
/*     */   }
/*     */   
/*     */   private double R_D_exp(double paramDouble, boolean paramBoolean) {
/*  73 */     return paramBoolean ? paramDouble : Math.exp(paramDouble);
/*     */   }
/*     */   
/*     */   private double R_D_0(boolean paramBoolean) {
/*  77 */     return paramBoolean ? Double.NEGATIVE_INFINITY : 0.0D;
/*     */   }
/*     */   
/*     */   private double R_D_1(boolean paramBoolean) {
/*  81 */     return paramBoolean ? 0.0D : 1.0D;
/*     */   }
/*     */   
/*     */   public double dbinom_raw(double paramDouble1, double paramDouble2, double paramDouble3, double paramDouble4, boolean paramBoolean) {
/*  85 */     if (paramDouble3 == 0.0D) return (paramDouble1 == 0.0D) ? R_D_1(paramBoolean) : R_D_0(paramBoolean); 
/*  86 */     if (paramDouble4 == 0.0D) return (paramDouble1 == paramDouble2) ? R_D_1(paramBoolean) : R_D_0(paramBoolean);
/*     */     
/*  88 */     if (paramDouble1 == 0.0D) {
/*  89 */       if (paramDouble2 == 0.0D) return R_D_1(paramBoolean); 
/*  90 */       double d = (paramDouble3 < 0.1D) ? (-bd0(paramDouble2, paramDouble2 * paramDouble4) - paramDouble2 * paramDouble3) : (paramDouble2 * Math.log(paramDouble4));
/*  91 */       return R_D_exp(d, paramBoolean);
/*     */     } 
/*  93 */     if (paramDouble1 == paramDouble2) {
/*  94 */       double d = (paramDouble4 < 0.1D) ? (-bd0(paramDouble2, paramDouble2 * paramDouble3) - paramDouble2 * paramDouble4) : (paramDouble2 * Math.log(paramDouble3));
/*  95 */       return R_D_exp(d, paramBoolean);
/*     */     } 
/*  97 */     if (paramDouble1 < 0.0D || paramDouble1 > paramDouble2) return R_D_0(paramBoolean);
/*     */     
/*  99 */     double d1 = stirlerr(paramDouble2) - stirlerr(paramDouble1) - stirlerr(paramDouble2 - paramDouble1) - bd0(paramDouble1, paramDouble2 * paramDouble3) - bd0(paramDouble2 - paramDouble1, paramDouble2 * paramDouble4);
/* 100 */     double d2 = 1.8378770664093456D + Math.log(paramDouble1) + Math.log1p(-paramDouble1 / paramDouble2);
/*     */     
/* 102 */     return R_D_exp(d1 - 0.5D * d2, paramBoolean);
/*     */   }
/*     */   
/*     */   private double bd0(double paramDouble1, double paramDouble2) {
/* 106 */     if (!IsFinite(paramDouble1) || !IsFinite(paramDouble2) || paramDouble2 == 0.0D) throw new IllegalArgumentException("Invalid distribution parameter.");
/*     */     
/* 108 */     if (Math.abs(paramDouble1 - paramDouble2) < 0.1D * (paramDouble1 + paramDouble2)) {
/* 109 */       double d1 = (paramDouble1 - paramDouble2) / (paramDouble1 + paramDouble2);
/* 110 */       double d2 = (paramDouble1 - paramDouble2) * d1;
/* 111 */       if (Math.abs(d2) < Double.MIN_VALUE) return d2; 
/* 112 */       double d3 = 2.0D * paramDouble1 * d1;
/* 113 */       d1 *= d1; byte b;
/* 114 */       for (b = 1; b < 1000; b = (byte)(b + 1)) {
/* 115 */         d3 *= d1;
/* 116 */         double d = d2 + d3 / ((b << 1) + 1);
/* 117 */         if (d == d2)
/* 118 */           return d; 
/* 119 */         d2 = d;
/*     */       } 
/*     */     } 
/*     */     
/* 123 */     return paramDouble1 * Math.log(paramDouble1 / paramDouble2) + paramDouble2 - paramDouble1;
/*     */   }
/*     */   
/*     */   public static boolean IsFinite(double paramDouble) {
/* 127 */     return (!Double.isNaN(paramDouble) && !Double.isInfinite(paramDouble));
/*     */   }
/*     */   
/*     */   private double stirlerr(double paramDouble) {
/* 131 */     double d1 = 0.08333333333333333D;
/* 132 */     double d2 = 0.002777777777777778D;
/* 133 */     double d3 = 7.936507936507937E-4D;
/* 134 */     double d4 = 5.952380952380953E-4D;
/* 135 */     double d5 = 8.417508417508417E-4D;
/*     */     
/* 137 */     double[] arrayOfDouble = { 0.0D, 0.15342640972002736D, 0.08106146679532726D, 0.05481412105191765D, 0.0413406959554093D, 0.03316287351993629D, 0.02767792568499834D, 0.023746163656297496D, 0.020790672103765093D, 0.018488450532673187D, 0.016644691189821193D, 0.015134973221917378D, 0.013876128823070748D, 0.012810465242920227D, 0.01189670994589177D, 0.011104559758206917D, 0.010411265261972096D, 0.009799416126158804D, 0.009255462182712733D, 0.008768700134139386D, 0.00833056343336287D, 0.00793411456431402D, 0.007573675487951841D, 0.007244554301320383D, 0.00694284010720953D, 0.006665247032707682D, 0.006408994188004207D, 0.006171712263039458D, 0.0059513701127588475D, 0.0057462165130101155D, 0.005554733551962801D };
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
/* 148 */     double d6 = 0.9189385332046728D;
/* 149 */     if (paramDouble <= 15.0D) {
/* 150 */       double d = paramDouble + paramDouble;
/* 151 */       if (d == (int)d) return arrayOfDouble[(int)d]; 
/* 152 */       return lgammafn(paramDouble + 1.0D) - (paramDouble + 0.5D) * Math.log(paramDouble) + paramDouble - d6;
/*     */     } 
/*     */     
/* 155 */     double d7 = paramDouble * paramDouble;
/* 156 */     if (paramDouble > 500.0D) return (d1 - d2 / d7) / paramDouble; 
/* 157 */     if (paramDouble > 80.0D) return (d1 - (d2 - d3 / d7) / d7) / paramDouble; 
/* 158 */     if (paramDouble > 35.0D) return (d1 - (d2 - (d3 - d4 / d7) / d7) / d7) / paramDouble;
/*     */     
/* 160 */     return (d1 - (d2 - (d3 - (d4 - d5 / d7) / d7) / d7) / d7) / paramDouble;
/*     */   }
/*     */   
/*     */   double lgammafn(double paramDouble) {
/* 164 */     double d1 = 2.5327372760800758E305D;
/* 165 */     double d2 = 1.4901161193847656E-8D;
/*     */     
/* 167 */     if (paramDouble <= 0.0D && paramDouble == trunc(paramDouble)) {
/* 168 */       return Double.POSITIVE_INFINITY;
/*     */     }
/*     */     
/* 171 */     double d3 = Math.abs(paramDouble);
/*     */     
/* 173 */     if (d3 < 1.0E-306D) return -Math.log(d3); 
/* 174 */     if (d3 <= 10.0D) return Math.log(Math.abs(gammafn(paramDouble)));
/*     */     
/* 176 */     if (d3 > d1) {
/* 177 */       return Double.POSITIVE_INFINITY;
/*     */     }
/*     */     
/* 180 */     if (paramDouble > 0.0D) {
/* 181 */       return 0.9189385332046728D + (paramDouble - 0.5D) * Math.log(paramDouble) - paramDouble + lgammacor(paramDouble);
/*     */     }
/*     */     
/* 184 */     double d4 = Math.abs(sinpi(d3));
/*     */     
/* 186 */     if (d4 == 0.0D) {
/* 187 */       return Double.NaN;
/*     */     }
/*     */     
/* 190 */     double d5 = 0.22579135264472744D + (paramDouble - 0.5D) * Math.log(d3) - paramDouble - Math.log(d4) - lgammacor(d3);
/*     */     
/* 192 */     if (Math.abs((paramDouble - trunc(paramDouble - 0.5D)) * d5 / paramDouble) < d2) {
/* 193 */       throw new IllegalArgumentException("Invalid distribution parameter.");
/*     */     }
/*     */     
/* 196 */     return d5;
/*     */   }
/*     */   
/*     */   private static double trunc(double paramDouble) {
/* 200 */     if (paramDouble >= 0.0D) {
/* 201 */       return Math.floor(paramDouble);
/*     */     }
/* 203 */     return -Math.floor(Math.abs(paramDouble));
/*     */   }
/*     */ 
/*     */   
/*     */   private double gammafn(double paramDouble) {
/* 208 */     double d1, arrayOfDouble[] = { 0.00857119559098933D, 0.004415381324841007D, 0.05685043681599363D, -0.00421983539641856D, 0.0013268081812124603D, -1.8930245297988805E-4D, 3.606925327441245E-5D, -6.056761904460864E-6D, 1.0558295463022833E-6D, -1.811967365542384E-7D, 3.117724964715322E-8D, -5.354219639019687E-9D, 9.193275519859589E-10D, -1.5779412802883398E-10D, 2.7079806229349544E-11D, -4.64681865382573E-12D, 7.97335019200742E-13D, -1.368078209830916E-13D, 2.3473194865638007E-14D, -4.027432614949067E-15D, 6.910051747372101E-16D, -1.185584500221993E-16D, 2.034148542496374E-17D, -3.490054341717406E-18D, 5.987993856485306E-19D, -1.027378057872228E-19D, 1.7627028160605298E-20D, -3.024320653735306E-21D, 5.188914660218398E-22D, -8.902770842456576E-23D, 1.5274740684933426E-23D, -2.620731256187363E-24D, 4.496464047830539E-25D, -7.714712731336878E-26D, 1.323635453126044E-26D, -2.2709994129429287E-27D, 3.8964189980039913E-28D, -6.685198115125953E-29D, 1.1469986631400244E-29D, -1.9679385863451348E-30D, 3.376448816585338E-31D, -5.793070335782136E-32D };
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
/*     */ 
/*     */     
/* 222 */     byte b = 22;
/* 223 */     double d2 = -170.5674972726612D;
/* 224 */     double d3 = 171.61447887182297D;
/* 225 */     double d4 = 2.2474362225598545E-308D;
/* 226 */     double d5 = 1.4901161193847656E-8D;
/*     */     
/* 228 */     if (Double.isNaN(paramDouble)) return paramDouble;
/*     */     
/* 230 */     if (paramDouble == 0.0D || (paramDouble < 0.0D && paramDouble == Math.round(paramDouble))) {
/* 231 */       return Double.NaN;
/*     */     }
/*     */     
/* 234 */     double d6 = Math.abs(paramDouble);
/*     */     
/* 236 */     if (d6 <= 10.0D) {
/* 237 */       int i = (int)paramDouble;
/* 238 */       if (paramDouble < 0.0D) i--; 
/* 239 */       d6 = paramDouble - i;
/* 240 */       i--;
/* 241 */       d1 = chebyshev_eval(d6 * 2.0D - 1.0D, arrayOfDouble, b) + 0.9375D;
/* 242 */       if (i == 0) {
/* 243 */         return d1;
/*     */       }
/* 245 */       if (i < 0) {
/* 246 */         if (paramDouble < -0.5D && Math.abs(paramDouble - (int)(paramDouble - 0.5D) / paramDouble) < d5) {
/* 247 */           throw new IllegalArgumentException("Invalid distribution parameter.");
/*     */         }
/* 249 */         if (d6 < d4) {
/* 250 */           if (paramDouble > 0.0D) return Double.POSITIVE_INFINITY; 
/* 251 */           return Double.NEGATIVE_INFINITY;
/*     */         } 
/* 253 */         i = -i; byte b2;
/* 254 */         for (b2 = 0; b2 < i; b2 = (byte)(b2 + 1)) {
/* 255 */           d1 /= paramDouble + b2;
/*     */         }
/* 257 */         return d1;
/*     */       }  byte b1;
/* 259 */       for (b1 = 1; b1 <= i; b1 = (byte)(b1 + 1)) {
/* 260 */         d1 *= d6 + b1;
/*     */       }
/* 262 */       return d1;
/*     */     } 
/*     */     
/* 265 */     if (paramDouble > d3) {
/* 266 */       return Double.POSITIVE_INFINITY;
/*     */     }
/*     */     
/* 269 */     if (paramDouble < d2) {
/* 270 */       return 0.0D;
/*     */     }
/*     */     
/* 273 */     if (d6 <= 50.0D && d6 == (int)d6) {
/* 274 */       d1 = 1.0D; byte b1;
/* 275 */       for (b1 = 2; b1 < d6; ) {
/* 276 */         d1 *= b1;
/* 277 */         b1 = (byte)(b1 + 1);
/*     */       } 
/*     */     } else {
/* 280 */       d1 = Math.exp((d6 - 0.5D) * Math.log(d6) - d6 + 0.9189385332046728D + (
/* 281 */           (2.0D * d6 == 2.0D * d6) ? stirlerr(d6) : lgammacor(d6)));
/*     */     } 
/* 283 */     if (paramDouble > 0.0D) {
/* 284 */       return d1;
/*     */     }
/* 286 */     if (Math.abs((paramDouble - (int)(paramDouble - 0.5D)) / paramDouble) < d5) {
/* 287 */       throw new IllegalArgumentException("Invalid distribution parameter.");
/*     */     }
/* 289 */     double d7 = sinpi(d6);
/* 290 */     if (d7 == 0.0D) {
/* 291 */       return Double.POSITIVE_INFINITY;
/*     */     }
/* 293 */     return -3.141592653589793D / d6 * d7 * d1;
/*     */   }
/*     */   
/*     */   private double chebyshev_eval(double paramDouble, double[] paramArrayOfdouble, int paramInt) {
/* 297 */     if (paramInt < 1 || paramInt > 1000) return Double.NaN; 
/* 298 */     if (paramDouble < -1.1D || paramDouble > 1.1D) return Double.NaN; 
/* 299 */     double d1 = paramDouble * 2.0D;
/* 300 */     double d2 = 0.0D, d3 = 0.0D;
/* 301 */     double d4 = 0.0D;
/*     */ 
/*     */     
/* 304 */     return 0.0D;
/*     */   }
/*     */   
/*     */   static double sinpi(double paramDouble) {
/* 308 */     double d1 = Math.abs(paramDouble) % 2.0D;
/* 309 */     int i = (int)Math.round(2.0D * d1);
/*     */     
/* 311 */     assert i >= 0 && i <= 4;
/*     */     
/* 313 */     double d2 = 0.0D;
/*     */     
/* 315 */     switch (i)
/*     */     { case 0:
/* 317 */         d2 = Math.sin(Math.PI * d1);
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
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */         
/* 335 */         return Math.copySign(1.0D, paramDouble) * d2;case 1: d2 = Math.cos(Math.PI * (d1 - 0.5D)); return Math.copySign(1.0D, paramDouble) * d2;case 2: d2 = Math.sin(Math.PI * (1.0D - d1)); return Math.copySign(1.0D, paramDouble) * d2;case 3: d2 = -Math.cos(Math.PI * (d1 - 1.5D)); return Math.copySign(1.0D, paramDouble) * d2;case 4: d2 = Math.sin(Math.PI * (d1 - 2.0D)); return Math.copySign(1.0D, paramDouble) * d2; }  assert false; d2 = Double.NaN; return Math.copySign(1.0D, paramDouble) * d2;
/*     */   }
/*     */   
/*     */   private double lgammacor(double paramDouble) {
/* 339 */     double[] arrayOfDouble = { 0.16663894804518634D, -1.384948176067564E-5D, 9.81082564692473E-9D, -1.809129475572494E-11D, 6.221098041892606E-14D, -3.399615005417722E-16D, 2.683181998482699E-18D, -2.868042435334643E-20D, 3.9628370610464347E-22D, -6.831888753985767E-24D, 1.4292273559424982E-25D, -3.5475981581010704E-27D, 1.025680058010471E-28D, -3.401102254316749E-30D, 1.276642195630063E-31D };
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */     
/* 346 */     byte b = 5;
/* 347 */     double d1 = 9.490626562425156E7D;
/* 348 */     double d2 = 3.745194030963158E306D;
/*     */     
/* 350 */     if (paramDouble < 10.0D) return Double.NaN; 
/* 351 */     if (paramDouble >= d2) {
/* 352 */       throw new IllegalArgumentException("Invalid distribution parameter.");
/*     */     }
/*     */     
/* 355 */     if (paramDouble < d1) {
/* 356 */       double d = 10.0D / paramDouble;
/* 357 */       return chebyshev_eval(d * d * 2.0D - 1.0D, arrayOfDouble, b) / paramDouble;
/*     */     } 
/* 359 */     return 1.0D / paramDouble * 12.0D;
/*     */   }
/*     */ }


/* Location:              [original local path omitted]
 * Java compiler version: 11 (55.0)
 * JD-Core Version:       1.1.3
 */