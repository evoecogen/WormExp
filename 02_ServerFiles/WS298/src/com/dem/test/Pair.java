/*    */ package com.dem.test;
/*    */ 
/*    */ class Pair<L, R> {
/*    */   final L left;
/*    */   final R right;
/*    */   
/*    */   public Pair(L paramL, R paramR) {
/*  8 */     this.left = paramL;
/*  9 */     this.right = paramR;
/*    */   }
/* 11 */   public L getLeft() { return this.left; } public R getRight() {
/* 12 */     return this.right;
/*    */   } static <L, R> Pair<L, R> of(L paramL, R paramR) {
/* 14 */     return new Pair<>(paramL, paramR);
/*    */   }
/*    */ }


/* Location:              [original local path omitted]
 * Java compiler version: 11 (55.0)
 * JD-Core Version:       1.1.3
 */