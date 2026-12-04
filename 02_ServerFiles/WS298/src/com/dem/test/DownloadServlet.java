/*    */ package com.dem.test;
/*    */ import java.io.PrintWriter;
/*    */ import java.util.Arrays;
/*    */ import java.util.HashSet;
/*    */ import java.util.LinkedHashMap;
/*    */ import javax.servlet.http.HttpServlet;
import javax.servlet.ServletException;
import java.io.IOException;
/*    */ import javax.servlet.http.HttpServletRequest;
/*    */ import javax.servlet.http.HttpServletResponse;
/*    */ import javax.servlet.http.HttpSession;
/*    */ 
/*    */ public class DownloadServlet extends HttpServlet {
/*    */   protected void doPost(HttpServletRequest paramHttpServletRequest, HttpServletResponse paramHttpServletResponse) throws ServletException, IOException {
/* 13 */     HttpSession httpSession = paramHttpServletRequest.getSession();
/* 14 */     LinkedHashMap linkedHashMap = (LinkedHashMap)httpSession.getAttribute("ResultsTable");
/*    */     
/* 16 */     if (linkedHashMap == null) {
/* 17 */       paramHttpServletResponse.sendRedirect("index.do");
/*    */       
/*    */       return;
/*    */     } 
/* 21 */     ResultTable resultTable = (ResultTable)linkedHashMap.get("org");
/* 22 */     if (resultTable == null) {
/* 23 */       paramHttpServletResponse.sendRedirect("index.do");
/*    */       
/*    */       return;
/*    */     } 
/*    */     
/* 28 */     String[] arrayOfString1 = paramHttpServletRequest.getParameter("Setselect").split(",");
/* 29 */     HashSet hashSet1 = new HashSet(Arrays.asList((Object[])arrayOfString1));
/*    */ 
/*    */     
/* 32 */     String[] arrayOfString2 = paramHttpServletRequest.getParameterValues("IDselect");
/*    */     
/* 34 */     HashSet hashSet2 = (arrayOfString2 != null) ? new HashSet(Arrays.asList((Object[])arrayOfString2)) : new HashSet();
/*    */ 
/*    */     
/* 37 */     StringBuilder stringBuilder = new StringBuilder();
/* 38 */     stringBuilder.append("Category,Term,Counts,ListSize,PopHit,Pop Size,P-value,Bonferroni,FDR,OverlappedID,uniqueIDofInput,uniqueIDofCuratedset,Refs\n");
/*    */     
/* 40 */     Integer[] arrayOfInteger = resultTable.getIndex();
/* 41 */     for (int b = 0; b < arrayOfInteger.length; b++) {
/* 42 */       int i = arrayOfInteger[b].intValue();
/* 43 */       if (hashSet1.contains(String.valueOf(b))) {
/*    */         
/* 45 */         String str1 = resultTable.getDescription()[i];
/* 46 */         String str2 = resultTable.getSetname()[i];
/* 47 */         String str3 = String.valueOf(resultTable.getCounts()[i]);
/* 48 */         String str4 = String.valueOf(resultTable.getTestSize());
/* 49 */         String str5 = String.valueOf(resultTable.getSizeofSet()[i]);
/* 50 */         String str6 = String.valueOf(resultTable.getPopsize());
/* 51 */         String str7 = String.format("%.4g", new Object[] { resultTable.getPvalue()[i] });
/* 52 */         String str8 = String.format("%.4g", new Object[] { resultTable.getBonferroni()[i] });
/* 53 */         String str9 = String.format("%.4g", new Object[] { resultTable.getBH()[i] });
/* 54 */         String str10 = resultTable.getRefs()[i];
/*    */ 
/*    */ 
/*    */         
/* 58 */         String str11 = hashSet2.contains("overlapped") ? String.join(";", (Iterable)resultTable.getOverlapID()[i]) : "";
/*    */         
/* 60 */         String str12 = hashSet2.contains("uid1") ? String.join(";", (Iterable)resultTable.getuID1()[i]) : "";
/*    */         
/* 62 */         String str13 = hashSet2.contains("uid2") ? String.join(";", (Iterable)resultTable.getuID2()[i]) : "";
/*    */ 
/*    */         
/* 65 */         str2 = str2.replace("\"", "\"\"");
/* 66 */         str1 = str1.replace("\"", "\"\"");
/*    */ 
/*    */         
/* 69 */         stringBuilder.append(String.format("\"%s\",\"%s\",%s,%s,%s,%s,%s,%s,%s,\"%s\",\"%s\",\"%s\",\"%s\"\n", new Object[] { str1, str2, str3, str4, str5, str6, str7, str8, str9, str11, str12, str13, str10 }));
/*    */       } 
/*    */     } 
/*    */ 
/*    */ 
/*    */     
/* 75 */     paramHttpServletResponse.setContentType("text/csv");
/* 76 */     paramHttpServletResponse.setHeader("Content-Disposition", "attachment; filename=results.csv");
/*    */ 
/*    */     
/* 79 */     PrintWriter printWriter = paramHttpServletResponse.getWriter(); try {
/* 80 */       printWriter.write(stringBuilder.toString());
/* 81 */       if (printWriter != null) printWriter.close(); 
/*    */     } catch (Throwable throwable) {
/*    */       if (printWriter != null)
/*    */         try {
/*    */           printWriter.close();
/*    */         } catch (Throwable throwable1) {
/*    */           throwable.addSuppressed(throwable1);
/*    */         }  
/*    */       throw throwable;
/*    */     } 
/*    */   }
/*    */ }


/* Location:              [original local path omitted]
 * Java compiler version: 11 (55.0)
 * JD-Core Version:       1.1.3
 */