package com.demo.struts.data;

import java.io.Serializable;
import java.util.List;
import java.util.ArrayList;

// A simple class to hold dataset info for the frontend
public class DatasetInfo implements Serializable {
    private static final long serialVersionUID = 1L;

    private String identifier;
    private String name;
    private String description;
    private String template; // Assuming template is a string for now

    // Getters and Setters
    public String getIdentifier() { return identifier; }
    public void setIdentifier(String identifier) { this.identifier = identifier; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public String getDescription() { return description; }
    public void setDescription(String description) { this.description = description; }
    
    public String getTemplate() { return template; }
    public void setTemplate(String template) { this.template = template; }
}