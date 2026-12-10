## App

**TuneSync** — a native Qt/PyQt6 media library in the style of classic iTunes for
Linux, with a podcast client, an online metadata and artwork editor, and two-way USB
synchronisation for iPhones, iPads and classic iPods.

- Upstream: https://github.com/PeWieser/tunesync
- License: MIT
- App-ID: `io.github.PeWieser.TuneSync`

## Packaging notes

- Runtime `org.kde.Platform//6.11` with `com.riverbankcomputing.PyQt.BaseApp//6.11`
  (PyQt6 provided by the BaseApp, WebEngine removed via `BASEAPP_REMOVE_WEBENGINE`).
- The full `libimobiledevice` stack is built from pinned release tarballs:
  `libusb`, `libplist`, `libimobiledevice-glue`, `libtatsu`, `libusbmuxd`,
  `libimobiledevice`.
- Python dependencies are pinned wheels with SHA256 in `python3-dependencies.json`;
  the build has no network access.
- `x-checker-data` is present for all six C libraries and for the app source itself.

## Sandbox permissions

- `--device=all` and `--filesystem=/media`, `/run/media`, `/mnt`:
  required to reach USB storage and mount points for iPods and camera imports.
- `--filesystem=/run/usbmuxd` plus `--system-talk-name=org.libimobiledevice.usbmuxd`:
  the sandboxed app talks to the host's `usbmuxd` daemon, which owns the USB device
  and its udev rules.
- `--filesystem=xdg-music`, `xdg-videos`, `xdg-pictures`, `xdg-download` and
  `~/Podcasts`: media locations the user selects in the app.

## Host dependency clarification

TuneSync is a fully self-contained media library, podcast client and metadata editor.
The complete `libimobiledevice` stack and all Python dependencies are built inside the
Flatpak. Apple device access goes through the socket exposed by the host's `usbmuxd`
service, which is the only supported way for a sandboxed application to talk to iOS
devices on Linux — the daemon owns the USB device and its udev rules. TuneSync does not
shell out to host binaries for any core feature; `ffmpeg` (video remuxing) and
`cdparanoia` (audio CD import) are optional fallbacks. Without a connected device, every
library, podcast and metadata feature works inside the sandbox.

## Tested

- Local `flatpak-builder` build for `x86_64`, installed and started.
- Library import, podcast subscription and playback verified inside the sandbox.
- AppStream validated with `flatpak-builder-lint appstream`; desktop file validated
  with `desktop-file-validate`.
