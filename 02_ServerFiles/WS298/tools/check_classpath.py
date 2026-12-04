"""Read-only check for duplicate backend class definitions in a deployment."""
import sys
from pathlib import Path
from zipfile import ZipFile, is_zipfile

targets = {"com/dem/test/Hi.class", "com/dem/test/ResultTable.class",
           "com/demo/struts/actions/ForwardToFlaskServlet.class"}
for path in sorted(Path(sys.argv[1]).glob("*.jar")):
    if is_zipfile(path):
        with ZipFile(path) as archive:
            matches = sorted(targets.intersection(archive.namelist()))
        if matches:
            print(path.resolve(), ":", ", ".join(matches))
