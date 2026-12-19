"""Reproduce the audited ZIP from the source manifest without network access."""
from pathlib import Path
import json
import hashlib
from zipfile import ZipFile, ZipInfo

tools = Path(__file__).resolve().parent
root = tools.parent
manifest = json.loads((tools / 'manifest.json').read_bytes())
files = {n: (root / n).read_bytes() for n in manifest}
if {n: hashlib.sha256(b).hexdigest() for n, b in files.items()} != manifest:
    raise ValueError('Modified source files. Review and refresh the manifest.')
target = root / 'geomapia_terrain.1.2.1.zip'
with ZipFile(target, 'x') as output:
    for name, contents in files.items():
        info = ZipInfo(name, (2026, 12, 19, 0, 0, 0))
        info.create_system = 0
        output.writestr(info, contents, compress_type=8, compresslevel=9)
print(hashlib.sha256(target.read_bytes()).hexdigest())

