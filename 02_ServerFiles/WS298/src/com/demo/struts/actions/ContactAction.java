/*    */ package com.demo.struts.actions;
/*    */ 
/*    */ import com.demo.struts.forms.ContactForm;
/*    */ import java.util.Properties;
/*    */ import javax.mail.Address;
/*    */ import javax.mail.Message;
/*    */ import javax.mail.Session;
/*    */ import javax.mail.Transport;
/*    */ import javax.mail.internet.InternetAddress;
/*    */ import javax.mail.internet.MimeMessage;
/*    */ import javax.servlet.http.HttpServletRequest;
/*    */ import javax.servlet.http.HttpServletResponse;
/*    */ import org.apache.log4j.Logger;
/*    */ import org.apache.struts.action.ActionForm;
/*    */ import org.apache.struts.action.ActionForward;
/*    */ import org.apache.struts.action.ActionMapping;
/*    */ import org.apache.struts.actions.DispatchAction;
/*    */ import org.apache.struts.util.MessageResources;
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ 
/*    */ public class ContactAction
/*    */   extends DispatchAction
/*    */ {
/* 31 */   protected static final Logger LOG = Logger.getLogger(ContactAction.class);
/*    */ 
/*    */ 
/*    */   
/*    */   public ActionForward execute(ActionMapping mapping, ActionForm form, HttpServletRequest request, HttpServletResponse response) throws Exception {
/* 36 */     System.out.println("aa");
/* 37 */     ContactForm ff = (ContactForm)form;
/*    */     
/*    */     try {
/* 40 */       Properties webProperties = (Properties)request.getSession().getServletContext().getAttribute("WE_PROPERTIES");
/* 41 */       MessageResources strings = getResources(request);
/* 42 */       String host = webProperties.getProperty("mail.host");
/* 43 */       String from = ff.getMonkey();
/* 44 */       String subject = ff.getSubject();
/* 45 */       String text = ff.getMessage();
/*    */       
/* 47 */       String dest = webProperties.getProperty("feedback.destination");
/* 48 */       Properties properties = System.getProperties();
/* 49 */       properties.put("mail.smtp.host", host);
/* 50 */       System.out.println(host);
/* 51 */       System.out.println(dest);
/* 52 */       MimeMessage message = new MimeMessage(Session.getDefaultInstance(properties, null));
/* 53 */       message.setFrom((Address)new InternetAddress(from));
/* 54 */       message.addRecipient(Message.RecipientType.TO, (Address)InternetAddress.parse(dest, true)[0]);
/* 55 */       message.setSubject(subject);
/* 56 */       message.setText(text);
/* 57 */       Transport.send((Message)message);
/*    */ 
/*    */ 
/*    */       
/* 61 */       request.setAttribute("sent", Boolean.TRUE);
/* 62 */       ff.reset(mapping, request);
/*    */     }
/* 64 */     catch (Exception e) {
/*    */       
/* 66 */       request.setAttribute("response", e);
/*    */     } 
/* 68 */     return mapping.findForward("contact");
/*    */   }
/*    */ }


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\demo\struts\actions\ContactAction.class
 * Java compiler version: 6 (50.0)
 * JD-Core Version:       1.1.3
 */