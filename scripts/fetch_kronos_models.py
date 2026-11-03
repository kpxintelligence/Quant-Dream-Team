#!/usr/bin/env python3
"""Download pinned public safetensors for local research; never call inference APIs."""
import argparse
import hashlib
import json
import os
from pathlib import Path

MODELS={'Kronos-small':'901c26c1332695a2a8f243eb2f37243a37bea320',
        'Kronos-Tokenizer-base':'0e0117387f39004a9016484a186a908917e22426'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,default=Path.home()/'.vibe-trading/research/kronos-models')
    root=p.parse_args().directory;root.mkdir(parents=True,exist_ok=True)
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    from huggingface_hub import snapshot_download
    manifest={}
    for name,revision in MODELS.items():
        target=root/name
        snapshot_download('NeoQuasar/'+name,revision=revision,allow_patterns=['config.json','model.safetensors','README.md'],
                          local_dir=target,token=False,max_workers=2)
        manifest[name]=dict(revision=revision,files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in target.iterdir() if p.is_file()})
        if not (target/'model.safetensors').is_file():raise ValueError('Missing safetensors; no pickle fallback')
    path=root/'manifest.json'
    if path.exists() and json.loads(path.read_text())!=manifest:raise ValueError('Existing model manifest differs; preserve it and use another directory')
    path.write_text(json.dumps(manifest,indent=2)+'\n')
    print(path)


if __name__=='__main__':main()
