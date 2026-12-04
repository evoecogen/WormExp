/*     */ package com.demo.struts.actions;
/*     */ 
/*     */ import com.dem.test.ResultTable;
/*     */ import com.dem.test.WEInterface;
/*     */ import com.demo.util.TimeLimit;
/*     */ import java.io.BufferedReader;
/*     */ import java.io.StringReader;
/*     */ import java.rmi.Naming;
/*     */ import java.util.ArrayList;
/*     */ import java.util.TimerTask;
/*     */ import javax.servlet.http.HttpServletRequest;
/*     */ import javax.servlet.http.HttpServletResponse;
/*     */ import javax.servlet.http.HttpSession;
/*     */ import org.apache.commons.lang.text.StrMatcher;
/*     */ import org.apache.commons.lang.text.StrTokenizer;
/*     */ import org.apache.struts.action.ActionForm;
/*     */ import org.apache.struts.action.ActionForward;
/*     */ import org.apache.struts.action.ActionMapping;
/*     */ import org.apache.struts.actions.DispatchAction;
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ 
/*     */ public class KeywordsSearch
/*     */   extends DispatchAction
/*     */ {
/*     */   public ActionForward execute(ActionMapping mapping, ActionForm form, HttpServletRequest request, HttpServletResponse response) throws Exception {
/*  31 */     HttpSession session = request.getSession();
/*  32 */     String[] searchterm = request.getParameterValues("searchTerm");
/*  33 */     ArrayList<ArrayList<String>> glist = (ArrayList<ArrayList<String>>)session.getAttribute("TestList");
/*     */     
/*  35 */     int maxBagSize = 100;
/*  36 */     BufferedReader reader = null;
/*  37 */     if (searchterm != null && searchterm.length == 1 && searchterm[0].length() > 0) {
/*     */       
/*  39 */       String trimmedText = searchterm[0].trim();
/*  40 */       if (trimmedText.length() == 0) {
/*     */         
/*  42 */         session.setAttribute("searcherror", "Please paste right key words!");
/*  43 */         return new ActionForward("/SearchResTable.do", true);
/*     */       } 
/*  45 */       reader = new BufferedReader(new StringReader(trimmedText));
/*     */     }
/*     */     else {
/*     */       
/*  49 */       session.setAttribute("searcherror", "Please paste right keywords!");
/*  50 */       return new ActionForward("/SearchResTable.do", true);
/*     */     } 
/*  52 */     reader.mark(10000);
/*     */     
/*  54 */     char[] buf = new char[10000];
/*     */     
/*  56 */     int read = reader.read(buf, 0, 10000);
/*  57 */     for (int i = 0; i < read; i++) {
/*  58 */       if (buf[i] == '\000') {
/*     */         
/*  60 */         session.setAttribute("searcherror", "Key words wrong!");
/*  61 */         return new ActionForward("/SearchResTable.do", true);
/*     */       } 
/*     */     } 
/*  64 */     reader.reset();
/*     */ 
/*     */     
/*  67 */     ArrayList<String> list = new ArrayList<String>();
/*  68 */     int elementCount = 0;
/*     */     
/*  70 */     Boolean vterms = Boolean.valueOf(false); String thisLine;
/*  71 */     while ((thisLine = reader.readLine()) != null) {
/*     */       
/*  73 */       String bagUploadDelims = ",";
/*     */       
/*  75 */       StrMatcher matcher = StrMatcher.charSetMatcher(bagUploadDelims);
/*  76 */       StrTokenizer st = new StrTokenizer(thisLine, matcher, StrMatcher.doubleQuoteMatcher());
/*  77 */       while (st.hasNext()) {
/*     */         
/*  79 */         String token = st.nextToken();
/*     */         
/*  81 */         elementCount++;
/*     */         
/*  83 */         if (elementCount == 1)
/*     */         
/*  85 */         { if (token.equals("@set")) { vterms = Boolean.valueOf(true); }
/*  86 */           else { list.add(token); }
/*     */            }
/*  88 */         else { list.add(token); }
/*  89 */          if (elementCount > maxBagSize) {
/*     */           
/*  91 */           session.setAttribute("searcherror", "Too many IDs (should be less than 100)!");
/*  92 */           return new ActionForward("/SearchResTable.do", true);
/*     */         } 
/*     */       } 
/*     */     } 
/*     */     
/*  97 */     if (!vterms.booleanValue() && (glist == null || (glist != null && ((ArrayList)glist.get(0)).size() == 0))) {
/*     */       
/*  99 */       session.setAttribute("searcherror", "Please first upload a id list!");
/* 100 */       return new ActionForward("/SearchResTable.do", true);
/*     */     } 
/*     */     
/*     */     try {
/* 104 */       WEInterface hi = (WEInterface)Naming.lookup("//127.0.0.1:1099/A");
/* 105 */       ResultTable rt = hi.search(list, glist, vterms);
/*     */ 
/*     */       
/* 108 */       if (rt == null) { session.setAttribute("searchtablenull", "null"); }
/*     */       else
/* 110 */       { session.setAttribute("SearchTable", rt);
/* 111 */         TimeLimit tl = null;
/* 112 */         if (session.getAttribute("STtimer") != null) {
/*     */           
/* 114 */           tl = (TimeLimit)session.getAttribute("STtimer");
/* 115 */           tl.timer.cancel();
/*     */         } 
/* 117 */         tl = new TimeLimit(session, "SearchTable");
/* 118 */         tl.timer.schedule((TimerTask)tl, 1800000L);
/* 119 */         session.setAttribute("STtimer", tl); }
/*     */ 
/*     */     
/* 122 */     } catch (Exception e) {
/*     */       
/* 124 */       System.out.println("HiClient exception: " + e);
/*     */     } 
/*     */     
/* 127 */     return new ActionForward("/SearchResTable.do", true);
/*     */   }
/*     */ }


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\demo\struts\actions\KeywordsSearch.class
 * Java compiler version: 6 (50.0)
 * JD-Core Version:       1.1.3
 */