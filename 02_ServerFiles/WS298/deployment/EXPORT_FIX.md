# WormExp WS298 enrichment export fix

Apply this patch over the existing public WS298 Tomcat application. The archive is an overlay for the two files listed below. Keep the existing webapp, data, and Python PCoA service in place.

1. Back up `table.jsp` and `WEB-INF/classes/com/demo/struts/actions/DownloadAction.class` from the deployed `wormexp` webapp.
2. Replace both files with their matching copies under `wormexp-webapp/wormexp/` in this archive.
3. Restart Tomcat so that the application loads the updated class. Reload the results page in the browser to load the updated form code.
4. Check **Download TSV** and **Run PCoA** on a results table with more than 1,000 selected rows. With BT-3 at enrichment FDR <= 0.05, the TSV should contain 1,796 data rows. With HDBSCAN only, min cluster size 10, min samples 1, Jaccard for both distances, overlap percentile 70, and minimum term coverage 5%, PCoA should contain 490 terms and four assigned clusters.

The results form now sends the selected row numbers in one field. The PCoA upload checks the number of exported rows before starting the analysis. The patch was verified with the Tomcat connector limit set to 1,000 form fields.
