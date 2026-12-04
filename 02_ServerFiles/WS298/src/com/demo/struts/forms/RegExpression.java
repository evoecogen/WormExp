package com.demo.struts.forms;

public class RegExpression {
  public static final String REG_int = "^\\d*$";
  
  public static final String REG_float = "^\\d+(\\.\\d+)?$";
  
  public static final String REG_date = "^[\\d]{4}([-][\\d]{2}){2}$";
  
  public static final String REG_time = "^[\\d]{4}([-][\\d]{2}){2}([][12]{1}[\\d]{1}([:][123456]{1}[\\d]{1}){2}){1}$";
  
  public static final String REG_datetime = "^[\\d]{4}([-][\\d]{2}){2}([][12]{1}[\\d]{1}([:][123456]{1}[\\d]{1}){2}){1}$";
  
  public static final String REG_email = "^[\\w\\d]+@[\\w\\d]+(\\.[\\w\\d]+)+$";
  
  public static final String REG_phone = "^(\\d+[-]){0,2}\\d+$";
  
  public static final String REG_mobile = "^[1]\\d{10}$";
  
  public static final String REG_postcode = "^\\d{6}$";
  
  public static final String REG_url = "^[\\w]+[:][/]{2}([\\w]+\\.)+([\\w]+[/])+[\\w\\.]*$";
}


/* Location:              C:\Program Files\Apache Software Foundation\Tomcat 8.5\webapps\wormexp\WEB-INF\classes\!\com\demo\struts\forms\RegExpression.class
 * Java compiler version: 6 (50.0)
 * JD-Core Version:       1.1.3
 */