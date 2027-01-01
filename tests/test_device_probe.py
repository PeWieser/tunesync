"""Tests für die lesende Geräteprobe (tools/device_probe.py), ohne Hardware und ohne Qt."""

from __future__ import annotations

import importlib.util
import struct
from pathlib import Path

_PROBE_PATH = Path(__file__).resolve().parents[1] / "tools" / "device_probe.py"
_spec = importlib.util.spec_from_file_location("tunesync_device_probe", _PROBE_PATH)
probe = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(probe)


def _mhbd(header_len: int = 0xF4, scheme: int = 0, hash58: bool = False, hash72: bool = False) -> bytes:
    data = bytearray(header_len)
    data[0:4] = b"mhbd"
    struct.pack_into("<II", data, 4, header_len, header_len + 100)
    struct.pack_into("<I", data, 0x10, 0x30)
    struct.pack_into("<H", data, 0x30, scheme)
    if hash58:
        data[0x58:0x58 + 20] = b"\x01" * 20
    if hash72:
        data[0x72:0x72 + 46] = b"\x02" * 46
    return bytes(data)


def test_mhbd_header_detects_hash72_signature():
    head = probe.parse_mhbd_header(_mhbd(scheme=2, hash72=True))
    assert head["gueltig"] is True
    assert head["hashing_scheme"] == 2
    assert head["hash72_vorhanden"] is True
    assert head["hash58_vorhanden"] is False
    assert head["hashAB_vorhanden"] is False
    assert head["db_version"] == 0x30


def test_mhbd_header_ignores_fields_beyond_header_length():
    # Ein alter, kurzer Kopf (0x68 Byte) kann kein hash72-Feld enthalten,
    # auch wenn dahinter zufällig Daten stehen.
    data = bytearray(_mhbd(header_len=0x68))
    data += b"\x05" * 0x100
    head = probe.parse_mhbd_header(bytes(data))
    assert head["hash72_vorhanden"] is False


def test_mhbd_header_rejects_other_data():
    assert probe.parse_mhbd_header(b"not a database")["gueltig"] is False


def test_redact_removes_identifying_values_recursively():
    raw = {
        "ProductType": "iPod1,1",
        "SerialNumber": "ABC123",
        "DeviceName": "Moritz' iPod",
        "WiFiAddress": "00:11:22:33:44:55",
        "Nested": {"InternationalMobileEquipmentIdentity": "1234", "ProductVersion": "3.1.3"},
        "Blob": b"\x00\x01",
    }
    clean = probe.redact(raw)
    assert clean["ProductType"] == "iPod1,1"
    assert clean["SerialNumber"] == probe.REDACTED
    assert clean["DeviceName"] == probe.REDACTED
    assert clean["WiFiAddress"] == probe.REDACTED
    assert clean["Nested"]["InternationalMobileEquipmentIdentity"] == probe.REDACTED
    assert clean["Nested"]["ProductVersion"] == "3.1.3"
    assert clean["Blob"] == "<2 Bytes>"


def test_short_udid_never_exposes_full_identifier():
    assert probe.short_udid("0123456789abcdef0123456789abcdef01234567") == "01234567…"
    assert probe.short_udid("01234567") == probe.REDACTED
    assert probe.redact({'udid': 'private'})['udid'] == probe.REDACTED


def test_classify_ipod_touch_1g_on_iphone_os_3():
    for version in (None, 2, 3, 4, 5):
        result = probe.classify_ios("iPod1,1", "3.1.3", version)
        assert result["syncweg"] == "ios_legacy"
        assert "pruefsumme" not in result
        assert "hash72" not in result["hinweis"]


def test_classify_unknown_db_version_on_old_ios_stays_libgpod():
    assert probe.classify_ios("iPhone1,2", "3.1.3", None)["syncweg"] == "libgpod"


def test_classify_ios4_needs_hashab():
    assert probe.classify_ios("iPhone3,1", "4.3.5", 5)["syncweg"] == "libgpod_hashab"


def test_classify_iphone_6s_on_ios15_does_not_promise_native_sync():
    assert probe.classify_ios("iPhone8,1", "15.8.8", None)["syncweg"] == "app_dateifreigabe"


def test_classify_current_iphone_uses_rustunes():
    assert probe.classify_ios("iPhone17,2", "26.7.3", None)["syncweg"] == "rustunes"


def test_classify_unreadable_version():
    assert probe.classify_ios("", "", None)["syncweg"] == "unbekannt"


def test_parse_sysinfo_and_lenient_plist():
    info = probe.parse_sysinfo("ModelNumStr: MA446\nVisibleBuildID: 0x01118000\n\nkaputt")
    assert info == {"ModelNumStr": "MA446", "VisibleBuildID": "0x01118000"}
    raw = b"garbage\n<?xml version=\"1.0\"?><plist version=\"1.0\"><dict><key>DBVersion</key><integer>3</integer></dict></plist>"
    assert probe.load_plist_lenient(raw) == {"DBVersion": 3}
    assert probe.load_plist_lenient(b"no plist here") is None


def test_build_report_without_devices(monkeypatch, tmp_path):
    monkeypatch.setattr(probe, "list_ios_udids", lambda: ([], ""))
    monkeypatch.setattr(probe, "_candidate_mounts", lambda: [])
    out = tmp_path / "bericht.json"
    assert probe.main(["--output", str(out), "--no-rustunes"]) == 0
    text = out.read_text(encoding="utf-8")
    assert '"geraete": []' in text
    assert str(out) not in text


def test_classic_ipod_probe_reads_sysinfo_and_db(tmp_path):
    control = tmp_path / "iPod_Control"
    (control / "Device").mkdir(parents=True)
    (control / "iTunes").mkdir(parents=True)
    (control / "Device" / "SysInfo").write_text("ModelNumStr: xB029\nFirewireGuid: 0x000A27001234ABCD\n", encoding="utf-8")
    (control / "iTunes" / "iTunesDB").write_bytes(_mhbd(scheme=1, hash58=True))
    dev = probe.probe_classic_ipod(tmp_path)
    assert dev["sysinfo"]["ModelNumStr"] == "xB029"
    assert dev["sysinfo"]["FirewireGuid"] == probe.REDACTED
    assert dev["datenbank_kopf"]["hash58_vorhanden"] is True
    assert dev["itunessd_vorhanden"] is False
