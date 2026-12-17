<p align="center">
  <img src="icons/harbour-galaxybuds-512.png" alt="Galaxy Buds for Sailfish OS Icon" width="128" />
</p>

<h1 align="center">harbour-galaxybuds</h1>

<p align="center">
  <strong>Native Sailfish OS Silica client for Samsung Galaxy Buds3 Pro</strong><br/>
  Pure QML + Python (PyOtherSide) &bull; Direct BlueZ 5 RFCOMM/SPP &bull; Active Cover
</p>

> **Latest Update (`v0.3.1` — December 17, 2026):** Fixed immediate disconnects after connecting (and `"Could not open SPP channel..."` errors) on Sailfish OS devices without `python3-dbus`/`sdptool` or with busy BlueZ profiles. Added a built-in pure-Python Bluetooth L2CAP SDP client to look up the exact Samsung `UUID_SPP_NEW` RFCOMM channel, removed the unsafe blind channel `[1..5]` fallback, hardened BlueZ `Profile1` disconnect handling against stale-callback races, and added wrapped status diagnostics plus a lightweight `~/.cache/harbour-galaxybuds/connection.log` trace. To update, run `git pull` inside your `harbour-galaxybuds` folder and re-run `./install.sh root@192.168.2.15` from your PC (or `devel-su ./install.sh` directly on your phone), then reopen the **Galaxy Buds** app.

---

## Overview

`harbour-galaxybuds` is a native Sailfish OS application built with **Sailfish Silica QML** and **Python 3 (`pyotherside`)** that lets you monitor and control **Samsung Galaxy Buds3 Pro** (`SM-R630`) — as well as compatible models (`Buds3`, `Buds2 Pro`, `Buds2`, `Buds FE`, `Buds Pro`) — directly from Sailfish OS without needing Android AppSupport or the Samsung Wearable app.

It implements Samsung's binary Bluetooth SPP protocol directly over **BlueZ 5 (`org.bluez.ProfileManager1`)** with an automatic direct Linux `AF_BLUETOOTH` RFCOMM socket fallback, matching the protocol specification from the open-source [GalaxyBudsClient](https://github.com/TimSchneeb/GalaxyBudsClient) project.

## Screenshots

Captured live on a Fairphone 5 running Sailfish OS 5.0:

<p align="center">
  <img src="screenshots/main-page.png" alt="Main Page - Battery & Noise Controls" width="320" />
  &nbsp;&nbsp;&nbsp;&nbsp;
  <img src="screenshots/controls-page.png" alt="Sound, Equalizer, Controls & Paired Devices" width="320" />
</p>

## Features

- **Native Sailfish OS Silica UI & Active Cover**
  - Seamlessly adapts to your active Sailfish Ambience theme and colors.
  - Active Cover displays live **Left / Right / Case** battery percentages, current Noise Control mode, and quick Cover Actions to cycle Noise Control modes or reconnect without opening the app.
- **Live Battery & Wearing Status**
  - Real-time Left earbud, Right earbud, and Charging Case battery levels, charging indicators, wearing placement (`In ear`, `Outside`, `In case`, `Closed case`, `Charging`), and firmware version.
- **Noise Controls (ANC / Ambient / Adaptive)**
  - Switch between **Off**, **Active Noise Canceling (ANC)**, **Ambient Sound**, and **Adaptive** mode.
  - Ambient sound volume slider (`Low` / `Medium` / `High`) and **Extra-high ambient volume** toggle.
  - **Voice detect** (auto-switches to ambient sound when speaking).
  - **Siren detect (Buds3 Pro)** (lets emergency sirens and alarms pass through).
  - **Noise controls with one earbud**.
- **Sound & Equalizer**
  - 6 built-in EQ presets: `Normal`, `Bass boost`, `Soft`, `Dynamic`, `Clear`, `Treble boost`.
  - **Gaming mode** (low-latency audio mode).
- **Android & Sailfish Media Playback Control**
  - Displays live **Now Playing** metadata (app name, song title, artist, album) for Android media players such as **YouTube Music** and Spotify (via `FP5-AppSupport`'s `/run/fp5-appsupport/media.sock`) as well as Sailfish OS MPRIS2 players.
  - Built-in **Previous / Play-Pause / Next** controls on the main page and Active Cover, plus an enable/disable toggle (**Control Android media players**) that coordinates with `fp5-appsupport-mediad` and BlueZ `mpris-proxy` so physical 1x/2x/3x stem pinches control Android playback even with the screen off.
  - Automatic pause on earbud removal also pauses active Android media playback when enabled.
- **Controls & Extras**
  - **Lock touch & pinch controls** on the Buds3 Pro stems.
  - **Individual stem pinch gestures:** Single pinch (**Play / Pause**), Double pinch (**Next track** / answer & end calls), Triple pinch (**Previous track**), and Pinch & hold (**Noise controls**).
  - **Auto-pause when earbud removed**.
  - **Ambient sound during calls** (sidetone).
  - **Seamless earbud connection**.
  - **Find my earbuds** (triggers audible ringing even while wearing).

## Architecture

| Component | Path | Role |
|---|---|---|
| Entry & state bridge | [`qml/harbour-galaxybuds.qml`](qml/harbour-galaxybuds.qml) | `ApplicationWindow`, `PyOtherSide` bridge, auto-connect on startup |
| Main Silica page | [`qml/pages/MainPage.qml`](qml/pages/MainPage.qml) | Battery gauges, Noise Controls, EQ, toggles, paired device list |
| Active Cover | [`qml/cover/CoverPage.qml`](qml/cover/CoverPage.qml) | Live battery summary & one-tap ANC cycling from Sailfish Home |
| Bluetooth SPP backend | [`python/buds_backend.py`](python/buds_backend.py) | Samsung binary SPP framing (`0xFD`/`0xDD`, CRC16-CCITT), 53-byte Buds3 Pro status decoder, BlueZ 5 `Profile1` + `AF_BLUETOOTH` RFCOMM |
| Launcher entry | [`harbour-galaxybuds.desktop`](harbour-galaxybuds.desktop) | Sailfish OS desktop launcher (`sailfish-qml harbour-galaxybuds`) |
| App icons | [`icons/`](icons/) | Custom Sailfish silhouette icons (`86x86`, `108x108`, `128x128`, `172x172`, `512x512`) |

## Requirements

On your Sailfish OS device:

- `libsailfishapp-launcher` (`/usr/bin/sailfish-qml`)
- `pyotherside-qml-plugin-python3-qt5`
- *(Optional)* `python3-dbus` & `python3-gobject` — used automatically when installed; if absent, the backend falls back seamlessly to Sailfish OS's built-in BlueZ D-Bus CLI + direct Linux `AF_BLUETOOTH` RFCOMM sockets.

Install missing packages via `pkcon`:

```bash
devel-su pkcon install libsailfishapp-launcher pyotherside-qml-plugin-python3-qt5
```

## Installation

### Option 1: Direct install on Sailfish OS

Copy this repository to your phone and run:

```bash
devel-su ./install.sh
```

### Option 2: Install over SSH from your PC

```bash
./install.sh root@192.168.2.15
```

### Usage

1. Pair your **Samsung Galaxy Buds3 Pro** in Sailfish OS **Settings → Bluetooth**.
2. Open **Galaxy Buds** from the App Grid.
3. The app automatically detects paired Galaxy Buds and opens the Bluetooth SPP control channel (or tap **Connect to Galaxy Buds** / select your device from the list).

## Credits & License

- Samsung Galaxy Buds binary SPP protocol constants, CRC16-CCITT table, and Buds3 Pro extended status payload layout are based on the open-source [TimSchneeb/GalaxyBudsClient](https://github.com/TimSchneeb/GalaxyBudsClient) project.
- Licensed under the **GNU General Public License v3.0** — see [LICENSE](LICENSE).
