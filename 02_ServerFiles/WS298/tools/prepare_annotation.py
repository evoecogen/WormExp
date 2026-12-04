"""Extract release-matched gene biotypes from official WormBase canonical GTF.

Downloads are explicit; this command only reads the named local gzip and writes
the named outputs. Gene IDs absent from this annotation remain Unclassified.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path


def prepare(source: Path, destination: Path, release: str, source_url: str) -> dict:
    genes: dict[str, tuple[str, str]] = {}
    declared_release = None
    with gzip.open(source, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#!genebuild-version "):
                declared_release = line.split()[1]
            if line.startswith("#"):
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) != 9:
                raise ValueError("Malformed GTF row")
            if fields[2] != "gene":
                continue
            attributes = dict(re.findall(r'(\w+) "([^"\n]*)";', fields[8]))
            gene = attributes.get("gene_id")
            biotype = attributes.get("gene_biotype")
            if not gene or not biotype:
                raise ValueError("Gene feature lacks gene_id or gene_biotype")
            value = (biotype, fields[0])
            if gene in genes and genes[gene] != value:
                raise ValueError(f"Conflicting annotation for {gene}")
            genes[gene] = value
    if declared_release != release:
        raise ValueError(f"GTF declares {declared_release}, expected {release}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["GeneID", "Biotype", "Chromosome", "AnnotationRelease"])
        for gene, (biotype, chromosome) in sorted(genes.items()):
            writer.writerow([gene, biotype, chromosome, release])
    metadata = {
        "annotation_release": release,
        "source_url": source_url,
        "source_file": str(source.resolve()),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "derived_file": str(destination.resolve()),
        "derived_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
        "gene_count": len(genes),
        "biotype_counts": dict(Counter(value[0] for value in genes.values())),
        "missing_gene_policy": "Unclassified; never infer biotype from an identifier",
    }
    destination.with_suffix(".provenance.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--release", required=True)
    parser.add_argument("--source-url", required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.destination, args.release, args.source_url), indent=2))
