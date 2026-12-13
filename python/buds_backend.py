#!/usr/bin/env python3
"""Native Sailfish OS Bluetooth SPP/RFCOMM backend for Samsung Galaxy Buds3 Pro
(also compatible with Buds3, Buds2 Pro, Buds2, Buds FE, Buds Pro).

Implements the exact binary SPP protocol from TimSchneeb/GalaxyBudsClient:
- SOM=0xFD, EOM=0xDD, 2-byte little-endian header, 1-byte MsgId, payload, 2-byte CRC16-CCITT
- Connects via BlueZ 5 ProfileManager1 (org.bluez.Profile1) on UUID
  2e73a4ad-332d-41fc-90e2-16bef06523f2 (Uuids.SppNew) with automatic fallback
  to direct Linux AF_BLUETOOTH RFCOMM sockets via ctypes.
"""

from __future__ import annotations

import ctypes
import os
import select
import struct
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import pyotherside  # type: ignore
except ImportError:
    pyotherside = None

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

# Exact UUIDs from GalaxyBudsClient/Model/Constants.cs
UUID_SPP_NEW = "2e73a4ad-332d-41fc-90e2-16bef06523f2"
UUID_SPP_STANDARD = "00001101-0000-1000-8000-00805f9b34fb"
UUID_SPP_LEGACY = "00001102-0000-1000-8000-00805f9b34fd"

PROFILE_OBJ_PATH = "/org/sailfishos/galaxybuds/profile"

# Exact framing bytes from GalaxyBudsClient/Message/SppMessageEnums.cs
SOM = 0xFD
EOM = 0xDD

# Exact MsgIds from GalaxyBudsClient/Message/SppMessageEnums.cs
MSG_DEBUG_GET_VERSION = 36
MSG_STATUS_UPDATED = 96
MSG_EXTENDED_STATUS_UPDATED = 97
MSG_VERSION_INFO = 99
MSG_PAUSE_MEDIA_WHEN_ONE_BUD_REMOVED = 108
MSG_SET_ANC_WITH_ONE_EARBUD = 111
MSG_NOISE_CONTROLS_UPDATE = 119
MSG_NOISE_CONTROLS = 120
MSG_SET_DETECT_CONVERSATIONS = 122
MSG_NOISE_REDUCTION_LEVEL = 131
MSG_AMBIENT_VOLUME = 132
MSG_EQUALIZER = 134
MSG_GAME_MODE = 135
MSG_MANAGER_INFO = 136
MSG_SET_SIDETONE = 139
MSG_LOCK_TOUCHPAD = 144
MSG_EXTRA_HIGH_AMBIENT = 150
MSG_FIND_MY_EARBUDS_START = 160
MSG_FIND_MY_EARBUDS_STOP = 161
MSG_FIND_MY_EARBUDS_ON_WEARING_START = 166
MSG_SET_SEAMLESS_CONNECTION = 175
MSG_UASC_SIREN_DETECT = 222

# Exact CRC16-CCITT table from GalaxyBudsClient/Utils/Crc16.cs (poly 0x1021, init 0x0000)
CRC16_TAB = (
    0, 4129, 8258, 12387, 16516, 20645, 24774, 28903, 33032, 37161, 41290,
    45419, 49548, 53677, 57806, 61935, 4657, 528, 12915, 8786, 21173, 17044, 29431, 25302,
    37689, 33560, 45947, 41818, 54205, 50076, 62463, 58334, 9314, 13379, 1056, 5121, 25830,
    29895, 17572, 21637, 42346, 46411, 34088, 38153, 58862, 62927, 50604, 54669, 13907,
    9842, 5649, 1584, 30423, 26358, 22165, 18100, 46939, 42874, 38681, 34616, 63455, 59390,
    55197, 51132, 18628, 22757, 26758, 30887, 2112, 6241, 10242, 14371, 51660, 55789,
    59790, 63919, 35144, 39273, 43274, 47403, 23285, 19156, 31415, 27286, 6769, 2640,
    14899, 10770, 56317, 52188, 64447, 60318, 39801, 35672, 47931, 43802, 27814, 31879,
    19684, 23749, 11298, 15363, 3168, 7233, 60846, 64911, 52716, 56781, 44330, 48395,
    36200, 40265, 32407, 28342, 24277, 20212, 15891, 11826, 7761, 3696, 65439, 61374,
    57309, 53244, 48923, 44858, 40793, 36728, 37256, 33193, 45514, 41451, 53516, 49453,
    61774, 57711, 4224, 161, 12482, 8419, 20484, 16421, 28742, 24679, 33721, 37784, 41979,
    46042, 49981, 54044, 58239, 62302, 689, 4752, 8947, 13010, 16949, 21012, 25207, 29270,
    46570, 42443, 38312, 34185, 62830, 58703, 54572, 50445, 13538, 9411, 5280, 1153, 29798,
    25671, 21540, 17413, 42971, 47098, 34713, 38840, 59231, 63358, 50973, 55100, 9939,
    14066, 1681, 5808, 26199, 30326, 17941, 22068, 55628, 51565, 63758, 59695, 39368,
    35305, 47498, 43435, 22596, 18533, 30726, 26663, 6336, 2273, 14466, 10403, 52093,
    56156, 60223, 64286, 35833, 39896, 43963, 48026, 19061, 23124, 27191, 31254, 2801,
    6864, 10931, 14994, 64814, 60687, 56684, 52557, 48554, 44427, 40424, 36297, 31782,
    27655, 23652, 19525, 15522, 11395, 7392, 3265, 61215, 65342, 53085, 57212, 44955,
    49082, 36825, 40952, 28183, 32310, 20053, 24180, 11923, 16050, 3793, 7920,
)

PLACEMENT_LABELS = {
    0: "Disconnected",
    1: "In ear",
    2: "Outside",
    3: "In case",
    4: "Closed case",
    5: "Charging",
}

NOISE_MODE_LABELS = {
    0: "Off",
    1: "ANC",
    2: "Ambient sound",
    3: "Adaptive",
}


def crc16_ccitt(data: bytes) -> int:
    crc = 0
    for b in data:
        crc = (CRC16_TAB[((crc >> 8) ^ b) & 0xFF] ^ (crc << 8)) & 0xFFFF
    return crc


def encode_spp_message(msg_id: int, payload: bytes = b"", is_response: bool = False) -> bytes:
    """Encode an SPP packet matching SppMessage.Encode() for Buds3 Pro."""
    size = 1 + len(payload) + 2  # MsgId + payload + CRC16
    header = size & 0x03FF
    if is_response:
        header |= 0x1000
    body = bytes([msg_id & 0xFF]) + payload
    crc = crc16_ccitt(body)
    return struct.pack("<BH", SOM, header) + body + struct.pack("<HB", crc, EOM)


def decode_spp_stream(buf: bytearray) -> List[Tuple[int, bytes]]:
    """Extract all complete valid SPP packets from a rolling stream buffer."""
    out: List[Tuple[int, bytes]] = []
    while len(buf) >= 6:
        som_idx = buf.find(SOM)
        if som_idx < 0:
            buf.clear()
            break
        if som_idx > 0:
            del buf[:som_idx]
        if len(buf) < 6:
            break

        header = struct.unpack_from("<H", buf, 1)[0]
        size = header & 0x03FF
        total = 1 + 2 + size + 1  # SOM + hdr(2) + (id+payload+crc) + EOM
        if size < 3 or size > 1020:
            del buf[0]
            continue
        if len(buf) < total:
            # Wait for more bytes from RFCOMM socket
            break

        if buf[total - 1] != EOM:
            del buf[0]
            continue

        msg_id = buf[3]
        payload_len = size - 3
        payload = bytes(buf[4 : 4 + payload_len])
        crc1 = buf[4 + payload_len]
        crc2 = buf[5 + payload_len]
        # Verify CRC (GalaxyBudsClient swaps crc1/crc2 before checking crc == 0)
        check_data = bytes([msg_id]) + payload + bytes([crc2, crc1])
        if crc16_ccitt(check_data) != 0:
            del buf[0]
            continue

        out.append((msg_id, payload))
        del buf[:total]
    return out


def _open_rfcomm_direct(mac: str, channel: int) -> int:
    """Fallback direct Linux AF_BLUETOOTH RFCOMM socket connect via libc ctypes."""
    AF_BLUETOOTH = 31
    SOCK_STREAM = 1
    BTPROTO_RFCOMM = 3

    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    fd = libc.socket(AF_BLUETOOTH, SOCK_STREAM, BTPROTO_RFCOMM)
    if fd < 0:
        return -1

    # Set 4s connect timeout via SO_SNDTIMEO / SO_RCVTIMEO
    tv = struct.pack("ll", 4, 0)
    libc.setsockopt(fd, 1, 21, tv, len(tv))  # SOL_SOCKET=1, SO_SNDTIMEO=21
    libc.setsockopt(fd, 1, 20, tv, len(tv))  # SO_RCVTIMEO=20

    # struct sockaddr_rc { sa_family_t rc_family; bdaddr_t rc_bdaddr[6] (reversed); uint8_t rc_channel; }
    mac_bytes = bytes(int(x, 16) for x in reversed(mac.split(":")))
    addr = struct.pack("<H6sBB", AF_BLUETOOTH, mac_bytes, channel & 0xFF, 0)
    rc = libc.connect(fd, addr, 10)
    if rc != 0:
        os.close(fd)
        return -1
    return fd


class _BluezSppProfile(dbus.service.Object):
    """org.bluez.Profile1 handler that receives connected RFCOMM file descriptors."""

    def __init__(self, bus: dbus.Bus, path: str, on_fd: Callable[[int, str], None], on_disc: Callable[[str], None]):
        super().__init__(bus, path)
        self._on_fd = on_fd
        self._on_disc = on_disc

    @dbus.service.method("org.bluez.Profile1", in_signature="", out_signature="")
    def Release(self) -> None:
        pass

    @dbus.service.method("org.bluez.Profile1", in_signature="oha{sv}", out_signature="")
    def NewConnection(self, device: str, fd: dbus.types.UnixFd, properties: Dict[str, Any]) -> None:
        raw_fd = fd.take()
        self._on_fd(raw_fd, str(device))

    @dbus.service.method("org.bluez.Profile1", in_signature="o", out_signature="")
    def RequestDisconnection(self, device: str) -> None:
        self._on_disc(str(device))


class GalaxyBudsController:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._fd: int = -1
        self._stop_rx = threading.Event()
        self._rx_thread: Optional[threading.Thread] = None
        self._dbus_thread: Optional[threading.Thread] = None
        self._glib_loop: Optional[GLib.MainLoop] = None
        self._bus: Optional[dbus.SystemBus] = None
        self._profile: Optional[_BluezSppProfile] = None
        self._profile_registered_uuid: str = ""
        self._pending_fd_event = threading.Event()
        self._pending_fd: int = -1

        self.state: Dict[str, Any] = {
            "connected": False,
            "connecting": False,
            "deviceName": "Galaxy Buds3 Pro",
            "deviceMac": "",
            "statusText": "Disconnected",
            "batteryL": -1,
            "batteryR": -1,
            "batteryCase": -1,
            "chargingL": False,
            "chargingR": False,
            "chargingCase": False,
            "placementL": "Disconnected",
            "placementR": "Disconnected",
            "noiseControlMode": 0,
            "noiseControlLabel": "Off",
            "ambientVolume": 1,
            "extraHighAmbient": False,
            "ancHigh": True,
            "ancWithOneEarbud": False,
            "voiceDetect": False,
            "sirenDetect": False,
            "equalizerMode": 0,
            "touchpadLock": False,
            "singleTapOn": True,
            "doubleTapOn": True,
            "tripleTapOn": True,
            "touchHoldOn": True,
            "doubleTapCallOn": True,
            "touchHoldCallOn": True,
            "gamingMode": False,
            "sidetone": False,
            "autoPause": False,
            "seamlessConnection": True,
            "findMyBuds": False,
            "lightingControl": 0,
            "firmware": "",
            "devices": [],
        }

        self._init_dbus_loop()

    def _emit(self) -> None:
        if pyotherside is not None:
            try:
                pyotherside.send("stateChanged", dict(self.state))
            except Exception:
                pass

    def _init_dbus_loop(self) -> None:
        try:
            dbus.mainloop.glib.threads_init()
            dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
            self._bus = dbus.SystemBus()
            self._glib_loop = GLib.MainLoop()
            self._dbus_thread = threading.Thread(target=self._glib_loop.run, daemon=True)
            self._dbus_thread.start()
        except Exception as exc:
            self.state["statusText"] = f"BlueZ D-Bus error: {exc}"

    def _on_profile_fd(self, fd: int, _dev_path: str) -> None:
        self._pending_fd = fd
        self._pending_fd_event.set()

    def _on_profile_disconnect(self, _dev_path: str) -> None:
        self.disconnect()

    def _ensure_profile(self, uuid: str) -> bool:
        if self._bus is None:
            return False
        try:
            mgr = dbus.Interface(
                self._bus.get_object("org.bluez", "/org/bluez"),
                "org.bluez.ProfileManager1",
            )
            if self._profile is not None and self._profile_registered_uuid != uuid:
                try:
                    mgr.UnregisterProfile(PROFILE_OBJ_PATH)
                except Exception:
                    pass
                self._profile.remove_from_connection()
                self._profile = None
                self._profile_registered_uuid = ""
            if self._profile is None:
                self._profile = _BluezSppProfile(
                    self._bus, PROFILE_OBJ_PATH, self._on_profile_fd, self._on_profile_disconnect
                )
                opts = {
                    "Role": "client",
                    "AutoConnect": dbus.Boolean(False),
                }
                mgr.RegisterProfile(PROFILE_OBJ_PATH, uuid, opts)
                self._profile_registered_uuid = uuid
            return True
        except Exception:
            return False

    def list_devices(self) -> List[Dict[str, Any]]:
        """Return paired Bluetooth devices from BlueZ, prioritizing Galaxy Buds."""
        devices: List[Dict[str, Any]] = []
        if self._bus is None:
            return devices
        try:
            om = dbus.Interface(
                self._bus.get_object("org.bluez", "/"),
                "org.freedesktop.DBus.ObjectManager",
            )
            objects = om.GetManagedObjects()
            for path, ifaces in objects.items():
                dev = ifaces.get("org.bluez.Device1")
                if not dev:
                    continue
                if not bool(dev.get("Paired", False)):
                    continue
                addr = str(dev.get("Address", ""))
                name = str(dev.get("Alias", "") or dev.get("Name", "") or addr)
                connected = bool(dev.get("Connected", False))
                uuids = [str(u).lower() for u in dev.get("UUIDs", [])]
                is_buds = (
                    "buds" in name.lower()
                    or UUID_SPP_NEW in uuids
                    or UUID_SPP_LEGACY in uuids
                )
                devices.append({
                    "path": str(path),
                    "address": addr,
                    "name": name,
                    "btConnected": connected,
                    "isBuds": is_buds,
                    "hasSppNew": UUID_SPP_NEW in uuids,
                })
        except Exception as exc:
            self.state["statusText"] = f"BlueZ scan error: {exc}"

        devices.sort(key=lambda d: (not d["isBuds"], not d["btConnected"], d["name"].lower()))
        self.state["devices"] = devices
        self._emit()
        return devices

    def connect(self, mac: str = "") -> bool:
        """Connect to the specified (or auto-detected) Galaxy Buds device."""
        threading.Thread(target=self._connect_worker, args=(mac,), daemon=True).start()
        return True

    def _connect_worker(self, mac: str) -> None:
        self.disconnect(silent=True)
        devices = self.list_devices()
        target = None
        if mac:
            for d in devices:
                if d["address"].upper() == mac.upper():
                    target = d
                    break
        else:
            for d in devices:
                if d["isBuds"]:
                    target = d
                    break

        if not target:
            self.state["connecting"] = False
            self.state["connected"] = False
            self.state["statusText"] = "No paired Galaxy Buds found. Pair your earbuds in Settings -> Bluetooth."
            self._emit()
            return

        self.state["connecting"] = True
        self.state["deviceName"] = target["name"]
        self.state["deviceMac"] = target["address"]
        self.state["statusText"] = f"Connecting to {target['name']}..."
        self._emit()

        fd = -1
        # Method 1: BlueZ ProfileManager1 + ConnectProfile (handles SDP UUID resolution automatically)
        if self._bus is not None:
            dev_obj = self._bus.get_object("org.bluez", target["path"])
            dev_iface = dbus.Interface(dev_obj, "org.bluez.Device1")
            if not target["btConnected"]:
                try:
                    dev_iface.Connect()
                    time.sleep(0.8)
                except Exception:
                    pass

            for uuid in (UUID_SPP_NEW, UUID_SPP_STANDARD, UUID_SPP_LEGACY):
                self._pending_fd = -1
                self._pending_fd_event.clear()
                if not self._ensure_profile(uuid):
                    continue
                try:
                    dev_iface.ConnectProfile(uuid, timeout=8)
                except Exception:
                    pass
                if self._pending_fd_event.wait(timeout=3.0) and self._pending_fd >= 0:
                    fd = self._pending_fd
                    break

        # Method 2: Direct RFCOMM socket fallback (Samsung Buds3 Pro commonly uses channel 1..5)
        if fd < 0:
            for ch in (1, 2, 3, 4, 5, 6, 8, 9):
                cand = _open_rfcomm_direct(target["address"], ch)
                if cand >= 0:
                    fd = cand
                    break

        if fd < 0:
            self.state["connecting"] = False
            self.state["connected"] = False
            self.state["statusText"] = (
                f"Could not open SPP channel for {target['name']}. "
                "Make sure the charging case is open or the earbuds are in your ears."
            )
            self._emit()
            return

        with self._lock:
            self._fd = fd
            self._stop_rx.clear()

        self.state["connecting"] = False
        self.state["connected"] = True
        self.state["statusText"] = "Connected"
        self._emit()

        self._rx_thread = threading.Thread(target=self._rx_loop, daemon=True)
        self._rx_thread.start()

        # Handshake: send MANAGER_INFO (Samsung device type=1, Android SDK 34) + request version
        time.sleep(0.15)
        self._send(MSG_MANAGER_INFO, bytes([1, 1, 34]))
        time.sleep(0.15)
        self._send(MSG_DEBUG_GET_VERSION)

    def disconnect(self, silent: bool = False) -> None:
        self._stop_rx.set()
        with self._lock:
            if self._fd >= 0:
                try:
                    if self.state.get("findMyBuds"):
                        self._send_locked(MSG_FIND_MY_EARBUDS_STOP, b"")
                except Exception:
                    pass
                try:
                    os.close(self._fd)
                except OSError:
                    pass
                self._fd = -1
        self.state["connected"] = False
        self.state["connecting"] = False
        self.state["findMyBuds"] = False
        if not silent:
            self.state["statusText"] = "Disconnected"
            self._emit()

    def _send_locked(self, msg_id: int, payload: bytes) -> bool:
        if self._fd < 0:
            return False
        pkt = encode_spp_message(msg_id, payload)
        try:
            view = memoryview(pkt)
            total = 0
            while total < len(pkt):
                n = os.write(self._fd, view[total:])
                if n <= 0:
                    return False
                total += n
            return True
        except OSError:
            return False

    def _send(self, msg_id: int, payload: bytes = b"") -> bool:
        with self._lock:
            return self._send_locked(msg_id, payload)

    def _rx_loop(self) -> None:
        buf = bytearray()
        while not self._stop_rx.is_set():
            with self._lock:
                fd = self._fd
            if fd < 0:
                break
            try:
                rlist, _, _ = select.select([fd], [], [], 0.5)
                if not rlist:
                    continue
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                buf.extend(chunk)
                for msg_id, payload in decode_spp_stream(buf):
                    self._handle_message(msg_id, payload)
            except OSError:
                break

        if not self._stop_rx.is_set():
            self.disconnect(silent=True)
            self.state["statusText"] = "Connection lost"
            self._emit()

    def _handle_message(self, msg_id: int, p: bytes) -> None:
        changed = False
        if msg_id == MSG_STATUS_UPDATED and len(p) >= 7:
            self.state["batteryL"] = int(p[1])
            self.state["batteryR"] = int(p[2])
            pl_l = (p[5] & 0xF0) >> 4
            pl_r = p[5] & 0x0F
            case_bat = int(p[6])
            self.state["batteryCase"] = case_bat if case_bat <= 100 else -1
            if len(p) >= 8:
                ch = p[7]
                self.state["chargingL"] = bool(ch & (1 << 4))
                self.state["chargingR"] = bool(ch & (1 << 2))
                self.state["chargingCase"] = bool(ch & (1 << 0))
                if self.state["chargingL"]:
                    pl_l = 5
                if self.state["chargingR"]:
                    pl_r = 5
            self.state["placementL"] = PLACEMENT_LABELS.get(pl_l, "Unknown")
            self.state["placementR"] = PLACEMENT_LABELS.get(pl_r, "Unknown")
            changed = True

        elif msg_id == MSG_EXTENDED_STATUS_UPDATED and len(p) >= 25:
            self.state["batteryL"] = int(p[2])
            self.state["batteryR"] = int(p[3])
            pl_l = (p[6] & 0xF0) >> 4
            pl_r = p[6] & 0x0F
            case_bat = int(p[7])
            self.state["batteryCase"] = case_bat if case_bat <= 100 else -1
            self.state["equalizerMode"] = int(p[9])

            # AdvancedTouchLock (Buds2 / Buds3 Pro layout)
            tbyte = p[10]
            self.state["touchHoldOn"] = bool(tbyte & (1 << 0))
            self.state["tripleTapOn"] = bool(tbyte & (1 << 1))
            self.state["doubleTapOn"] = bool(tbyte & (1 << 2))
            self.state["singleTapOn"] = bool(tbyte & (1 << 3))
            self.state["doubleTapCallOn"] = bool(tbyte & (1 << 4))
            self.state["touchHoldCallOn"] = bool(tbyte & (1 << 5))
            self.state["touchpadLock"] = not bool(tbyte & (1 << 7))

            nc_mode = int(p[12])
            self.state["noiseControlMode"] = nc_mode
            self.state["noiseControlLabel"] = NOISE_MODE_LABELS.get(nc_mode, "Off")
            self.state["seamlessConnection"] = (p[19] == 0)
            self.state["ambientVolume"] = int(p[23])
            self.state["ancHigh"] = bool(p[24])

            if len(p) >= 34:
                self.state["voiceDetect"] = (p[26] == 1)
                self.state["ancWithOneEarbud"] = (p[28] == 1)
                self.state["sidetone"] = (p[33] == 1)

            # Buds3 Pro tail (ExtendedStatusUpdateDecoder.cs lines 649..776)
            if len(p) >= 43:
                ch = p[42]
                self.state["chargingL"] = bool(ch & (1 << 4))
                self.state["chargingR"] = bool(ch & (1 << 2))
                self.state["chargingCase"] = bool(ch & (1 << 0))
                if self.state["chargingL"]:
                    pl_l = 5
                if self.state["chargingR"]:
                    pl_r = 5
            if len(p) >= 45:
                self.state["extraHighAmbient"] = bool(p[44])
            if len(p) >= 46:
                self.state["autoPause"] = bool(p[45])
            if len(p) >= 51:
                self.state["lightingControl"] = int(p[50])
            if len(p) >= 53:
                self.state["sirenDetect"] = bool(p[52])

            self.state["placementL"] = PLACEMENT_LABELS.get(pl_l, "Unknown")
            self.state["placementR"] = PLACEMENT_LABELS.get(pl_r, "Unknown")
            changed = True

        elif msg_id == MSG_NOISE_CONTROLS_UPDATE and len(p) >= 1:
            nc_mode = int(p[0])
            self.state["noiseControlMode"] = nc_mode
            self.state["noiseControlLabel"] = NOISE_MODE_LABELS.get(nc_mode, "Off")
            changed = True

        elif msg_id == MSG_AMBIENT_VOLUME and len(p) >= 1:
            self.state["ambientVolume"] = int(p[0])
            changed = True

        elif msg_id in (MSG_DEBUG_GET_VERSION, MSG_VERSION_INFO) and len(p) >= 2:
            try:
                txt = "".join(chr(b) for b in p if 32 <= b < 127).strip()
                if txt:
                    self.state["firmware"] = txt[:48]
                    changed = True
            except Exception:
                pass

        elif msg_id == MSG_FIND_MY_EARBUDS_STOP:
            self.state["findMyBuds"] = False
            changed = True

        if changed:
            self._emit()

    # --- Control API exposed to QML ---

    def set_noise_control(self, mode: int) -> None:
        mode = max(0, min(3, int(mode)))
        if self._send(MSG_NOISE_CONTROLS, bytes([mode])):
            self.state["noiseControlMode"] = mode
            self.state["noiseControlLabel"] = NOISE_MODE_LABELS.get(mode, "Off")
            self._emit()

    def cycle_noise_control(self) -> None:
        order = [0, 1, 2, 3]
        cur = self.state.get("noiseControlMode", 0)
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else 1
        self.set_noise_control(nxt)

    def set_ambient_volume(self, level: int) -> None:
        level = max(0, min(2, int(level)))
        if self._send(MSG_AMBIENT_VOLUME, bytes([level])):
            self.state["ambientVolume"] = level
            self._emit()

    def set_extra_high_ambient(self, enabled: bool) -> None:
        val = 1 if enabled else 0
        if self._send(MSG_EXTRA_HIGH_AMBIENT, bytes([val])):
            self.state["extraHighAmbient"] = bool(enabled)
            self._emit()

    def set_anc_level(self, high: bool) -> None:
        val = 1 if high else 0
        if self._send(MSG_NOISE_REDUCTION_LEVEL, bytes([val])):
            self.state["ancHigh"] = bool(high)
            self._emit()

    def set_anc_one_earbud(self, enabled: bool) -> None:
        val = 1 if enabled else 0
        if self._send(MSG_SET_ANC_WITH_ONE_EARBUD, bytes([val])):
            self.state["ancWithOneEarbud"] = bool(enabled)
            self._emit()

    def set_voice_detect(self, enabled: bool) -> None:
        val = 1 if enabled else 0
        if self._send(MSG_SET_DETECT_CONVERSATIONS, bytes([val])):
            self.state["voiceDetect"] = bool(enabled)
            self._emit()

    def set_siren_detect(self, enabled: bool) -> None:
        val = 1 if enabled else 0
        if self._send(MSG_UASC_SIREN_DETECT, bytes([val])):
            self.state["sirenDetect"] = bool(enabled)
            self._emit()

    def set_equalizer(self, mode: int) -> None:
        # 0 = Normal (off), 1..5 = BassBoost, Soft, Dynamic, Clear, TrebleBoost
        mode = max(0, min(5, int(mode)))
        if self._send(MSG_EQUALIZER, bytes([mode])):
            self.state["equalizerMode"] = mode
            self._emit()

    def set_touch_lock(self, locked: bool) -> None:
        payload = bytes([
            0 if locked else 1,
            1 if self.state.get("singleTapOn", True) else 0,
            1 if self.state.get("doubleTapOn", True) else 0,
            1 if self.state.get("tripleTapOn", True) else 0,
            1 if self.state.get("touchHoldOn", True) else 0,
            1 if self.state.get("doubleTapCallOn", True) else 0,
            1 if self.state.get("touchHoldCallOn", True) else 0,
        ])
        if self._send(MSG_LOCK_TOUCHPAD, payload):
            self.state["touchpadLock"] = bool(locked)
            self._emit()

    def set_gaming_mode(self, enabled: bool) -> None:
        val = 1 if enabled else 0
        if self._send(MSG_GAME_MODE, bytes([val])):
            self.state["gamingMode"] = bool(enabled)
            self._emit()

    def set_sidetone(self, enabled: bool) -> None:
        val = 1 if enabled else 0
        if self._send(MSG_SET_SIDETONE, bytes([val])):
            self.state["sidetone"] = bool(enabled)
            self._emit()

    def set_auto_pause(self, enabled: bool) -> None:
        val = 1 if enabled else 0
        if self._send(MSG_PAUSE_MEDIA_WHEN_ONE_BUD_REMOVED, bytes([val])):
            self.state["autoPause"] = bool(enabled)
            self._emit()

    def set_seamless_connection(self, enabled: bool) -> None:
        # Note: Samsung protocol uses inverted boolean for SET_SEAMLESS_CONNECTION
        val = 0 if enabled else 1
        if self._send(MSG_SET_SEAMLESS_CONNECTION, bytes([val])):
            self.state["seamlessConnection"] = bool(enabled)
            self._emit()

    def set_find_my_buds(self, active: bool) -> None:
        msg = MSG_FIND_MY_EARBUDS_ON_WEARING_START if active else MSG_FIND_MY_EARBUDS_STOP
        if self._send(msg):
            self.state["findMyBuds"] = bool(active)
            self._emit()


_CONTROLLER: Optional[GalaxyBudsController] = None


def init() -> Dict[str, Any]:
    global _CONTROLLER
    if _CONTROLLER is None:
        _CONTROLLER = GalaxyBudsController()
    _CONTROLLER.list_devices()
    return dict(_CONTROLLER.state)


def refresh_devices() -> List[Dict[str, Any]]:
    assert _CONTROLLER is not None
    return _CONTROLLER.list_devices()


def connect(mac: str = "") -> bool:
    assert _CONTROLLER is not None
    return _CONTROLLER.connect(mac)


def disconnect() -> None:
    if _CONTROLLER is not None:
        _CONTROLLER.disconnect()


def set_noise_control(mode: int) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_noise_control(mode)


def cycle_noise_control() -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.cycle_noise_control()


def set_ambient_volume(level: int) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_ambient_volume(level)


def set_extra_high_ambient(enabled: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_extra_high_ambient(enabled)


def set_anc_level(high: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_anc_level(high)


def set_anc_one_earbud(enabled: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_anc_one_earbud(enabled)


def set_voice_detect(enabled: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_voice_detect(enabled)


def set_siren_detect(enabled: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_siren_detect(enabled)


def set_equalizer(mode: int) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_equalizer(mode)


def set_touch_lock(locked: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_touch_lock(locked)


def set_gaming_mode(enabled: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_gaming_mode(enabled)


def set_sidetone(enabled: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_sidetone(enabled)


def set_auto_pause(enabled: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_auto_pause(enabled)


def set_seamless_connection(enabled: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_seamless_connection(enabled)


def set_find_my_buds(active: bool) -> None:
    assert _CONTROLLER is not None
    _CONTROLLER.set_find_my_buds(active)
