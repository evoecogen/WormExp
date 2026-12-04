# Run WormExp PCoA locally

1. Run enrichment in [WormExp](https://wormexp.evolbio.mpg.de/wormexp/). Download the results with **Shared IDs**, **UID of Input**, and **UID of Curated Set** enabled. Keep the downloaded file as provided.
2. In a Python 3.11 or newer environment, install JupyterLab and the notebook dependencies. Run these commands from this directory.

   ```bash
   python -m pip install -r requirements.txt jupyterlab
   python -m jupyterlab
   ```

3. Open [`WormExp_PCoA.ipynb`](WormExp_PCoA.ipynb), set `results_file` to your download, and run all cells. Select the same Python environment as your notebook kernel. The notebook writes the PCoA scatter, input similarity plot, term network, leading terms, and, when there is an assigned cluster to display, the overlap heatmap.

The notebook calls the [PCoA implementation in this repository](../02_ServerFiles/changed_files/pcoa_core.py). Keep the repository folders together when running it. The hosted app may use a newer implementation or different defaults.

To try the workflow, start with the [example gene list](../05_Example_data/).
