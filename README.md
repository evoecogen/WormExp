# WormExp v3.0

Gene set exploration and enrichment analysis for *Caenorhabditis elegans*.

[**Open WormExp**](https://wormexp.evolbio.mpg.de/wormexp/) · [User manual (PDF)](https://wormexp.evolbio.mpg.de/wormexp/assets/Supplement_WormExp_20261125.pdf) · [Example data](05_Example_data/) · [Run PCoA locally](04_PCoA_Notebooks/)

## Overview

WormExp compares a *C. elegans* gene list with curated expression signatures from published transcriptomic and proteomic studies. The database covers experimental conditions, tissues, developmental stages, genetic perturbations, and responses to food, stress, and infection. Use it to compare your results with published experiments, identify candidate regulators, and generate hypotheses.

The **December 2026 update** documents a collection of **5,762 gene sets** based on [WormBase](https://wormbase.org/) release **WS298**, compared with 1,786 in the original WormExp. WormExp v3.0 also introduces an updated web interface, principal coordinates analysis (PCoA), and clustering to help identify groups of related enrichment terms and redundant gene sets.

![WormExp workflow from gene identifiers through enrichment, PCoA and clustering, to interpretation of results](03_Manuals/figures/wormexp-workflow.png)

## Quick start

1. **Validate your gene list.** Paste or upload one gene per line using WormBase gene IDs, gene names, or sequence IDs. WormExp reports unrecognized identifiers and excludes them from analysis. Review the validation details for the status of recognized identifiers. You can also upload a custom background gene list.
2. **Run enrichment analysis.** WormExp tests for over-representation with a one-tailed hypergeometric test, equivalent to a one-sided Fisher’s exact test. The results include Bonferroni-adjusted p-values and Benjamini–Hochberg false discovery rates (FDR).
3. **Inspect the results.** Filter gene sets by overlap or significance. Click an overlap count to inspect the shared genes and their descriptions. Follow the reference links to find the original study and experimental context.
4. **Select Run PCoA.** WormExp filters enriched terms and calculates pairwise distances for ordination and clustering. It also compares retained terms with the input gene list. Explore the four plots and the leading terms per cluster. Download results before the 30-minute online session expires.

## Explore the plots

The examples below are from the [WormExp v3.0 user manual](https://wormexp.evolbio.mpg.de/wormexp/assets/Supplement_WormExp_20261125.pdf#page=11).

### PCoA scatter plot

Each point represents an enriched gene set. Colours indicate clusters, point size reflects the number of shared genes, and the black diamond marks the input gene list.

![PCoA scatter plot with coloured gene-set clusters and a black diamond for the input gene list](03_Manuals/figures/pcoa-scatter.png)

### Input similarity plot

Compare each term’s similarity to the input with **term coverage**, the percentage of that term’s genes found in your list.

![Input similarity on the horizontal axis and term coverage on the vertical axis](03_Manuals/figures/input-similarity.png)

### Clustered overlap heatmap

Inspect gene sharing among terms in a selected cluster. Each cell shows the percentage of the row term’s genes shared with the column term.

![Overlap heatmap with a dendrogram and an FDR annotation track](03_Manuals/figures/overlap-heatmap.png)

### Term network plot

Explore connections among selected terms. Edges connect gene sets within the chosen distance threshold, and thicker edges indicate greater similarity.

![Term network with cluster colours and edges connecting similar gene sets](03_Manuals/figures/term-network.png)

## Run WormExp locally

### Run PCoA from a web export

Run enrichment on [WormExp](https://wormexp.evolbio.mpg.de/wormexp/). When downloading results, select **Shared IDs**, **UID of Input**, and **UID of Curated Set**. These columns provide the genes shared between the query and each term, plus the genes unique to each set. Follow the [local notebook instructions](04_PCoA_Notebooks/) to install the Python dependencies and analyse the downloaded table.

### Run the full web application

WormExp uses a Java web application on Apache Tomcat, a Java enrichment server accessed through Remote Method Invocation (RMI), and a Python Flask service for PCoA. Download `WormExp_v3.0.zip` from the [GitHub release](https://github.com/evoecogen/WormExp/releases/tag/v3.0-pcoa-update-2026-05), then extract it. The following commands are for Windows PowerShell.

1. **Start the enrichment server.** In `WormExp_enrichment_analysis_server`, extract `all_genesets.ws298.txt.zip` into that directory. The extracted `all_genesets.ws298.txt` must be next to `dat.properties`, which lists the dataset, gene ID file, and references file. From that directory, run the following command and wait for `Hi Server is ready.`

   ```powershell
   java "-Djava.rmi.server.hostname=127.0.0.1" -classpath "test.jar;commons-math3-3.6.1.jar" com.dem.test.HiServer
   ```

   On Linux and macOS, separate the JARs with `:`. If the RMI server reports a connection error during startup, check that the machine’s hostname resolves to a reachable local address.

2. **Start the PCoA service.** Install the packages in [`requirements.txt`](04_PCoA_Notebooks/requirements.txt) plus `Flask` and `flask-cors` in your Python environment. In a separate terminal, from `Wormexp_flask_pcoa_server`, run the following command to start Flask on port `5000`.

   ```powershell
   python -m flask --app pcoa_service run --host 127.0.0.1 --port 5000
   ```

3. **Deploy the web application.** Copy `Tomcat_webapps_app/wormexp` into Tomcat’s `webapps` directory. In the deployed copy, move `WEB-INF/lib/test_old_replaced_to_debug.jar` outside `webapps` before starting Tomcat. That legacy JAR can cause the enrichment results page to fail because it contains an older `ResultTable` class. Start Tomcat from its `bin` directory (`startup.bat` on Windows, `startup.sh` on Linux/macOS). Open [http://localhost:8085/wormexp/](http://localhost:8085/wormexp/) if Tomcat’s HTTP connector is configured for port `8085`. Use `8080` for the default configuration.

The release was packaged for Tomcat 8.5, which [reached end of support](https://tomcat.apache.org/tomcat-85-eol.html). Use this setup for local testing.

## Repository structure

| Path | Contents |
| --- | --- |
| [`02_ServerFiles/`](02_ServerFiles/) | Source updates and release notes. The complete server bundle is available under [Releases](https://github.com/evoecogen/WormExp/releases). |
| [`03_Manuals/`](03_Manuals/) | WormExp v3.0 user manual link and figure sources. |
| [`04_PCoA_Notebooks/`](04_PCoA_Notebooks/) | Jupyter notebook and Python requirements for local PCoA and clustering. |
| [`05_Example_data/`](05_Example_data/) | Example *C. elegans* query gene list. |
| [`00_Archive/`](00_Archive/) | Earlier WormExp versions, project background, and historical documentation. |

## License and citation

WormExp software is distributed under the [MIT License](https://opensource.org/license/mit).

Please cite the original publication when using WormExp in your research.

Yang, W., Dierking, K., & Schulenburg, H. (2016). WormExp: a web-based application for a *Caenorhabditis elegans*-specific gene expression enrichment analysis. *Bioinformatics, 32*(6), 943–945. [https://doi.org/10.1093/bioinformatics/btv667](https://doi.org/10.1093/bioinformatics/btv667)
