"""Record public catalog entries for the pinned setup. Never fetch the artifacts."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
RECORDS = (('10578602', 'gitbug-java_offline_environments_1.tar.gz'),
           ('10578617', 'gitbug-java_offline_environments_2.tar.gz'),
           ('10592626', 'act-cache.zip'))
IMAGE = 'nunosaavedra/gitbug-actions'
TAG = 'setup'
HUB = f'https://hub.docker.com/v2/repositories/{IMAGE}/tags/{TAG}'
LIMIT = 300000

def fetch_json(url):
    req = Request(url, headers={'Accept': 'application/json',
                                'User-Agent': 'research-reproducibility-check/1.0'})
    with urlopen(req, timeout=16) as response:
        raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT or response.status != 200:
            raise ValueError('unexpected response')
        return json.loads(raw)

def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def online():
    files = []
    for rid, name in RECORDS:
        api = f'https://zenodo.org/api/records/{rid}/files'
        entries = fetch_json(api)['entries']
        item, = [f for f in entries if f['key'] == name]
        if not re.fullmatch(r'md5:[a-f0-9]{32}', item['checksum']) or item['size'] <= 0:
            raise ValueError('invalid catalog metadata')
        files.append(dict(record=rid, name=name, api=api, catalog_checksum=item['checksum'],
                          bytes=item['size'], observed_utc=stamp()))
    data = fetch_json(HUB)
    image, = [im for im in data['images'] if im['os'] == 'linux'
              and im['architecture'] == 'amd64' and not im.get('variant')]
    if data['name'] != TAG or image['size'] <= 0 or not re.fullmatch(
            r'sha256:[0-9a-f]{64}', image['digest']):
        raise ValueError('unexpected registry metadata')
    platform = {k:image[k] for k in ('os','architecture','size','digest')}
    registry = dict(repo=IMAGE, tag=TAG, api=HUB, platform=platform,
                    tag_digest=data['digest'], tag_last_updated=data.get('last_updated'),
                    tag_full_size=data.get('full_size'), observed_utc=stamp())
    return dict(zenodo=files, registry=registry, artifact_bodies_fetched=0)

if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, default=ROOT/'gitbug-setup.new.json')
    args = p.parse_args()
    if args.out.exists():
        raise FileExistsError('choose a new snapshot')
    doc = online()
    with args.out.open('x', encoding='utf-8', newline='\n') as dest:
        json.dump(doc, dest, indent=2, sort_keys=True)
        dest.write('\n')
