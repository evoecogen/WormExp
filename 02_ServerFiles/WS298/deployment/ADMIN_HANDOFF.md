# WormExp v3 WS298 deployment handoff

This release replaces the existing public WS297 site at
`https://wormexp.evolbio.mpg.de/wormexp/` with the current local WS298
enrichment analysis and PCoA software. The public server has not been changed
by creation of this package.

## Folders

The flat deployment ZIP extracts directly into the folders below. Upload the
ZIP to the server and extract it in a new, empty directory. On Windows, use a
short extraction path such as `C:\WormExpDeploy`; extracting inside an existing
release folder can create a second nested copy and exceed Windows path limits.

- `wormexp-webapp/wormexp/`: complete Tomcat webapp for the `/wormexp` context,
  including JSP pages, static assets, runtime JARs, compiled classes and WS298
  upload annotations.
- `enrichment-server/`: Java RMI enrichment server, WS298 gene-set data,
  identifier mapping, references, annotation, and `dat.properties`.
- `pcoa-service/`: Python PCoA service and runtime requirements.
- `MANIFEST.csv`: relative file paths, sizes and SHA-256 hashes.

The bundled webapp is assembled from the tested local source and current local
Tomcat static resources. Upload/session files, local Windows path diagnostics,
source archives and unused legacy AMD email classes are excluded. Back up the
old webapp and all service/data directories before replacement. Before replacing
the Tomcat webapp, verify that the extracted package contains
`wormexp-webapp/wormexp/WEB-INF/applicationContext.xml`, `tiles-defs.xml`,
`validation.xml`, `validator-rules.xml`, `struts-config_1_2.dtd`, and
`tags/test.tag`. The Spring listener and Struts plug-ins need these files.
Replace the old webapp directory only after that check, so old WS297 classes
cannot shadow the new ones.

For this PCoA-only update, replace both `pcoa-service/pcoa_core.py` and
`pcoa-service/pcoa_service.py` in the deployed PCoA service and restart that
Python service. Do not replace the Tomcat webapp for a PCoA-only update.
The optimized distance and identical-set calculations preserve the existing
PCoA and clustering definitions.

The 2026-11-25 and 2026-12-01 full ZIPs omitted the Spring and Struts
configuration files listed above. Do not use either ZIP to replace the Tomcat
webapp. If one was already deployed, restore the missing `WEB-INF` files from
the previous webapp backup or deploy this corrected full package. Preserve
server-owned runtime content such as `WEB-INF/datasets` when replacing the
webapp, and restore its ownership and permissions after extraction.

## Runtime layout

Keep all three services on the same host:

```text
Internet HTTPS -> existing reverse proxy -> Tomcat /wormexp
                                          -> Java RMI 127.0.0.1:1099
                                          -> PCoA WSGI 127.0.0.1:5000
```

Tomcat's Java actions currently connect to RMI at `127.0.0.1:1099`.
Set Tomcat's `PCOA_SERVICE_URL` environment variable to
`http://127.0.0.1:5000/pcoa_network_page`.
Keep ports 1099, 5000 and Tomcat's internal HTTP port closed to the public;
publish only the existing HTTPS proxy. Use Java 17 or newer. The app was tested
locally on Tomcat 8.5; for a public deployment, validate it on a supported
Tomcat 9 release. Tomcat 8.5 is end of life.

## Enrichment service

The three large data files in `enrichment-server/` are required. The paths in
`dat.properties` are relative to that file, so keep the folder contents
together. Start the enrichment service from the folder with a command similar
to:

```sh
java -Dwormexp.properties=/absolute/path/enrichment-server/dat.properties \
  -Djava.rmi.server.hostname=127.0.0.1 \
  -cp 'test.jar:commons-math3-3.6.1.jar' com.dem.test.HiServer
```

Stop the previous RMI process first; Tomcat and RMI must use this same release's
backend classes. Restrict RMI traffic to localhost with the host firewall.

## PCoA service

Create a Python 3.13 environment and install `pcoa-service/requirements.txt`.
Set `PCOA_CACHE_DIR` to a private writable directory outside the webroot.
Run the service behind the existing Tomcat proxy with a production WSGI server,
for example on Linux:

```sh
cd /absolute/path/pcoa-service
PCOA_CACHE_DIR=/private/path/pcoa-cache \
  gunicorn --workers 1 --threads 4 --timeout 1800 \
  --bind 127.0.0.1:5000 pcoa_service:app
```

The local Flask development server used during development should not be used
for an internet deployment. Make the PCoA process restart automatically after
a reboot. Protect the private cache from direct web access.

## Webapp and publication

Deploy `wormexp-webapp/wormexp` as the Tomcat `/wormexp` context. Configure the
existing reverse proxy to keep the public URL
`https://wormexp.evolbio.mpg.de/wormexp/` and forward to the internal Tomcat
port. Set the proxy's upstream response timeout for `/wormexp/pcoa_network_page`
to at least 300 seconds so slower PCoA runs do not end in a 504 response.
Tomcat's PCoA forwarding read timeout is 30 minutes. Preserve HTTPS and ensure
the old WS297 deployment is not left on the Tomcat classpath. The bundled PDF
manual is the 2026-11-25 revision.

Before switching public traffic, verify on an internal/staging URL:

1. Homepage identifies WS298 and the updated manual opens.
2. Upload a gene list; enrichment returns results and a 32,813-gene default
   universe for the bundled dataset.
3. `ResultsTable.tsv` includes `OverlappedID_symbols` after `OverlappedID`.
4. Run PCoA; the Leading terms and All Input similarity terms downloads include
   `OverlappedID_symbols`.
5. Check custom-background analysis, figures, downloads, and server logs.

After the checks pass, switch the public URL and repeat the same checks there.
If a check fails, restore the backed-up webapp, RMI server/data and PCoA service
as one matching set.

The legacy contact form and bundled third-party JARs need an administrator's
security review before public rollout. In particular, the package omits two
unused AMD email classes from the old app; do not preserve old copies of them
when replacing the webapp.
