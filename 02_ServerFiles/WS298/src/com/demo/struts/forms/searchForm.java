/*    */ package com.demo.struts.forms;
/*    */ 
/*    */ import org.apache.struts.action.ActionForm;
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ public class searchForm
/*    */   extends ActionForm
/*    */ {
/*    */   private static final long serialVersionUID = 1L;
/*    */   private String text;
/*    */   
/*    */   public void setText(String text) {
/* 19 */     this.text = text;
/*    */   }
/*    */ 
/*    */   
/*    */   public String getText() {
/* 24 */     return this.text;
/*    */   }
/*    */ }


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\demo\struts\forms\searchForm.class
 * Java compiler version: 6 (50.0)
 * JD-Core Version:       1.1.3
 */