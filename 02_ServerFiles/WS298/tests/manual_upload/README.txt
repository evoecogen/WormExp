Upload smoke-test inputs

Both files contain the same 20 unique, valid protein-coding WBGene identifiers. Every identifier appears in the configured WS298 mapping and the audited default enrichment universe. These are synthetic parser-test selections, not a biological experiment.

CSV: UTF-8 with a BOM, quoted single-column identifiers, Windows CRLF endings, and no header. The first identifier is WBGene00000001 (aap-1). This reproduces the file structure behind the previous BOM/first-identifier upload problem.

TSV: plain UTF-8 without a BOM, one unquoted identifier per line, LF endings, and no header. A single-column TSV needs no tab separators.

Upload each file separately as the test/query list, with no custom background. Expected: 20 recognised unique identifiers, zero unknown identifiers, and the first gene retained. Both uploads should produce identical effective query counts and enrichment output with identical settings. An empty result table at a stringent significance cutoff does not indicate an upload failure.

These are gene-list uploads for WormExp. They are not enrichment-result tables for direct upload to the Flask PCoA page.

Identifiers:
WBGene00000001	aap-1
WBGene00000002	aat-1
WBGene00000003	aat-2
WBGene00000004	aat-3
WBGene00000005	aat-4
WBGene00000006	aat-5
WBGene00000007	aat-6
WBGene00000008	aat-7
WBGene00000009	aat-8
WBGene00000010	aat-9
WBGene00000012	abf-1
WBGene00000013	abf-2
WBGene00000014	abf-3
WBGene00000015	abf-4
WBGene00000016	abf-5
WBGene00000017	abf-6
WBGene00000018	abl-1
WBGene00000019	abt-1
WBGene00000020	abt-2
WBGene00000022	abt-4
