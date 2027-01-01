"""Die Referenz ist kein Befund über das gerade angeschlossene Gerät."""

from test_device_probe import probe


def test_touch_reference_is_specific_to_exact_device_and_version():
    for model, os in [('iPod1,1', '3.1.2'), ('iPod2,1', '3.1.3'), ('iPod1,1', '')]:
        assert 'referenz_pruefsumme' not in probe.classify_ios(model, os, 3)


def test_touch_reference_never_replaces_live_afc_result(monkeypatch):
    values = {'ProductType': 'iPod1,1', 'ProductVersion': '3.1.3'}
    monkeypatch.setattr(probe, 'run', lambda *a, **kw: {'rc': 0})
    monkeypatch.setattr(probe, '_ideviceinfo', lambda _, domain=None: {
        'werte': {'DBVersion': 4} if domain else values,
    })
    for result in [{'verfuegbar': False}, {'datenbank_kopf': {'datei': 'iTunesDB', 'gueltig': False}}]:
        monkeypatch.setattr(probe, 'probe_afc', lambda _: result.copy())
        device = probe.probe_ios_device('test', False, False)
        ref = device['einordnung']
        assert ref['syncweg'] == 'ios_legacy'
        assert ref['referenz_datenbank'] == 'iTunes_Control/iTunes/iTunesCDB'
        assert ref['referenz_pruefsumme'] == 'Hash58'
        assert 'Hash58' in ref['hinweis'] and 'kein Messwert' in ref['hinweis']
        assert 'pruefsumme' not in ref
        assert device['afc'] == result
        assert device['itunes_domain']['DBVersion'] == 4
