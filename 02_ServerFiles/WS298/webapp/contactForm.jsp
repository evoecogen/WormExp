<%@ page contentType="text/html; charset=UTF-8" pageEncoding="UTF-8" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/core" prefix="c" %>
<%@ taglib uri="http://java.sun.com/jsp/jstl/fmt" prefix="fmt" %>
<%@ taglib uri="/WEB-INF/struts-html.tld" prefix="html" %>
<!DOCTYPE html>
<html>
<head>
    <title>Contact Feedback Form</title>
    <link rel="stylesheet" type="text/css" href="css/contactForm.css"/>
</head>
<body>
<div class="body">
  <!-- Use styleId for Struts form, not id -->
  <html:form action="/contactAction" styleId="contactForm">
    <table cellspacing="0" cellpadding="3" border="0">
      <tr>
        <td><fmt:message key="contact.name"/></td>
        <td>
          <html:text property="name" size="40" styleId="fbname"/>
        </td>
      </tr>
      <tr>
        <td><fmt:message key="contact.email"/></td>
        <td><span id="monkey"></span></td>
      </tr>
      <tr>
        <td><fmt:message key="contact.subject"/></td>
        <td><html:text property="subject" size="40"/></td>
      </tr>
      <tr>
        <td><fmt:message key="contact.message"/></td>
        <td>
          <html:textarea property="message" cols="80" rows="10" style="width: 100%" styleId="fbcomment"/>
        </td>
      </tr>
      <tr>
        <td colspan="2" align="center"><html:submit/></td>
      </tr>
    </table>
  </html:form>
</div>
<!-- JavaScript references at the end of body for best practice -->
<script src="js/jquery-3.6.0.min.js"></script>
<script src="js/feedbackForm.js"></script>
</body>
</html>
