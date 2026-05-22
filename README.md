# WormExp

## News:
### 22.05.2026: 
In May 2025, WormExp has been updated to v3. The new release includes at least 5760 new gene sets (expression clusters). constructed from all published transcriptomics and proteomics studies across diverse experimental conditions curated by WormBase. Additionally, the new version introduces an improved web interface and new tools, including principal coordinates analysis and clustering, facilitating visualization of enrichment results.

## Description:
WormExp is a transcriptomics database for Caenorhabditis elegans (C. elegans). Updating the database is instrumental, as conducting gene enrichment analysis is an integral part for studies on C. elegans. It is therefore vital, that such a database is correctly set up and regularly updated. This GitHub repository provides documentation on the update procedure and allows updates from the community to continuously improve the database. 

The repository has the following structure: 
- 00_Archive:   Contains files no longer needed, but will also not be deleted 
- 01_Background:    Contains background information and literature about the project, like the underlying JAVA project.
- 02_ServerFiles:   Copy of the current files active on the server as well as former versions.
- 03_Documentation:	    All documentation and information about his project and its structure.
- 04_Scripts:   Contains all scripts that have been used for updating the database, but also helpful scripts for visualization purposes.
- 05_QualityManagement:	    Contains folders with test sets and test WormExp databases to test for errors
- 06_Datafinder:    Contains folders and files with found GEO accession numbers
- 07_Wormbase:  Contains a collection of WormBase ID changes 

For detailed information about the update procedure, see "./03_Documentation/SOP-01-A1_Updating_WormExp.docx". 
