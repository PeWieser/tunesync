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

from tunesync.core.apple_sync import AppleDevice, AppleDeviceManager
from tunesync.core.database import Database
from tunesync.core.library import MediaLibraryManager
from tunesync.core.podcasts import PodcastEngine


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


def test_apple_device_sync_music_playlists_and_podcasts(tmp_path: Path) -> None:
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
    dev = AppleDevice(
        udid="SIM-TEST-IPHONE",
        name="Test iPhone",
        device_class="ios_modern",
        model_name="iPhone 16",
        product_version="18.2",
        mount_point=str(afc_dir),
    )
    db.get_or_create_device_profile(dev.udid, dev.name, dev.device_class)
    res = sync_mgr.sync_device(dev)
    assert res["status"] == "success"
    assert res["copied"] == 2  # 1 Song + 1 Podcast-Episode

    target_root = Path(res["target_path"])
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
def test_gui_renders_offscreen(tmp_path: Path) -> None:
    from PyQt6.QtWidgets import QApplication
    from tunesync.ui.main_window import TuneSyncMainWindow

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "gui.db")
    win = TuneSyncMainWindow(db=db, enable_demo_device=True)
    win.show()
    app.processEvents()
    assert win.windowTitle().startswith("TuneSync")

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
def test_battery_charging_and_global_last_10_podcast_sync(tmp_path: Path) -> None:
    import time
    from PyQt6.QtWidgets import QApplication
    from tunesync.core.download_manager import BackgroundDownloadManager

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "v11.db")
    pod_engine = PodcastEngine(db, download_root=tmp_path / "pods")
    sync_mgr = AppleDeviceManager(db)

    # 1. Prüfe Akkustand- und Ladezustands-Formatierung
    dev_chg = AppleDevice(
        udid="SIM-BATT-1",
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
        udid="SIM-BATT-2",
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
    res = sync_mgr.sync_device(dev_chg)
    assert res["copied"] == 10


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


def test_v12_two_way_status_sync_vlc_sqlite_and_deleted_episode(tmp_path: Path) -> None:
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
    dev = AppleDevice(
        udid="SIM-TWOWAY-IPHONE",
        name="ZweiWege iPhone",
        device_class="ios_modern",
        mount_point=str(afc_dir),
    )
    db.get_or_create_device_profile(dev.udid, dev.name, "ios_modern")

    # 1. Erster Sync: Song + beide ungespielte Podcast-Episoden landen auf dem iPhone
    r1 = sync_mgr.sync_device(dev)
    assert r1["copied"] == 3
    sync_root = Path(r1["target_path"])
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
def test_v12_player_eq_speed_column_browser_and_dcim_backup(tmp_path: Path) -> None:
    from PyQt6.QtWidgets import QApplication
    from tunesync.core.player import ITUNES_EQ_PRESETS, AudioPlayerBackend
    from tunesync.ui.equalizer_dialog import EqualizerDialog
    from tunesync.ui.main_window import TuneSyncMainWindow

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "v12_ui.db")

    # 2 Alben in verschiedenen Genres für den 3-Spalten-Browser einfügen
    db.upsert_track(
        {"file_path": str(tmp_path / "a.mp3"), "title": "Song A", "artist": "Artist 1", "album": "Album X", "genre": "Electronic"}
    )
    db.upsert_track(
        {"file_path": str(tmp_path / "b.mp3"), "title": "Song B", "artist": "Artist 2", "album": "Album Y", "genre": "Jazz"}
    )

    player = AudioPlayerBackend()
    player.set_playback_rate(1.5)
    assert player.playback_rate == 1.5
    player.set_equalizer("Rock", ITUNES_EQ_PRESETS["Rock"], crossfade_sec=4)
    af = player.build_ffmpeg_audio_filter()
    assert "equalizer=" in af and "atempo=1.50" in af

    win = TuneSyncMainWindow(db=db, enable_demo_device=True)
    win.show()
    app.processEvents()

    # 3-Spalten-Browser einschalten und nach Genre 'Jazz' filtern
    win.toggle_column_browser(True)
    app.processEvents()
    assert win.column_browser_frame.isVisible()
    assert win.col_genres_list.count() == 3  # Alle + Electronic + Jazz
    # Zeile 2 = Jazz auswählen
    win.col_genres_list.setCurrentRow(2)
    app.processEvents()
    assert len(win._displayed_tracks) == 1
    assert win._displayed_tracks[0]["genre"] == "Jazz"

    # Equalizer-Dialog instanziieren
    eq_dlg = EqualizerDialog(db, win.player, win)
    assert len(eq_dlg.current_gains()) == 10
    eq_dlg.close()

    # DCIM-Import & Backup-Restore im Simulationsmodus prüfen
    sim_dev = list(win._devices_by_udid.values())[0]
    ok_dcim, cnt_dcim, _ = win.sync_mgr.import_dcim_photos(sim_dev, tmp_path / "dcim_out")
    assert ok_dcim and cnt_dcim >= 1
    ok_bak, _ = win.sync_mgr.create_ios_backup(sim_dev.udid, tmp_path / "bak_dir")
    assert ok_bak
    ok_res, _ = win.sync_mgr.restore_ios_backup(sim_dev.udid, tmp_path / "bak_dir")
    assert ok_res

    win.close()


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
    assert f"Icon={app_id}" in desktop
    assert "Exec=tunesync" in desktop
    assert (repo_root / "flatpak" / f"{app_id}.svg").is_file()


@requires_qt
def test_v20_self_explanatory_icon_ui(tmp_path: Path) -> None:
    """Icon-First-Oberfläche: keine überflüssigen Button-Texte."""
    from PyQt6.QtWidgets import QApplication
    from tunesync.ui.main_window import TuneSyncMainWindow

    app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "v20.db")
    win = TuneSyncMainWindow(db=db, enable_demo_device=False)
    assert win.eq_btn.text() == ""
    assert win.mini_btn.text() == ""
    assert win.dl_activity_btn.text() == ""
    assert win.btn_col_browser.text() == ""
    assert win.btn_music_list.text() == ""
    assert win.btn_music_grid.text() == ""
    assert win.add_source_btn.text() == ""
    assert win.only_unplayed_chk.text() == ""
    assert win.device_page.sync_now_btn.text() == ""
    assert win.device_page.pair_btn.text() == ""
    assert win.device_page.tabs.tabText(0) == ""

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
    win = TuneSyncMainWindow(db=db, enable_demo_device=True)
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

    # Geräte-Panel hat 6 gleichberechtigte iTunes-Tabs (Summary, Music, Movies, Audiobooks, Podcasts, System)
    assert win.device_page.tabs.count() == 6

    # Live-Umschaltung auf Englisch prüfen
    db.set_setting("ui_language", "en")
    set_language("en")
    win.retranslate_ui("en")
    top_menus_en = [a.text() for a in win.menuBar().actions()]
    assert top_menus_en == ["File", "View", "Controls", "Devices"]
    assert win.sidebar.topLevelItem(0).text(0) == "LIBRARY"
    children_en = [win.sidebar.topLevelItem(0).child(i).text(0) for i in range(4)]
    assert children_en == ["Music", "Movies & Videos", "Audiobooks", "Podcasts"]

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

    win = TuneSyncMainWindow(db=db, enable_demo_device=True)
    win.resize(1260, 780)
    win.show()
    dev = list(win._devices_by_udid.values())[0]
    win.device_page.load_device(dev)
    win.stack.setCurrentWidget(win.device_page)
    app.processEvents()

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



