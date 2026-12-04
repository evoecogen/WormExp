/*     */ package com.demo.struts.actions;
/*     */ 
/*     */ import com.dem.test.WEInterface;
import com.demo.util.UploadIdentifierAudit;
import com.demo.util.UploadedGeneDetails;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
/*     */ import com.demo.struts.forms.UploadForm;
/*     */ import com.demo.util.TimeLimit;
/*     */ import java.io.BufferedReader;
/*     */ import java.io.InputStreamReader;
/*     */ import java.io.StringReader;
/*     */ import java.rmi.Naming;
/*     */ import java.util.ArrayList;
import java.util.List;
/*     */ import java.util.TimerTask;
/*     */ import javax.servlet.http.HttpServletRequest;
/*     */ import javax.servlet.http.HttpServletResponse;
/*     */ import javax.servlet.http.HttpSession;
/*     */ import org.apache.commons.lang.StringUtils;
/*     */ import org.apache.commons.lang.text.StrMatcher;
/*     */ import org.apache.commons.lang.text.StrTokenizer;
/*     */ import org.apache.struts.action.ActionForm;
/*     */ import org.apache.struts.action.ActionForward;
/*     */ import org.apache.struts.action.ActionMapping;
/*     */ import org.apache.struts.actions.DispatchAction;
/*     */ import org.apache.struts.upload.FormFile;
/*     */ 
/*     */ public class UploadAction
/*     */   extends DispatchAction
/*     */ {
/*     */   private static final int READ_AHEAD_CHARS = 30000;
    protected WEInterface enrichmentService() throws Exception {
        return (WEInterface) Naming.lookup("//127.0.0.1:1099/A");
    }
    protected UploadedGeneDetails identifierAnnotations(HttpServletRequest request) throws IOException {
        return UploadedGeneDetails.forApplication(request.getSession().getServletContext());
    }
/*     */   
/*     */   public ActionForward execute(ActionMapping paramActionMapping, ActionForm paramActionForm, HttpServletRequest paramHttpServletRequest, HttpServletResponse paramHttpServletResponse) throws Exception {
/*  30 */     HttpSession httpSession = paramHttpServletRequest.getSession();
/*  31 */     UploadForm uploadForm = (UploadForm)paramActionForm;
/*     */     
/*  33 */     String str1 = uploadForm.getType();
/*  34 */     if (StringUtils.isEmpty(str1)) {
/*  35 */       httpSession.setAttribute("uploadingerror", "Please select a type!");
/*  36 */       return paramActionMapping.findForward("success");
/*     */     } 
/*     */     
/*  39 */     char c = '田';
/*  40 */     BufferedReader bufferedReader = null;
/*  41 */     FormFile formFile = uploadForm.getFile();
/*     */     
/*  43 */     if (formFile != null && formFile.getFileName() != null && formFile.getFileName().length() > 0) {
/*  44 */       String str3 = formFile.getFileName();
/*  45 */       Integer integer = Integer.valueOf(str3.lastIndexOf('.'));
/*  46 */       if (integer.intValue() > 0)
/*  47 */         str3 = str3.substring(0, integer.intValue()); 
/*  48 */       str3 = str3.replaceAll("_", " ");
/*     */       
/*  50 */       String str4 = formFile.getContentType();
/*  51 */       if (!"application/octet-stream".equals(str4) && (str4 == null || !str4.startsWith("text"))) {
/*  52 */         httpSession.setAttribute("uploadingerror", "Only text file is accepted!");
/*  53 */         return paramActionMapping.findForward("success");
/*     */       } 
/*  55 */       if (formFile.getFileSize() == 0) {
/*  56 */         httpSession.setAttribute("uploadingerror", "The file size is 0!");
/*  57 */         return paramActionMapping.findForward("success");
/*     */       } 
/*  59 */       bufferedReader = new BufferedReader(new InputStreamReader(formFile.getInputStream(), StandardCharsets.UTF_8));
/*     */     }
/*  61 */     else if (uploadForm.getText() != null && uploadForm.getText().length() != 0) {
/*  62 */       String str = uploadForm.getText().trim();
/*  63 */       if (str.length() == 0) {
/*  64 */         httpSession.setAttribute("uploadingerror", "Please paste right id!");
/*  65 */         return paramActionMapping.findForward("success");
/*     */       } 
/*  67 */       bufferedReader = new BufferedReader(new StringReader(str));
/*     */     } else {
/*  69 */       httpSession.setAttribute("uploadingerror", "Please upload ids!");
/*  70 */       return paramActionMapping.findForward("success");
/*     */     } 
/*     */     
        ArrayList<String> arrayList = new ArrayList<>();
        List<List<String>> inputRows;
        try (BufferedReader inputReader = bufferedReader) {
            inputRows = UploadIdentifierAudit.readGeneRows(inputReader, 30000);
            for (List<String> row : inputRows) arrayList.addAll(row);
        } catch (java.io.IOException error) {
            httpSession.setAttribute("uploadingerror", error.getMessage());
            return paramActionMapping.findForward("success");
        }
/*     */     try {
            UploadIdentifierAudit audit = UploadIdentifierAudit.inspect(inputRows, identifierAnnotations(paramHttpServletRequest));
/*     */       String str;
/* 104 */       WEInterface wEInterface = enrichmentService();
/* 105 */       ArrayList<ArrayList<String>> arrayList1 = wEInterface.check(audit.getSafeIdentifiers());
            arrayList1.get(2).addAll(audit.getAmbiguousIdentifiers());
/*     */       
/* 107 */       if (str1.equals(String.valueOf(1))) {
/* 108 */         str = "TestList";
/* 109 */       } else if (str1.equals(String.valueOf(2))) {
/* 110 */         str = "Background";
/*     */       } else {
/* 112 */         httpSession.setAttribute("uploadingerror", "Please select a type!");
/* 113 */         return paramActionMapping.findForward("success");
/*     */       } 
/*     */       
/* 116 */       httpSession.setAttribute(str, arrayList1);
        httpSession.setAttribute(str + "Audit", audit);
        httpSession.setAttribute(str + "SubmittedCount", arrayList.size());
        httpSession.setAttribute(str + "UniqueSubmittedCount", new java.util.HashSet<>(arrayList).size());
/*     */       
/* 118 */       TimeLimit timeLimit = null;
/* 119 */       if (httpSession.getAttribute(String.valueOf(str) + "timer") != null) {
/* 120 */         timeLimit = (TimeLimit)httpSession.getAttribute(String.valueOf(str) + "timer");
/* 121 */         timeLimit.timer.cancel();
/*     */       } 
/* 123 */       timeLimit = new TimeLimit(httpSession, str);
/* 124 */       timeLimit.timer.schedule((TimerTask)timeLimit, 1800000L);
/* 125 */       httpSession.setAttribute(String.valueOf(str) + "timer", timeLimit);
/*     */ 
/*     */       
/* 128 */       httpSession.removeAttribute("uploadingerror");
/* 129 */       return paramActionMapping.findForward("success");
/*     */     }
/* 131 */     catch (Exception exception) {
/* 132 */       System.out.println("HiClient exception: " + String.valueOf(exception));
/* 133 */       exception.printStackTrace();
/* 134 */       httpSession.setAttribute("uploadingerror", "Connection to server failed: " + exception.getMessage());
/* 135 */       return paramActionMapping.findForward("success");
/*     */     } 
/*     */   }
/*     */ }


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\demo\struts\actions\UploadAction.class
 * Java compiler version: 21 (65.0)
 * JD-Core Version:       1.1.3
 */
