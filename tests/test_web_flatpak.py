import importlib.util
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location('build_web_flatpak', Path(__file__).resolve().parents[1] / 'packaging/build_web_flatpak.py')
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)


def test_web_build_requires_both_local_assets(tmp_path):
    html = tmp_path / 'index.html'
    html.write_text('<script type="module" src="./app.js"></script><link rel="stylesheet" href="./app.css">')
    (tmp_path / 'app.js').write_text('test')
    with pytest.raises(ValueError):
        web.check_assets(tmp_path)
    (tmp_path / 'app.css').write_text('body{}')
    web.check_assets(tmp_path)
    html.write_text(html.read_text().replace('./app.js', 'https://example.org/app.js'))
    with pytest.raises(ValueError):
        web.check_assets(tmp_path)


def test_web_variant_preserves_original_manifest(tmp_path, monkeypatch):
    source = tmp_path / 'src'
    stage = tmp_path / 'stage'
    index = source / 'tunesync/ui/web/index.html'
    index.parent.mkdir(parents=True)
    index.write_text('<script src="./entry.js"></script><link rel="stylesheet" href="./style.css">')
    for name in ['entry.js', 'style.css']:
        (index.parent / name).write_text('test')
    manifest = web.APP_ID + '.json'
    for path in ['LICENSE', 'README.md', 'pyproject.toml', 'tools/device_probe.py', 'packaging/build_flatpak.sh', manifest]:
        (source/path).parent.mkdir(parents=True, exist_ok=True)
        (source/path).write_bytes((web.ROOT/path).read_bytes())
    (source/'flatpak').mkdir()
    before = (source/manifest).read_bytes()
    monkeypatch.setattr(web, 'ROOT', source)
    result = web.prepare(stage)
    assert 'BASEAPP_REMOVE_WEBENGINE' not in result['build-options']['env']
    assert before == (source/manifest).read_bytes()
    assert (stage/'tunesync/ui/web/entry.js').is_file()
    commands = next(m['build-commands'] for m in result['modules'] if isinstance(m,dict) and m['name']=='tunesync')
    assert any('python3 -m tunesync.ui.web_shell' in cmd for cmd in commands)
    assert not any('npm install' in cmd for cmd in commands)
