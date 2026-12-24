"""Fetch official challenge data without redistributing it in a public Git repo."""
from pathlib import Path
from urllib.request import urlopen
import zipfile, io, hashlib, json
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/"data"/"twiggy_genie_v1"
URL="https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
FILES={"restaurants.json","restaurants.csv","dishes.json","dishes.csv","intents.json","README.md"}
if not all((DEST/f).exists() for f in FILES):
    raw=urlopen(URL,timeout=30).read()
    print("Dataset ZIP SHA256:",hashlib.sha256(raw).hexdigest())
    DEST.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name in FILES:(DEST/name).write_bytes(z.read("twiggy_genie_v1/"+name))
for name,count in [("restaurants.json",120),("dishes.json",3000),("intents.json",40)]:
    actual=len(json.loads((DEST/name).read_text()))
    if actual!=count:raise SystemExit(f"Unexpected {name} count: {actual}")
print("Official data ready: 120 restaurants, 3,000 dishes, 40 intents.")
