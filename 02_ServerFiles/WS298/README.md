# WormExp v3.0 source for WS298

This directory contains the Java enrichment server, the Tomcat webapp source and startup configuration, and the Python PCoA service. It also contains the WS298 annotation tables used by the webapp, tests, and packaging tools.

## Updates

- The enrichment results page sends its selected row indices in one form field. Run PCoA checks the exported row count before starting the analysis. This fixes incomplete exports on servers with a form parameter limit.
- PCoA calculates gene set distances with sparse matrices, preserves the existing distance definitions, and offers an optional agglomerative k. The results page links back to the enrichment home page.
- The deployment source includes the Spring and Struts files required for webapp startup and the WS298 gene metadata views.

## Build and deployment

Use [the deployment handoff](deployment/ADMIN_HANDOFF.md) for the runtime layout, required data files and libraries, and deployment checks. [The export fix](deployment/EXPORT_FIX.md) lists the two files to update on an existing WS298 installation.

Run `powershell -File build.ps1 -Test` with Java 17 and the libraries from an existing WormExp Tomcat deployment. The build looks for these libraries in the sibling `Tomcat_webapps_app` directory or the local `lib` folder. For the Python service, install `deployment/requirements.txt` and run `python -m pytest -q` from `pcoa/`.

This is a source snapshot. It requires the curated dataset, identifier mapping, reference files and runtime libraries from a WS298 distribution to build a complete deployment.
