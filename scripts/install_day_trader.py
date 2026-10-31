#!/usr/bin/env python3
"""Verify the project pack or bundle it with a deployed Quant runtime library.

Never installs skills into Codex/Claude or the shared user skill directory.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from quant_core.day_trader import verify_pack
from quant_core.state import SafetyError

SOURCE = ROOT / 'vendor/day-trader'


def install(library=None):
    manifest = verify_pack()
    if library is not None:
        vendor = Path(library).expanduser().resolve() / 'vendor'
        vendor.mkdir(parents=True, exist_ok=True)
        destination = vendor / 'day-trader'
        if destination.is_symlink():
            raise SafetyError('Preserve existing runtime symlink')
        if destination.exists():
            present = {str(p.relative_to(destination)) for p in destination.rglob('*')
                       if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
            if present != set(manifest['files']) or any(
                    hashlib.sha256((destination / p).read_bytes()).hexdigest() != sha
                    for p, sha in manifest['files'].items()):
                raise SafetyError('Existing Quant bundle differs; preserve it before updating')
        else:
            with tempfile.TemporaryDirectory(prefix='.day-trader-', dir=vendor) as tmp:
                staged = Path(tmp) / 'day-trader'
                shutil.copytree(SOURCE, staged, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
                staged.rename(destination)
        for name in ('day-trader.lock.json', 'day-trader-qdt.patch'):
            shutil.copyfile(ROOT / 'vendor' / name, vendor / name)
    return {'scope':'quant_project', 'count':11, 'verified':True,
            'commit':manifest['commit'], 'qdt_patch':manifest['qdt_patch'],
            'runtime_library':str(library) if library else None, 'assistant_skills_installed':False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-lib', type=Path, help='Bundle alongside the deployed quant_core package')
    args = parser.parse_args()
    print(json.dumps(install(args.runtime_lib), indent=2))


if __name__ == '__main__':
    main()
