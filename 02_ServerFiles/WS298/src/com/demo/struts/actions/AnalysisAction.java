/*    */ package com.demo.struts.actions;
/*    */ 
/*    */ import com.dem.test.ResultTable;
import com.dem.test.GeneUniverseSummary;
import com.demo.util.UploadIdentifierAudit;
import java.util.Map;
/*    */ import com.dem.test.WEInterface;
/*    */ import com.demo.util.TimeLimit;
/*    */ import java.rmi.Naming;
/*    */ import java.util.ArrayList;
/*    */ import java.util.LinkedHashMap;
/*    */ import java.util.List;
/*    */ import java.util.TimerTask;
/*    */ import javax.servlet.http.HttpServletRequest;
/*    */ import javax.servlet.http.HttpServletResponse;
/*    */ import javax.servlet.http.HttpSession;
/*    */ import org.apache.struts.action.ActionForm;
/*    */ import org.apache.struts.action.ActionForward;
/*    */ import org.apache.struts.action.ActionMapping;
/*    */ import org.apache.struts.actions.DispatchAction;
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ public class AnalysisAction
/*    */   extends DispatchAction
/*    */ {
/*    */   public ActionForward execute(ActionMapping mapping, ActionForm form, HttpServletRequest request, HttpServletResponse response) {
/* 26 */     String[] dataset = request.getParameterValues("dataset");
/* 27 */     String[] additional = request.getParameterValues("additional");
/* 28 */     HttpSession session = request.getSession();
/*    */     
/*    */     try {
/* 33 */       ArrayList<ArrayList<String>> glist = (ArrayList<ArrayList<String>>)session.getAttribute("TestList");
/* 34 */       ArrayList<ArrayList<String>> bg = (ArrayList<ArrayList<String>>)session.getAttribute("Background");
            UploadIdentifierAudit queryAudit = (UploadIdentifierAudit) session.getAttribute("TestListAudit");
            UploadIdentifierAudit backgroundAudit = (UploadIdentifierAudit) session.getAttribute("BackgroundAudit");
            if ((glist != null && queryAudit != null && queryAudit.isBlocking())
                    || (bg != null && backgroundAudit != null && backgroundAudit.isBlocking())) {
                return new ActionForward("/index.do", true);
            }
/* 31 */       WEInterface hi = (WEInterface)Naming.lookup("//127.0.0.1:1099/A");
/* 35 */       List<String> background = null;
/* 36 */       if (glist == null) {
/*    */         
/* 38 */         session.setAttribute("listerror", "There is no tested list! Please upload one!");
/* 39 */         return new ActionForward("/ResTable.do", true);
/*    */       } 
/* 41 */       if (bg != null && ((ArrayList)bg.get(0)).size() == 0) {
/*    */         
/* 43 */         session.setAttribute("listerror", "There is no item in the background list! Please check it!");
/* 44 */         return new ActionForward("/ResTable.do", true);
/*    */       } 
/* 46 */       if (bg != null)
/*    */       {
/* 48 */         background = bg.get(0);
/*    */       }
/*    */       
/* 51 */       if (glist != null && ((ArrayList)glist.get(0)).size() == 0) {
/*    */         
/* 53 */         session.setAttribute("listerror", "There is no item in the tested list! Please check it!");
/* 54 */         return new ActionForward("/ResTable.do", true);
/*    */       } 
/* 56 */       if (session.getAttribute("listerror") != null) session.removeAttribute("listerror"); 
/* 57 */       LinkedHashMap<String, ResultTable> rt = hi.analysis(glist, dataset, background);
/* 58 */       if (rt.get("org") != null && rt.get("org").getUniverseSummary() != null) {
            GeneUniverseSummary summary = rt.get("org").getUniverseSummary();
            Map<String,Integer> counts = new LinkedHashMap<>(summary.getCounts());
            if (session.getAttribute("TestListSubmittedCount") instanceof Integer) counts.put("Submitted query size", (Integer) session.getAttribute("TestListSubmittedCount"));
            if (background != null && session.getAttribute("BackgroundSubmittedCount") instanceof Integer) {
                counts.put("Submitted background identifiers", (Integer) session.getAttribute("BackgroundSubmittedCount"));
                counts.put("Unique submitted background identifiers", (Integer) session.getAttribute("BackgroundUniqueSubmittedCount"));
                counts.put("Excluded/unknown identifiers", counts.get("Unique submitted background identifiers") - counts.get("Effective hypergeometric universe"));
            }
            rt.get("org").setUniverseSummary(new GeneUniverseSummary(summary.getMode(), summary.getAnnotationRelease(), counts, summary.getMembersTsv(), summary.getSummaryTsv(), summary.getAnnotationSource(), summary.getBiotypeCounts()));
        }
        session.setAttribute("ResultsTable", rt);
/* 59 */       TimeLimit tl = null;
/* 60 */       if (session.getAttribute("RTtimer") != null) {
/*    */         
/* 62 */         tl = (TimeLimit)session.getAttribute("RTtimer");
/* 63 */         tl.timer.cancel();
/*    */       } 
/* 65 */       tl = new TimeLimit(session, "ResultsTable");
/* 66 */       tl.timer.schedule((TimerTask)tl, 1800000L);
/* 67 */       session.setAttribute("RTtimer", tl);
/*    */     }
/* 69 */     catch (Exception e) {
/*    */       
/* 71 */       request.getServletContext().log("Enrichment analysis failed.", e);
        session.removeAttribute("ResultsTable");
        session.setAttribute("listerror", "Enrichment analysis failed; check that the query has genes in the effective background.");
/*    */     } 
/*    */ 
/*    */     
/* 75 */     if (additional != null) session.setAttribute("resflag", "TRUE");
/*    */ 
/*    */     
/* 78 */     return new ActionForward("/ResTable.do", true);
/*    */   }
/*    */ }


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\demo\struts\actions\AnalysisAction.class
 * Java compiler version: 6 (50.0)
 * JD-Core Version:       1.1.3
 */
