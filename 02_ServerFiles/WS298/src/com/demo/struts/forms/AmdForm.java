/*    */ package com.demo.struts.forms;
/*    */ 
/*    */ import java.util.ArrayList;
/*    */ import java.util.List;
/*    */ import java.util.regex.Matcher;
/*    */ import java.util.regex.Pattern;
/*    */ import javax.servlet.http.HttpServletRequest;
/*    */ import org.apache.struts.action.ActionErrors;
/*    */ import org.apache.struts.action.ActionForm;
/*    */ import org.apache.struts.action.ActionMapping;
/*    */ import org.apache.struts.action.ActionMessage;
/*    */ import org.apache.struts.upload.FormFile;
/*    */ 
/*    */ public class AmdForm
/*    */   extends ActionForm
/*    */ {
/* 17 */   protected FormFile file1 = null;
/* 18 */   protected FormFile file2 = null;
/* 19 */   protected String email = null;
/* 20 */   protected String backgroundfile = null;
/*    */ 
/*    */   
/*    */   public ActionErrors validate(ActionMapping arg0, HttpServletRequest arg1) {
/* 24 */     ActionErrors errors = new ActionErrors();
/*    */     
/* 26 */     List<String> list = new ArrayList<String>();
/* 27 */     list.add("exe"); list.add("doc"); list.add("xls");
/* 28 */     if ((this.file1.getFileName() == null || this.file1.getFileName().equals("")) && (this.backgroundfile == null || this.backgroundfile.equals(""))) {
/*    */       
/* 30 */       errors.add("backgroundfile", new ActionMessage("amd.error.background"));
/*    */     }
/* 32 */     else if (this.file1.getFileName() != null && !this.file1.getFileName().equals("")) {
/*    */       
/* 34 */       String ext = this.file1.getFileName().substring(this.file1.getFileName().lastIndexOf('.') + 1, this.file1.getFileName().length()).toLowerCase();
/* 35 */       if (list.contains(ext)) {
/* 36 */         errors.add("org.apache.struts.action.GLOBAL_MESSAGE", new ActionMessage("amd.error.file"));
/*    */       }
/*    */     } 
/* 39 */     if (this.file2.getFileName() == null || this.file2.getFileName().equals("")) {
/*    */       
/* 41 */       errors.add("sample", new ActionMessage("amd.error.sample"));
/*    */     }
/*    */     else {
/*    */       
/* 45 */       String ext = this.file2.getFileName().substring(this.file2.getFileName().lastIndexOf('.') + 1, this.file2.getFileName().length()).toLowerCase();
/* 46 */       if (list.contains(ext)) {
/* 47 */         errors.add("org.apache.struts.action.GLOBAL_MESSAGE", new ActionMessage("amd.error.file"));
/*    */       }
/*    */     } 
/* 50 */     Pattern p = Pattern.compile("^[\\w\\d]+@[\\w\\d]+(\\.[\\w\\d]+)+$");
/* 51 */     Matcher m = p.matcher(this.email);
/* 52 */     if (!m.find()) {
/* 53 */       errors.add("email", new ActionMessage("amd.error.email"));
/*    */     }
/* 55 */     arg1.setAttribute("amdFormBean", this);
/* 56 */     return errors;
/*    */   }
/*    */ 
/*    */   
/*    */   public FormFile getFile1() {
/* 61 */     return this.file1;
/*    */   }
/*    */ 
/*    */   
/*    */   public void setFile1(FormFile file1) {
/* 66 */     this.file1 = file1;
/*    */   }
/*    */ 
/*    */   
/*    */   public FormFile getFile2() {
/* 71 */     return this.file2;
/*    */   }
/*    */ 
/*    */   
/*    */   public void setFile2(FormFile file2) {
/* 76 */     this.file2 = file2;
/*    */   }
/*    */ 
/*    */   
/*    */   public String getEmail() {
/* 81 */     return this.email;
/*    */   }
/*    */ 
/*    */   
/*    */   public void setEmail(String email) {
/* 86 */     this.email = email;
/*    */   }
/*    */ 
/*    */   
/*    */   public String getBackgroundfile() {
/* 91 */     return this.backgroundfile;
/*    */   }
/*    */ 
/*    */   
/*    */   public void setBackgroundfile(String backgroundfile) {
/* 96 */     this.backgroundfile = backgroundfile;
/*    */   }
/*    */ }


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\demo\struts\forms\AmdForm.class
 * Java compiler version: 6 (50.0)
 * JD-Core Version:       1.1.3
 */