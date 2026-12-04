/*    */ package com.demo.struts.forms;
/*    */ 
/*    */ import javax.servlet.http.HttpServletRequest;
/*    */ import org.apache.struts.action.ActionForm;
/*    */ import org.apache.struts.action.ActionMapping;
/*    */ import org.apache.struts.upload.FormFile;
/*    */ 
/*    */ public class UploadForm
/*    */   extends ActionForm {
/*    */   private static final long serialVersionUID = 1L;
/*    */   private FormFile formFile;
/*    */   private String text;
/*    */   private String type;
/*    */   
/*    */   public String getType() {
/* 16 */     return this.type;
/*    */   }
/*    */   
/*    */   public void setType(String paramString) {
/* 20 */     this.type = paramString;
/*    */   }
/*    */   
/*    */   public void setText(String paramString) {
/* 24 */     this.text = paramString;
/*    */   }
/*    */   
/*    */   public String getText() {
/* 28 */     return this.text;
/*    */   }
/*    */   
/*    */   public void setFile(FormFile paramFormFile) {
/* 32 */     this.formFile = paramFormFile;
/*    */   }
/*    */   
/*    */   public FormFile getFile() {
/* 36 */     return this.formFile;
/*    */   }
/*    */   
/*    */   public void reset(ActionMapping paramActionMapping, HttpServletRequest paramHttpServletRequest) {
/* 40 */     super.reset(paramActionMapping, paramHttpServletRequest);
/* 41 */     this.formFile = null;
/* 42 */     this.text = "";
/* 43 */     this.type = "";
/*    */   }
/*    */ }


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\demo\struts\forms\UploadForm.class
 * Java compiler version: 21 (65.0)
 * JD-Core Version:       1.1.3
 */