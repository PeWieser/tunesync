"""Apple-Geräte-Erkennung & Synchronisierungs-Engine für Linux:
1. Moderne iPhones / iPads / iPod touch (iOS/iPadOS):
   - USB-Erkennung, Pairing (`idevicepair`), Akku-/Speicher-Infos (`ideviceinfo`)
   - App-Erkennung (`ifuse --list-apps`) & AFC App Document Sync (`ifuse --documents <BUNDLE_ID>`)
   - Synchronisiert Musik, M3U8-Playlists, Hörbücher und heruntergeladene Podcasts inkrementell
     (inkl. automatischem Entfernen gehörter Podcast-Folgen wie in iTunes!)
   - Lokale iOS-Vollbackups (`idevicebackup2`) und Kamera-Foto-Import (`DCIM`)
2. Klassische iPods (iPod Classic, Nano, Mini, Shuffle):
   - Erkennung gemounteter `iPod_Control`-Laufwerke unter `/media/$USER`, `/run/media/$USER`, `/mnt`
   - Direkte Synchronisierung in die native iPod-Datenbank über `libgpod` (Python-Bindings `gpod` oder CLI/C-Helper)
     bzw. strukturierter Sync + Playlisten-Aktualisierung.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
import sqlite3
import struct
from typing import Any, Callable, Optional

from .database import Database
from .i18n import tr
from .library import TRANSCODE_SOURCE_EXTENSIONS, MediaLibraryManager, transcode_audio_for_device

KNOWN_IOS_MEDIA_APPS: dict[str, str] = {
    "org.videolan.vlc-ios": "VLC for Mobile (Musik, Videos & Podcasts)",
    "com.foobar2000.mobile": "foobar2000 mobile (Musik & Playlists)",
    "com.tortugapower.audiobookplayer": "BookPlayer (Podcasts & Hörbücher)",
    "com.readdle.ReaddleDocsIPad": "Documents by Readdle (Alle Medien)",
    "com.firecore.infuse": "Infuse (Videos & Filme)",
}


@dataclass
class AppleDevice:
    udid: str
    name: str
    device_class: str  # ios_modern, ios_legacy (iPod touch 1G), ios_unknown oder ipod_classic
    model_name: str = ""
    product_version: str = ""
    battery_percent: int = -1
    battery_charging: bool = False
    battery_full_charged: bool = False
    external_power_connected: bool = False
    total_bytes: int = 0
    free_bytes: int = 0
    paired: bool = True
    mount_point: str = ""  # Für klassische iPods
    installed_media_apps: list[tuple[str, str]] = field(default_factory=list)
    # True only when the device explicitly reported free-space telemetry. Zero is valid.
    storage_available_known: bool = False

    def battery_status_label(self) -> str:
        """Kompakter Akkustatus (nur Zahl & Ladestatus)."""
        if self.battery_percent < 0:
            return "—"
        if self.battery_charging or self.external_power_connected:
            return f"{self.battery_percent}%+"
        return f"{self.battery_percent}%"

    def battery_badge_short(self) -> str:
        if self.battery_percent < 0:
            return ""
        suffix = "+" if (self.battery_charging or self.external_power_connected) else ""
        return f"{self.battery_percent}%{suffix}"


def is_running_in_flatpak() -> bool:
    return Path("/.flatpak-info").exists() or bool(os.environ.get("FLATPAK_ID"))


def _has_cmd(name: str) -> bool:
    if shutil.which(name) is not None:
        return True
    if is_running_in_flatpak() and shutil.which("flatpak-spawn") is not None:
        try:
            proc = subprocess.run(
                ["flatpak-spawn", "--host", "sh", "-c", f"command -v {name}"],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            return proc.returncode == 0
        except Exception:
            return False
    return False


def _run_cmd(cmd: list[str], timeout: int = 20) -> tuple[int, str, str]:
    exec_cmd = cmd
    if shutil.which(cmd[0]) is None and is_running_in_flatpak() and shutil.which("flatpak-spawn") is not None:
        exec_cmd = ["flatpak-spawn", "--host", *cmd]
    try:
        proc = subprocess.run(
            exec_cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return 127, "", f"Befehl nicht gefunden: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"Zeitüberschreitung bei: {' '.join(cmd)}"


def _safe_rel_name(text: str) -> str:
    cleaned = "".join(c if c not in '<>:"/\\|?*\x00' else "_" for c in (text or "")).strip(" .")
    return cleaned or "Unknown"


class AppleDeviceManager:
    """Erkennt sowohl moderne iOS-Geräte als auch klassische iPods und führt den iTunes-Sync durch."""

    def __init__(self, db: Database) -> None:
        self.db = db

    @staticmethod
    def check_system_dependencies() -> dict[str, bool]:
        tools = {
            "idevice_id": _has_cmd("idevice_id"),
            "ideviceinfo": _has_cmd("ideviceinfo"),
            "idevicepair": _has_cmd("idevicepair"),
            "idevicebackup2": _has_cmd("idevicebackup2"),
            "ifuse": _has_cmd("ifuse"),
            "fusermount": _has_cmd("fusermount") or _has_cmd("fusermount3"),
            "rsync": _has_cmd("rsync"),
        }
        try:
            import gpod  # type: ignore  # noqa: F401
            tools["python_gpod"] = True
        except ImportError:
            tools["python_gpod"] = False
        return tools

    # ---------------- Geräte-Erkennung ----------------
    def detect_devices(self, include_demo_if_empty: bool = False) -> list[AppleDevice]:
        devices: list[AppleDevice] = []
        devices.extend(self._detect_ios_devices())
        devices.extend(self._detect_classic_ipods())

        if not devices and include_demo_if_empty:
            # Simulationsmodus zum Testen/Vorführen ohne physisch angestecktes Kabel
            demo_root = Path(tempfile.gettempdir()) / "itunes-linux-work" / "simulated_iphone_afc"
            demo_root.mkdir(parents=True, exist_ok=True)
            devices.append(
                AppleDevice(
                    udid="SIM-IPHONE-16-PRO-DEMO",
                    name="iPhone 16 Pro",
                    device_class="ios_modern",
                    model_name="Vorschau",
                    product_version="18.2",
                    battery_percent=88,
                    battery_charging=True,
                    battery_full_charged=False,
                    external_power_connected=True,
                    total_bytes=256 * 1024**3,
                    free_bytes=142 * 1024**3,
                    paired=True,
                    storage_available_known=True,
                    mount_point=str(demo_root),
                    installed_media_apps=[
                        ("org.videolan.vlc-ios", "VLC for Mobile"),
                        ("com.foobar2000.mobile", "foobar2000 mobile"),
                        ("com.tortugapower.audiobookplayer", "BookPlayer"),
                    ],
                )
            )
        return devices

    def _detect_ios_devices(self) -> list[AppleDevice]:
        if not _has_cmd("idevice_id"):
            return []
        rc, out, _ = _run_cmd(["idevice_id", "-l"], timeout=5)
        if rc != 0 or not out:
            return []

        found: list[AppleDevice] = []
        for line in out.splitlines():
            udid = line.strip()
            if not udid:
                continue
            pair_rc, _, _ = _run_cmd(["idevicepair", "-u", udid, "validate"], timeout=5)
            paired = pair_rc == 0

            name = f"iOS-Gerät ({udid[:8]})"
            model = "iPhone / iPad"
            ios_ver = ""
            total_b = 0
            free_b = 0
            free_space_known = False
            device_class = "ios_unknown"
            batt = -1
            batt_charging = False
            batt_full = False
            ext_power = False

            if paired and _has_cmd("ideviceinfo"):
                rc_i, info_out, _ = _run_cmd(["ideviceinfo", "-u", udid], timeout=8)
                if rc_i == 0:
                    kv = self._parse_kv(info_out)
                    name = kv.get("DeviceName", name)
                    product_type = (kv.get("ProductType") or "").strip()
                    model = product_type or model
                    ios_ver = kv.get("ProductVersion", "")
                    if product_type:
                        device_class = "ios_modern"
                        if product_type.lower() == "ipod1,1":
                            # The first-generation iPod touch uses an obsolete database/protocol
                            # stack. Detect it explicitly so we never treat it like current iOS.
                            device_class = "ios_legacy"

                rc_d, disk_out, _ = _run_cmd(
                    ["ideviceinfo", "-u", udid, "-q", "com.apple.disk_usage"],
                    timeout=8,
                )
                if rc_d == 0:
                    dkv = self._parse_kv(disk_out)
                    total_raw = dkv.get("TotalDataCapacity") or dkv.get("TotalDiskCapacity")
                    free_raw = dkv.get("TotalDataAvailable") or dkv.get("AmountDataAvailable")
                    try:
                        total_b = max(0, int(total_raw or 0))
                    except (TypeError, ValueError):
                        total_b = 0
                    try:
                        if free_raw is not None:
                            free_b = max(0, int(free_raw))
                            free_space_known = True
                    except (TypeError, ValueError):
                        free_b = 0
                        free_space_known = False

                rc_b, batt_out, _ = _run_cmd(
                    ["ideviceinfo", "-u", udid, "-q", "com.apple.mobile.battery"],
                    timeout=5,
                )
                if rc_b == 0:
                    bkv = self._parse_kv(batt_out)
                    if "BatteryCurrentCapacity" in bkv:
                        try:
                            batt = int(bkv["BatteryCurrentCapacity"])
                        except ValueError:
                            batt = -1
                    batt_charging = bkv.get("BatteryIsCharging", "").lower() == "true"
                    batt_full = bkv.get("FullyCharged", "").lower() == "true"
                    ext_power = bkv.get("ExternalConnected", "").lower() == "true"

            apps = self.list_ios_sharing_apps(udid) if paired and device_class == "ios_modern" else []
            self.db.get_or_create_device_profile(udid, name, device_class, model, ios_ver)
            found.append(
                AppleDevice(
                    udid=udid,
                    name=name,
                    device_class=device_class,
                    model_name=model,
                    product_version=ios_ver,
                    battery_percent=batt,
                    battery_charging=batt_charging,
                    battery_full_charged=batt_full,
                    external_power_connected=ext_power,
                    total_bytes=total_b,
                    free_bytes=free_b,
                    paired=paired,
                    storage_available_known=free_space_known,
                    installed_media_apps=apps,
                )
            )
        return found

    def _detect_classic_ipods(self) -> list[AppleDevice]:
        user = os.environ.get("USER") or "user"
        roots = [
            Path(f"/media/{user}"),
            Path(f"/run/media/{user}"),
            Path("/mnt"),
            Path(f"/var/run/host/media/{user}"),
            Path(f"/var/run/host/run/media/{user}"),
            Path("/var/run/host/mnt"),
        ]
        found: list[AppleDevice] = []
        seen_real: set[Path] = set()
        for r in roots:
            if not r.is_dir():
                continue
            try:
                children = list(r.iterdir())
            except PermissionError:
                continue
            for mp in children:
                ipod_ctrl = mp / "iPod_Control"
                if ipod_ctrl.is_dir():
                    real_mp = mp.resolve()
                    if real_mp in seen_real:
                        continue
                    seen_real.add(real_mp)
                    stat = shutil.disk_usage(mp)
                    udid = f"IPOD-{mp.name.upper()}"
                    name = mp.name or "iPod Classic"
                    self.db.get_or_create_device_profile(udid, name, "ipod_classic", "iPod Classic / Nano", "iPod OS")
                    found.append(
                        AppleDevice(
                            udid=udid,
                            name=name,
                            device_class="ipod_classic",
                            model_name="Klassischer iPod (Massenspeicher)",
                            product_version="iTunesDB",
                            total_bytes=stat.total,
                            free_bytes=stat.free,
                            paired=True,
                            storage_available_known=True,
                            mount_point=str(mp),
                        )
                    )
        return found

    @staticmethod
    def _parse_kv(text: str) -> dict[str, str]:
        res: dict[str, str] = {}
        for line in text.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                res[k.strip()] = v.strip()
        return res

    def pair_ios_device(self, udid: str) -> tuple[bool, str]:
        rc, out, err = _run_cmd(["idevicepair", "-u", udid, "pair"], timeout=15)
        if rc == 0:
            return True, out or "Gerät erfolgreich gekoppelt."
        return False, err or out or "Kopplung fehlgeschlagen. Bitte Gerät entsperren und 'Diesem Computer vertrauen' antippen."

    def list_ios_sharing_apps(self, udid: str) -> list[tuple[str, str]]:
        if not _has_cmd("ifuse"):
            return [(k, v) for k, v in KNOWN_IOS_MEDIA_APPS.items()]
        rc, out, _ = _run_cmd(["ifuse", "-u", udid, "--list-apps"], timeout=10)
        if rc != 0 or not out:
            return []
        apps: list[tuple[str, str]] = []
        reader = csv.reader(out.splitlines())
        for row in reader:
            if not row or row[0] == "CFBundleIdentifier":
                continue
            bundle_id = row[0].strip()
            display = row[2].strip() if len(row) > 2 else bundle_id
            apps.append((bundle_id, display))
        return apps

    # ---------------- Synchronisierungs-Auswahl berechnen ----------------
    def build_sync_plan(self, udid: str) -> dict[str, Any]:
        """Berechnet anhand des Geräteprofils genau die Musik-Tracks, Playlists und Podcast-Episoden für den Sync."""
        with self.db._connect() as conn:
            row = conn.execute("SELECT * FROM device_profiles WHERE udid = ?", (udid,)).fetchone()
        if not row:
            raise ValueError(f"Kein Geräteprofil für {udid} gefunden.")
        profile = dict(row)

        tracks: list[dict[str, Any]] = []
        playlists_to_export: list[tuple[str, list[dict[str, Any]]]] = []

        if profile["sync_music"]:
            mode = profile["sync_music_mode"]
            if mode == "all":
                tracks.extend(self.db.list_tracks(media_kind="music"))
                for pl in self.db.list_playlists():
                    playlists_to_export.append((pl["name"], self.db.list_tracks(playlist_id=int(pl["id"]))))
            elif mode == "checked":
                tracks.extend(self.db.list_tracks(media_kind="music", only_checked=True))
            elif mode == "selected_playlists":
                sel_ids = set(json.loads(profile.get("selected_playlists_json") or "[]"))
                seen_ids: set[int] = set()
                for pl in self.db.list_playlists():
                    if int(pl["id"]) in sel_ids:
                        pl_tracks = self.db.list_tracks(playlist_id=int(pl["id"]))
                        playlists_to_export.append((pl["name"], pl_tracks))
                        for t in pl_tracks:
                            if int(t["id"]) not in seen_ids:
                                seen_ids.add(int(t["id"]))
                                tracks.append(t)

        # Filme & Videos (eigenständige iTunes-Medienkategorie)
        if profile.get("sync_videos", 1):
            v_mode = profile.get("sync_videos_mode", "all")
            v_tracks = self.db.list_tracks(
                media_kind="video",
                only_checked=(v_mode == "checked"),
            )
            existing_ids = {int(t["id"]) for t in tracks}
            for vt in v_tracks:
                if int(vt["id"]) not in existing_ids:
                    tracks.append(vt)
                    existing_ids.add(int(vt["id"]))

        # Hörbücher (eigenständige iTunes-Medienkategorie)
        if profile.get("sync_audiobooks", 1):
            ab_mode = profile.get("sync_audiobooks_mode", "all")
            ab_tracks = self.db.list_tracks(
                media_kind="audiobook",
                only_checked=(ab_mode == "checked"),
            )
            existing_ids = {int(t["id"]) for t in tracks}
            for abt in ab_tracks:
                if int(abt["id"]) not in existing_ids:
                    tracks.append(abt)
                    existing_ids.add(int(abt["id"]))

        episodes: list[dict[str, Any]] = []
        if profile["sync_podcasts"]:
            pod_mode = profile["sync_podcasts_mode"]
            sel_pods = set(json.loads(profile.get("selected_podcasts_json") or "[]"))
            pod_selection_mode = str(profile.get("podcast_selection_mode") or "all")

            if pod_mode.startswith("global_last_"):
                # Die N neuesten Episoden über ALLE (bzw. ausgewählten) Podcasts hinweg
                try:
                    global_n = int(pod_mode.split("_")[-1])
                except ValueError:
                    global_n = 10
                all_dl_eps = self.db.list_episodes(only_downloaded=True)
                if pod_selection_mode == "selected":
                    all_dl_eps = [e for e in all_dl_eps if int(e["podcast_id"]) in sel_pods]
                if profile.get("remove_played_podcasts_on_sync"):
                    all_dl_eps = [e for e in all_dl_eps if not e.get("played")]
                episodes = all_dl_eps[:global_n]
            else:
                all_pods = self.db.list_podcasts()
                for pod in all_pods:
                    pid = int(pod["id"])
                    if pod_selection_mode == "selected" and pid not in sel_pods:
                        continue
                    pod_eps = self.db.list_episodes(podcast_id=pid, only_downloaded=True)
                    if pod_mode == "unplayed":
                        pod_eps = [e for e in pod_eps if not e.get("played")]
                    elif pod_mode.startswith("last_unplayed_"):
                        pod_eps = [e for e in pod_eps if not e.get("played")]
                        try:
                            n = int(pod_mode.split("_")[-1])
                            pod_eps = pod_eps[:n]
                        except ValueError:
                            pass
                    elif pod_mode.startswith("last_"):
                        try:
                            n = int(pod_mode.split("_")[1])
                            pod_eps = pod_eps[:n]
                        except ValueError:
                            pass
                    if profile.get("remove_played_podcasts_on_sync"):
                        pod_eps = [e for e in pod_eps if not e.get("played")]
                    episodes.extend(pod_eps)

        return {
            "profile": profile,
            "tracks": tracks,
            "playlists": playlists_to_export,
            "episodes": episodes,
        }

    # ---------------- Synchronisierung ausführen (inkl. Zwei-Wege-Status-Sync & On-the-fly Transcoding) ----------------
    def sync_device(
        self,
        device: AppleDevice,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> dict[str, Any]:
        # Die erste iPod-touch-Generation benötigt eine historische iTunesDB-/Firmware-
        # Kombination, die hier weder erkannt noch auf Hardware validiert ist. Fail closed:
        # keinesfalls den modernen AFC-/App-Container-Pfad dafür verwenden.
        if device.device_class == "ios_legacy":
            message = tr("dev.legacy_sync_blocked")
            self.db.record_sync_log(device.udid, device.name, "error", 0, 0, message)
            raise RuntimeError(message)
        if device.device_class == "ios_unknown":
            message = tr("dev.unknown_sync_blocked")
            self.db.record_sync_log(device.udid, device.name, "error", 0, 0, message)
            raise RuntimeError(message)
        if device.device_class not in ("ios_modern", "ipod_classic"):
            raise RuntimeError(f"Unbekannte Geräteklasse: {device.device_class}")

        # Vor der Planberechnung: Profil laden, damit 2-Wege-Status-Sync ZUERST rückwärts ausgeführt werden kann!
        with self.db._connect() as conn:
            row = conn.execute("SELECT * FROM device_profiles WHERE udid = ?", (device.udid,)).fetchone()
        if not row:
            raise ValueError(f"Kein Geräteprofil für {device.udid} gefunden.")
        initial_profile = dict(row)

        if device.device_class == "ipod_classic":
            return self._sync_classic_ipod(device, initial_profile, progress_cb)
        return self._sync_modern_ios(device, initial_profile, progress_cb)

    def _pull_two_way_status_ios(self, udid: str, mount_dir: Path) -> dict[str, int]:
        """
        Zwei-Wege-Status-Sync vom iPhone/iPad zurück nach TuneSync:
        1. Liest VLC (`MediaLibrary.sqlite`), BookPlayer-Progress oder `.tunesync_state.json` im App-Container aus
           (Gespielt-Status, Wiedergabeposition/Bookmark, Play-Count & Sterne-Bewertung).
        2. Erkennt auf dem iPhone in VLC/BookPlayer/foobar2000 manuell gelöschte Podcast-Episoden
           anhand von `device_synced_items` und markiert sie in TuneSync automatisch als 'Gespielt'!
        """
        stats = {"episodes_marked_played": 0, "positions_updated": 0, "tracks_updated": 0}
        sync_root = mount_dir / "TuneSync"

        # A) VLC MediaLibrary.sqlite im App-Dokumentencontainer (oder Library/MediaLibrary.sqlite) prüfen
        vlc_playback_by_filename: dict[str, dict[str, float]] = {}
        for db_cand in list(mount_dir.glob("**/MediaLibrary.sqlite"))[:3]:
            try:
                with sqlite3.connect(f"file:{db_cand}?mode=ro", uri=True) as vconn:
                    vconn.row_factory = sqlite3.Row
                    tables = {
                        r[0]
                        for r in vconn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                    }
                    # VLC-iOS Schema (ZFILE + ZMOVIE / ZMEDIA)
                    if "ZFILE" in tables and "ZMOVIE" in tables:
                        rows = vconn.execute(
                            """
                            SELECT f.ZPATH AS path, m.ZPLAYCOUNT AS play_count,
                                   m.ZLASTPOSITION AS last_pos, m.ZDURATION AS duration
                            FROM ZFILE f
                            LEFT JOIN ZMOVIE m ON f.ZMOVIE = m.Z_PK
                            WHERE f.ZPATH IS NOT NULL
                            """
                        ).fetchall()
                        for r in rows:
                            fn = Path(str(r["path"])).name
                            pc = int(r["play_count"] or 0)
                            lp = float(r["last_pos"] or 0.0)
                            dur = float(r["duration"] or 0.0)
                            # VLC speichert ZLASTPOSITION oft als 0.0..1.0 Fortschritt oder Millisekunden
                            progress_ratio = lp if 0.0 <= lp <= 1.0 else ((lp / dur) if dur > 0 else 0.0)
                            pos_sec = (lp * (dur / 1000.0 if dur > 10000 else dur)) if 0.0 < lp <= 1.0 and dur > 0 else (lp / 1000.0 if lp > 10000 else lp)
                            vlc_playback_by_filename[fn] = {
                                "play_count": pc,
                                "progress_ratio": progress_ratio,
                                "position_sec": max(0.0, pos_sec),
                            }
            except Exception:
                pass

        # B) Offene JSON-Statusdatei (.tunesync_state.json / BookPlayer / Companion-Export) prüfen
        # WICHTIG: Unveränderte Ausgangseinträge unseres eigenen Sync-Manifests nicht mit externen Updates verwechseln!
        companion_state: dict[str, dict[str, Any]] = {}
        for state_file in (sync_root / ".tunesync_state.json", mount_dir / ".tunesync_state.json"):
            if state_file.is_file():
                try:
                    payload = json.loads(state_file.read_text(encoding="utf-8"))
                    is_own_manifest = str(payload.get("generator", "")).startswith("TuneSync Linux")
                    for entry in payload.get("items", []):
                        key_fn = Path(str(entry.get("file") or entry.get("filename") or "")).name
                        if not key_fn:
                            continue
                        if is_own_manifest and not entry.get("updated_on_device"):
                            continue
                        companion_state[key_fn] = entry
                except Exception:
                    pass

        # C) Zuvor synchronisierte Podcast-Episoden abgleichen (inkl. "Auf iPhone gelöscht => Gespielt")
        prev_ep_items = self.db.list_device_synced_items(udid, "episode")
        if prev_ep_items:
            all_eps_by_id = {int(e["id"]): e for e in self.db.list_episodes()}
            for item in prev_ep_items:
                ep_id = int(item["item_id"])
                rel_p = item["device_rel_path"]
                dev_file = sync_root / rel_p
                fn = dev_file.name
                ep_row = all_eps_by_id.get(ep_id)
                if not ep_row:
                    continue

                # 1. Datei wurde vom Nutzer in der iOS-App gelöscht -> als gehört markieren
                if sync_root.exists() and not dev_file.exists():
                    if not ep_row.get("played"):
                        self.db.mark_episode_played(ep_id, True, float(ep_row.get("duration_sec") or 0.0))
                        stats["episodes_marked_played"] += 1
                    continue

                # 2. VLC / Companion Fortschritt oder Playcount vorhanden
                st = companion_state.get(fn) or vlc_playback_by_filename.get(fn)
                if st:
                    played_flag = bool(st.get("played")) or int(st.get("play_count", 0)) >= 1 or float(st.get("progress_ratio", 0.0)) >= 0.92
                    pos_s = float(st.get("position_sec") or 0.0)
                    if played_flag and not ep_row.get("played"):
                        self.db.mark_episode_played(ep_id, True, pos_s)
                        stats["episodes_marked_played"] += 1
                    elif pos_s > float(ep_row.get("playback_position_sec") or 0.0) + 5.0:
                        self.db.mark_episode_played(ep_id, bool(ep_row.get("played")), pos_s)
                        stats["positions_updated"] += 1

        # D) Zuvor synchronisierte Musik-Tracks abgleichen (Play-Count & Rating zurückschreiben)
        prev_track_items = self.db.list_device_synced_items(udid, "track")
        for item in prev_track_items:
            tid = int(item["item_id"])
            fn = Path(item["device_rel_path"]).name
            st = companion_state.get(fn) or vlc_playback_by_filename.get(fn)
            if not st:
                continue
            tr = self.db.get_track(tid)
            if not tr:
                continue
            updated = False
            dev_pc = int(st.get("play_count") or 0)
            if dev_pc > int(tr.get("play_count") or 0):
                self.db.set_track_play_count(tid, dev_pc)
                updated = True
            if "rating" in st and int(st["rating"]) != int(tr.get("rating") or 0):
                self.db.set_track_rating(tid, int(st["rating"]))
                updated = True
            if updated:
                stats["tracks_updated"] += 1

        return stats

    def _write_ios_state_manifest(
        self,
        sync_root: Path,
        synced_tracks: list[tuple[dict[str, Any], Path]],
        synced_episodes: list[tuple[dict[str, Any], Path]],
    ) -> None:
        """Schreibt `.tunesync_state.json` mit aktuellem Status auf das Gerät (für 2-Wege-Sync & Dritt-Tools)."""
        items: list[dict[str, Any]] = []
        for t, dest in synced_tracks:
            items.append(
                {
                    "type": "track",
                    "id": int(t["id"]),
                    "filename": dest.name,
                    "rel_path": str(dest.relative_to(sync_root)),
                    "play_count": int(t.get("play_count") or 0),
                    "rating": int(t.get("rating") or 0),
                }
            )
        for ep, dest in synced_episodes:
            items.append(
                {
                    "type": "episode",
                    "id": int(ep["id"]),
                    "filename": dest.name,
                    "rel_path": str(dest.relative_to(sync_root)),
                    "played": bool(ep.get("played")),
                    "position_sec": float(ep.get("playback_position_sec") or 0.0),
                }
            )
        manifest_path = sync_root / ".tunesync_state.json"
        manifest_path.write_text(
            json.dumps({"generator": "TuneSync Linux 1.2.0", "items": items}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _sync_modern_ios(
        self,
        device: AppleDevice,
        initial_profile: dict[str, Any],
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> dict[str, Any]:
        app_id = initial_profile.get("target_ios_app") or "org.videolan.vlc-ios"

        is_simulated = device.udid.startswith("SIM-")
        temp_mnt: Optional[Path] = None
        if is_simulated and device.mount_point:
            mount_dir = Path(device.mount_point) / app_id
            mount_dir.mkdir(parents=True, exist_ok=True)
        else:
            base_tmp = (Path.home() / ".cache" / "tunesync_mnt") if is_running_in_flatpak() else None
            if base_tmp:
                base_tmp.mkdir(parents=True, exist_ok=True)
            temp_mnt = Path(tempfile.mkdtemp(prefix="tunesync_ios_", dir=str(base_tmp) if base_tmp else None))
            rc, _, err = _run_cmd(["ifuse", "-u", device.udid, "--documents", app_id, str(temp_mnt)], timeout=20)
            if rc != 0:
                shutil.rmtree(temp_mnt, ignore_errors=True)
                msg = (
                    f"Konnte App-Ordner '{app_id}' nicht über ifuse einbinden: {err}. "
                    "Stelle sicher, dass die Ziel-App (z. B. VLC oder foobar2000) auf dem iPhone installiert ist."
                )
                self.db.record_sync_log(device.udid, device.name, "error", 0, 0, msg)
                raise RuntimeError(msg)
            mount_dir = temp_mnt

        copied = 0
        removed = 0
        transcoded_count = 0
        two_way_stats = {"episodes_marked_played": 0, "positions_updated": 0, "tracks_updated": 0}
        try:
            # Schritt 1: Zwei-Wege-Status-Sync VOM iPhone ZU TuneSync (bevor der Sync-Plan berechnet wird!)
            if initial_profile.get("two_way_status_sync", 1):
                if progress_cb:
                    progress_cb(0, 100, "Zwei-Wege-Status: Lese Wiedergabestatus vom Gerät …")
                two_way_stats = self._pull_two_way_status_ios(device.udid, mount_dir)

            # Schritt 2: Sync-Plan mit aktualisiertem Gespielt-/Smart-Playlist-Status berechnen
            plan = self.build_sync_plan(device.udid)
            profile = plan["profile"]
            do_transcode = bool(profile.get("transcode_for_device", 0))
            transcode_kbps = int(profile.get("transcode_bitrate_kbps") or 192)

            sync_root = mount_dir / "TuneSync"
            music_root = sync_root / "Music"
            movies_root = sync_root / "Movies"
            audiobooks_root = sync_root / "Audiobooks"
            podcast_root = sync_root / "Podcasts"
            playlist_root = sync_root / "Playlists"
            for rdir in (music_root, movies_root, audiobooks_root, podcast_root, playlist_root):
                rdir.mkdir(parents=True, exist_ok=True)

            tracks = plan["tracks"]
            episodes = plan["episodes"]
            playlists = plan["playlists"]
            total_steps = max(1, len(tracks) + len(episodes) + len(playlists))
            step = 0

            expected_music_files: set[Path] = set()
            synced_track_manifest: list[tuple[int, str]] = []
            synced_track_pairs: list[tuple[dict[str, Any], Path]] = []
            override_names: dict[int, str] = {}

            for t in tracks:
                step += 1
                src = Path(t["file_path"])
                if progress_cb:
                    progress_cb(step, total_steps, f"Musik: {t['title']}")
                if not src.is_file():
                    continue
                mkind = t.get("media_kind") or "music"
                needs_conv = mkind != "video" and do_transcode and src.suffix.lower() in TRANSCODE_SOURCE_EXTENSIONS
                target_name = src.with_suffix(".mp3").name if needs_conv and shutil.which("ffmpeg") else src.name
                if mkind == "video":
                    sub_folder = _safe_rel_name(t.get("show_name") or t.get("album") or "")
                    dest = (movies_root / sub_folder / target_name) if sub_folder and sub_folder != "Unknown" else (movies_root / target_name)
                elif mkind == "audiobook":
                    dest = audiobooks_root / _safe_rel_name(t.get("artist") or "Author") / target_name
                else:
                    dest = (
                        music_root
                        / _safe_rel_name(t.get("artist") or "Unknown")
                        / _safe_rel_name(t.get("album") or "Unknown")
                        / target_name
                    )
                if not dest.exists() or (not needs_conv and dest.stat().st_size != src.stat().st_size):
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if needs_conv:
                        did_conv, actual_dest = transcode_audio_for_device(src, dest, bitrate_kbps=transcode_kbps, codec="mp3")
                        dest = actual_dest
                        if did_conv:
                            transcoded_count += 1
                    else:
                        shutil.copy2(src, dest)
                    copied += 1

                expected_music_files.add(dest)
                override_names[int(t["id"])] = dest.name
                synced_track_manifest.append((int(t["id"]), str(dest.relative_to(sync_root))))
                synced_track_pairs.append((t, dest))

            # Nicht mehr ausgewählte Medien vom Gerät entfernen
            for flag_key, rdir in (
                ("sync_music", music_root),
                ("sync_videos", movies_root),
                ("sync_audiobooks", audiobooks_root),
            ):
                if profile.get(flag_key, 1):
                    for existing in list(rdir.rglob("*")):
                        if existing.is_file() and existing not in expected_music_files:
                            existing.unlink(missing_ok=True)
                            removed += 1
            self.db.replace_device_synced_items(device.udid, "track", synced_track_manifest)

            # M3U8 Playlists schreiben
            for existing_pl in playlist_root.glob("*.m3u8"):
                existing_pl.unlink(missing_ok=True)
            for pl_name, pl_tracks in playlists:
                step += 1
                if progress_cb:
                    progress_cb(step, total_steps, f"Wiedergabeliste: {pl_name}")
                pl_file = playlist_root / f"{_safe_rel_name(pl_name)}.m3u8"
                MediaLibraryManager.export_m3u_playlist(
                    pl_name,
                    pl_tracks,
                    pl_file,
                    relative_prefix="../Music",
                    override_filenames=override_names,
                )

            # Podcasts synchronisieren (inkl. Auto-Cleanup gespielter Episoden)
            expected_podcast_files: set[Path] = set()
            synced_ep_manifest: list[tuple[int, str]] = []
            synced_ep_pairs: list[tuple[dict[str, Any], Path]] = []

            for ep in episodes:
                step += 1
                src = Path(ep["local_path"])
                if progress_cb:
                    progress_cb(step, total_steps, f"Podcast: {ep['title']}")
                if not src.is_file():
                    continue
                dest = podcast_root / _safe_rel_name(ep.get("podcast_title") or "Podcasts") / src.name
                expected_podcast_files.add(dest)
                if not dest.exists() or dest.stat().st_size != src.stat().st_size:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dest)
                    copied += 1
                synced_ep_manifest.append((int(ep["id"]), str(dest.relative_to(sync_root))))
                synced_ep_pairs.append((ep, dest))

            if profile["sync_podcasts"]:
                for existing in list(podcast_root.rglob("*")):
                    if existing.is_file() and existing not in expected_podcast_files:
                        existing.unlink(missing_ok=True)
                        removed += 1
                self.db.replace_device_synced_items(device.udid, "episode", synced_ep_manifest)

            self._write_ios_state_manifest(sync_root, synced_track_pairs, synced_ep_pairs)

            two_way_note = ""
            if any(two_way_stats.values()):
                two_way_note = (
                    f" | Zwei-Wege-Sync: {two_way_stats['episodes_marked_played']} Episoden vom Gerät als gehört übernommen, "
                    f"{two_way_stats['tracks_updated']} Titel-Zähler/Wertungen aktualisiert"
                )
            conv_note = f" ({transcoded_count} on-the-fly konvertiert)" if transcoded_count else ""
            summary = (
                f"Sync mit {device.name} ({app_id}) abgeschlossen: "
                f"{copied} Dateien übertragen{conv_note}, {removed} veraltete/gehörte Dateien entfernt{two_way_note}."
            )
            self.db.record_sync_log(device.udid, device.name, "success", copied, removed, summary)
            return {
                "status": "success",
                "copied": copied,
                "removed": removed,
                "transcoded": transcoded_count,
                "two_way": two_way_stats,
                "summary": summary,
                "target_path": str(sync_root),
            }
        finally:
            if temp_mnt is not None:
                umount_bin = "fusermount3" if _has_cmd("fusermount3") else ("fusermount" if _has_cmd("fusermount") else "")
                if umount_bin:
                    _run_cmd([umount_bin, "-u", str(temp_mnt)], timeout=10)
                shutil.rmtree(temp_mnt, ignore_errors=True)

    def _pull_two_way_status_classic_ipod(self, udid: str, mp: Path) -> dict[str, int]:
        """
        Zwei-Wege-Status-Sync für klassische iPods:
        - Liest `playcount`, `rating` (0..100 -> 0..5) und `bookmark_time` direkt über `libgpod` aus,
          ODER liest im Ordner-/Rockbox-Modus gelöschte Podcast-Episoden sowie `.tunesync_state.json`.
        """
        stats = {"episodes_marked_played": 0, "positions_updated": 0, "tracks_updated": 0}
        try:
            import gpod  # type: ignore

            itdb = gpod.itdb_parse(str(mp), None)
            if itdb is not None:
                tracks_by_key = {(t.get("artist") or "", t.get("title") or ""): t for t in self.db.list_tracks()}
                eps_by_key = {(e.get("podcast_title") or "", e.get("title") or ""): e for e in self.db.list_episodes()}
                for gtr in gpod.sw_get_tracks(itdb):
                    artist = getattr(gtr, "artist", "") or ""
                    title = getattr(gtr, "title", "") or ""
                    pcount = int(getattr(gtr, "playcount", 0) or 0)
                    recent_pc = int(getattr(gtr, "recent_playcount", 0) or 0)
                    total_pc = max(pcount, pcount + recent_pc)
                    stars = int(round(int(getattr(gtr, "rating", 0) or 0) / 20.0))
                    bmark_sec = float(getattr(gtr, "bookmark_time", 0) or 0) / 1000.0

                    if (artist, title) in eps_by_key:
                        ep = eps_by_key[(artist, title)]
                        if total_pc >= 1 and not ep.get("played"):
                            self.db.mark_episode_played(int(ep["id"]), True, bmark_sec)
                            stats["episodes_marked_played"] += 1
                        elif bmark_sec > float(ep.get("playback_position_sec") or 0.0) + 5.0:
                            self.db.mark_episode_played(int(ep["id"]), bool(ep.get("played")), bmark_sec)
                            stats["positions_updated"] += 1
                    elif (artist, title) in tracks_by_key:
                        tr = tracks_by_key[(artist, title)]
                        changed = False
                        if total_pc > int(tr.get("play_count") or 0):
                            self.db.set_track_play_count(int(tr["id"]), total_pc)
                            changed = True
                        if 0 < stars <= 5 and stars != int(tr.get("rating") or 0):
                            self.db.set_track_rating(int(tr["id"]), stars)
                            changed = True
                        if changed:
                            stats["tracks_updated"] += 1
                return stats
        except ImportError:
            pass

        # Fallback für Ordner-/Rockbox-Modus: Prüfe gelöschte Podcast-Dateien + .tunesync_state.json
        prev_eps = self.db.list_device_synced_items(udid, "episode")
        if prev_eps:
            all_eps = {int(e["id"]): e for e in self.db.list_episodes()}
            for item in prev_eps:
                ep_id = int(item["item_id"])
                dev_f = mp / item["device_rel_path"]
                ep = all_eps.get(ep_id)
                if ep and not dev_f.exists() and not ep.get("played"):
                    self.db.mark_episode_played(ep_id, True, float(ep.get("duration_sec") or 0.0))
                    stats["episodes_marked_played"] += 1
        return stats

    def _sync_classic_ipod(
        self,
        device: AppleDevice,
        initial_profile: dict[str, Any],
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> dict[str, Any]:
        mp = Path(device.mount_point)
        if not mp.is_dir():
            raise RuntimeError(f"iPod-Mountpunkt {mp} ist nicht erreichbar.")

        two_way_stats = {"episodes_marked_played": 0, "positions_updated": 0, "tracks_updated": 0}
        if initial_profile.get("two_way_status_sync", 1):
            two_way_stats = self._pull_two_way_status_classic_ipod(device.udid, mp)

        plan = self.build_sync_plan(device.udid)
        profile = plan["profile"]
        # Klassische iPods unterstützen KEIN FLAC/OGG nativ -> bei aktiviertem Schalter (oder FLAC) via FFmpeg wandeln
        do_transcode = bool(profile.get("transcode_for_device", 1))
        transcode_kbps = int(profile.get("transcode_bitrate_kbps") or 192)

        tracks = plan["tracks"]
        episodes = plan["episodes"]
        copied = 0
        removed = 0
        transcoded_count = 0

        # Wenn python3-gpod (libgpod) auf dem Zielsystem installiert ist, echte iTunesDB schreiben:
        try:
            import gpod  # type: ignore

            itdb = gpod.itdb_parse(str(mp), None)
            if itdb is None:
                raise RuntimeError("iTunesDB konnte nicht über libgpod geöffnet werden.")
            existing_titles = {
                (gpod.itdb_track_get_artist(t) or "", gpod.itdb_track_get_title(t) or "")
                for t in gpod.sw_get_tracks(itdb)
            }
            master_pl = gpod.itdb_playlist_mpl(itdb)
            total = max(1, len(tracks) + len(episodes))
            idx = 0
            with tempfile.TemporaryDirectory(prefix="tunesync_ipod_conv_") as conv_tmp:
                for t in tracks:
                    idx += 1
                    if progress_cb:
                        progress_cb(idx, total, f"iPod Musik: {t['title']}")
                    key = (t.get("artist") or "", t.get("title") or "")
                    src = Path(t["file_path"])
                    if key in existing_titles or not src.is_file():
                        continue
                    src_for_ipod = src
                    if do_transcode and src.suffix.lower() in TRANSCODE_SOURCE_EXTENSIONS:
                        did_c, conv_file = transcode_audio_for_device(
                            src,
                            Path(conv_tmp) / src.with_suffix(".mp3").name,
                            bitrate_kbps=transcode_kbps,
                            codec="mp3",
                        )
                        src_for_ipod = conv_file
                        if did_c:
                            transcoded_count += 1
                    gtr = gpod.itdb_track_new()
                    gtr.title = t["title"]
                    gtr.artist = t["artist"]
                    gtr.album = t["album"]
                    gtr.genre = t.get("genre") or ""
                    gtr.rating = int(t.get("rating") or 0) * 20
                    gtr.playcount = int(t.get("play_count") or 0)
                    gtr.tracklen = int(float(t.get("duration_sec") or 0) * 1000)
                    gtr.mediatype = 1  # Audio
                    gpod.itdb_track_add(itdb, gtr, -1)
                    gpod.itdb_playlist_add_track(master_pl, gtr, -1)
                    gpod.itdb_cp_track_to_ipod(gtr, str(src_for_ipod), None)
                    copied += 1

                podcasts_pl = gpod.itdb_playlist_podcasts(itdb)
                for ep in episodes:
                    idx += 1
                    if progress_cb:
                        progress_cb(idx, total, f"iPod Podcast: {ep['title']}")
                    key = (ep.get("podcast_title") or "", ep.get("title") or "")
                    src = Path(ep["local_path"])
                    if key in existing_titles or not src.is_file():
                        continue
                    gtr = gpod.itdb_track_new()
                    gtr.title = ep["title"]
                    gtr.artist = ep.get("podcast_title") or "Podcast"
                    gtr.album = ep.get("podcast_title") or "Podcast"
                    gtr.genre = "Podcast"
                    gtr.mediatype = 4  # Podcast Flag in iTunesDB
                    gtr.remember_playback_position = 1
                    gpod.itdb_track_add(itdb, gtr, -1)
                    if podcasts_pl:
                        gpod.itdb_playlist_add_track(podcasts_pl, gtr, -1)
                    else:
                        gpod.itdb_playlist_add_track(master_pl, gtr, -1)
                    gpod.itdb_cp_track_to_ipod(gtr, str(src), None)
                    copied += 1

            gpod.itdb_write(itdb, None)
            summary = f"Klassischer iPod '{device.name}' über libgpod synchronisiert ({copied} neue Titel/Podcasts)."
            self.db.record_sync_log(device.udid, device.name, "success", copied, removed, summary)
            return {"status": "success", "copied": copied, "removed": removed, "two_way": two_way_stats, "summary": summary}
        except ImportError:
            # Fallback für Rockbox-iPods oder Systeme ohne python3-gpod: Strukturierter Ordner-Sync + 2-Wege-Manifest
            music_dir = mp / "Music"
            pod_dir = mp / "Podcasts"
            music_dir.mkdir(parents=True, exist_ok=True)
            pod_dir.mkdir(parents=True, exist_ok=True)
            synced_ep_manifest: list[tuple[int, str]] = []
            expected_pod_files: set[Path] = set()

            for t in tracks:
                src = Path(t["file_path"])
                if src.is_file():
                    needs_conv = do_transcode and src.suffix.lower() in TRANSCODE_SOURCE_EXTENSIONS
                    target_name = src.with_suffix(".mp3").name if needs_conv and shutil.which("ffmpeg") else src.name
                    dest = music_dir / _safe_rel_name(t["artist"]) / _safe_rel_name(t["album"]) / target_name
                    if not dest.exists():
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        if needs_conv:
                            did_c, dest = transcode_audio_for_device(src, dest, bitrate_kbps=transcode_kbps, codec="mp3")
                            if did_c:
                                transcoded_count += 1
                        else:
                            shutil.copy2(src, dest)
                        copied += 1
            for ep in episodes:
                src = Path(ep["local_path"])
                if src.is_file():
                    dest = pod_dir / _safe_rel_name(ep["podcast_title"]) / src.name
                    expected_pod_files.add(dest)
                    if not dest.exists():
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, dest)
                        copied += 1
                    synced_ep_manifest.append((int(ep["id"]), str(dest.relative_to(mp))))

            if profile["sync_podcasts"]:
                for existing in list(pod_dir.rglob("*")):
                    if existing.is_file() and existing not in expected_pod_files:
                        existing.unlink(missing_ok=True)
                        removed += 1
                self.db.replace_device_synced_items(device.udid, "episode", synced_ep_manifest)

            summary = (
                f"iPod '{device.name}' im Ordner-/Rockbox-Modus synchronisiert ({copied} Dateien übertragen, {removed} entfernt). "
                "Tipp: Für die originale Apple-iPod-Firmware unter Ubuntu 'python3-gpod' / 'libgpod4' installieren."
            )
            self.db.record_sync_log(device.udid, device.name, "success", copied, removed, summary)
            return {
                "status": "success",
                "copied": copied,
                "removed": removed,
                "transcoded": transcoded_count,
                "two_way": two_way_stats,
                "summary": summary,
            }

    # ---------------- iOS Backup, Restore & DCIM Fotos-Import ----------------
    def create_ios_backup(self, udid: str, dest_dir: Path | str) -> tuple[bool, str]:
        target = Path(dest_dir)
        target.mkdir(parents=True, exist_ok=True)
        if udid.startswith("SIM-"):
            marker = target / "Simulated_Backup_Manifest.json"
            marker.write_text(json.dumps({"udid": udid, "status": "ok", "created": self.db.now_iso()}), encoding="utf-8")
            return True, f"Simulations-Backup unter {target} erstellt."
        rc, out, err = _run_cmd(["idevicebackup2", "-u", udid, "backup", "--full", str(target)], timeout=1800)
        return (rc == 0), (out or err)

    def restore_ios_backup(self, udid: str, backup_dir: Path | str) -> tuple[bool, str]:
        """Stellt ein lokales iOS-Backup über `idevicebackup2 restore` wieder her."""
        source = Path(backup_dir)
        if not source.is_dir():
            return False, f"Backup-Ordner nicht gefunden: {source}"
        if udid.startswith("SIM-"):
            marker = source / "Simulated_Backup_Manifest.json"
            if marker.is_file():
                return True, f"Simulations-Backup aus {source} erfolgreich geprüft und wiederhergestellt."
            return True, f"Simulations-Wiederherstellung aus {source} abgeschlossen."
        rc, out, err = _run_cmd(
            ["idevicebackup2", "-u", udid, "restore", "--system", "--settings", str(source)],
            timeout=3600,
        )
        return (rc == 0), (out or err or "Backup-Wiederherstellung abgeschlossen.")

    def import_dcim_photos(self, device: AppleDevice, dest_dir: Path | str) -> tuple[bool, int, str]:
        """
        Importiert Kamera-Fotos und -Videos (HEIC, JPG, PNG, MOV, MP4) aus dem `DCIM`-Ordner
        eines gekoppelten iPhones/iPads über `ifuse` in einen lokalen Linux-Ordner.
        """
        target = Path(dest_dir)
        target.mkdir(parents=True, exist_ok=True)
        media_exts = {".jpg", ".jpeg", ".heic", ".heif", ".png", ".mov", ".mp4", ".m4v", ".dng"}

        is_sim = device.udid.startswith("SIM-")
        temp_mnt: Optional[Path] = None
        if is_sim and device.mount_point:
            dcim_dir = Path(device.mount_point) / "DCIM" / "100APPLE"
            dcim_dir.mkdir(parents=True, exist_ok=True)
            # Im Simulationsmodus eine kleine Beispiel-Kameradatei bereitstellen, falls leer
            sample_img = dcim_dir / "IMG_0001_DEMO.JPG"
            if not any(dcim_dir.iterdir()):
                sample_img.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9")
            root_dcim = Path(device.mount_point) / "DCIM"
        else:
            if not _has_cmd("ifuse"):
                return False, 0, "Paket 'ifuse' nicht gefunden."
            base_tmp = (Path.home() / ".cache" / "tunesync_mnt") if is_running_in_flatpak() else None
            if base_tmp:
                base_tmp.mkdir(parents=True, exist_ok=True)
            temp_mnt = Path(tempfile.mkdtemp(prefix="tunesync_dcim_", dir=str(base_tmp) if base_tmp else None))
            rc, _, err = _run_cmd(["ifuse", "-u", device.udid, str(temp_mnt)], timeout=20)
            if rc != 0:
                shutil.rmtree(temp_mnt, ignore_errors=True)
                return False, 0, f"DCIM-Mount fehlgeschlagen: {err}"
            root_dcim = temp_mnt / "DCIM"

        copied = 0
        try:
            if not root_dcim.is_dir():
                return False, 0, "Kein DCIM-Kameraordner auf dem Gerät gefunden."
            for f in sorted(root_dcim.rglob("*")):
                if f.is_file() and f.suffix.lower() in media_exts:
                    out_f = target / f.name
                    if not out_f.exists() or out_f.stat().st_size != f.stat().st_size:
                        shutil.copy2(f, out_f)
                        copied += 1
            return True, copied, f"{copied} Fotos/Videos importiert."
        finally:
            if temp_mnt is not None:
                umount_bin = "fusermount3" if _has_cmd("fusermount3") else ("fusermount" if _has_cmd("fusermount") else "")
                if umount_bin:
                    _run_cmd([umount_bin, "-u", str(temp_mnt)], timeout=10)
                shutil.rmtree(temp_mnt, ignore_errors=True)
