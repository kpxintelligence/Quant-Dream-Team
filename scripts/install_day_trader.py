#!/usr/bin/env python3
"""Install the pinned eleven-skill pack from this checkout, without a network.

Defaults to QDT's skill directory. Pass --dest ~/.codex/skills for Codex or
--dest ~/.claude/skills for Claude. Existing modified skills are never replaced.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'vendor/day-trader'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(destination, verify_only=False, upgrade_known=False):
    manifest = json.loads((ROOT / 'vendor/day-trader.lock.json').read_text())
    files = manifest['files']
    names = sorted({Path(p).parts[0] for p in files if p.endswith('/SKILL.md')})
    assert len(names) == 11, 'Expected eleven pinned skills'
    if digest(ROOT / 'vendor/day-trader-qdt.patch') != manifest['patch_sha256']:
        raise RuntimeError('QDT patch checksum mismatch')
    # Validate the entire source and every existing destination before any copy.
    for relative, sha in files.items():
        if digest(SOURCE / relative) != sha:
            raise RuntimeError('Source checksum mismatch: ' + relative)
    replace = set()
    for name in names:
        target = destination / name
        if target.is_symlink():
            raise RuntimeError('Preserve existing skill symlink: ' + name)
        if not target.exists():
            if verify_only:
                raise RuntimeError('Skill not installed: ' + name)
            continue
        expected = {p for p in files if p.startswith(name + '/')}
        present = {str(p.relative_to(destination)) for p in target.rglob('*')
                   if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
        if expected != present:
            raise RuntimeError('Existing skill differs; preserve and review it before updating: ' + name)
        if any(digest(destination / p) != files[p] for p in expected):
            known = all(digest(destination / p) in {files[p], manifest['upstream_files'][p]} for p in expected)
            if not upgrade_known or verify_only or not known:
                raise RuntimeError('Existing skill differs; preserve and review it before updating: ' + name)
            replace.add(name)
    if not verify_only:
        destination.mkdir(parents=True, exist_ok=True)
        for name in names:
            if (destination / name).exists() and name not in replace:
                continue
            with tempfile.TemporaryDirectory(prefix='.day-trader-', dir=destination) as temp:
                staged = Path(temp) / name
                shutil.copytree(SOURCE / name, staged, ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
                target = destination / name
                backup = None
                if name in replace:
                    backups = destination / '.day-trader-backups'
                    backups.mkdir(exist_ok=True)
                    backup = Path(tempfile.mkdtemp(prefix=name + '-',dir=backups)) / name
                    target.rename(backup)
                try:
                    staged.rename(target)
                except Exception:
                    if backup:
                        backup.rename(target)
                    raise
        shutil.copyfile(SOURCE / 'LICENSE', destination / 'day-trader-LICENSE.txt')
    return {'installed':names, 'count':len(names), 'commit':manifest['commit'], 'qdt_patch':manifest['qdt_patch'],
            'destination':str(destination), 'verified':True, 'starts_bots':False}


def main():
    default = Path(os.environ.get('QUANT_STATE_DIR', str(Path.home() / '.vibe-trading'))) / 'skills'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dest', type=Path, default=default)
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--upgrade-known',action='store_true',help='upgrade only checksum-matched upstream files; retain backups')
    args = parser.parse_args()
    print(json.dumps(install(args.dest.expanduser().resolve(), args.verify, args.upgrade_known), indent=2))


if __name__ == '__main__':
    main()
