"""Build and hash-check a curated portable source archive; optionally sync local plugins."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = (
    'plugin.json', '.codex-plugin/plugin.json', '.claude-plugin/plugin.json',
    'requirements.txt', 'README.md', 'CHANGELOG.md', 'VERSION', '.gitignore',
    'Start Fortnite Chroma.cmd', 'Setup Fortnite Chroma.cmd',
)
DIRECTORIES = ('runtime', 'tests', 'skills', 'tools', 'workshop', 'research/official-wrapper')
SOURCE_SUFFIXES = {'.py', '.ps1', '.md', '.json', '.html', '.cpp', '.h'}
EXCLUDED_NAMES = {'state.json', 'verification.json', 'package-verification.json', 'watchdog-state.json', 'autostart-pause.json'}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def source_files():
    files = [ROOT / name for name in ROOT_FILES]
    for directory in DIRECTORIES:
        files.extend(p for p in (ROOT / directory).rglob('*')
                     if p.is_file() and '__pycache__' not in p.parts
                     and p.name not in EXCLUDED_NAMES
                     and (p.suffix in SOURCE_SUFFIXES or p.name == 'LICENSE'))
    files = sorted(set(files))
    assert all(p.is_file() and p.is_relative_to(ROOT) for p in files)
    return files

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sync-local', action='store_true',
                        help='Also update existing local plugin copies; preserve their generated MCP paths.')
    args = parser.parse_args()
    version = (ROOT / 'VERSION').read_text().strip()
    files = source_files()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = ROOT / 'backups' / ('package-' + stamp)
    backup.mkdir(parents=True)
    hashes = {p.relative_to(ROOT).as_posix(): digest(p) for p in files}
    targets = []
    if args.sync_local:
        candidates = [
            ROOT.parent / 'plugin-package' / 'fortnite-chroma',
            Path.home() / '.codex/plugins/cache/razer-local/fortnite-chroma' / version,
            Path.home() / '.claude/plugins/cache/razer-local/fortnite-chroma' / version,
        ]
        for target in candidates:
            if not target.is_dir():
                continue
            targets.append(target)
            for source in files:
                relative = source.relative_to(ROOT)
                destination = target / relative
                if destination.is_file() and digest(destination) != hashes[relative.as_posix()]:
                    previous = backup / str(len(targets)) / relative
                    previous.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(destination, previous)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
                assert digest(destination) == hashes[relative.as_posix()]
    archive_path = ROOT.parent / ('fortnite-chroma-' + version + '.zip')
    if archive_path.exists():
        shutil.copy2(archive_path, backup / archive_path.name)
    temporary = archive_path.with_suffix('.zip.tmp')
    with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for source in files:
            archive.write(source, 'fortnite-chroma/' + source.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(temporary) as archive:
        assert len(archive.namelist()) == len(files)
        for relative, expected in hashes.items():
            assert hashlib.sha256(archive.read('fortnite-chroma/' + relative)).hexdigest() == expected
    temporary.replace(archive_path)
    receipt = {
        'timestamp': stamp, 'controller_version': version,
        'files': hashes, 'targets': [str(p) for p in targets],
        'archive': str(archive_path), 'archive_sha256': digest(archive_path),
        'backup': str(backup), 'verified': True, 'physical_verified': False,
        'excludes': ['state', 'logs', 'commands', 'captures', 'backups', 'venv', 'generated MCP paths'],
    }
    (ROOT / 'package-verification.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps({'verified': True, 'files': len(files), 'archive': str(archive_path),
                      'sha256': receipt['archive_sha256'], 'synced_targets': len(targets)}))

if __name__ == '__main__':
    main()
