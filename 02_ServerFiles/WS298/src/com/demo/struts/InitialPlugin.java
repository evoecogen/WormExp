/*     */ package com.demo.struts;
/*     */
/*     */ import com.dem.test.WEInterface;
/*     */ import java.io.InputStream;
/*     */ import java.net.MalformedURLException;
/*     */ import java.rmi.Naming;
/*     */ import java.rmi.NotBoundException;
/*     */ import java.rmi.RemoteException;
/*     */ import java.util.Enumeration;
/*     */ import java.util.HashMap;
/*     */ import java.util.LinkedHashMap;
/*     */ import java.util.Map;
/*     */ import java.util.Properties;
/*     */ import java.util.Vector;
/*     */ import javax.servlet.ServletContext;
/*     */ import javax.servlet.ServletException;
/*     */ import org.apache.commons.lang.StringUtils;
/*     */ import org.apache.log4j.Logger;
/*     */ import org.apache.struts.action.ActionServlet;
/*     */ import org.apache.struts.action.PlugIn;
/*     */ import org.apache.struts.config.ModuleConfig;
/*     */ import org.apache.struts.util.LabelValueBean;
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */
/*     */ public class InitialPlugin
/*     */   implements PlugIn
/*     */ {
/*  58 */   private static final Logger LOG = Logger.getLogger(InitialPlugin.class);
/*     */
/*  60 */   private static final Map<String, String> DERIVED_PROPERTIES = new HashMap<String, String>() {
/*     */
/*     */     };
/*     */
/*     */   public void init(ActionServlet servlet, ModuleConfig config) throws ServletException {
/*  65 */     this.servlet = servlet;
/*  66 */     long start = System.currentTimeMillis();
/*     */
/*  68 */     ServletContext servletContext = servlet.getServletContext();
/*     */
/*     */
/*  71 */     Properties webProperties = loadWebProperties(servletContext);
/*  72 */     if (webProperties == null) {
/*  73 */       throw new ServletException("webProperties is null");
/*     */     }
/*     */
/*     */
/*     */
/*  78 */     LOG.debug("Application initialised in " + (System.currentTimeMillis() - start) + "ms");
/*     */   }
/*     */
/*     */
/*     */   private ActionServlet servlet;
/*     */
/*     */
/*     */   private Properties loadWebProperties(ServletContext servletContext) {
/*  86 */     Properties webProperties = new Properties();
/*  87 */     InputStream modelPropertiesStream = servletContext.getResourceAsStream("/WEB-INF/wormexp.properties");
/*  88 */     if (modelPropertiesStream != null) {
/*     */
/*     */       try {
/*     */
/*  92 */         webProperties.load(modelPropertiesStream);
/*     */       }
/*  94 */       catch (Exception e) {
/*     */
/*  96 */         LOG.error("Unable to load web.properties", e);
/*  97 */         return webProperties;
/*     */       }
/*     */     }
/* 100 */     Properties trimProperties = trimProperties(webProperties);
/* 101 */     setComputedProperties(trimProperties);
/* 102 */     servletContext.setAttribute("WE_PROPERTIES", trimProperties);
/*     */     try {
/* 104 */       setCategories();
/* 105 */     } catch (MalformedURLException e) {
/* 106 */       e.printStackTrace();
/* 107 */     } catch (RemoteException e) {
/* 108 */       e.printStackTrace();
/* 109 */     } catch (NotBoundException e) {
/* 110 */       e.printStackTrace();
/*     */     }
/* 112 */     setInputType(trimProperties);
/* 113 */     return trimProperties;
/*     */   }
/*     */
/*     */
/*     */   private void setComputedProperties(Properties props) {
/* 118 */     Map<String, String> computedMapping = DERIVED_PROPERTIES;
/* 119 */     for (String dest : computedMapping.keySet()) {
/* 120 */       if (StringUtils.isBlank(props.getProperty(dest))) {
/*     */
/* 122 */         String src = computedMapping.get(dest);
/* 123 */         if (src != null) {
/* 124 */           props.setProperty(dest, props.getProperty(src));
/*     */         }
/*     */       }
/*     */     }
/*     */   }
/*     */
/*     */
/*     */   private Properties trimProperties(Properties webProperties) {
/* 132 */     Properties trimProperties = new Properties();
/* 133 */     for (Map.Entry<Object, Object> property : webProperties.entrySet()) {
/* 134 */       trimProperties.put(property.getKey(), ((String)property.getValue()).trim());
/*     */     }
/* 136 */     return trimProperties;
/*     */   }
/*     */
/*     */
/*     */   private void setCategories() throws MalformedURLException, RemoteException, NotBoundException {
/* 141 */     WEInterface hi = (WEInterface)Naming.lookup("//127.0.0.1:1099/A");
/* 142 */     LinkedHashMap<String, HashMap<String, Object>> bagOfTabs = hi.getDataStatistics();
/* 143 */     this.servlet.getServletContext().setAttribute("wetabs", bagOfTabs);
/*     */   }
/*     */
/*     */   private static Properties getPropertiesStartingWith(String str, Properties props) {
/* 147 */     if (str == null) {
/* 148 */       throw new NullPointerException("str cannot be null, props param: " + props);
/*     */     }
/* 150 */     if (props == null) {
/* 151 */       throw new NullPointerException("props cannot be null, str param: " + str);
/*     */     }
/* 153 */     Properties subset = new Properties();
/* 154 */     Enumeration<Object> propertyEnum = props.keys();
/* 155 */     while (propertyEnum.hasMoreElements()) {
/*     */
/* 157 */       String propertyName = (String)propertyEnum.nextElement();
/* 158 */       if (propertyName.startsWith(str)) {
/* 159 */         subset.put(propertyName, props.get(propertyName));
/*     */       }
/*     */     }
/* 162 */     return subset;
/*     */   }
/*     */
/*     */   private static Properties stripStart(String prefix, Properties props) {
/* 166 */     if (prefix == null) {
/* 167 */       throw new NullPointerException("prefix cannot be null");
/*     */     }
/* 169 */     if (props == null) {
/* 170 */       throw new NullPointerException("props cannot be null");
/*     */     }
/* 172 */     Properties ret = new Properties();
/* 173 */     Enumeration<Object> propertyEnum = props.keys();
/* 174 */     while (propertyEnum.hasMoreElements()) {
/*     */
/* 176 */       String propertyName = (String)propertyEnum.nextElement();
/* 177 */       if (propertyName.startsWith(String.valueOf(prefix) + ".")) {
/* 178 */         ret.put(propertyName.substring(prefix.length() + 1), props.get(propertyName));
/*     */       }
/*     */     }
/* 181 */     return ret;
/*     */   }
/*     */
/*     */   private void setInputType(Properties webProperties) {
/* 185 */     Properties props = getPropertiesStartingWith("we.input", webProperties);
/* 186 */     if (props.size() != 0) {
/*     */
/* 188 */       props = stripStart("we.input", props);
/* 189 */       int i = 1;
/*     */
/* 191 */       Vector<LabelValueBean> vecESTIMATE_CD = new Vector();
/* 192 */       while (props.containsKey(String.valueOf(i) + ".id")) {
/*     */
/*     */
/* 195 */         String identifier = (String)props.get(String.valueOf(i) + ".id");
/*     */
/*     */
/*     */
/* 199 */         vecESTIMATE_CD.add(new LabelValueBean(identifier, String.valueOf(i)));
/*     */
/* 201 */         i++;
/*     */       }
/* 203 */       this.servlet.getServletContext().setAttribute("weinputtabs", vecESTIMATE_CD);
/*     */     } else {
/* 205 */       throw new NullPointerException("There is no input type in '/WEB-INF/wormexp.properties'!");
/*     */     }
/*     */   }
/*     */
/*     */   public void destroy() {
/* 210 */     this.servlet.getServletContext().removeAttribute("WE_PROPERTIES");
/* 211 */     this.servlet.getServletContext().removeAttribute("wetabs");
/* 212 */     this.servlet.getServletContext().removeAttribute("weinputtabs");
/*     */   }
/*     */ }
