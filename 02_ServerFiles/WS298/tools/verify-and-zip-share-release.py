"""Verify a WormExp admin handoff folder and make a transferable ZIP."""

import csv
import hashlib
import os
import sys
import zipfile
from pathlib import Path


def long_path(path: Path) -> str:
    resolved = os.path.abspath(path)
    return "\\\\?\\" + resolved if sys.platform == "win32" else resolved


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(long_path(path), "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--flat"):
    raise SystemExit("Usage: verify-and-zip-share-release.py RELEASE_DIR [--flat]")
release = Path(sys.argv[1]).resolve()
flat = len(sys.argv) == 3
manifest = release / "MANIFEST.csv"
with open(long_path(manifest), newline="", encoding="utf-8-sig") as stream:
    records = list(csv.DictReader(stream))

paths = {record["Path"] for record in records}
required = {
    "wormexp-webapp/wormexp/WEB-INF/classes/com/demo/struts/actions/DownloadAction.class",
    "wormexp-webapp/wormexp/WEB-INF/applicationContext.xml",
    "wormexp-webapp/wormexp/WEB-INF/datasets/.keep",
    "wormexp-webapp/wormexp/WEB-INF/struts-config_1_2.dtd",
    "wormexp-webapp/wormexp/WEB-INF/tags/test.tag",
    "wormexp-webapp/wormexp/WEB-INF/tmp/.keep",
    "wormexp-webapp/wormexp/WEB-INF/tiles-defs.xml",
    "wormexp-webapp/wormexp/WEB-INF/validation.xml",
    "wormexp-webapp/wormexp/WEB-INF/validator-rules.xml",
    "wormexp-webapp/wormexp/WEB-INF/data/WS298_gene_identifiers.csv",
    "wormexp-webapp/wormexp/WEB-INF/lib/test.jar",
    "wormexp-webapp/wormexp/assets/Supplement_WormExp_20261125.pdf",
    "enrichment-server/test.jar",
    "enrichment-server/all_genesets.ws298.txt",
    "enrichment-server/c_elegans.WS298.geneIDs.txt",
    "enrichment-server/references_ws298.txt",
    "pcoa-service/pcoa_core.py",
    "pcoa-service/pcoa_service.py",
    "pcoa-service/requirements.txt",
    "ADMIN_HANDOFF.md",
}
missing = required - paths
assert not missing, f"Required release files missing: {sorted(missing)}"
assert not any(
    fragment in path
    for path in paths
    for fragment in ("/upload/", "runtime-data-paths.txt", "SendEmail.class", "AmdAction.class")
), "Runtime uploads, local paths, or unused legacy email classes entered the release."

for record in records:
    file = release / record["Path"]
    try:
        size = os.stat(long_path(file)).st_size
    except FileNotFoundError as error:
        raise AssertionError(f"Missing file: {record['Path']}") from error
    assert size == int(record["Bytes"]), f"Size mismatch: {record['Path']}"
    assert sha256(file) == record["SHA256"], f"Hash mismatch: {record['Path']}"

assert sha256(release / "enrichment-server/test.jar") == sha256(
    release / "wormexp-webapp/wormexp/WEB-INF/lib/test.jar"
), "Tomcat and RMI backend JARs differ."
with zipfile.ZipFile(long_path(release / "enrichment-server/test.jar")) as backend_jar:
    assert "com/dem/test/ResultTsv.class" in backend_jar.namelist(), "Result TSV class missing from backend JAR."

archive_path = (
    release.with_name(release.name + "_flat.zip") if flat
    else release.with_suffix(".zip")
)
with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for relative in sorted(paths | {"MANIFEST.csv"}):
        archive_name = relative if flat else release.name + "/" + relative
        archive.write(long_path(release / relative), arcname=archive_name)
with zipfile.ZipFile(archive_path) as archive:
    damaged = archive.testzip()
    assert damaged is None, f"ZIP CRC failure: {damaged}"
    assert len(archive.namelist()) == len(records) + 1

print(f"PASS: {len(records)} files verified against the manifest")
print(f"FOLDER: {release}")
print(f"ZIP: {archive_path} ({archive_path.stat().st_size} bytes)")
