"""Optionales WebEngine-Bundle aus einer separaten Build-Kopie erzeugen."""

import argparse
import json
import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_ID = 'io.github.PeWieser.TuneSync'


class References(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []

    def handle_starttag(self, tag, attrs):
        if tag == 'script' or (tag == 'link' and dict(attrs).get('rel') == 'stylesheet'):
            self.assets.append(dict(attrs).get('src' if tag == 'script' else 'href', ''))


def check_assets(web: Path):
    parser = References()
    parser.feed((web / 'index.html').read_text(encoding='utf-8'))
    if {Path(url).suffix for url in parser.assets} != {'.js', '.css'}:
        raise ValueError('Bitte die Weboberfläche zuerst mit pnpm build erstellen.')
    for url in parser.assets:
        target = web / url
        if url != './' + target.name or target.is_symlink() or not target.is_file() or not target.stat().st_size:
            raise ValueError(f'Web-Ressource fehlt oder ist nicht lokal: {url}')


def prepare(stage: Path):
    # Keine node_modules, Benutzerdaten, alten Build-Verzeichnisse oder .git-Objekte ins Bundle übernehmen.
    check_assets(ROOT / 'tunesync/ui/web')
    for path in ['LICENSE', 'README.md', 'pyproject.toml', 'tools/device_probe.py', 'packaging/build_flatpak.sh']:
        dest = stage / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / path, dest)
    for path in ['tunesync', 'flatpak']:
        shutil.copytree(ROOT / path, stage / path, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    name = APP_ID + '.json'
    manifest = json.loads((ROOT / name).read_text(encoding='utf-8'))
    manifest['build-options']['env'].pop('BASEAPP_REMOVE_WEBENGINE', None)
    module = next(m for m in manifest['modules'] if isinstance(m, dict) and m['name'] == 'tunesync')
    commands = module['build-commands']
    commands.insert(0, 'test -s tunesync/ui/web/index.html')
    commands.append('python3 -c "from PyQt6 import QtWebEngineWidgets, QtWebChannel; '
                    'from tunesync.ui.web_shell import WEB; assert (WEB / \'index.html\').is_file()"')
    commands.append("printf '%s\\n' '#!/bin/sh' 'exec python3 -m tunesync.ui.web_shell \"$@\"' > ${FLATPAK_DEST}/bin/tunesync")
    commands.append('chmod 755 ${FLATPAK_DEST}/bin/tunesync')
    (stage / name).write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return manifest


def main():
    parser = argparse.ArgumentParser(description='Experimentelle TuneSync-WebEngine-Variante bauen')
    parser.add_argument('--check', action='store_true', help='Nur Quellen und abgeleitetes Manifest prüfen')
    parser.add_argument('--output', default='TuneSync-Web.flatpak')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='tunesync-web-') as tmp:
        stage = Path(tmp)
        prepare(stage)
        if args.check:
            print('Web-Ressourcen und Manifest vorbereitet; kein Flatpak gebaut.')
            return
        subprocess.run(['./packaging/build_flatpak.sh', str(Path(args.output).resolve())], cwd=stage, check=True)


if __name__ == '__main__':
    main()
