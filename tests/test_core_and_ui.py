"""Automatisierte Tests für Mediathek, Podcast-Engine (Feed, Auto-Download, Aufbewahrungsregeln)
und Apple-Geräte-Synchronisierung (iPhone/iPad AFC & iPod-Profil) inkl. Headless-PyQt6-Test."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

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
    assert "74%" in dev_chg.battery_status_label()
    assert "Wird geladen" in dev_chg.battery_status_label()
    assert "⚡74%" == dev_chg.battery_badge_short()

    dev_dis = AppleDevice(
        udid="SIM-BATT-2",
        name="iPad",
        device_class="ios_modern",
        battery_percent=18,
        battery_charging=False,
    )
    assert "18%" in dev_dis.battery_status_label()
    assert "Entlädt" in dev_dis.battery_status_label()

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
