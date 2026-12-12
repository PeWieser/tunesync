"""Automatisierte Tests für Mediathek, Podcast-Engine (Feed, Auto-Download, Aufbewahrungsregeln)
und Apple-Geräte-Synchronisierung (iPhone/iPad AFC & iPod-Profil) inkl. Headless-PyQt6-Test."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _qt_available() -> bool:
    """PyQt6 wird nur für UI-Tests benötigt; in nackten Containern fehlt sie oft."""
    try:
        from PyQt6.QtWidgets import QApplication  # noqa: F401
    except Exception:
        return False
    return True


requires_qt = pytest.mark.skipif(not _qt_available(), reason="PyQt6 bzw. Qt-Bibliotheken nicht verfügbar")


def _wait_for_device_scan(app, window, timeout: float = 5.0) -> None:
    """Pump Qt events until the asynchronous startup/device scan has delivered its result."""
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        worker = window._device_scan_worker
        if worker is None:
            return
        time.sleep(0.01)
    raise AssertionError("Timed out waiting for the asynchronous device scan")


def _mock_ifuse_mount(monkeypatch, device_root: Path) -> None:
    """Map the production ifuse mount call to a temporary local fixture for unit tests only."""
    from tunesync.core import apple_sync as apple_sync_module

    real_run_cmd = apple_sync_module._run_cmd
    real_has_cmd = apple_sync_module._has_cmd
    real_rmtree = apple_sync_module.shutil.rmtree

    def fake_has_cmd(name: str) -> bool:
        if name == "ifuse":
            return True
        if name in {"fusermount", "fusermount3"}:
            return False
        return real_has_cmd(name)

    def fake_run_cmd(cmd: list[str], timeout: int = 20) -> tuple[int, str, str]:
        if cmd and cmd[0] == "ifuse":
            if "--list-apps" in cmd:
                return 0, "CFBundleIdentifier,Path,DisplayName\norg.videolan.vlc-ios,,VLC for Mobile", ""
            if "--documents" in cmd:
                source = device_root / cmd[cmd.index("--documents") + 1]
            else:
                source = device_root
            source.mkdir(parents=True, exist_ok=True)
            mount = Path(cmd[-1])
            mount.rmdir()
            mount.symlink_to(source, target_is_directory=True)
            return 0, "", ""
        return real_run_cmd(cmd, timeout=timeout)

    def safe_rmtree(path, *args, **kwargs):
        candidate = Path(path)
        if candidate.is_symlink():
            candidate.unlink(missing_ok=True)
            return None
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(apple_sync_module, "_has_cmd", fake_has_cmd)
    monkeypatch.setattr(apple_sync_module, "_run_cmd", fake_run_cmd)
    monkeypatch.setattr(apple_sync_module.shutil, "rmtree", safe_rmtree)


def _disable_device_discovery(monkeypatch) -> None:
    """Prevent UI tests from scanning or auto-syncing any real hardware."""
    from tunesync.core.apple_sync import AppleDeviceManager

    monkeypatch.setattr(AppleDeviceManager, "_detect_ios_devices", lambda _self: [])
    monkeypatch.setattr(AppleDeviceManager, "_detect_classic_ipods", lambda _self: [])


from tunesync.core.apple_sync import AppleDevice, AppleDeviceManager
from tunesync.core.database import Database
from tunesync.core.library import MediaLibraryManager
from tunesync.core.podcasts import PodcastEngine


def test_device_detection_has_no_demo_fallback(tmp_path: Path, monkeypatch) -> None:
    manager = AppleDeviceManager(Database(tmp_path / "no-demo-device.db"))
    monkeypatch.setattr(manager, "_detect_ios_devices", lambda: [])
    monkeypatch.setattr(manager, "_detect_classic_ipods", lambda: [])
    assert manager.detect_devices() == []
    with pytest.raises(TypeError):
        manager.detect_devices(include_demo_if_empty=True)


def test_podcast_subscribe_autodownload_and_retention(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    pod_dir = tmp_path / "podcasts"
    engine = PodcastEngine(db, download_root=pod_dir)

    # Erzeuge 3 lokale Test-MP3-Episoden + RSS-Feed
    ep1 = tmp_path / "ep1.mp3"
    ep2 = tmp_path / "ep2.mp3"
    ep3 = tmp_path / "ep3.mp3"
    for p, content in [(ep1, b"ID3-EP1-DATA"), (ep2, b"ID3-EP2-DATA"), (ep3, b"ID3-EP3-DATA")]:
        p.write_bytes(content)

    rss_file = tmp_path / "feed.xml"
    rss_file.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
          <channel>
            <title>Linux &amp; Apple Talk</title>
            <itunes:author>Tech Studio</itunes:author>
            <description>Wöchentlicher Podcast rund um Linux und Apple.</description>
            <item>
              <guid>ep-3</guid>
              <title>Folge 3: Automatischer Sync</title>
              <pubDate>Wed, 09 Dec 2026 10:00:00 GMT</pubDate>
              <itunes:duration>42:15</itunes:duration>
              <enclosure url="{ep3}" length="12" type="audio/mpeg"/>
            </item>
            <item>
              <guid>ep-2</guid>
              <title>Folge 2: Podcast Regeln</title>
              <pubDate>Wed, 02 Dec 2026 10:00:00 GMT</pubDate>
              <itunes:duration>35:00</itunes:duration>
              <enclosure url="{ep2}" length="12" type="audio/mpeg"/>
            </item>
            <item>
              <guid>ep-1</guid>
              <title>Folge 1: Willkommen</title>
              <pubDate>Wed, 25 Nov 2026 10:00:00 GMT</pubDate>
              <itunes:duration>28:10</itunes:duration>
              <enclosure url="{ep1}" length="12" type="audio/mpeg"/>
            </item>
          </channel>
        </rss>
        """,
        encoding="utf-8",
    )

    info = engine.subscribe(str(rss_file), auto_download=True, keep_rule="unplayed", download_latest_count=2)
    assert info["total_episodes"] == 3
    assert info["downloaded_now"] == 2

    eps = db.list_episodes(podcast_id=info["podcast_id"])
    assert len(eps) == 3
    downloaded_before = [e for e in eps if e["downloaded"] == 1]
    assert len(downloaded_before) == 2

    # Folge 3 als gespielt markieren -> Aufbewahrungsregel 'unplayed' muss lokalen Download löschen!
    newest_ep = eps[0]
    db.mark_episode_played(int(newest_ep["id"]), True)
    removed_cnt = engine.apply_retention_policy(info["podcast_id"])
    assert removed_cnt == 1

    eps_after = db.list_episodes(podcast_id=info["podcast_id"], only_downloaded=True)
    assert len(eps_after) == 1
    assert eps_after[0]["guid"] == "ep-2"


def test_global_auto_download_preference_gates_subscribe_and_refresh(tmp_path: Path) -> None:
    db = Database(tmp_path / "global-auto-download.db")
    db.set_setting("podcast_global_auto_download", "0")
    engine = PodcastEngine(db, download_root=tmp_path / "podcasts")
    episode_a = tmp_path / "auto-a.mp3"
    episode_b = tmp_path / "auto-b.mp3"
    episode_a.write_bytes(b"episode-a")
    episode_b.write_bytes(b"episode-b")
    feed = tmp_path / "global-auto.xml"

    def write_feed(include_second: bool) -> None:
        second = (
            f"<item><guid>b</guid><title>Episode B</title><pubDate>Tue, 08 Dec 2026 10:00:00 GMT</pubDate>"
            f"<enclosure url='{episode_b}' length='9' type='audio/mpeg'/></item>"
            if include_second else ""
        )
        feed.write_text(
            f"<?xml version='1.0'?><rss version='2.0'><channel><title>Global Auto</title>"
            f"<item><guid>a</guid><title>Episode A</title><pubDate>Mon, 07 Dec 2026 10:00:00 GMT</pubDate>"
            f"<enclosure url='{episode_a}' length='9' type='audio/mpeg'/></item>{second}</channel></rss>",
            encoding="utf-8",
        )

    queued: list[int] = []
    write_feed(False)
    subscribed = engine.subscribe(
        str(feed),
        auto_download=True,
        download_latest_count=1,
        enqueue_downloads_cb=lambda ids: queued.extend(ids),
    )
    assert subscribed["queued_episode_ids"] == []
    assert queued == []
    assert db.list_episodes(podcast_id=subscribed["podcast_id"], only_downloaded=True) == []

    db.set_setting("podcast_global_auto_download", "1")
    write_feed(True)
    refreshed = engine.refresh_podcast(
        subscribed["podcast_id"], enqueue_downloads_cb=lambda ids: queued.extend(ids)
    )
    assert refreshed["new_episodes"] == 1
    assert refreshed["queued_episode_ids"] == queued
    assert len(queued) == 1


@requires_qt
def test_settings_dialog_saves_preferences_and_api_keys(tmp_path: Path) -> None:
    from tunesync.core.i18n import set_language
    from tunesync.ui.settings_dialog import SettingsDialog
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    set_language("de")
    db = Database(tmp_path / "settings-dialog.db")
    dialog = SettingsDialog(db)
    assert dialog.tabs.count() == 5
    assert "Medien" in dialog.auto_sync_chk.text()
    dialog.auto_sync_chk.setChecked(False)
    dialog.tray_chk.setChecked(False)
    dialog.volume_spin.setValue(42)
    dialog.skip_back_spin.setValue(9)
    dialog.skip_forward_spin.setValue(51)
    dialog.concurrent_spin.setValue(4)
    dialog.download_dir_edit.setText(str(tmp_path / "custom-podcasts"))
    dialog.podcast_interval_spin.setValue(25)
    dialog.global_auto_download_chk.setChecked(False)
    dialog.tmdb_edit.setText("tmdb-test-token")
    dialog.audiodb_edit.setText("audiodb-test-key")
    dialog.gbooks_edit.setText("books-test-key")
    dialog._save()

    assert db.get_setting("auto_sync_devices") == "0"
    assert db.get_setting("close_to_tray") == "0"
    assert db.get_setting("playback_volume") == "42"
    assert db.get_setting("skip_back_seconds") == "9"
    assert db.get_setting("skip_forward_seconds") == "51"
    assert db.get_setting("download_max_concurrent") == "4"
    assert db.get_setting("podcast_download_dir") == str(tmp_path / "custom-podcasts")
    assert db.get_setting("podcast_check_interval_min") == "25"
    assert db.get_setting("podcast_global_auto_download") == "0"
    assert db.get_setting("api_key_tmdb") == "tmdb-test-token"
    assert db.get_setting("api_key_audiodb") == "audiodb-test-key"
    assert db.get_setting("api_key_googlebooks") == "books-test-key"
    dialog.close()


@requires_qt
def test_main_window_applies_saved_settings_at_runtime(tmp_path: Path, monkeypatch) -> None:
    from PyQt6.QtWidgets import QApplication
    from tunesync.core.i18n import set_language
    from tunesync.ui import main_window as main_window_module

    app = QApplication.instance() or QApplication([])
    set_language("de")
    db = Database(tmp_path / "runtime-settings.db")
    db.set_setting("close_to_tray", "0")
    _disable_device_discovery(monkeypatch)
    window = main_window_module.TuneSyncMainWindow(db=db)
    _wait_for_device_scan(app, window)

    class _Signal:
        def connect(self, _callback) -> None:
            pass

    class _AcceptedSettings:
        def __init__(self, _db, parent=None) -> None:
            self.language_changed = _Signal()

        def exec(self) -> int:
            db.set_setting("playback_volume", "48")
            db.set_setting("skip_back_seconds", "8")
            db.set_setting("skip_forward_seconds", "44")
            db.set_setting("download_max_concurrent", "5")
            db.set_setting("podcast_check_interval_min", "17")
            db.set_setting("podcast_download_dir", str(tmp_path / "runtime-downloads"))
            return 1

    monkeypatch.setattr(main_window_module, "SettingsDialog", _AcceptedSettings)
    window.open_settings_dialog()

    assert window.download_mgr.max_concurrent == 5
    assert window._podcast_timer.interval() == 17 * 60 * 1000
    assert window.vol_slider.value() == 48
    assert window.player._volume == 48
    assert window.skip_back_btn.toolTip() == "8 s zurück"
    assert window.skip_fwd_btn.toolTip() == "44 s vor"
    assert window.podcast_engine.download_dir == tmp_path / "runtime-downloads"

    skipped: list[float] = []
    window.player.skip_relative = skipped.append
    window._skip_backward()
    window._skip_forward()
    assert skipped == [-8.0, 44.0]
    window._force_quit = True
    window.close()


def test_apple_device_sync_music_playlists_and_podcasts(tmp_path: Path, monkeypatch) -> None:
    db = Database(tmp_path / "sync.db")
    lib = MediaLibraryManager(db)
    pod_engine = PodcastEngine(db, download_root=tmp_path / "pod_dl")
    sync_mgr = AppleDeviceManager(db)

    # Musikdatei + Playlist anlegen
    song = tmp_path / "Sunrise.mp3"
    song.write_bytes(b"FAKE-MP3-AUDIO-BYTES")
    tid = lib.import_file(song)
    assert tid is not None
    pl_id = db.create_playlist("Favoriten")
    db.add_track_to_playlist(pl_id, tid)

    # Podcast mit 1 heruntergeladener Folge anlegen
    ep_audio = tmp_path / "pod_ep.mp3"
    ep_audio.write_bytes(b"PODCAST-AUDIO-CONTENT")
    rss = tmp_path / "pod.xml"
    rss.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><title>Daily Linux</title>
        <item><guid>g1</guid><title>Episode Eins</title>
        <pubDate>Wed, 09 Dec 2026 12:00:00 GMT</pubDate>
        <enclosure url="{ep_audio}" length="21" type="audio/mpeg"/></item>
        </channel></rss>""",
        encoding="utf-8",
    )
    sub = pod_engine.subscribe(str(rss), auto_download=True, keep_rule="all", download_latest_count=1)

    # Simuliertes iPhone synchronisieren
    afc_dir = tmp_path / "iphone_afc"
    _mock_ifuse_mount(monkeypatch, afc_dir)
    dev = AppleDevice(
        udid="TEST-IPHONE",
        name="Test iPhone",
        device_class="ios_modern",
        model_name="iPhone 16",
        product_version="18.2",
        paired=True,
    )
    db.get_or_create_device_profile(dev.udid, dev.name, dev.device_class)
    res = sync_mgr.sync_device(dev)
    assert res["status"] == "success"
    assert res["copied"] == 2  # 1 Song + 1 Podcast-Episode

    target_root = afc_dir / "org.videolan.vlc-ios" / "TuneSync"
    assert any(target_root.joinpath("Music").rglob("Sunrise.mp3"))
    assert any(target_root.joinpath("Podcasts").rglob("*Episode Eins*"))
    assert (target_root / "Playlists" / "Favoriten.m3u8").is_file()

    # Wenn die Podcast-Folge jetzt gehört wurde, muss der nächste Sync sie automatisch vom iPhone löschen!
    ep_row = db.list_episodes(podcast_id=sub["podcast_id"])[0]
    db.mark_episode_played(int(ep_row["id"]), True)
    res2 = sync_mgr.sync_device(dev)
    assert res2["removed"] == 1
    assert not any(target_root.joinpath("Podcasts").rglob("*Episode Eins*"))


@requires_qt
def test_gui_renders_offscreen(tmp_path: Path, monkeypatch) -> None:
    from PyQt6.QtWidgets import QApplication
    from tunesync.core import apple_sync as apple_sync_module
    from tunesync.ui.main_window import TuneSyncMainWindow

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "gui.db")
    monkeypatch.setattr(apple_sync_module.AppleDeviceManager, "_detect_ios_devices", lambda _self: [])
    monkeypatch.setattr(apple_sync_module.AppleDeviceManager, "_detect_classic_ipods", lambda _self: [])
    win = TuneSyncMainWindow(db=db)
    win.show()
    app.processEvents()
    _wait_for_device_scan(app, win)
    assert win.windowTitle().startswith("TuneSync")
    assert win._devices_by_udid == {}
    menu_texts = [
        action.text()
        for top_action in win.menuBar().actions()
        if top_action.menu() is not None
        for action in top_action.menu().actions()
    ]
    assert not any(text.strip().lower() == "demo" for text in menu_texts)

    # Cover-Grid Ansichten umschalten
    win.set_music_display_style("grid")
    app.processEvents()
    win.set_podcast_display_style("grid")
    app.processEvents()

    # MiniPlayer öffnen und zurückkehren
    win.enter_mini_player()
    app.processEvents()
    assert win.mini_player.isVisible()
    win.exit_mini_player()
    app.processEvents()
    assert win.isVisible()
    win.close()


@requires_qt
def test_battery_charging_and_global_last_10_podcast_sync(tmp_path: Path, monkeypatch) -> None:
    import time
    from PyQt6.QtWidgets import QApplication
    from tunesync.core.download_manager import BackgroundDownloadManager

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "v11.db")
    pod_engine = PodcastEngine(db, download_root=tmp_path / "pods")
    sync_mgr = AppleDeviceManager(db)

    # 1. Prüfe Akkustand- und Ladezustands-Formatierung
    dev_chg = AppleDevice(
        udid="TEST-BATT-1",
        name="Max iPhone",
        device_class="ios_modern",
        battery_percent=74,
        battery_charging=True,
        external_power_connected=True,
        mount_point=str(tmp_path / "afc"),
    )
    assert "74%+" == dev_chg.battery_status_label()
    assert "74%+" == dev_chg.battery_badge_short()

    dev_dis = AppleDevice(
        udid="TEST-BATT-2",
        name="iPad",
        device_class="ios_modern",
        battery_percent=18,
        battery_charging=False,
    )
    assert "18%" == dev_dis.battery_status_label()

    # 2. Erzeuge 14 Podcast-Episoden und lade sie über den BackgroundDownloadManager herunter
    items_xml = []
    for i in range(1, 15):
        mp3 = tmp_path / f"ep_{i:02d}.mp3"
        mp3.write_bytes(f"AUDIO-{i}".encode())
        items_xml.append(
            f"<item><guid>g-{i}</guid><title>Folge {i:02d}</title>"
            f"<pubDate>Wed, {i:02d} Dec 2026 10:00:00 GMT</pubDate>"
            f"<enclosure url='{mp3}' length='8' type='audio/mpeg'/></item>"
        )
    rss = tmp_path / "many.xml"
    rss.write_text(
        f"<?xml version='1.0'?><rss version='2.0'><channel><title>MegaCast</title>"
        + "".join(items_xml)
        + "</channel></rss>",
        encoding="utf-8",
    )
    sub = pod_engine.subscribe(str(rss), auto_download=False, download_latest_count=0)
    all_eps = db.list_episodes(podcast_id=sub["podcast_id"])
    assert len(all_eps) == 14

    dl_mgr = BackgroundDownloadManager(db, pod_engine, max_concurrent=2)
    dl_mgr.enqueue_many([int(e["id"]) for e in all_eps])

    deadline = time.time() + 10.0
    while dl_mgr.active_count > 0 and time.time() < deadline:
        app.processEvents()
        time.sleep(0.03)
    app.processEvents()

    dl_eps = db.list_episodes(podcast_id=sub["podcast_id"], only_downloaded=True)
    assert len(dl_eps) == 14

    # 3. Sync-Modus 'global_last_10' testen -> darf exakt die 10 neuesten Folgen synchronisieren!
    db.get_or_create_device_profile(dev_chg.udid, dev_chg.name, "ios_modern")
    db.save_device_profile(
        {
            "udid": dev_chg.udid,
            "target_ios_app": "org.videolan.vlc-ios",
            "auto_sync_on_connect": True,
            "sync_music": False,
            "sync_music_mode": "all",
            "selected_playlists": [],
            "sync_podcasts": True,
            "sync_podcasts_mode": "global_last_10",
            "selected_podcasts": [],
            "remove_played_podcasts_on_sync": True,
        }
    )
    plan = sync_mgr.build_sync_plan(dev_chg.udid)
    assert len(plan["episodes"]) == 10
    _mock_ifuse_mount(monkeypatch, tmp_path / "battery-afc")
    res = sync_mgr.sync_device(dev_chg)
    assert res["copied"] == 10


def test_paused_http_podcast_download_resumes_from_range(tmp_path: Path, monkeypatch) -> None:
    import threading
    import tunesync.core.podcasts as podcasts_module

    db = Database(tmp_path / "range-resume.db")
    podcast_id = db.upsert_podcast({"feed_url": "https://example.org/range.xml", "title": "Range Cast"})
    episode_id, _ = db.upsert_episode(
        podcast_id,
        {"guid": "range-episode", "title": "Range Episode", "audio_url": "https://example.org/audio.mp3"},
    )
    calls: list[dict] = []

    class FakeResponse:
        def __init__(self, status_code: int, headers: dict[str, str], chunks: list[bytes]):
            self.status_code = status_code
            self.headers = headers
            self.chunks = chunks

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def raise_for_status(self):
            pass

        def iter_content(self, chunk_size: int):
            assert chunk_size == 65536
            yield from self.chunks

    def fake_get(url: str, **kwargs):
        calls.append({"url": url, **kwargs})
        if kwargs.get("headers", {}).get("Range"):
            return FakeResponse(
                206,
                {"Content-Length": "5", "Content-Range": "bytes 5-9/10"},
                [b"world"],
            )
        return FakeResponse(200, {"Content-Length": "10"}, [b"hello", b"world"])

    monkeypatch.setattr(podcasts_module.requests, "get", fake_get)
    engine = PodcastEngine(db, download_root=tmp_path / "range-downloads")
    pause = threading.Event()

    def pause_after_first_chunk(done: int, _total: int) -> None:
        if done >= 5:
            pause.set()

    with pytest.raises(podcasts_module.DownloadPaused):
        engine.download_episode(
            episode_id,
            progress_cb=pause_after_first_chunk,
            should_pause=pause.is_set,
        )
    part_files = list((tmp_path / "range-downloads").rglob("*.part"))
    assert len(part_files) == 1
    assert part_files[0].read_bytes() == b"hello"
    assert not db.get_episode(episode_id)["downloaded"]

    final_path = engine.download_episode(episode_id)
    assert len(calls) == 2
    assert calls[1]["headers"]["Range"] == "bytes=5-"
    assert final_path.read_bytes() == b"helloworld"
    assert db.get_episode(episode_id)["downloaded"] == 1
    assert db.get_episode(episode_id)["file_size"] == 10


def test_cancelled_podcast_download_removes_partial_file(tmp_path: Path, monkeypatch) -> None:
    import tunesync.core.podcasts as podcasts_module

    db = Database(tmp_path / "cancel-download.db")
    podcast_id = db.upsert_podcast({"feed_url": "https://example.org/cancel.xml", "title": "Cancel Cast"})
    episode_id, _ = db.upsert_episode(
        podcast_id,
        {"guid": "cancel-me", "title": "Partial Episode", "audio_url": "https://example.org/partial.mp3"},
    )

    class FakeResponse:
        headers = {"Content-Length": "16"}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def raise_for_status(self):
            pass

        def iter_content(self, chunk_size):
            assert chunk_size == 65536
            yield b"partial-data"

    monkeypatch.setattr(podcasts_module.requests, "get", lambda *_args, **_kwargs: FakeResponse())
    engine = PodcastEngine(db, download_root=tmp_path / "partial-downloads")

    def cancel(_written: int, _total: int) -> None:
        raise InterruptedError("cancelled")

    with pytest.raises(InterruptedError):
        engine.download_episode(episode_id, progress_cb=cancel)
    assert list((tmp_path / "partial-downloads").rglob("*.part")) == []
    assert db.get_episode(episode_id)["downloaded"] == 0


def test_device_profile_selection_migration_and_empty_selected_sync(tmp_path: Path) -> None:
    import json
    import sqlite3

    db_path = tmp_path / "selection-migration.db"
    db = Database(db_path)
    legacy_selected = db.get_or_create_device_profile("legacy-selected", "Legacy Selected", "ios_modern")
    legacy_all = db.get_or_create_device_profile("legacy-all", "Legacy All", "ios_modern")
    db.save_device_profile({"udid": legacy_selected["udid"], "selected_podcasts": [17]})
    db.save_device_profile({"udid": legacy_all["udid"], "selected_podcasts": []})

    # Simuliere ein älteres Schema ohne das explizite Auswahlfeld.
    with sqlite3.connect(db_path) as conn:
        conn.execute("ALTER TABLE device_profiles DROP COLUMN podcast_selection_mode")

    db = Database(db_path)
    selected_profile = db.get_or_create_device_profile("legacy-selected", "Legacy Selected", "ios_modern")
    all_profile = db.get_or_create_device_profile("legacy-all", "Legacy All", "ios_modern")
    assert selected_profile["podcast_selection_mode"] == "selected"
    assert json.loads(selected_profile["selected_podcasts_json"]) == [17]
    assert all_profile["podcast_selection_mode"] == "all"

    podcast_id = db.upsert_podcast({"feed_url": "https://example.org/selection.xml", "title": "Selection Cast"})
    episode_id, _ = db.upsert_episode(
        podcast_id,
        {"guid": "one", "title": "Episode One", "audio_url": "https://example.org/one.mp3", "pub_timestamp": 10},
    )
    db.mark_episode_downloaded(episode_id, str(tmp_path / "one.mp3"), 128)
    db.get_or_create_device_profile("empty-selection", "Empty Selection", "ios_modern")
    base_profile = {
        "udid": "empty-selection",
        "sync_music": False,
        "sync_videos": False,
        "sync_audiobooks": False,
        "sync_podcasts": True,
        "sync_podcasts_mode": "all_downloaded",
        "remove_played_podcasts_on_sync": False,
    }
    manager = AppleDeviceManager(db)

    db.save_device_profile({**base_profile, "podcast_selection_mode": "selected", "selected_podcasts": []})
    assert manager.build_sync_plan("empty-selection")["episodes"] == []
    db.save_device_profile(
        {**base_profile, "sync_podcasts_mode": "global_last_10", "podcast_selection_mode": "selected", "selected_podcasts": []}
    )
    assert manager.build_sync_plan("empty-selection")["episodes"] == []

    db.save_device_profile({**base_profile, "podcast_selection_mode": "selected", "selected_podcasts": [podcast_id]})
    assert len(manager.build_sync_plan("empty-selection")["episodes"]) == 1

    db.save_device_profile({**base_profile, "podcast_selection_mode": "all", "selected_podcasts": []})
    assert len(manager.build_sync_plan("empty-selection")["episodes"]) == 1


def test_first_generation_ipod_touch_is_detected_as_legacy_and_sync_fails_closed(tmp_path: Path, monkeypatch) -> None:
    from tunesync.core import apple_sync as apple_sync_module

    db = Database(tmp_path / "legacy-touch.db")
    manager = AppleDeviceManager(db)
    monkeypatch.setattr(
        apple_sync_module,
        "_has_cmd",
        lambda name: name in {"idevice_id", "ideviceinfo"},
    )

    def fake_run_cmd(cmd: list[str], timeout: int = 20) -> tuple[int, str, str]:
        if cmd[0] == "idevice_id":
            return 0, "LEGACY-TOUCH-UDID", ""
        if cmd[0] == "idevicepair":
            return 0, "SUCCESS", ""
        if cmd[0] == "ideviceinfo" and "com.apple.disk_usage" in cmd:
            return 0, "TotalDataCapacity: 8589934592\nTotalDataAvailable: 3221225472", ""
        if cmd[0] == "ideviceinfo" and "com.apple.mobile.battery" in cmd:
            return 1, "", "not available"
        if cmd[0] == "ideviceinfo":
            return 0, "DeviceName: My old iPod\nProductType: iPod1,1\nProductVersion: 3.1.3", ""
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(apple_sync_module, "_run_cmd", fake_run_cmd)
    monkeypatch.setattr(
        manager,
        "list_ios_sharing_apps",
        lambda _udid: pytest.fail("Legacy iPod touch must not probe modern app sharing"),
    )
    devices = manager._detect_ios_devices()
    assert len(devices) == 1
    legacy = devices[0]
    assert legacy.device_class == "ios_legacy"
    assert legacy.model_name == "iPod1,1"
    assert legacy.storage_available_known is True
    assert legacy.total_bytes == 8589934592
    assert legacy.free_bytes == 3221225472

    device_mount = tmp_path / "legacy-device"
    device_mount.mkdir()
    sentinel = device_mount / "keep-me.txt"
    sentinel.write_text("unchanged", encoding="utf-8")
    with pytest.raises(RuntimeError, match="iPod touch"):
        manager.sync_device(legacy)
    assert sentinel.read_text(encoding="utf-8") == "unchanged"
    assert db.list_sync_logs(legacy.udid)[0]["status"] == "error"

    unidentified = AppleDevice(
        udid="UNIDENTIFIED-IOS",
        name="Unidentified device",
        device_class="ios_unknown",
        paired=True,
    )
    with pytest.raises(RuntimeError):
        manager.sync_device(unidentified)
    assert db.list_sync_logs(unidentified.udid)[0]["status"] == "error"


def test_ios_backup2_guards_legacy_versions_and_mocks_supported_path(tmp_path: Path, monkeypatch) -> None:
    from tunesync.core import apple_sync as apple_sync_module

    db = Database(tmp_path / "backup2-compatibility.db")
    manager = AppleDeviceManager(db)
    commands: list[list[str]] = []

    def fake_run_cmd(cmd: list[str], timeout: int = 20) -> tuple[int, str, str]:
        commands.append(cmd)
        return 0, "mocked success", ""

    monkeypatch.setattr(apple_sync_module, "_run_cmd", fake_run_cmd)
    legacy = AppleDevice(
        udid="LEGACY-TOUCH-UDID",
        name="iPod touch 1G",
        device_class="ios_legacy",
        model_name="iPod1,1",
        product_version="3.1.3",
        paired=True,
    )
    legacy_backup = tmp_path / "legacy-backup"
    ok, message = manager.create_ios_backup(legacy, legacy_backup)
    assert not ok and "1. Generation" in message
    assert not legacy_backup.exists()
    legacy_restore = tmp_path / "legacy-restore"
    legacy_restore.mkdir()
    ok, message = manager.restore_ios_backup(legacy, legacy_restore)
    assert not ok and "1. Generation" in message
    assert commands == []

    unsupported_devices = [
        AppleDevice("IOS3", "Old iOS", "ios_modern", product_version="3.1.3", paired=True),
        AppleDevice("UNKNOWN", "Unknown", "ios_unknown", paired=True),
        AppleDevice("NO-VERSION", "No version", "ios_modern", paired=True),
        AppleDevice("UNPAIRED", "Unpaired", "ios_modern", product_version="4.0", paired=False),
        AppleDevice("CLASSIC", "Classic iPod", "ipod_classic", product_version="iPod OS", paired=True),
    ]
    for index, device in enumerate(unsupported_devices):
        assert manager.ios_backup2_block_reason(device)
        blocked_target = tmp_path / f"blocked-{index}"
        ok, _ = manager.create_ios_backup(device, blocked_target)
        assert not ok
        assert not blocked_target.exists()
    assert commands == []

    compatible = AppleDevice(
        "IOS4-TEST", "iOS 4 test device", "ios_modern", product_version="4.0", paired=True
    )
    assert manager.ios_backup2_block_reason(compatible) is None
    ok, message = manager.restore_ios_backup(compatible, tmp_path / "missing-backup")
    assert not ok and "Backup-Ordner nicht gefunden" in message
    assert commands == []

    ok, message = manager.create_ios_backup(compatible, tmp_path / "ios4-backup")
    assert ok and message == "mocked success"
    restore_source = tmp_path / "ios4-restore-source"
    restore_source.mkdir()
    ok, message = manager.restore_ios_backup(compatible, restore_source)
    assert ok and message == "mocked success"
    assert len(commands) == 2
    assert commands[0][0] == commands[1][0] == "idevicebackup2"
    assert commands[0][3:5] == ["backup", "--full"]
    assert commands[1][3:5] == ["restore", "--system"]

    def failed_run_cmd(cmd: list[str], timeout: int = 20) -> tuple[int, str, str]:
        return (124 if "restore" in cmd else 17), "", "mocked invalid backup or timeout"

    monkeypatch.setattr(apple_sync_module, "_run_cmd", failed_run_cmd)
    ok, message = manager.create_ios_backup(compatible, tmp_path / "failed-backup")
    assert not ok and message == "mocked invalid backup or timeout"
    ok, message = manager.restore_ios_backup(compatible, restore_source)
    assert not ok and message == "mocked invalid backup or timeout"


def test_dcim_import_is_gated_and_uses_ifuse_mount_only(tmp_path: Path, monkeypatch) -> None:
    manager = AppleDeviceManager(Database(tmp_path / "dcim-guards.db"))
    unpaired = AppleDevice(
        "TEST-UNPAIRED-DCIM",
        "Unpaired iPhone",
        "ios_modern",
        product_version="18.2",
        paired=False,
    )
    blocked_target = tmp_path / "blocked-dcim"
    ok, count, message = manager.import_dcim_photos(unpaired, blocked_target)
    assert not ok and count == 0
    assert "gesperrt" in message
    assert not blocked_target.exists()

    device_root = tmp_path / "real-device-mount-fixture"
    camera_dir = device_root / "DCIM" / "100APPLE"
    camera_dir.mkdir(parents=True)
    fixture_photo = camera_dir / "IMG_0042.JPG"
    fixture_photo.write_bytes(b"unit-test-jpeg-fixture")
    _mock_ifuse_mount(monkeypatch, device_root)

    paired = AppleDevice(
        "TEST-PAIRED-DCIM",
        "Paired iPhone",
        "ios_modern",
        product_version="18.2",
        paired=True,
    )
    destination = tmp_path / "imported-photos"
    ok, count, message = manager.import_dcim_photos(paired, destination)
    assert ok and count == 1
    assert (destination / fixture_photo.name).read_bytes() == fixture_photo.read_bytes()
    assert "1 Fotos/Videos" in message


def test_podcast_station_crud_filters_unplayed_and_limits(tmp_path: Path) -> None:
    db = Database(tmp_path / "stations.db")
    show_a = db.upsert_podcast({"feed_url": "https://example.org/a.xml", "title": "Show A"})
    show_b = db.upsert_podcast({"feed_url": "https://example.org/b.xml", "title": "Show B"})
    episodes = []
    for podcast_id, guid, title, published in (
        (show_a, "a1", "A old", 10),
        (show_a, "a2", "A played", 20),
        (show_a, "a3", "A newest", 30),
        (show_b, "b1", "B newest", 40),
    ):
        episode_id, _ = db.upsert_episode(
            podcast_id,
            {
                "guid": guid,
                "title": title,
                "audio_url": f"https://example.org/{guid}.mp3",
                "pub_timestamp": published,
            },
        )
        episodes.append(episode_id)
    db.mark_episode_played(episodes[1], True)

    station_id = db.create_podcast_station(
        "News Mix", [show_a, show_b, show_a], only_unplayed=True, max_episodes=2
    )
    station = db.get_podcast_station(station_id)
    assert station["podcast_ids"] == [show_a, show_b]
    visible = db.list_station_episodes(station_id)
    assert [episode["title"] for episode in visible] == ["B newest", "A newest"]
    assert db.list_station_episodes(station_id, search="A newest")[0]["title"] == "A newest"

    db.update_podcast_station(station_id, "Show A only", [show_a], only_unplayed=False, max_episodes=1)
    assert [episode["title"] for episode in db.list_station_episodes(station_id)] == ["A newest"]
    db.delete_podcast_station(station_id)
    assert db.list_station_episodes(station_id) == []
    assert db.get_podcast_station(station_id) is None


def test_storage_aggregates_and_latest_episode_lookup(tmp_path: Path) -> None:
    db = Database(tmp_path / "aggregate.db")
    for kind, name, size in (("music", "song", 101), ("video", "movie", 202), ("audiobook", "book", 303)):
        db.upsert_track({"file_path": str(tmp_path / f"{name}.media"), "title": name, "media_kind": kind, "file_size": size})

    p1 = db.upsert_podcast({"feed_url": "https://example.org/first.xml", "title": "First"})
    p2 = db.upsert_podcast({"feed_url": "https://example.org/second.xml", "title": "Second"})
    ep_old, _ = db.upsert_episode(p1, {"guid": "old", "title": "Old", "audio_url": "https://example.org/old.mp3", "pub_timestamp": 1, "file_size": 17})
    ep_new, _ = db.upsert_episode(p1, {"guid": "new", "title": "New", "audio_url": "https://example.org/new.mp3", "pub_timestamp": 2, "file_size": 19})
    ep_played, _ = db.upsert_episode(p2, {"guid": "played", "title": "Played", "audio_url": "https://example.org/played.mp3", "pub_timestamp": 3, "played": 1, "file_size": 23})
    db.mark_episode_played(ep_new, True)

    totals = db.get_library_storage_totals()
    assert totals == {"music": 101, "video": 202, "audiobook": 303, "podcasts": 59}
    with db._connect() as conn:
        plan = conn.execute(
            "EXPLAIN QUERY PLAN SELECT t.* FROM tracks t WHERE t.media_kind = ? "
            "ORDER BY t.artist COLLATE NOCASE, t.album COLLATE NOCASE, t.track_number ASC, t.title COLLATE NOCASE",
            ("music",),
        ).fetchall()
    assert not any("USE TEMP B-TREE FOR ORDER BY" in row["detail"] for row in plan)
    latest = db.list_latest_episodes_by_podcast()
    assert latest[p1]["title"] == "New"
    assert latest[p2]["title"] == "Played"
    latest_unplayed = db.list_latest_episodes_by_podcast(only_unplayed=True)
    assert latest_unplayed[p1]["title"] == "Old"
    assert p2 not in latest_unplayed


def test_smart_playlist_sidebar_uses_one_track_snapshot(tmp_path: Path, monkeypatch) -> None:
    db = Database(tmp_path / "smart-snapshot.db")
    for index, genre in enumerate(("Jazz", "Rock", "Jazz")):
        db.upsert_track({"file_path": str(tmp_path / f"track-{index}.mp3"), "title": f"Track {index}", "genre": genre})
    db.create_smart_playlist("Jazz", {"rules": [{"field": "genre", "op": "is", "value": "Jazz"}]})
    db.create_smart_playlist("Rock", {"rules": [{"field": "genre", "op": "is", "value": "Rock"}]})

    original_list_tracks = db.list_tracks
    calls = 0

    def counted_list_tracks(*args, **kwargs):
        nonlocal calls
        calls += 1
        return original_list_tracks(*args, **kwargs)

    monkeypatch.setattr(db, "list_tracks", counted_list_tracks)
    playlists = db.list_playlists()
    assert calls == 1
    assert {item["name"]: item["track_count"] for item in playlists} == {"Jazz": 2, "Rock": 1}


@requires_qt
def test_device_panel_persists_empty_selected_podcast_mode(tmp_path: Path, monkeypatch) -> None:
    import json
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
    from tunesync.core.i18n import set_language
    from tunesync.ui.device_panel import DeviceSummaryPanel

    app = QApplication.instance() or QApplication([])
    set_language("de")
    db = Database(tmp_path / "device-selection-ui.db")
    db.upsert_podcast({"feed_url": "https://example.org/ui-selection.xml", "title": "UI Cast"})
    panel = DeviceSummaryPanel(db, AppleDeviceManager(db))
    device = AppleDevice(
        udid="TEST-EMPTY-SELECTION",
        name="Test iPhone",
        device_class="ios_modern",
        product_version="18.2",
        paired=True,
    )
    panel.load_device(device)

    assert panel.bak_create_btn.isEnabled()
    assert panel.bak_restore_btn.isEnabled()
    assert "Sync-Sperrdatei" in panel.backup_access_note_lbl.text()
    assert "Kein Backup oder Restore" in panel.sync_now_btn.toolTip()
    assert "Medien" in panel.auto_sync_chk.text()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_args, **_kwargs: str(tmp_path / "backup-target"))
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.No,
    )
    monkeypatch.setattr(
        panel.sync_mgr,
        "create_ios_backup",
        lambda *_args, **_kwargs: pytest.fail("Backup must not start after the user declines the warning"),
    )
    panel._run_backup()
    assert panel.capacity_lbl.text() == "Nicht gemeldet"
    assert panel.segmented_bar._segments[0][0] == "Speicherbelegung unbekannt"
    assert panel.all_podcasts_chk.isChecked()
    assert panel.podcasts_list.count() == 1

    capacity_only = AppleDevice(
        udid="TEST-CAPACITY-ONLY",
        name="Capacity-only iPhone",
        device_class="ios_modern",
        total_bytes=8 * 1024**3,
        free_bytes=0,
        storage_available_known=False,
    )
    panel.load_device(capacity_only)
    assert panel.capacity_lbl.text() == "8 GB"
    assert panel.segmented_bar._segments[0][0] == "Freier Speicher nicht gemeldet"
    assert not panel.bak_create_btn.isEnabled()
    assert not panel.bak_restore_btn.isEnabled()
    assert panel.backup_access_note_lbl.isHidden()
    assert "Version" in panel.bak_create_btn.toolTip()
    legacy = AppleDevice(
        udid="LEGACY-TOUCH-UI",
        name="Old iPod touch",
        device_class="ios_legacy",
        model_name="iPod1,1",
        product_version="3.1.3",
    )
    panel.load_device(legacy)
    assert not panel.sync_now_btn.isEnabled()
    assert not panel.pair_btn.isEnabled()
    assert not panel.bak_create_btn.isEnabled()
    assert not panel.bak_restore_btn.isEnabled()
    assert not panel.dcim_import_btn.isEnabled()
    assert "Sicherung/Wiederherstellung für den iPod touch" in panel.latest_backup_lbl.text()
    assert "keine Kamera" in panel.dcim_import_btn.toolTip()
    assert panel.sync_status_lbl.text() == "Schreib-Sync gesperrt (nicht geprüft)"
    assert "nicht validiert" in panel.sync_status_lbl.toolTip().lower()
    unknown = AppleDevice(
        udid="UNKNOWN-IOS-UI",
        name="Unknown iOS device",
        device_class="ios_unknown",
        paired=False,
    )
    panel.load_device(unknown)
    assert panel.pair_btn.isEnabled()
    assert not panel.sync_now_btn.isEnabled()
    assert panel.sync_status_lbl.text() == "Sync deaktiviert"
    panel.load_device(device)
    assert panel.podcasts_list.item(0).checkState() == Qt.CheckState.Checked

    panel.all_podcasts_chk.setChecked(False)
    panel.podcasts_list.item(0).setCheckState(Qt.CheckState.Unchecked)
    saved = db.get_or_create_device_profile(device.udid, device.name, device.device_class)
    assert saved["podcast_selection_mode"] == "selected"
    assert json.loads(saved["selected_podcasts_json"]) == []
    assert AppleDeviceManager(db).build_sync_plan(device.udid)["episodes"] == []
    panel.close()


@requires_qt
def test_library_import_worker_updates_the_library(tmp_path: Path, monkeypatch) -> None:
    import time
    from PyQt6.QtWidgets import QApplication
    from tunesync.ui.main_window import TuneSyncMainWindow

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "async-import.db")
    _disable_device_discovery(monkeypatch)
    window = TuneSyncMainWindow(db=db)
    _wait_for_device_scan(app, window)
    media = tmp_path / "async-import.mp3"
    media.write_bytes(b"not-a-valid-mp3-but-readable-as-a-file")

    window._start_library_import([str(media)])
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and window._library_import_worker is not None:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()

    tracks = db.list_tracks()
    assert len(tracks) == 1
    assert tracks[0]["file_path"] == str(media.resolve())
    assert "1" in window.status_lbl.text()
    window.close()


@requires_qt
def test_close_to_tray_preference_controls_window_close(tmp_path: Path, monkeypatch) -> None:
    from PyQt6.QtWidgets import QApplication
    from tunesync.ui.main_window import TuneSyncMainWindow

    class _FakeTray:
        def __init__(self) -> None:
            self.hidden = False

        def hide(self) -> None:
            self.hidden = True

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "tray-preference.db")
    db.set_setting("close_to_tray", "1")
    _disable_device_discovery(monkeypatch)
    window = TuneSyncMainWindow(db=db)
    _wait_for_device_scan(app, window)
    tray = _FakeTray()
    window.tray_icon = tray
    window.show()
    window.close()
    assert not window.isVisible()
    assert not tray.hidden  # Hidden to tray, not fully quit.

    db.set_setting("close_to_tray", "0")
    window._force_quit = True
    window.close()
    assert tray.hidden


@requires_qt
def test_quit_cancels_queued_downloads_after_confirmation(tmp_path: Path, monkeypatch) -> None:
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from tunesync.core.download_manager import DownloadJob
    from tunesync.ui import main_window as main_window_module

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "quit-downloads.db")
    db.set_setting("close_to_tray", "0")
    _disable_device_discovery(monkeypatch)
    window = main_window_module.TuneSyncMainWindow(db=db)
    _wait_for_device_scan(app, window)
    job = DownloadJob(21, "Queued", "Show", 5, "queued")
    window.download_mgr._jobs[job.episode_id] = job
    window.download_mgr._queue.append(job.episode_id)
    monkeypatch.setattr(
        main_window_module.QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )

    window.show()
    window.close()
    app.processEvents()
    assert job.status == "cancelled"
    assert window._quit_after_downloads
    assert not window.isVisible()


@requires_qt
def test_global_auto_sync_setting_gates_device_connect_sync(tmp_path: Path, monkeypatch) -> None:
    from PyQt6.QtWidgets import QApplication
    from tunesync.core.i18n import set_language
    from tunesync.ui.main_window import TuneSyncMainWindow

    app = QApplication.instance() or QApplication([])
    set_language("de")
    db = Database(tmp_path / "global-auto-sync.db")
    db.set_setting("auto_sync_devices", "0")
    db.set_setting("close_to_tray", "0")
    _disable_device_discovery(monkeypatch)
    window = TuneSyncMainWindow(db=db)
    _wait_for_device_scan(app, window)
    device = AppleDevice(
        udid="TEST-AUTO-SYNC-GATE",
        name="Sync Gate iPhone",
        device_class="ios_modern",
        paired=True,
    )
    db.get_or_create_device_profile(device.udid, device.name, device.device_class)
    loaded: list[str] = []
    triggered: list[str] = []
    monkeypatch.setattr(window.device_page, "load_device", lambda dev: loaded.append(dev.udid))
    monkeypatch.setattr(window.device_page, "trigger_sync", lambda: triggered.append("sync"))

    window._on_devices_detected([device], initial=False)
    assert loaded == []
    assert triggered == []

    db.set_setting("auto_sync_devices", "1")
    window._on_devices_detected([], initial=False)
    window._on_devices_detected([device], initial=False)
    assert loaded == [device.udid]
    assert triggered == ["sync"]

    unidentified = AppleDevice(
        udid="AUTO-SYNC-UNKNOWN",
        name="Unknown iOS device",
        device_class="ios_unknown",
        paired=True,
    )
    window._on_devices_detected([], initial=False)
    window._on_devices_detected([unidentified], initial=False)
    assert loaded == [device.udid]
    assert triggered == ["sync"]
    window._force_quit = True
    window.close()


@requires_qt
def test_downloads_activity_view_is_localized_and_can_retry(tmp_path: Path, monkeypatch) -> None:
    from PyQt6.QtWidgets import QApplication, QPushButton
    from tunesync.core.download_manager import BackgroundDownloadManager, DownloadJob
    from tunesync.core.i18n import set_language
    from tunesync.core.podcasts import PodcastEngine
    from tunesync.ui.downloads_dialog import DownloadsActivityDialog

    app = QApplication.instance() or QApplication([])
    set_language("de")
    db = Database(tmp_path / "downloads-view.db")
    manager = BackgroundDownloadManager(db, PodcastEngine(db, download_root=tmp_path / "downloads"))
    jobs = [
        DownloadJob(1, "Folge gerade geladen", "Audio Nord", 10, "downloading", 32, 100),
        DownloadJob(2, "Wartende Folge", "Audio Süd", 11, "queued"),
        DownloadJob(3, "Fertige Folge", "Audio West", 12, "finished", 100, 100),
        DownloadJob(4, "Fehlgeschlagene Folge", "Audio Ost", 13, "failed", error="HTTP 503"),
        DownloadJob(5, "Abgebrochene Folge", "Audio Mitte", 14, "cancelled"),
    ]
    manager._jobs = {job.episode_id: job for job in jobs}
    dialog = DownloadsActivityDialog(manager)

    assert dialog.table.rowCount() == 5
    assert dialog.table.horizontalHeaderItem(2).text() == "Status"
    assert dialog.table.item(0, 2).text() == "Lädt"
    assert dialog.table.item(3, 2).toolTip().endswith("HTTP 503")
    assert dialog.table.horizontalHeaderItem(5).text() == "Rate · Restzeit"
    actions = dialog.table.cellWidget(3, 6)
    assert actions is not None
    retry_button = actions.findChild(QPushButton)
    assert isinstance(retry_button, QPushButton)
    retried: list[int] = []
    monkeypatch.setattr(manager, "enqueue", lambda episode_id: retried.append(episode_id) or True)
    retry_button.click()
    assert retried == [4]

    set_language("en")
    dialog.retranslate_ui()
    assert dialog.table.horizontalHeaderItem(2).text() == "Status"
    assert dialog.table.item(0, 2).text() == "Downloading"
    dialog.close()
    set_language("de")


def test_v12_smart_playlists_and_tag_editor_id3_roundtrip(tmp_path: Path) -> None:
    db = Database(tmp_path / "v12_smart.db")
    lib = MediaLibraryManager(db, artwork_dir=tmp_path / "art")

    # 3 MP3-Dateien erzeugen, per Strg+I-Logik (update_track_and_tags) echte ID3v2-Tags + Lyrics schreiben
    s1 = tmp_path / "rock_hit.mp3"
    s2 = tmp_path / "jazz_smooth.mp3"
    s3 = tmp_path / "rock_classic.mp3"
    for p in (s1, s2, s3):
        p.write_bytes(b"\xff\xfb\x90\x64" + b"\x00" * 512)

    t1 = lib.import_file(s1)
    t2 = lib.import_file(s2)
    t3 = lib.import_file(s3)
    assert t1 and t2 and t3

    ok1, _ = lib.update_track_and_tags(
        t1,
        {
            "title": "Thunder Road",
            "artist": "The E-Street",
            "album": "Born To Run",
            "genre": "Rock",
            "year": 1975,
            "rating": 5,
            "lyrics": "The screen door slams...",
            "comment": "Remastered",
        },
    )
    assert ok1
    lib.update_track_and_tags(
        t2,
        {"title": "Blue in Green", "artist": "Miles Davis", "album": "Kind of Blue", "genre": "Jazz", "year": 1959, "rating": 5},
    )
    lib.update_track_and_tags(
        t3,
        {"title": "Garage Demo", "artist": "Indie Kids", "album": "EP", "genre": "Rock", "year": 2022, "rating": 2},
    )

    # Prüfe Mutagen-Roundtrip direkt aus Datei
    from tunesync.core.library import extract_media_metadata

    reread = extract_media_metadata(s1)
    assert reread["title"] == "Thunder Road"
    assert reread["artist"] == "The E-Street"
    assert reread["genre"] == "Rock"
    assert reread["year"] == 1975
    assert "screen door" in reread["lyrics"]

    # Smart Playlist: Genre enthält 'Rock' UND Wertung >= 4
    smart_id = db.create_smart_playlist(
        "Rock Favoriten 4+",
        {
            "match": "all",
            "rules": [
                {"field": "genre", "op": "contains", "value": "Rock"},
                {"field": "rating", "op": "gte", "value": "4"},
            ],
            "limit": 10,
            "sort_by": "highest_rated",
        },
    )
    matched = db.list_tracks(playlist_id=smart_id)
    assert len(matched) == 1
    assert matched[0]["title"] == "Thunder Road"

    pls = {p["id"]: p for p in db.list_playlists()}
    assert pls[smart_id]["track_count"] == 1


def test_v12_two_way_status_sync_vlc_sqlite_and_deleted_episode(tmp_path: Path, monkeypatch) -> None:
    import sqlite3

    db = Database(tmp_path / "twoway.db")
    lib = MediaLibraryManager(db)
    pod_engine = PodcastEngine(db, download_root=tmp_path / "pod_dl")
    sync_mgr = AppleDeviceManager(db)

    song = tmp_path / "Anthem.mp3"
    song.write_bytes(b"MP3-DATA-ANTHEM")
    tid = lib.import_file(song)
    assert tid is not None

    ep_a = tmp_path / "ep_alpha.mp3"
    ep_b = tmp_path / "ep_beta.mp3"
    ep_a.write_bytes(b"ALPHA-AUDIO")
    ep_b.write_bytes(b"BETA-AUDIO")
    rss = tmp_path / "twoway_pod.xml"
    rss.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><title>Linux ZweiWege</title>
        <item><guid>a</guid><title>Alpha Folge</title>
        <pubDate>Wed, 09 Dec 2026 12:00:00 GMT</pubDate>
        <enclosure url="{ep_a}" length="11" type="audio/mpeg"/></item>
        <item><guid>b</guid><title>Beta Folge</title>
        <pubDate>Tue, 08 Dec 2026 12:00:00 GMT</pubDate>
        <enclosure url="{ep_b}" length="10" type="audio/mpeg"/></item>
        </channel></rss>""",
        encoding="utf-8",
    )
    sub = pod_engine.subscribe(str(rss), auto_download=True, keep_rule="all", download_latest_count=2)

    afc_dir = tmp_path / "iphone_twoway_afc"
    _mock_ifuse_mount(monkeypatch, afc_dir)
    dev = AppleDevice(
        udid="TEST-TWOWAY-IPHONE",
        name="ZweiWege iPhone",
        device_class="ios_modern",
        paired=True,
    )
    db.get_or_create_device_profile(dev.udid, dev.name, "ios_modern")

    # 1. Erster Sync: Song + beide ungespielte Podcast-Episoden landen im mockbaren ifuse-Ziel
    r1 = sync_mgr.sync_device(dev)
    assert r1["copied"] == 3
    sync_root = afc_dir / "org.videolan.vlc-ios" / "TuneSync"
    synced_pod_files = sorted(sync_root.joinpath("Podcasts").rglob("*.mp3"))
    assert len(synced_pod_files) == 2

    # 2. Simuliere Nutzung auf dem iPhone:
    #    a) Nutzer löscht 'Alpha Folge' in VLC auf dem iPhone -> muss beim nächsten Sync in TuneSync als gespielt gelten!
    alpha_on_dev = [f for f in synced_pod_files if "Alpha" in f.name or "alpha" in f.name.lower()][0]
    beta_on_dev = [f for f in synced_pod_files if f != alpha_on_dev][0]
    alpha_on_dev.unlink()

    #    b) VLC schreibt in seine MediaLibrary.sqlite, dass 'Beta Folge' zu 96% gehört wurde und 'Anthem.mp3' 4x gespielt wurde
    vlc_db_path = afc_dir / "org.videolan.vlc-ios" / "MediaLibrary.sqlite"
    with sqlite3.connect(vlc_db_path) as vconn:
        vconn.execute("CREATE TABLE ZMOVIE (Z_PK INTEGER PRIMARY KEY, ZPLAYCOUNT INT, ZLASTPOSITION REAL, ZDURATION REAL)")
        vconn.execute("CREATE TABLE ZFILE (Z_PK INTEGER PRIMARY KEY, ZPATH TEXT, ZMOVIE INT)")
        vconn.execute("INSERT INTO ZMOVIE VALUES (1, 1, 0.96, 1800.0)")
        vconn.execute("INSERT INTO ZFILE VALUES (1, ?, 1)", (f"TuneSync/Podcasts/{beta_on_dev.name}",))
        vconn.execute("INSERT INTO ZMOVIE VALUES (2, 4, 0.5, 210.0)")
        vconn.execute("INSERT INTO ZFILE VALUES (2, 'TuneSync/Music/Anthem.mp3', 2)")

    # 3. Zweiter Sync: Zwei-Wege-Status-Sync zieht beide Episoden als gespielt + erhöht Play-Count von Anthem auf 4!
    r2 = sync_mgr.sync_device(dev)
    assert r2["two_way"]["episodes_marked_played"] == 2
    assert r2["two_way"]["tracks_updated"] == 1

    updated_track = db.get_track(tid)
    assert updated_track is not None and updated_track["play_count"] == 4
    eps_after = db.list_episodes(podcast_id=sub["podcast_id"])
    assert all(e["played"] == 1 for e in eps_after)


@requires_qt
def test_v12_player_eq_speed_and_column_browser(tmp_path: Path, monkeypatch) -> None:
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication
    from tunesync.core import apple_sync as apple_sync_module
    from tunesync.core.player import ITUNES_EQ_PRESETS, AudioPlayerBackend
    from tunesync.ui.equalizer_dialog import EqualizerDialog
    from tunesync.ui.main_window import TuneSyncMainWindow

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "v12_ui.db")

    # 2 Alben in verschiedenen Genres für die fünf Filterdimensionen des Spaltenbrowsers.
    db.upsert_track(
        {
            "file_path": str(tmp_path / "a.mp3"),
            "title": "Song A",
            "artist": "Artist 1",
            "album": "Album X",
            "album_artist": "Album Artist A",
            "genre": "Electronic",
            "year": 2024,
        }
    )
    db.upsert_track(
        {
            "file_path": str(tmp_path / "b.mp3"),
            "title": "Song B",
            "artist": "Artist 2",
            "album": "Album Y",
            "album_artist": "Album Artist B",
            "genre": "Jazz",
            "year": 2025,
        }
    )

    player = AudioPlayerBackend()
    player.set_playback_rate(1.5)
    assert player.playback_rate == 1.5
    player.set_equalizer("Rock", ITUNES_EQ_PRESETS["Rock"], crossfade_sec=4)
    af = player.build_ffmpeg_audio_filter()
    assert "equalizer=" in af and "atempo=1.50" in af

    monkeypatch.setattr(apple_sync_module.AppleDeviceManager, "_detect_ios_devices", lambda _self: [])
    monkeypatch.setattr(apple_sync_module.AppleDeviceManager, "_detect_classic_ipods", lambda _self: [])
    win = TuneSyncMainWindow(db=db)
    win.show()
    app.processEvents()
    _wait_for_device_scan(app, win)
    assert win._devices_by_udid == {}

    win.tracks_table.sortItems(3, Qt.SortOrder.DescendingOrder)
    app.processEvents()
    assert [track["artist"] for track in win._track_table_order()] == ["Artist 2", "Artist 1"]
    for row in range(win.tracks_table.rowCount()):
        table_id = int(win.tracks_table.item(row, 0).data(Qt.ItemDataRole.UserRole))
        assert int(win._track_by_table_row(row)["id"]) == table_id

    # Fünf Filterfacetten einschalten; Genre -> Album-Künstler -> Jahr muss kumulativ filtern.
    win.toggle_column_browser(True)
    app.processEvents()
    assert win.column_browser_frame.isVisible()
    assert win.col_genres_list.count() == 3  # Alle + Electronic + Jazz
    assert win.col_artists_list.count() == 3
    assert win.col_albums_list.count() == 3
    assert win.col_album_artists_list.count() == 3
    assert win.col_years_list.count() == 3
    win.col_genres_list.setCurrentRow(2)  # Jazz
    app.processEvents()
    assert len(win._displayed_tracks) == 1
    assert win._displayed_tracks[0]["genre"] == "Jazz"
    assert win.col_album_artists_list.count() == 2
    win.col_album_artists_list.setCurrentRow(1)
    app.processEvents()
    assert win._col_album_artist_filter == "Album Artist B"
    assert win.col_years_list.count() == 2
    win.col_years_list.setCurrentRow(1)
    app.processEvents()
    assert len(win._displayed_tracks) == 1
    assert win._displayed_tracks[0]["year"] == 2025

    # Equalizer-Dialog instanziieren
    eq_dlg = EqualizerDialog(db, win.player, win)
    assert len(eq_dlg.current_gains()) == 10
    eq_dlg.close()

    win.close()


@requires_qt
def test_podcast_station_navigation_shows_filtered_episodes(tmp_path: Path, monkeypatch) -> None:
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication
    from tunesync.core.i18n import set_language
    from tunesync.ui.main_window import TuneSyncMainWindow

    app = QApplication.instance() or QApplication([])
    set_language("de")
    db = Database(tmp_path / "station-navigation.db")
    db.set_setting("close_to_tray", "0")
    podcast_id = db.upsert_podcast({"feed_url": "https://example.org/station-ui.xml", "title": "Station UI Show"})
    played_id, _ = db.upsert_episode(
        podcast_id,
        {"guid": "played", "title": "Played Episode", "audio_url": "https://example.org/played.mp3", "pub_timestamp": 1},
    )
    newest_id, _ = db.upsert_episode(
        podcast_id,
        {"guid": "newest", "title": "Newest Episode", "audio_url": "https://example.org/newest.mp3", "pub_timestamp": 2},
    )
    db.mark_episode_played(played_id, True)
    station_id = db.create_podcast_station("UI Station", [podcast_id], only_unplayed=True, max_episodes=1)

    _disable_device_discovery(monkeypatch)
    window = TuneSyncMainWindow(db=db)
    _wait_for_device_scan(app, window)
    window.reload_sidebar()
    station_item = None
    for top_index in range(window.sidebar.topLevelItemCount()):
        root = window.sidebar.topLevelItem(top_index)
        stack = [root]
        while stack:
            item = stack.pop()
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if payload == ("podcast_station", station_id):
                station_item = item
                break
            stack.extend(item.child(i) for i in range(item.childCount()))
        if station_item is not None:
            break
    assert station_item is not None
    window._on_sidebar_clicked(station_item, 0)
    assert window._current_station_id == station_id
    assert window.pod_header_lbl.text() == "UI Station"
    assert window.episodes_table.rowCount() == 1
    assert window._displayed_episodes[0]["id"] == newest_id
    window._force_quit = True
    window.close()


@requires_qt
def test_up_next_queue_shuffle_repeat_and_reorder(tmp_path: Path, monkeypatch) -> None:
    from PyQt6.QtWidgets import QApplication
    from tunesync.core.i18n import set_language
    from tunesync.ui import main_window as main_window_module

    app = QApplication.instance() or QApplication([])
    set_language("de")
    db = Database(tmp_path / "up-next.db")
    db.set_setting("close_to_tray", "0")
    for index, title in enumerate(("Track One", "Track Two", "Track Three")):
        db.upsert_track(
            {
                "file_path": str(tmp_path / f"track-{index}.mp3"),
                "title": title,
                "artist": "Queue Test",
            }
        )
    tracks = db.list_tracks()
    _disable_device_discovery(monkeypatch)
    window = main_window_module.TuneSyncMainWindow(db=db)
    _wait_for_device_scan(app, window)
    entries = [window._track_queue_entry(track) for track in tracks]
    window._play_queue = entries
    window._queue_index = 0
    monkeypatch.setattr(main_window_module.random, "shuffle", lambda items: items.reverse())

    window._set_shuffle_enabled(True)
    assert [entry["id"] for entry in window._play_queue] == [tracks[0]["id"], tracks[2]["id"], tracks[1]["id"]]

    window._queue_index = 2
    window._cycle_repeat_mode()  # off -> all
    assert [entry["id"] for entry in window._queue_upcoming_entries()] == [tracks[0]["id"], tracks[2]["id"]]
    reordered_tokens = [
        int(entry["queue_token"]) for entry in reversed(window._queue_upcoming_entries())
    ]
    window._on_up_next_order_changed(reordered_tokens)
    assert [entry["id"] for entry in window._play_queue] == [
        tracks[1]["id"], tracks[2]["id"], tracks[0]["id"]
    ]
    assert window._queue_index == 0

    window._clear_up_next()
    assert [entry["id"] for entry in window._play_queue] == [tracks[1]["id"]]
    window._add_track_to_up_next(tracks[0], play_next=True)
    assert [entry["id"] for entry in window._play_queue] == [tracks[1]["id"], tracks[0]["id"]]

    window.open_up_next()
    assert window._up_next_dlg.list_widget.count() == 1
    assert "Track One" in window._up_next_dlg.list_widget.item(0).text()
    assert window._up_next_dlg.clear_btn.objectName() == "TextBtn"
    assert window._up_next_dlg.close_btn.objectName() == "PrimaryBtn"
    window._up_next_dlg.close()
    window._force_quit = True
    window.close()


def test_flatpak_manifest_and_metadata() -> None:
    """Prüft Manifest, Python-Quellen, Metainfo, Desktop-Datei und Icon ohne Qt."""
    import json
    import xml.etree.ElementTree as ET

    repo_root = Path(__file__).resolve().parent.parent
    app_id = "io.github.PeWieser.TuneSync"
    manifest = json.loads((repo_root / f"{app_id}.json").read_text(encoding="utf-8"))
    assert manifest["id"] == app_id
    assert manifest["runtime"] == "org.kde.Platform"
    assert manifest["runtime-version"] == "6.11"
    assert manifest["base"] == "com.riverbankcomputing.PyQt.BaseApp"
    assert manifest["build-options"]["env"]["BASEAPP_REMOVE_WEBENGINE"] == "1"
    assert "--filesystem=/run/usbmuxd" in manifest["finish-args"]
    assert "--talk-name=org.freedesktop.Flatpak" in manifest["finish-args"]

    pydeps = json.loads((repo_root / "flatpak" / "python3-dependencies.json").read_text(encoding="utf-8"))
    assert len(pydeps["sources"]) >= 8
    for src in pydeps["sources"]:
        assert len(src["sha256"]) == 64
        assert src["url"].startswith("https://files.pythonhosted.org/")

    root = ET.parse(repo_root / "flatpak" / f"{app_id}.metainfo.xml").getroot()
    assert root.findtext("id") == app_id
    assert root.findtext("launchable") == f"{app_id}.desktop"
    assert root.find("screenshots") is not None
    assert root.find("releases") is not None

    desktop = (repo_root / "flatpak" / f"{app_id}.desktop").read_text(encoding="utf-8")
    assert "Type=Application" in desktop
    assert "Name=TuneSync" in desktop
    assert f"Icon={app_id}" in desktop
    assert "Exec=tunesync" in desktop
    assert "Categories=AudioVideo;Audio;Video;Player;" in desktop
    icon_path = repo_root / "flatpak" / f"{app_id}.svg"
    source_icon_path = repo_root / "assets" / "tunesync.svg"
    assert icon_path.is_file()
    assert source_icon_path.is_file()
    icon_root = ET.parse(icon_path).getroot()
    assert icon_root.tag.endswith("svg")
    assert icon_root.get("viewBox") == "0 0 512 512"
    icon_svg = source_icon_path.read_text(encoding="utf-8")
    assert "#20E3C3" in icon_svg and "#176BFA" in icon_svg
    assert 'stroke="#FFFFFF"' in icon_svg
    assert icon_path.read_bytes() == source_icon_path.read_bytes()

    app_module = next(
        module for module in manifest["modules"]
        if isinstance(module, dict) and module.get("name") == "tunesync"
    )
    commands = app_module["build-commands"]
    assert any(f"share/applications/{app_id}.desktop" in command for command in commands)
    assert any(f"share/icons/hicolor/scalable/apps/{app_id}.svg" in command for command in commands)
    installer = (repo_root / "packaging" / "install_ubuntu_debian.sh").read_text(encoding="utf-8")
    assert '"/usr/share/applications/${APP_ID}.desktop"' in installer
    assert '"/usr/share/icons/hicolor/scalable/apps/${APP_ID}.svg"' in installer
    main_source = (repo_root / "tunesync" / "main.py").read_text(encoding="utf-8")
    assert "app.setDesktopFileName(APP_ID)" in main_source
    assert "app.setWindowIcon(app_icon)" in main_source


@requires_qt
def test_device_illustrations_follow_apple_product_type() -> None:
    from tunesync.ui.icons import _device_illustration_variant

    assert _device_illustration_variant("ios_legacy", "iPod1,1") == "ipod_touch_1g"
    assert _device_illustration_variant("ios_modern", "iPhone15,2") == "iphone_dynamic_island"
    assert _device_illustration_variant("ios_modern", "iPhone14,2") == "iphone_notch"
    assert _device_illustration_variant("ios_modern", "iPad13,1") == "ipad"
    assert _device_illustration_variant("ios_unknown") == "ios_unknown"
    assert _device_illustration_variant("ipod_classic") == "ipod_classic"


@requires_qt
def test_v20_self_explanatory_icon_ui(tmp_path: Path, monkeypatch) -> None:
    """Toolbar bleibt icon-first; die Geräteansicht beschriftet zentrale Sync-Steuerelemente."""
    from PyQt6.QtWidgets import QApplication
    from tunesync.ui.main_window import TuneSyncMainWindow

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "v20.db")
    _disable_device_discovery(monkeypatch)
    win = TuneSyncMainWindow(db=db)
    _wait_for_device_scan(app, win)
    assert win.eq_btn.text() == ""
    assert win.mini_btn.text() == ""
    assert win.dl_activity_btn.text() == ""
    assert win.btn_col_browser.text() == ""
    assert win.btn_music_list.text() == ""
    assert win.btn_music_grid.text() == ""
    assert win.add_source_btn.text() == ""
    assert win.only_unplayed_chk.text() == ""
    assert win.btn_col_browser.accessibleName() == "Spaltenbrowser"
    assert win.device_page.sync_now_btn.text() == "Synchronisieren"
    assert win.device_page.pair_btn.text() == "Koppeln"
    assert win.device_page.tabs.tabText(0) == "Übersicht"
    assert win.device_page.tabs.tabText(1) == "Musik"

    tid = db.upsert_track({"file_path": str(tmp_path / "x.mp3"), "title": "Test", "artist": "Artist"})
    from tunesync.ui.track_info_dialog import TrackInfoDialog
    ti = TrackInfoDialog(db, win.library_mgr, tid, win)
    assert ti.tabs.tabText(0) == ""
    assert ti.tabs.tabText(1) == ""
    ti.close()
    win.close()


@requires_qt
def test_v21_bilingual_zebra_itunes_hierarchy_and_metadata_fetcher(tmp_path: Path, monkeypatch) -> None:
    import subprocess
    from PyQt6.QtWidgets import QApplication
    from tunesync.core.i18n import set_language, tr
    from tunesync.core.library import extract_media_metadata, write_video_metadata_ffmpeg
    from tunesync.core.metadata_fetcher import MetadataFetcher, guess_video_info_from_filename
    from tunesync.ui.main_window import TuneSyncMainWindow
    from tunesync.ui.settings_dialog import SettingsDialog

    # 1. Dateinamen-Erkennung wie PeWieser/videometaeditor
    tv_guess = guess_video_info_from_filename("Severance.S01E04.The.You.You.Are.1080p.mkv")
    assert tv_guess["is_tv"] is True
    assert tv_guess["show_name"] == "Severance"
    assert tv_guess["season_number"] == 1
    assert tv_guess["episode_number"] == 4
    assert tv_guess["episode_id"] == "S01E04"

    mov_guess = guess_video_info_from_filename("Interstellar (2014) 2160p BluRay.mp4")
    assert mov_guess["is_tv"] is False
    assert mov_guess["title"] == "Interstellar"
    assert mov_guess["year"] == 2014

    # 2. Verlustfreies FFmpeg-Video-Metadaten-Remuxing prüfen (CLI-Argumente + Nicht-Leere-Felder-Garantie)
    vid_file = tmp_path / "sample_movie.mkv"
    vid_file.write_bytes(b"MKV_HEADER")
    captured_cmd: list[str] = []

    def _fake_which(name: str):
        return f"/usr/bin/{name}" if name in ("ffmpeg", "ffprobe") else None

    def _fake_ff_run(cmd, **kwargs):
        captured_cmd.extend(cmd)
        out_p = Path(cmd[-1])
        out_p.write_bytes(b"REMUXED_MKV")
        return type("_R", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr("tunesync.core.library.shutil.which", _fake_which)
    monkeypatch.setattr("tunesync.core.library.subprocess.run", _fake_ff_run)
    ok_ff = write_video_metadata_ffmpeg(
        vid_file,
        {
            "title": "Severance Pilot",
            "artist": "Ben Stiller",
            "genre": "",  # leer -> darf NICHT geschrieben werden!
            "year": 2022,
            "lyrics": "Mark leads a team of office workers.",
            "show_name": "Severance",
            "season_number": 1,
            "episode_number": 1,
            "episode_id": "S01E01",
        },
    )
    assert ok_ff
    assert "title=Severance Pilot" in captured_cmd
    assert "show=Severance" in captured_cmd
    assert "season_number=1" in captured_cmd
    assert "episode_sort=1" in captured_cmd
    assert not any(arg.startswith("genre=") for arg in captured_cmd)

    # 3. TMDB / MusicBrainz / OpenLibrary Fetcher (Mock-HTTP) + API-Key-Handling
    db = Database(tmp_path / "v21.db")
    fetcher = MetadataFetcher(db)

    # Ohne TMDB-Key muss gezielt NO_TMDB_KEY gemeldet werden
    try:
        fetcher.search_tmdb("Inception", "movie")
        assert False, "Expected ValueError NO_TMDB_KEY"
    except ValueError as e:
        assert "NO_TMDB_KEY" in str(e)

    db.set_setting("api_key_tmdb", "test_tmdb_v3_key")

    class _DummyResp:
        def __init__(self, data: dict):
            self._data = data
            self.ok = True

        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return self._data

    def _fake_get(url: str, **kwargs):
        if "/genre/" in url:
            return _DummyResp({"genres": [{"id": 878, "name": "Science Fiction"}]})
        if "/search/movie" in url:
            return _DummyResp({
                "results": [{
                    "id": 27205,
                    "title": "Inception",
                    "release_date": "2010-07-16",
                    "genre_ids": [878],
                    "overview": "Dream heist.",
                    "poster_path": "/poster.jpg",
                }]
            })
        if "/credits" in url:
            return _DummyResp({"crew": [{"job": "Director", "name": "Christopher Nolan"}]})
        if "musicbrainz.org" in url:
            return _DummyResp({
                "recordings": [{
                    "title": "Blue in Green",
                    "artist-credit": [{"name": "Miles Davis"}],
                    "releases": [{"id": "rel-1", "title": "Kind of Blue", "date": "1959-08-17"}],
                    "tags": [{"name": "jazz"}],
                }]
            })
        if "openlibrary.org" in url:
            return _DummyResp({
                "docs": [{
                    "title": "Dune",
                    "author_name": ["Frank Herbert"],
                    "first_publish_year": 1965,
                    "subject": ["Science Fiction"],
                    "cover_i": 12345,
                }]
            })
        return _DummyResp({})

    monkeypatch.setattr(fetcher.session, "get", _fake_get)
    res_mov = fetcher.search_by_source("tmdb_movie", "Inception")
    assert len(res_mov) == 1 and res_mov[0].artist == "Christopher Nolan" and res_mov[0].year == 2010
    res_mus = fetcher.search_by_source("musicbrainz", "Blue in Green")
    assert len(res_mus) == 1 and res_mus[0].album == "Kind of Blue"
    res_ab = fetcher.search_by_source("openlibrary", "Dune")
    assert len(res_ab) == 1 and res_ab[0].artist == "Frank Herbert"

    # 4. Zebrastreifen, iTunes-Hierarchie & Live-Zweisprachigkeit (DE <-> EN) prüfen
    app = QApplication.instance() or QApplication([])
    set_language("de")
    db.set_setting("ui_language", "de")
    _disable_device_discovery(monkeypatch)
    win = TuneSyncMainWindow(db=db)
    _wait_for_device_scan(app, win)
    assert win.tracks_table.alternatingRowColors() is True
    assert win.episodes_table.alternatingRowColors() is True

    # Kein separates "Podcasts"-Topmenü mehr, sondern Ablage / Darstellung / Steuerung / Geräte
    top_menus_de = [a.text() for a in win.menuBar().actions()]
    assert "Podcasts" not in top_menus_de
    assert "Steuerung" in top_menus_de

    # Seitenleisten-Hierarchie unter MEDIATHEK: Musik, Filme & Videos, Hörbücher, Podcasts
    lib_root = win.sidebar.topLevelItem(0)
    assert lib_root.text(0) == "MEDIATHEK"
    children_de = [lib_root.child(i).text(0) for i in range(lib_root.childCount())]
    assert children_de[:4] == ["Musik", "Filme & Videos", "Hörbücher", "Podcasts"]

    # Geräte-Panel hat 6 gleichberechtigte iTunes-inspirierte Tabs; Qt-Mnemonics dürfen sichtbare '&' nicht verschlucken.
    assert win.device_page.tabs.count() == 6
    assert win.device_page.tabs.tabText(2) == "Filme && Videos"

    # Live-Umschaltung auf Englisch prüfen
    db.set_setting("ui_language", "en")
    set_language("en")
    win.retranslate_ui("en")
    top_menus_en = [a.text() for a in win.menuBar().actions()]
    assert top_menus_en == ["File", "View", "Controls", "Devices"]
    assert win.sidebar.topLevelItem(0).text(0) == "LIBRARY"
    children_en = [win.sidebar.topLevelItem(0).child(i).text(0) for i in range(4)]
    assert children_en == ["Music", "Movies & Videos", "Audiobooks", "Podcasts"]
    assert win.device_page.tabs.tabText(2) == "Movies && Videos"

    sdlg = SettingsDialog(db, win)
    assert sdlg.tmdb_edit.text() == "test_tmdb_v3_key"
    sdlg.close()
    win.close()
    set_language("de")


@requires_qt
def test_v22_itunes_device_summary_multicover_multilang_and_accessibility_audit(tmp_path: Path, monkeypatch) -> None:
    from PyQt6.QtWidgets import QApplication
    from tunesync.core.i18n import set_language
    from tunesync.core.metadata_fetcher import MetadataCandidate, MetadataFetcher
    from tunesync.ui.main_window import TuneSyncMainWindow
    from tunesync.ui.track_info_dialog import TrackInfoDialog
    from tunesync.ui.ui_auditor import audit_widget_tree, run_theme_contrast_audit

    # 1. Objektiver WCAG-2.1-AA-Kontrast-Check aller Stylesheet-Farbpaare
    for name, _fg, _bg, ratio, ok in run_theme_contrast_audit():
        assert ok, f"WCAG AA contrast failed for {name}: {ratio}:1"

    # 2. Mehrsprachige API-Abfrage + Multi-Cover-Galerie (TMDB /images & Cover Art Archive)
    db = Database(tmp_path / "v22.db")
    db.set_setting("api_key_tmdb", "demo_tmdb_key")
    fetcher = MetadataFetcher(db)
    seen_params: list[dict] = []

    class _Resp:
        def __init__(self, payload: dict):
            self._payload = payload
            self.ok = True

        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return self._payload

    def _mock_get(url: str, **kwargs):
        seen_params.append({"url": url, "params": kwargs.get("params") or {}})
        if "/movie/27205/images" in url:
            return _Resp({
                "posters": [
                    {"file_path": "/de_poster.jpg", "iso_639_1": "de", "width": 1000, "height": 1500},
                    {"file_path": "/en_poster.jpg", "iso_639_1": "en", "width": 1000, "height": 1500},
                    {"file_path": "/clean_poster.jpg", "iso_639_1": None, "width": 1000, "height": 1500},
                ]
            })
        if "/search/movie" in url:
            return _Resp({"results": [{"id": 27205, "title": "Inception", "poster_path": "/p1.jpg", "backdrop_path": "/b1.jpg"}]})
        return _Resp({})

    monkeypatch.setattr(fetcher.session, "get", _mock_get)
    cands_fr = fetcher.search_by_source("tmdb_movie", "Inception", language="fr-FR")
    assert any(p["params"].get("language") == "fr-FR" for p in seen_params if "/search/movie" in p["url"])
    assert len(cands_fr) == 1

    covers = fetcher.fetch_cover_options_for_candidate(
        MetadataCandidate(source="TMDB", title="Inception", tmdb_id=27205, tmdb_media_type="movie"),
        language="de-DE",
    )
    assert len(covers) == 3
    assert any("DE" in c.label for c in covers)
    assert any("EN" in c.label for c in covers)
    assert any("CLEAN" in c.label for c in covers)

    # 3. Originale iTunes-Geräteübersicht + Geometrie-/Überlappungs-/Accessibility-Audit (0 Fehler)
    app = QApplication.instance() or QApplication([])
    set_language("de")
    fp = tmp_path / "m.mp4"; fp.write_bytes(b"MP4")
    tid = db.upsert_track({"file_path": str(fp), "title": "Inception", "media_kind": "video"})

    _disable_device_discovery(monkeypatch)
    win = TuneSyncMainWindow(db=db)
    win.resize(1260, 780)
    win.show()
    _wait_for_device_scan(app, win)
    dev = AppleDevice(
        udid="TEST-UI-DEVICE",
        name="Test iPhone",
        device_class="ios_modern",
        model_name="iPhone15,2",
        product_version="18.2",
        battery_percent=84,
        battery_charging=True,
        external_power_connected=True,
        total_bytes=256 * 1024**3,
        free_bytes=142 * 1024**3,
        paired=True,
        storage_available_known=True,
    )
    win.device_page.load_device(dev)
    win.stack.setCurrentWidget(win.device_page)
    app.processEvents()

    assert win.device_page.pair_btn.text() == "Gekoppelt"
    assert not win.device_page.pair_btn.isEnabled()
    assert len(win.device_page.segmented_bar._segments) == 7
    rep_dev = audit_widget_tree(win, "DeviceSummary_DE")
    assert rep_dev.error_count == 0, f"Audit errors: {rep_dev.issues}"

    ti = TrackInfoDialog(db, win.library_mgr, tid, win)
    ti.setStyleSheet(win.styleSheet())
    ti.tabs.setCurrentIndex(1)
    ti.show()
    app.processEvents()
    assert ti.fetch_lang_combo.count() >= 8
    rep_ti = audit_widget_tree(ti, "TrackInfo_OnlineFetch_DE")
    assert rep_ti.error_count == 0, f"TrackInfo audit errors: {rep_ti.issues}"
    ti.close()
    app.processEvents()

    # 4. iTunes-Podcast-Sendungsliste (Cover + Neueste Folge + Beschreibung) & Podcast-Icon prüfen
    pid = db.upsert_podcast(
        {
            "feed_url": "https://example.org/feed.xml",
            "title": "Linux & Audio Deep Dive",
            "author": "Studio Berlin",
            "description": "Wöchentlicher Technik- und Musikproduktions-Podcast rund um Linux, PipeWire und offene Standards.",
            "category": "Technology",
        }
    )
    db.upsert_episode(
        pid,
        {
            "guid": "ep-42",
            "title": "Folge 42 — Verlustfreies Audio & iPhone-Sync unter Linux",
            "description": "Wie ALAC, USBMUXD und FFmpeg nahtlos zusammenspielen, ohne proprietäre Cloud-Zwänge.",
            "audio_url": "https://example.org/ep42.mp3",
            "pub_date": "2026-12-08",
            "duration_sec": 3180,
            "played": 0,
        },
    )
    win.show_podcast_view(None)
    win.set_podcast_display_style("shows_list")
    app.processEvents()
    assert win.podcast_view_stack.currentIndex() == 2
    assert win.podcast_shows_list.count() == 1
    rep_pod_de = audit_widget_tree(win, "PodcastShowsList_DE")
    assert rep_pod_de.error_count == 0, f"PodcastShowsList DE audit errors: {rep_pod_de.issues}"

    set_language("en")
    win.retranslate_ui("en")
    app.processEvents()
    rep_pod_en = audit_widget_tree(win, "PodcastShowsList_EN")
    assert rep_pod_en.error_count == 0, f"PodcastShowsList EN audit errors: {rep_pod_en.issues}"
    set_language("de")

    win.close()



