/*    */ package com.demo.struts.actions;
/*    */ 
/*    */ import javax.servlet.ServletContext;
/*    */ import javax.servlet.http.HttpServletRequest;
/*    */ import javax.servlet.http.HttpServletResponse;
/*    */ import javax.servlet.http.HttpSession;
/*    */ import org.apache.struts.action.Action;
/*    */ import org.apache.struts.action.ActionForm;
/*    */ import org.apache.struts.action.ActionForward;
/*    */ import org.apache.struts.action.ActionMapping;
/*    */ 
/*    */ 
/*    */ public class RemoveAction
/*    */   extends Action
/*    */ {
/*    */   public ActionForward execute(ActionMapping mapping, ActionForm form, HttpServletRequest request, HttpServletResponse response) {
/* 17 */     HttpSession session = request.getSession();
/* 18 */     ServletContext servletContext = request.getSession().getServletContext();
/* 19 */     String[] input = request.getParameterValues("input");
/* 20 */     if (input == null) {
/*    */       
/* 22 */       session.setAttribute("removeerror", "Please specific a parameter!");
/* 23 */       return new ActionForward("/index.do", true);
/*    */     } 
/* 25 */     if (input.length > 1) {
/*    */       
/* 27 */       session.setAttribute("removeerror", "Cannot remove! Too many parameters!");
/* 28 */       return new ActionForward("/index.do", true);
/*    */     } 
/* 30 */     String filein = input[0];
/* 31 */     if (filein.equals("testid")) {
/*    */       
/* 33 */       if (request.getSession().getAttribute("TestList") != null) request.getSession().removeAttribute("TestList"); 
            session.removeAttribute("TestListAudit");
/* 34 */       return new ActionForward("/index.do", true);
/* 35 */     }  if (filein.equals("background")) {
/*    */       
/* 37 */       if (request.getSession().getAttribute("Background") != null) request.getSession().removeAttribute("Background"); 
            session.removeAttribute("BackgroundAudit");
/* 38 */       return new ActionForward("/index.do", true);
/*    */     } 
/*    */     
/* 41 */     session.setAttribute("removeerror", "No such removing! Please specific a parameter!");
/* 42 */     return new ActionForward("/index.do", true);
/*    */   }
/*    */ }


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\demo\struts\actions\RemoveAction.class
 * Java compiler version: 6 (50.0)
 * JD-Core Version:       1.1.3
 */
