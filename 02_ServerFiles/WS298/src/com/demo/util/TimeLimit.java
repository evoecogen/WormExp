/*    */ package com.demo.util;
/*    */ 
/*    */ import java.util.Timer;
/*    */ import java.util.TimerTask;
/*    */ import javax.servlet.http.HttpSession;
/*    */ 
/*    */ 
/*    */ public class TimeLimit
/*    */   extends TimerTask
/*    */ {
/*    */   public Timer timer;
/*    */   private HttpSession session;
/*    */   private String sessionKey;
/*    */   
/*    */   public TimeLimit(HttpSession session, String sessionKey) {
/* 16 */     this.timer = new Timer();
/* 17 */     this.session = session;
/* 18 */     this.sessionKey = sessionKey;
/*    */   }
/*    */ 
/*    */   
/*    */   public void run() {
/* 23 */     this.session.removeAttribute(this.sessionKey);
        this.session.removeAttribute(this.sessionKey + "Audit");
/*    */   }
/*    */ }


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\dem\\util\TimeLimit.class
 * Java compiler version: 6 (50.0)
 * JD-Core Version:       1.1.3
 */
