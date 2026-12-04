WormExp WS298 identifier-resolution upload probes

Upload these files one at a time on the home page as "Gene list". They have no
header. Compare the uploading statistics and the Known/Unknown "See details"
view. The CSV files deliberately have two values per row; this is a test of the
current uploader, not a supported paired-ID validation format. Do not upload
them directly to the PCoA enrichment-result page.

File                         Submitted tokens  Expected known IDs  Expected unknown
id_name_consistent.csv                    40                  20                 0
id_name_conflicting.csv                   40                  21                 0
mixed_id_sequence_name.txt                20                  20                 0
ambiguous_symbol_pair.csv                   2                   2                 0
retired_and_unmapped.txt                   6                   3                 2

The first two files are based on the 20-ID geneset.tsv in the parent folder.
Every row in id_name_consistent.csv pairs a WBGene ID with its own current
WS298 gene name. In id_name_conflicting.csv, only row 1 differs:
WBGene00000001 (aap-1) is paired with ace-1 (WBGene00000035).
Current WormExp interprets both fields as independent identifiers and counts
21 distinct recognised genes. It does not report the row-level contradiction.
The consistent file resolves to 20 genes because duplicate forms collapse to
the same WBGene IDs.

mixed_id_sequence_name.txt alternates WBGene IDs, sequence names, and gene
names for the same 20 genes. It tests that each identifier type resolves when
used alone in the upload list. It does not establish precedence between
columns because the current uploader has no column semantics.

ambiguous_symbol_pair.csv contains the real WS298 Dead ID WBGene00000945 and
its recorded symbol dec-7. The same symbol also appears on the Live gene
WBGene00010540 in the configured WS298 mapping. The current name lookup keeps
the later mapping, so this single CSV row is counted as TWO different genes.
This is an especially important example of why a multi-column upload must
check agreement and alias ambiguity before trusting a gene name.

retired_and_unmapped.txt includes that ambiguous pair, plus WBGene00015502 /
madf-7 (Suppressed in WS298_gene_identifiers.csv). The three resulting known
IDs are WBGene00000945, WBGene00010540 and WBGene00015502. The other two
tokens, WBGene99999999 and OLD_DEC7_ALIAS_TEST_ONLY, are deliberately
invented unknown sentinels. They are NOT genuine older-release identifiers.
They show whether WormExp reports unknown inputs clearly. Recognition at
upload does not guarantee membership in the enrichment universe.

Current implementation: UploadAction reads each comma-, tab-, space-, or
newline-separated token, and Hi.check resolves each token independently as
WBGene ID, then sequence name, then gene name. Canonical IDs are deduplicated.
It neither checks whether columns on one row agree nor translates historical
aliases absent from the configured mapping. An authentic WS297-to-WS298 rename
test needs a verified WS297 source file or documented historical aliases; do
not use the invented sentinel above as evidence of release-specific behavior.

Suggested product rule to evaluate: keep one-identifier-per-line uploads for
IDs, sequence names, or gene names. If a future multi-column format accepts
multiple identifiers for one gene, resolve each nonempty field to a WS298
WBGene ID, reject conflicting or ambiguous rows with an explicit message, and
show a conversion report for unmapped older-release identifiers before any
enrichment analysis. Do not silently prefer one contradictory field.
