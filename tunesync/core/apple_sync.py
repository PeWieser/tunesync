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
from typing import Any, Callable, Optional

from .database import Database
from .library import MediaLibraryManager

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
    device_class: str  # "ios_modern" oder "ipod_classic"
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

    def battery_status_label(self) -> str:
        """Formatiert Akkustand + Ladezustand lesbar für Seitenleiste und Geräte-Header."""
        if self.battery_percent < 0:
            return "Akku: n/v"
        if self.battery_full_charged or (self.battery_percent >= 100 and self.external_power_connected):
            return f"🔌 {self.battery_percent}% (Vollständig geladen)"
        if self.battery_charging:
            return f"⚡ {self.battery_percent}% (Wird geladen)"
        if self.external_power_connected:
            return f"🔌 {self.battery_percent}% (Netzbetrieb)"
        icon = "🪫" if self.battery_percent <= 20 else "🔋"
        return f"{icon} {self.battery_percent}% (Entlädt / Akkubetrieb)"

    def battery_badge_short(self) -> str:
        if self.battery_percent < 0:
            return ""
        sym = "⚡" if (self.battery_charging or self.external_power_connected) else ("🪫" if self.battery_percent <= 20 else "🔋")
        return f"{sym}{self.battery_percent}%"


def _run_cmd(cmd: list[str], timeout: int = 20) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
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
            "idevice_id": shutil.which("idevice_id") is not None,
            "ideviceinfo": shutil.which("ideviceinfo") is not None,
            "idevicepair": shutil.which("idevicepair") is not None,
            "idevicebackup2": shutil.which("idevicebackup2") is not None,
            "ifuse": shutil.which("ifuse") is not None,
            "fusermount": (shutil.which("fusermount") or shutil.which("fusermount3")) is not None,
            "rsync": shutil.which("rsync") is not None,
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
                    name="iPhone (Simulations-Vorschau)",
                    device_class="ios_modern",
                    model_name="iPhone17,1 (iPhone 16 Pro)",
                    product_version="18.2",
                    battery_percent=88,
                    battery_charging=True,
                    battery_full_charged=False,
                    external_power_connected=True,
                    total_bytes=256 * 1024**3,
                    free_bytes=142 * 1024**3,
                    paired=True,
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
        if not shutil.which("idevice_id"):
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
            batt = -1
            batt_charging = False
            batt_full = False
            ext_power = False

            if paired and shutil.which("ideviceinfo"):
                rc_i, info_out, _ = _run_cmd(["ideviceinfo", "-u", udid], timeout=8)
                if rc_i == 0:
                    kv = self._parse_kv(info_out)
                    name = kv.get("DeviceName", name)
                    model = kv.get("ProductType", model)
                    ios_ver = kv.get("ProductVersion", "")

                rc_d, disk_out, _ = _run_cmd(
                    ["ideviceinfo", "-u", udid, "-q", "com.apple.disk_usage"],
                    timeout=8,
                )
                if rc_d == 0:
                    dkv = self._parse_kv(disk_out)
                    total_b = int(dkv.get("TotalDataCapacity") or dkv.get("TotalDiskCapacity") or 0)
                    free_b = int(dkv.get("TotalDataAvailable") or dkv.get("AmountDataAvailable") or 0)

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

            apps = self.list_ios_sharing_apps(udid) if paired else []
            self.db.get_or_create_device_profile(udid, name, "ios_modern", model, ios_ver)
            found.append(
                AppleDevice(
                    udid=udid,
                    name=name,
                    device_class="ios_modern",
                    model_name=model,
                    product_version=ios_ver,
                    battery_percent=batt,
                    battery_charging=batt_charging,
                    battery_full_charged=batt_full,
                    external_power_connected=ext_power,
                    total_bytes=total_b,
                    free_bytes=free_b,
                    paired=paired,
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
        ]
        found: list[AppleDevice] = []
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
        if not shutil.which("ifuse"):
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
                tracks = self.db.list_tracks()
                for pl in self.db.list_playlists():
                    playlists_to_export.append((pl["name"], self.db.list_tracks(playlist_id=int(pl["id"]))))
            elif mode == "checked":
                tracks = self.db.list_tracks(only_checked=True)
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

        episodes: list[dict[str, Any]] = []
        if profile["sync_podcasts"]:
            pod_mode = profile["sync_podcasts_mode"]
            sel_pods = set(json.loads(profile.get("selected_podcasts_json") or "[]"))

            if pod_mode.startswith("global_last_"):
                # Die N neuesten Episoden über ALLE (bzw. ausgewählten) Podcasts hinweg
                try:
                    global_n = int(pod_mode.split("_")[-1])
                except ValueError:
                    global_n = 10
                all_dl_eps = self.db.list_episodes(only_downloaded=True)
                if sel_pods:
                    all_dl_eps = [e for e in all_dl_eps if int(e["podcast_id"]) in sel_pods]
                if profile.get("remove_played_podcasts_on_sync"):
                    all_dl_eps = [e for e in all_dl_eps if not e.get("played")]
                episodes = all_dl_eps[:global_n]
            else:
                all_pods = self.db.list_podcasts()
                for pod in all_pods:
                    pid = int(pod["id"])
                    if sel_pods and pid not in sel_pods:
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

    # ---------------- Synchronisierung ausführen ----------------
    def sync_device(
        self,
        device: AppleDevice,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> dict[str, Any]:
        plan = self.build_sync_plan(device.udid)
        if device.device_class == "ipod_classic":
            return self._sync_classic_ipod(device, plan, progress_cb)
        return self._sync_modern_ios(device, plan, progress_cb)

    def _sync_modern_ios(
        self,
        device: AppleDevice,
        plan: dict[str, Any],
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> dict[str, Any]:
        profile = plan["profile"]
        app_id = profile.get("target_ios_app") or "org.videolan.vlc-ios"

        is_simulated = device.udid.startswith("SIM-")
        temp_mnt: Optional[Path] = None
        if is_simulated and device.mount_point:
            mount_dir = Path(device.mount_point) / app_id
            mount_dir.mkdir(parents=True, exist_ok=True)
        else:
            temp_mnt = Path(tempfile.mkdtemp(prefix="tunesync_ios_"))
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
        try:
            sync_root = mount_dir / "TuneSync"
            music_root = sync_root / "Music"
            podcast_root = sync_root / "Podcasts"
            playlist_root = sync_root / "Playlists"
            music_root.mkdir(parents=True, exist_ok=True)
            podcast_root.mkdir(parents=True, exist_ok=True)
            playlist_root.mkdir(parents=True, exist_ok=True)

            tracks = plan["tracks"]
            episodes = plan["episodes"]
            playlists = plan["playlists"]
            total_steps = max(1, len(tracks) + len(episodes) + len(playlists))
            step = 0

            expected_music_files: set[Path] = set()
            for t in tracks:
                step += 1
                src = Path(t["file_path"])
                if progress_cb:
                    progress_cb(step, total_steps, f"Musik: {t['title']}")
                if not src.is_file():
                    continue
                dest = (
                    music_root
                    / _safe_rel_name(t.get("artist") or "Unknown")
                    / _safe_rel_name(t.get("album") or "Unknown")
                    / src.name
                )
                expected_music_files.add(dest)
                if not dest.exists() or dest.stat().st_size != src.stat().st_size:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dest)
                    copied += 1

            # Nicht mehr ausgewählte Musik vom Gerät entfernen
            if profile["sync_music"]:
                for existing in list(music_root.rglob("*")):
                    if existing.is_file() and existing not in expected_music_files:
                        existing.unlink(missing_ok=True)
                        removed += 1

            # M3U8 Playlists schreiben
            for existing_pl in playlist_root.glob("*.m3u8"):
                existing_pl.unlink(missing_ok=True)
            for pl_name, pl_tracks in playlists:
                step += 1
                if progress_cb:
                    progress_cb(step, total_steps, f"Wiedergabeliste: {pl_name}")
                pl_file = playlist_root / f"{_safe_rel_name(pl_name)}.m3u8"
                MediaLibraryManager.export_m3u_playlist(pl_name, pl_tracks, pl_file, relative_prefix="../Music")

            # Podcasts synchronisieren (inkl. Auto-Cleanup gespielter Episoden)
            expected_podcast_files: set[Path] = set()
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

            if profile["sync_podcasts"]:
                for existing in list(podcast_root.rglob("*")):
                    if existing.is_file() and existing not in expected_podcast_files:
                        existing.unlink(missing_ok=True)
                        removed += 1

            summary = (
                f"Sync mit {device.name} ({app_id}) abgeschlossen: "
                f"{copied} Dateien übertragen, {removed} veraltete/gehörte Dateien entfernt."
            )
            self.db.record_sync_log(device.udid, device.name, "success", copied, removed, summary)
            return {
                "status": "success",
                "copied": copied,
                "removed": removed,
                "summary": summary,
                "target_path": str(sync_root),
            }
        finally:
            if temp_mnt is not None:
                umount_bin = shutil.which("fusermount") or shutil.which("fusermount3")
                if umount_bin:
                    _run_cmd([umount_bin, "-u", str(temp_mnt)], timeout=10)
                shutil.rmtree(temp_mnt, ignore_errors=True)

    def _sync_classic_ipod(
        self,
        device: AppleDevice,
        plan: dict[str, Any],
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> dict[str, Any]:
        mp = Path(device.mount_point)
        if not mp.is_dir():
            raise RuntimeError(f"iPod-Mountpunkt {mp} ist nicht erreichbar.")

        tracks = plan["tracks"]
        episodes = plan["episodes"]
        copied = 0
        removed = 0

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
            for t in tracks:
                idx += 1
                if progress_cb:
                    progress_cb(idx, total, f"iPod Musik: {t['title']}")
                key = (t.get("artist") or "", t.get("title") or "")
                if key in existing_titles or not Path(t["file_path"]).is_file():
                    continue
                gtr = gpod.itdb_track_new()
                gtr.title = t["title"]
                gtr.artist = t["artist"]
                gtr.album = t["album"]
                gtr.genre = t.get("genre") or ""
                gtr.tracklen = int(float(t.get("duration_sec") or 0) * 1000)
                gtr.mediatype = 1  # Audio
                gpod.itdb_track_add(itdb, gtr, -1)
                gpod.itdb_playlist_add_track(master_pl, gtr, -1)
                gpod.itdb_cp_track_to_ipod(gtr, str(t["file_path"]), None)
                copied += 1

            podcasts_pl = gpod.itdb_playlist_podcasts(itdb)
            for ep in episodes:
                idx += 1
                if progress_cb:
                    progress_cb(idx, total, f"iPod Podcast: {ep['title']}")
                key = (ep.get("podcast_title") or "", ep.get("title") or "")
                if key in existing_titles or not Path(ep["local_path"]).is_file():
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
                gpod.itdb_cp_track_to_ipod(gtr, str(ep["local_path"]), None)
                copied += 1

            gpod.itdb_write(itdb, None)
            summary = f"Klassischer iPod '{device.name}' über libgpod synchronisiert ({copied} neue Titel/Podcasts)."
            self.db.record_sync_log(device.udid, device.name, "success", copied, removed, summary)
            return {"status": "success", "copied": copied, "removed": removed, "summary": summary}
        except ImportError:
            # Fallback für Rockbox-iPods oder Systeme ohne python3-gpod: Strukturierter Ordner-Sync
            music_dir = mp / "Music"
            pod_dir = mp / "Podcasts"
            music_dir.mkdir(parents=True, exist_ok=True)
            pod_dir.mkdir(parents=True, exist_ok=True)
            for t in tracks:
                src = Path(t["file_path"])
                if src.is_file():
                    dest = music_dir / _safe_rel_name(t["artist"]) / _safe_rel_name(t["album"]) / src.name
                    if not dest.exists():
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, dest)
                        copied += 1
            for ep in episodes:
                src = Path(ep["local_path"])
                if src.is_file():
                    dest = pod_dir / _safe_rel_name(ep["podcast_title"]) / src.name
                    if not dest.exists():
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, dest)
                        copied += 1
            summary = (
                f"iPod '{device.name}' im Ordner-/Rockbox-Modus synchronisiert ({copied} Dateien). "
                "Tipp: Für die originale Apple-iPod-Firmware unter Ubuntu 'python3-gpod' / 'libgpod4' installieren."
            )
            self.db.record_sync_log(device.udid, device.name, "success", copied, removed, summary)
            return {"status": "success", "copied": copied, "removed": removed, "summary": summary}

    # ---------------- iOS Backup & Fotos-Import ----------------
    def create_ios_backup(self, udid: str, dest_dir: Path | str) -> tuple[bool, str]:
        target = Path(dest_dir)
        target.mkdir(parents=True, exist_ok=True)
        if udid.startswith("SIM-"):
            marker = target / "Simulated_Backup_Manifest.json"
            marker.write_text(json.dumps({"udid": udid, "status": "ok"}), encoding="utf-8")
            return True, f"Simulations-Backup unter {target} erstellt."
        rc, out, err = _run_cmd(["idevicebackup2", "-u", udid, "backup", "--full", str(target)], timeout=1800)
        return (rc == 0), (out or err)
