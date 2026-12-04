/*     */ package com.demo.struts.forms;
/*     */ 
/*     */ import javax.servlet.http.HttpServletRequest;
/*     */ import org.apache.commons.lang.StringUtils;
/*     */ import org.apache.struts.action.ActionErrors;
/*     */ import org.apache.struts.action.ActionMapping;
/*     */ import org.apache.struts.action.ActionMessage;
/*     */ import org.apache.struts.validator.ValidatorForm;
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ public class ContactForm
/*     */   extends ValidatorForm
/*     */ {
/*     */   private static final long serialVersionUID = 1L;
/*     */   private String name;
/*     */   private String monkey;
/*     */   private String subject;
/*     */   private String message;
/*     */   
/*     */   public String getName() {
/*  26 */     return this.name;
/*     */   }
/*     */ 
/*     */   
/*     */   public void setName(String name) {
/*  31 */     this.name = name;
/*     */   }
/*     */ 
/*     */   
/*     */   public String getMonkey() {
/*  36 */     return this.monkey;
/*     */   }
/*     */ 
/*     */   
/*     */   public void setMonkey(String monkey) {
/*  41 */     this.monkey = monkey;
/*     */   }
/*     */ 
/*     */   
/*     */   public String getSubject() {
/*  46 */     return this.subject;
/*     */   }
/*     */ 
/*     */   
/*     */   public void setSubject(String subject) {
/*  51 */     this.subject = subject;
/*     */   }
/*     */ 
/*     */   
/*     */   public String getMessage() {
/*  56 */     return this.message;
/*     */   }
/*     */ 
/*     */   
/*     */   public void setMessage(String message) {
/*  61 */     this.message = message;
/*     */   }
/*     */ 
/*     */   
/*     */   public ActionErrors validate(ActionMapping mapping, HttpServletRequest request) {
/*  66 */     ActionErrors errors = super.validate(mapping, request);
/*  67 */     if ((errors == null || errors.size() == 0) && getMonkey() != null && getMonkey().indexOf('@') == -1) {
/*     */       
/*  69 */       if (errors == null) {
/*  70 */         errors = new ActionErrors();
/*     */       }
/*  72 */       errors.add("org.apache.struts.action.GLOBAL_MESSAGE", new ActionMessage("errors.email", getMonkey()));
/*  73 */       request.setAttribute("response", "Please check that you have provided your email.");
/*     */     } 
/*  75 */     StringBuffer buffer = new StringBuffer();
/*  76 */     boolean badMessage = false;
/*  77 */     if (containsHeaders(getMessage(), buffer)) {
/*     */       
/*  79 */       this.message = buffer.toString();
/*  80 */       badMessage = true;
/*     */     } 
/*  82 */     buffer = new StringBuffer();
/*  83 */     if (containsHeaders(getMonkey(), buffer)) {
/*     */       
/*  85 */       this.monkey = buffer.toString();
/*  86 */       badMessage = true;
/*     */     } 
/*  88 */     buffer = new StringBuffer();
/*  89 */     if (containsHeaders(getSubject(), buffer)) {
/*     */       
/*  91 */       this.subject = buffer.toString();
/*  92 */       badMessage = true;
/*     */     } 
/*  94 */     buffer = new StringBuffer();
/*  95 */     if (containsHeaders(getName(), buffer)) {
/*     */       
/*  97 */       this.name = buffer.toString();
/*  98 */       badMessage = true;
/*     */     } 
/* 100 */     if (badMessage) {
/*     */       
/* 102 */       if (errors == null) {
/* 103 */         errors = new ActionErrors();
/*     */       }
/* 105 */       errors.add("org.apache.struts.action.GLOBAL_MESSAGE", new ActionMessage("errors.contact.invalidmessage"));
/*     */ 
/*     */       
/* 108 */       request.setAttribute("response", "Please check that you have provided your message.");
/*     */     } 
/* 110 */     return errors;
/*     */   }
/*     */ 
/*     */   
/*     */   protected boolean containsHeaders(String msg, StringBuffer buffer) {
/* 115 */     boolean found = false;
/* 116 */     if (StringUtils.isEmpty(msg)) {
/* 117 */       return found;
/*     */     }
/* 119 */     String[] lines = msg.split("\n");
/* 120 */     for (int i = 0; i < lines.length; i++) {
/* 121 */       if (isEmailHeader(lines[i], "to") || isEmailHeader(lines[i], "from") || isEmailHeader(lines[i], "bcc") || isEmailHeader(lines[i], "cc")) {
/*     */         
/* 123 */         found = true;
/*     */       }
/*     */       else {
/*     */         
/* 127 */         buffer.append(lines[i]);
/* 128 */         if (i < lines.length - 1) {
/* 129 */           buffer.append("\n");
/*     */         }
/*     */       } 
/*     */     } 
/* 133 */     return found;
/*     */   }
/*     */ 
/*     */   
/*     */   private boolean isEmailHeader(String line, String header) {
/* 138 */     return (line.toLowerCase().startsWith(String.valueOf(header) + ":") && line.indexOf("@") >= 0);
/*     */   }
/*     */ 
/*     */   
/*     */   public void reset(ActionMapping mapping, HttpServletRequest request) {
/* 143 */     super.reset(mapping, request);
/*     */     
/* 145 */     this.name = "";
/* 146 */     this.subject = "";
/* 147 */     this.message = createDefaultFeedbackMsg(request);
/* 148 */     this.monkey = "";
/*     */   }
/*     */ 
/*     */ 
/*     */   
/*     */   protected String createDefaultFeedbackMsg(HttpServletRequest request) {
/* 154 */     String msg = "\n\n\n\n---- Current page: ----\n\n";
/* 155 */     msg = String.valueOf(msg) + request.getAttribute("javax.servlet.forward.request_uri");
/* 156 */     if (request.getQueryString() != null) {
/* 157 */       msg = String.valueOf(msg) + "?" + request.getQueryString();
/*     */     }
/* 159 */     return msg;
/*     */   }
/*     */ }


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\demo\struts\forms\ContactForm.class
 * Java compiler version: 6 (50.0)
 * JD-Core Version:       1.1.3
 */