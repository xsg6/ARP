"""Verify the downloaded or server-side live archive against every manifest entry."""
import argparse, datetime, hashlib, json, zipfile
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('publication',type=Path);args=p.parse_args()
meta=json.loads((args.publication/'data-archive.json').read_text())
archive=args.publication/meta['path']
with archive.open('rb') as f:
    digest=hashlib.file_digest(f,'sha256').hexdigest()
assert digest==meta['sha256'] and archive.stat().st_size==meta['bytes']
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    manifest=json.loads(z.read('archive-file-manifest.json'))
    assert len(z.namelist())==len(set(z.namelist()))==meta['files']
    assert set(z.namelist())=={r['path'] for r in manifest}|{'archive-file-manifest.json'}
    for row in manifest:
        data=z.read(row['path'])
        assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256'],row['path']
result=dict(passed=True,verified_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    archive_sha256=digest,bytes=archive.stat().st_size,crc_passed=True,manifest_files_verified=len(manifest),
    archive_files=meta['files'],duplicate_entries=False)
(args.publication/'archive-verification.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
