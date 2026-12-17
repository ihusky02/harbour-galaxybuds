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
import errno
import fcntl
import json
import os
import re
import select
import shutil
import socket
import struct
import subprocess
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import pyotherside  # type: ignore
except ImportError:
    pyotherside = None

HAS_DBUS_GLIB = False
try:
    import dbus  # type: ignore
    import dbus.mainloop.glib  # type: ignore
    import dbus.service  # type: ignore
    from gi.repository import GLib  # type: ignore
    HAS_DBUS_GLIB = True
except Exception:
    dbus = None  # type: ignore
    GLib = None  # type: ignore

# Exact UUIDs from GalaxyBudsClient/Model/Constants.cs
UUID_SPP_NEW = "2e73a4ad-332d-41fc-90e2-16bef06523f2"
UUID_SPP_STANDARD = "00001101-0000-1000-8000-00805f9b34fb"
UUID_SPP_LEGACY = "00001102-0000-1000-8000-00805f9b34fd"

PROFILE_OBJ_PREFIX = "/org/sailfishos/galaxybuds/profile"
LOG_PATH = os.path.expanduser("~/.cache/harbour-galaxybuds/connection.log")


def _log(msg: str) -> None:
    """Append a lightweight diagnostic line (auto-trimmed to <= 64 KB)."""
    try:
        log_dir = os.path.dirname(LOG_PATH)
        os.makedirs(log_dir, exist_ok=True)
        if os.path.isfile(LOG_PATH) and os.path.getsize(LOG_PATH) > 65536:
            with open(LOG_PATH, "rb") as rf:
                rf.seek(-32768, os.SEEK_END)
                tail = rf.read()
            nl = tail.find(b"\n")
            if nl >= 0:
                tail = tail[nl + 1 :]
            with open(LOG_PATH, "wb") as wf:
                wf.write(tail)
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(f"[{ts}] {msg}\n")
    except OSError:
        pass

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
MSG_TOUCH_UPDATED = 145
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

# Android / Sailfish media playback bridge
FP5_MEDIA_SOCK_PATH = "/run/fp5-appsupport/media.sock"
ANDROID_MEDIA_CFG_PATH = os.path.expanduser("~/.config/harbour-galaxybuds/android_media_enabled")


def _read_android_media_enabled() -> bool:
    try:
        if os.path.isfile(ANDROID_MEDIA_CFG_PATH):
            with open(ANDROID_MEDIA_CFG_PATH, "r", encoding="utf-8") as fh:
                val = fh.read().strip().lower()
                return val not in ("0", "false", "off", "no")
    except OSError:
        pass
    return True


def _write_android_media_enabled(enabled: bool) -> None:
    try:
        os.makedirs(os.path.dirname(ANDROID_MEDIA_CFG_PATH), exist_ok=True)
        with open(ANDROID_MEDIA_CFG_PATH, "w", encoding="utf-8") as fh:
            fh.write("1\n" if enabled else "0\n")
    except OSError:
        pass


def _fp5_media_rpc(req: Dict[str, Any], timeout: float = 2.5) -> Optional[Dict[str, Any]]:
    if not os.path.exists(FP5_MEDIA_SOCK_PATH):
        return None
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect(FP5_MEDIA_SOCK_PATH)
        sock.sendall((json.dumps(req) + "\n").encode("utf-8"))
        data = b""
        while len(data) < 16384:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
            if b"\n" in data:
                break
        sock.close()
        if data:
            return json.loads(data.decode("utf-8", errors="ignore").splitlines()[0])
    except Exception:
        pass
    return None


def _mpris_session_cmd(method: str) -> bool:
    """Fallback: send MPRIS2 Player method to any active Sailfish/AppSupport MPRIS player."""
    dbus_send = shutil.which("dbus-send")
    if not dbus_send:
        return False
    try:
        res = subprocess.run(
            [
                dbus_send,
                "--session",
                "--print-reply",
                "--dest=org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus.ListNames",
            ],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        names = re.findall(r'"(org\.mpris\.MediaPlayer2\.[^"]+)"', res.stdout or "")
        for svc in names:
            subprocess.run(
                [
                    dbus_send,
                    "--session",
                    f"--dest={svc}",
                    "/org/mpris/MediaPlayer2",
                    f"org.mpris.MediaPlayer2.Player.{method}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=False,
            )
            return True
    except Exception:
        pass
    return False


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


_LIBC: Any = None


def _get_libc() -> Any:
    global _LIBC
    if _LIBC is None:
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        libc.socket.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
        libc.socket.restype = ctypes.c_int
        libc.connect.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        libc.connect.restype = ctypes.c_int
        libc.getsockopt.argtypes = [
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        libc.getsockopt.restype = ctypes.c_int
        _LIBC = libc
    return _LIBC


def _set_fd_nonblock(fd: int, nonblock: bool) -> None:
    flags = fcntl.fcntl(fd, fcntl.F_GETFL)
    if nonblock:
        fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)
    else:
        fcntl.fcntl(fd, fcntl.F_SETFL, flags & ~os.O_NONBLOCK)


def _connect_bt_fd_nonblock(sock_type: int, proto: int, sockaddr: bytes, timeout_sec: float) -> Tuple[int, int]:
    """Open & connect a raw Linux AF_BLUETOOTH socket with portable non-blocking timeout.

    Returns (fd, err) where fd >= 0 on success (switched back to blocking mode,
    with NO SO_RCVTIMEO/SO_SNDTIMEO left set) or (-1, errno) on failure.
    """
    AF_BLUETOOTH = 31
    libc = _get_libc()
    fd = libc.socket(AF_BLUETOOTH, sock_type, proto)
    if fd < 0:
        return -1, ctypes.get_errno()

    try:
        _set_fd_nonblock(fd, True)
        buf = ctypes.create_string_buffer(sockaddr, len(sockaddr))
        ctypes.set_errno(0)
        rc = libc.connect(fd, buf, len(sockaddr))
        if rc != 0:
            err = ctypes.get_errno()
            if err != errno.EINPROGRESS:
                os.close(fd)
                return -1, err
            _, wlist, xlist = select.select([], [fd], [fd], max(0.2, float(timeout_sec)))
            if not wlist and not xlist:
                os.close(fd)
                return -1, errno.ETIMEDOUT
            so_err = ctypes.c_int(0)
            optlen = ctypes.c_uint32(ctypes.sizeof(so_err))
            if libc.getsockopt(fd, socket.SOL_SOCKET, socket.SO_ERROR, ctypes.byref(so_err), ctypes.byref(optlen)) != 0:
                err2 = ctypes.get_errno() or errno.EIO
                os.close(fd)
                return -1, err2
            if so_err.value != 0:
                os.close(fd)
                return -1, int(so_err.value)
        _set_fd_nonblock(fd, False)
        return fd, 0
    except OSError as exc:
        try:
            os.close(fd)
        except OSError:
            pass
        return -1, exc.errno or errno.EIO


def _open_rfcomm_direct(mac: str, channel: int, timeout_sec: float = 2.5) -> Tuple[int, int]:
    """Open a blocking Linux AF_BLUETOOTH RFCOMM fd (native socket first, ctypes fallback)."""
    # Fast path: Python stdlib AF_BLUETOOTH (if compiled with BlueZ headers)
    if hasattr(socket, "AF_BLUETOOTH") and hasattr(socket, "BTPROTO_RFCOMM"):
        sock = None
        try:
            sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
            sock.settimeout(float(timeout_sec))
            sock.connect((mac, int(channel)))
            sock.settimeout(None)
            fd = os.dup(sock.fileno())
            sock.close()
            return fd, 0
        except socket.timeout:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            return -1, errno.ETIMEDOUT
        except OSError as exc:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            if exc.errno not in (errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT):
                return -1, exc.errno or errno.EIO

    # Portable ctypes fallback (works even if Python lacked bluetooth/bluetooth.h at build time)
    AF_BLUETOOTH = 31
    SOCK_STREAM = 1
    BTPROTO_RFCOMM = 3
    mac_bytes = bytes(int(x, 16) for x in reversed(mac.split(":")))
    # struct sockaddr_rc { sa_family_t rc_family; bdaddr_t rc_bdaddr[6]; uint8_t rc_channel; }
    addr = struct.pack("<H6sBB", AF_BLUETOOTH, mac_bytes, channel & 0xFF, 0)
    return _connect_bt_fd_nonblock(SOCK_STREAM, BTPROTO_RFCOMM, addr, timeout_sec)


def _open_l2cap_sdp(mac: str, timeout_sec: float = 3.0) -> Tuple[int, int]:
    """Open an outgoing L2CAP SEQPACKET connection to the remote Bluetooth SDP server (PSM 0x0001)."""
    if hasattr(socket, "AF_BLUETOOTH") and hasattr(socket, "BTPROTO_L2CAP"):
        sock = None
        try:
            sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_SEQPACKET, socket.BTPROTO_L2CAP)
            sock.settimeout(float(timeout_sec))
            sock.connect((mac, 0x0001))
            sock.settimeout(None)
            fd = os.dup(sock.fileno())
            sock.close()
            return fd, 0
        except socket.timeout:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            return -1, errno.ETIMEDOUT
        except OSError as exc:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            if exc.errno not in (errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT):
                return -1, exc.errno or errno.EIO

    AF_BLUETOOTH = 31
    SOCK_SEQPACKET = 5
    BTPROTO_L2CAP = 0
    mac_bytes = bytes(int(x, 16) for x in reversed(mac.split(":")))
    # struct sockaddr_l2 { uint16 family; uint16 psm; uint8 bdaddr[6]; uint16 cid; uint8 bdaddr_type; uint8 pad; }
    addr = struct.pack("<HH6sHBB", AF_BLUETOOTH, 0x0001, mac_bytes, 0, 0, 0)
    return _connect_bt_fd_nonblock(SOCK_SEQPACKET, BTPROTO_L2CAP, addr, timeout_sec)


def _sdp_parse_elem(data: bytes, pos: int) -> Tuple[Optional[Tuple[int, Any]], int]:
    """Decode one Bluetooth SDP Data Element starting at pos."""
    if pos >= len(data):
        return None, pos
    hdr = data[pos]
    pos += 1
    etype = hdr >> 3
    size_idx = hdr & 0x07

    if etype == 0:
        return (0, None), pos

    if size_idx <= 4:
        size = 1 << size_idx
    elif size_idx == 5:
        if pos + 1 > len(data):
            return None, len(data)
        size = data[pos]
        pos += 1
    elif size_idx == 6:
        if pos + 2 > len(data):
            return None, len(data)
        size = struct.unpack_from(">H", data, pos)[0]
        pos += 2
    else:
        if pos + 4 > len(data):
            return None, len(data)
        size = struct.unpack_from(">I", data, pos)[0]
        pos += 4

    end = min(len(data), pos + size)
    raw = data[pos:end]
    if etype in (6, 7):  # DES / DEA sequence
        items = []
        sub = 0
        while sub < len(raw):
            elem, nxt = _sdp_parse_elem(raw, sub)
            if elem is None or nxt <= sub:
                break
            items.append(elem)
            sub = nxt
        return (etype, items), end
    if etype == 1:  # Unsigned int
        val = int.from_bytes(raw, "big") if raw else 0
        return (1, val), end
    if etype == 3:  # UUID (2, 4, or 16 bytes)
        return (3, raw), end
    return (etype, raw), end


def _sdp_extract_rfcomm_channels(attr_lists_bytes: bytes) -> List[int]:
    """Walk an SDP ServiceSearchAttributeResponse AttributeLists payload and return RFCOMM channels."""
    channels: List[int] = []

    def _walk(elem: Tuple[int, Any]) -> None:
        etype, val = elem
        if etype not in (6, 7) or not isinstance(val, list):
            return
        # ProtocolDescriptor for RFCOMM is DES [ UUID(0x0003), UINT8(channel) ]
        if len(val) >= 2 and val[0][0] == 3 and val[1][0] == 1:
            uuid_raw = val[0][1]
            is_rfcomm = (
                (len(uuid_raw) == 2 and uuid_raw == b"\x00\x03")
                or (len(uuid_raw) == 4 and uuid_raw == b"\x00\x00\x00\x03")
                or (len(uuid_raw) == 16 and uuid_raw[:4] == b"\x00\x00\x00\x03")
            )
            if is_rfcomm:
                ch = int(val[1][1])
                if 1 <= ch <= 30 and ch not in channels:
                    channels.append(ch)
                return
        for item in val:
            _walk(item)

    pos = 0
    while pos < len(attr_lists_bytes):
        elem, nxt = _sdp_parse_elem(attr_lists_bytes, pos)
        if elem is None or nxt <= pos:
            break
        _walk(elem)
        pos = nxt
    return channels


def _sdp_encode_uuid_search_pattern(uuid_str: str) -> bytes:
    """Encode a 128-bit (or standard Bluetooth Base 16-bit) UUID as an SDP ServiceSearchPattern DES."""
    u = uuid_str.lower().strip()
    if u.startswith("0000") and u.endswith("-0000-1000-8000-00805f9b34fb"):
        u16 = int(u[4:8], 16)
        return b"\x35\x03\x19" + struct.pack(">H", u16)
    raw = bytes.fromhex(u.replace("-", ""))
    return b"\x35\x11\x1c" + raw


def _sdp_query_l2cap_uuid(fd: int, uuid_str: str, tx_id: int) -> List[int]:
    """Run one SDP ServiceSearchAttributeRequest (0x06) for ProtocolDescriptorList (0x0004)."""
    pattern = _sdp_encode_uuid_search_pattern(uuid_str)
    attr_id_list = b"\x35\x03\x09\x00\x04"  # DES [ uint16(0x0004 ProtocolDescriptorList) ]
    max_attr_bytes = struct.pack(">H", 0x0400)
    cont = b"\x00"
    attr_payload = bytearray()

    for step in range(8):
        params = pattern + max_attr_bytes + attr_id_list + cont
        pdu = struct.pack(">BHH", 0x06, (tx_id + step) & 0xFFFF, len(params)) + params
        try:
            os.write(fd, pdu)
            rlist, _, _ = select.select([fd], [], [], 2.5)
            if not rlist:
                break
            resp = os.read(fd, 4096)
        except OSError:
            break
        if len(resp) < 7 or resp[0] != 0x07:
            break
        byte_count = struct.unpack_from(">H", resp, 5)[0]
        body_end = 7 + byte_count
        if body_end >= len(resp):
            break
        attr_payload.extend(resp[7:body_end])
        c_len = resp[body_end]
        if c_len == 0 or body_end + 1 + c_len > len(resp):
            break
        cont = resp[body_end : body_end + 1 + c_len]

    return _sdp_extract_rfcomm_channels(bytes(attr_payload))


def _sdp_find_spp_channels_l2cap(mac: str) -> Tuple[List[int], List[int]]:
    """Query the earbuds' SDP server directly over L2CAP PSM 1 (zero external tools needed).

    Returns (primary_channels, secondary_channels) where primary_channels are
    specifically matched to Samsung's UUID_SPP_NEW / UUID_SPP_LEGACY.
    """
    primary: List[int] = []
    secondary: List[int] = []
    fd, err = _open_l2cap_sdp(mac, timeout_sec=3.0)
    if fd < 0:
        _log(f"L2CAP SDP connect failed for {mac}: errno={err} ({errno.errorcode.get(err, err)})")
        return primary, secondary
    try:
        for idx, uuid in enumerate((UUID_SPP_NEW, UUID_SPP_LEGACY, UUID_SPP_STANDARD)):
            chs = _sdp_query_l2cap_uuid(fd, uuid, 0x0100 + idx * 16)
            if chs:
                _log(f"L2CAP SDP {uuid} -> channels {chs}")
            target_list = primary if uuid in (UUID_SPP_NEW, UUID_SPP_LEGACY) else secondary
            for ch in chs:
                if ch not in primary and ch not in secondary:
                    target_list.append(ch)
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
    return primary, secondary


def _sdp_find_spp_channels(mac: str) -> Tuple[List[int], List[int]]:
    """Find Galaxy Buds SPP RFCOMM channels via pure-Python L2CAP SDP, with sdptool fallback."""
    primary, secondary = _sdp_find_spp_channels_l2cap(mac)
    if primary or secondary:
        return primary, secondary

    if not shutil.which("sdptool"):
        return [], []
    try:
        res = subprocess.run(
            ["sdptool", "browse", mac],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
        if res.returncode != 0 or not res.stdout:
            return [], []
        blocks = re.split(r"\n(?=Service Name:|Service RecHandle:)", res.stdout)
        for blk in blocks:
            ch_m = re.search(r"Channel:\s*(\d+)", blk)
            if not ch_m:
                continue
            ch = int(ch_m.group(1))
            if not (1 <= ch <= 30):
                continue
            low = blk.lower()
            if UUID_SPP_NEW in low or "2e73a4ad" in low or UUID_SPP_LEGACY in low:
                if ch not in primary:
                    primary.append(ch)
            elif "0x1101" in low or "serial port" in low or "spp" in low:
                if ch not in primary and ch not in secondary:
                    secondary.append(ch)
        if primary or secondary:
            _log(f"sdptool browse -> primary={primary}, secondary={secondary}")
    except Exception:
        pass
    return primary, secondary


def _verify_spp_fd(fd: int, timeout_sec: float = 1.6, send_handshake: bool = True) -> Tuple[bool, bool, List[Tuple[int, bytes]]]:
    """Verify an open RFCOMM fd speaks Samsung Galaxy Buds SPP framing (0xFD..0xDD + CRC16).

    Returns (verified_spp, rejected_non_spp, initial_packets).
    """
    handshake = encode_spp_message(MSG_MANAGER_INFO, bytes([1, 1, 34]))
    buf = bytearray()
    sent_retry = False
    start = time.monotonic()
    deadline = start + timeout_sec
    try:
        if send_handshake:
            os.write(fd, handshake)
        while time.monotonic() < deadline:
            now = time.monotonic()
            if send_handshake and not sent_retry and (now - start) >= max(0.55, timeout_sec * 0.45):
                try:
                    os.write(fd, handshake)
                except OSError:
                    return False, True, []
                sent_retry = True
            rem = max(0.05, min(0.3, deadline - now))
            rlist, _, _ = select.select([fd], [], [], rem)
            if not rlist:
                continue
            try:
                chunk = os.read(fd, 4096)
            except OSError as exc:
                if exc.errno in (errno.EINTR, errno.EAGAIN, errno.EWOULDBLOCK):
                    continue
                return False, True, []
            if not chunk:
                # Peer closed the channel immediately (e.g. non-SPP / wrong service)
                return False, True, []
            buf.extend(chunk)
            # Reject AT/HFP or ASCII-protocol channels before decode_spp_stream trims non-SOM bytes
            if b"AT+" in buf or b"\r\nOK\r\n" in buf or b"ERROR\r\n" in buf:
                return False, True, []
            pkts = decode_spp_stream(buf)
            if pkts:
                return True, False, pkts
    except OSError:
        return False, True, []
    return False, False, []


def _open_rfcomm_verified(
    mac: str,
    channels: List[int],
    *,
    sdp_confirmed: Optional[List[int]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Tuple[int, List[Tuple[int, bytes]], str]:
    """Connect over direct RFCOMM and verify the peer speaks Samsung Buds SPP framing.

    Only returns a verified Samsung SPP fd (or a quiet SDP-confirmed UUID_SPP_NEW fd).
    Never blindly attaches to unverified non-SPP channels like HFP/AutoSwitch.
    """
    confirmed_set = set(sdp_confirmed or [])
    quiet_confirmed_ch: int = -1
    err_counts: Dict[str, int] = {}

    for ch in channels:
        if cancel_check is not None and cancel_check():
            return -1, [], "cancelled"
        is_confirmed = ch in confirmed_set
        connect_timeout = 3.0 if is_confirmed else 1.8
        fd, err = _open_rfcomm_direct(mac, ch, timeout_sec=connect_timeout)
        if fd < 0:
            ename = errno.errorcode.get(err, str(err))
            err_counts[ename] = err_counts.get(ename, 0) + 1
            continue

        verify_timeout = 1.8 if is_confirmed else 1.1
        ok, rejected, pkts = _verify_spp_fd(fd, timeout_sec=verify_timeout, send_handshake=True)
        if ok:
            _log(f"Direct RFCOMM channel {ch} verified ({len(pkts)} initial pkt(s))")
            return fd, pkts, f"rfcomm ch {ch}"

        try:
            os.close(fd)
        except OSError:
            pass

        if rejected:
            _log(f"Direct RFCOMM channel {ch} rejected (closed or non-SPP)")
        elif is_confirmed and quiet_confirmed_ch < 0:
            _log(f"Direct RFCOMM SDP-confirmed channel {ch} stayed open but quiet during probe")
            quiet_confirmed_ch = ch

    # If an SDP-confirmed Samsung UUID channel stayed open (not rejected) but was quiet
    # during the initial probe (e.g. buds waking from case), open it cleanly once more.
    if quiet_confirmed_ch > 0 and (cancel_check is None or not cancel_check()):
        fd, err = _open_rfcomm_direct(mac, quiet_confirmed_ch, timeout_sec=3.0)
        if fd >= 0:
            _log(f"Re-opened SDP-confirmed channel {quiet_confirmed_ch} (quiet fallback)")
            return fd, [], f"rfcomm sdp ch {quiet_confirmed_ch}"

    summary = ", ".join(f"{k}x{v}" for k, v in sorted(err_counts.items())) or "no SPP reply"
    return -1, [], summary


def _parse_dbus_send_objects(text: str) -> List[Dict[str, Any]]:
    """Parse BlueZ ObjectManager output from `dbus-send --system --print-reply`."""
    devices: List[Dict[str, Any]] = []
    # Split by object path entries for Bluetooth devices (/org/bluez/hciX/dev_XX_XX_...)
    parts = re.split(r'(?=object path "/org/bluez/[^"]+/dev_[0-9A-Fa-f_]+")', text)
    for part in parts:
        pm = re.match(r'object path "(/org/bluez/[^"]+/dev_[0-9A-Fa-f_]+)"', part)
        if not pm:
            continue
        if '"org.bluez.Device1"' not in part:
            continue
        path = pm.group(1)
        # Restrict parsing to the org.bluez.Device1 dict section
        dev_sec = part.split('"org.bluez.Device1"', 1)[1]
        # Trim at the next D-Bus interface on the same object if any
        next_if = re.search(r'string "(?:org\.bluez\.|org\.freedesktop\.)', dev_sec)
        if next_if:
            dev_sec = dev_sec[: next_if.start()]
        paired_m = re.search(r'string "Paired"\s+variant\s+boolean\s+(true|false)', dev_sec)
        if not paired_m or paired_m.group(1) != "true":
            continue
        addr_m = re.search(r'string "Address"\s+variant\s+string\s+"([^"]+)"', dev_sec)
        alias_m = re.search(r'string "Alias"\s+variant\s+string\s+"([^"]*)"', dev_sec)
        name_m = re.search(r'string "Name"\s+variant\s+string\s+"([^"]*)"', dev_sec)
        conn_m = re.search(r'string "Connected"\s+variant\s+boolean\s+(true|false)', dev_sec)
        uuids_m = re.search(r'string "UUIDs"\s+variant\s+array\s*\[(.*?)\]', dev_sec, re.S)
        addr = addr_m.group(1) if addr_m else path.rsplit("dev_", 1)[-1].replace("_", ":")
        name = (alias_m.group(1) if alias_m else "") or (name_m.group(1) if name_m else "") or addr
        connected = bool(conn_m and conn_m.group(1) == "true")
        uuids = [u.lower() for u in re.findall(r'string "([^"]+)"', uuids_m.group(1))] if uuids_m else []
        is_buds = ("buds" in name.lower()) or (UUID_SPP_NEW in uuids) or (UUID_SPP_LEGACY in uuids)
        devices.append({
            "path": path,
            "address": addr,
            "name": name,
            "btConnected": connected,
            "isBuds": is_buds,
            "hasSppNew": UUID_SPP_NEW in uuids,
        })
    return devices


def _parse_gdbus_objects(text: str) -> List[Dict[str, Any]]:
    """Parse BlueZ ObjectManager output from `gdbus call --system`."""
    devices: List[Dict[str, Any]] = []
    parts = re.split(r"(?=objectpath '/org/bluez/[^']+/dev_[0-9A-Fa-f_]+')", text)
    for part in parts:
        pm = re.match(r"objectpath '(/org/bluez/[^']+/dev_[0-9A-Fa-f_]+)'", part)
        if not pm:
            continue
        if "'org.bluez.Device1'" not in part:
            continue
        path = pm.group(1)
        dev_sec = part.split("'org.bluez.Device1'", 1)[1]
        next_if = re.search(r"'(?:org\.bluez\.|org\.freedesktop\.)", dev_sec)
        if next_if:
            dev_sec = dev_sec[: next_if.start()]
        paired_m = re.search(r"'Paired'\s*:\s*<(?:@b\s+)?(true|false)>", dev_sec)
        if not paired_m or paired_m.group(1) != "true":
            continue
        addr_m = re.search(r"'Address'\s*:\s*<(?:@s\s+)?'([^']+)'>", dev_sec)
        alias_m = re.search(r"'Alias'\s*:\s*<(?:@s\s+)?'([^']*)'>", dev_sec)
        name_m = re.search(r"'Name'\s*:\s*<(?:@s\s+)?'([^']*)'>", dev_sec)
        conn_m = re.search(r"'Connected'\s*:\s*<(?:@b\s+)?(true|false)>", dev_sec)
        uuids_m = re.search(r"'UUIDs'\s*:\s*<(?:@as\s+)?\[(.*?)\]>", dev_sec, re.S)
        addr = addr_m.group(1) if addr_m else path.rsplit("dev_", 1)[-1].replace("_", ":")
        name = (alias_m.group(1) if alias_m else "") or (name_m.group(1) if name_m else "") or addr
        connected = bool(conn_m and conn_m.group(1) == "true")
        uuids = [u.lower() for u in re.findall(r"'([^']+)'", uuids_m.group(1))] if uuids_m else []
        is_buds = ("buds" in name.lower()) or (UUID_SPP_NEW in uuids) or (UUID_SPP_LEGACY in uuids)
        devices.append({
            "path": path,
            "address": addr,
            "name": name,
            "btConnected": connected,
            "isBuds": is_buds,
            "hasSppNew": UUID_SPP_NEW in uuids,
        })
    return devices


def _list_devices_bluetoothctl() -> List[Dict[str, Any]]:
    """Fallback device discovery via bluetoothctl."""
    devices: List[Dict[str, Any]] = []
    if not shutil.which("bluetoothctl"):
        return devices
    try:
        out = ""
        for args in (["bluetoothctl", "devices", "Paired"], ["bluetoothctl", "paired-devices"], ["bluetoothctl", "devices"]):
            res = subprocess.run(args, capture_output=True, text=True, timeout=4, check=False)
            if res.returncode == 0 and "Device " in res.stdout:
                out = res.stdout
                break
        for line in out.splitlines():
            m = re.match(r"\s*Device\s+([0-9A-Fa-f:]{17})\s+(.*)", line)
            if not m:
                continue
            addr = m.group(1).upper()
            name = m.group(2).strip() or addr
            connected = False
            paired = True
            uuids: List[str] = []
            info = subprocess.run(["bluetoothctl", "info", addr], capture_output=True, text=True, timeout=4, check=False)
            if info.returncode == 0:
                if "Paired: no" in info.stdout:
                    paired = False
                if "Connected: yes" in info.stdout:
                    connected = True
                uuids = [u.lower() for u in re.findall(r"\(([0-9a-fA-F-]{36})\)", info.stdout)]
            if not paired:
                continue
            path = f"/org/bluez/hci0/dev_{addr.replace(':', '_')}"
            is_buds = ("buds" in name.lower()) or (UUID_SPP_NEW in uuids) or (UUID_SPP_LEGACY in uuids)
            devices.append({
                "path": path,
                "address": addr,
                "name": name,
                "btConnected": connected,
                "isBuds": is_buds,
                "hasSppNew": UUID_SPP_NEW in uuids,
            })
    except Exception:
        pass
    return devices


def _list_devices_cli() -> List[Dict[str, Any]]:
    """Zero-dependency BlueZ device discovery using system CLI tools."""
    if shutil.which("dbus-send"):
        try:
            res = subprocess.run(
                [
                    "dbus-send", "--system", "--print-reply", "--dest=org.bluez",
                    "/", "org.freedesktop.DBus.ObjectManager.GetManagedObjects",
                ],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if res.returncode == 0 and res.stdout:
                devs = _parse_dbus_send_objects(res.stdout)
                if devs:
                    return devs
        except Exception:
            pass

    if shutil.which("gdbus"):
        try:
            res = subprocess.run(
                [
                    "gdbus", "call", "--system", "--dest", "org.bluez",
                    "--object-path", "/",
                    "--method", "org.freedesktop.DBus.ObjectManager.GetManagedObjects",
                ],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if res.returncode == 0 and res.stdout:
                devs = _parse_gdbus_objects(res.stdout)
                if devs:
                    return devs
        except Exception:
            pass

    return _list_devices_bluetoothctl()


def _bt_connect_cli(dev_path: str, mac: str) -> None:
    """Ask BlueZ to connect a paired device without python3-dbus."""
    if dev_path and shutil.which("dbus-send"):
        try:
            subprocess.run(
                [
                    "dbus-send", "--system", "--print-reply", "--dest=org.bluez",
                    dev_path, "org.bluez.Device1.Connect",
                ],
                capture_output=True,
                timeout=6,
                check=False,
            )
            return
        except Exception:
            pass
    if shutil.which("bluetoothctl"):
        try:
            subprocess.run(
                ["bluetoothctl", "connect", mac],
                capture_output=True,
                timeout=6,
                check=False,
            )
        except Exception:
            pass


if HAS_DBUS_GLIB:
    class _BluezSppProfile(dbus.service.Object):
        """org.bluez.Profile1 handler that receives connected RFCOMM file descriptors."""

        def __init__(
            self,
            bus: Any,
            path: str,
            on_fd: Callable[[int, str, str], None],
            on_disc: Callable[[str, str], None],
        ):
            super().__init__(bus, path)
            self._path = path
            self._on_fd = on_fd
            self._on_disc = on_disc

        @dbus.service.method("org.bluez.Profile1", in_signature="", out_signature="")
        def Release(self) -> None:
            pass

        @dbus.service.method("org.bluez.Profile1", in_signature="oha{sv}", out_signature="")
        def NewConnection(self, device: str, fd: Any, properties: Dict[str, Any]) -> None:
            raw_fd = fd.take()
            self._on_fd(raw_fd, str(device), self._path)

        @dbus.service.method("org.bluez.Profile1", in_signature="o", out_signature="")
        def RequestDisconnection(self, device: str) -> None:
            self._on_disc(str(device), self._path)
else:
    _BluezSppProfile = None  # type: ignore


class GalaxyBudsController:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._fd: int = -1
        self._conn_gen: int = 0
        self._rx_thread: Optional[threading.Thread] = None
        self._dbus_thread: Optional[threading.Thread] = None
        self._glib_loop: Any = None
        self._bus: Any = None
        self._profile: Any = None
        self._profile_path: str = ""
        self._profile_registered_uuid: str = ""
        self._profile_seq: int = 0
        self._pending_profile_path: str = ""
        self._active_profile_path: str = ""
        self._active_dev_path: str = ""
        self._active_profile_uuid: str = ""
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
            "androidMediaControl": _read_android_media_enabled(),
            "mediaAvailable": os.path.exists(FP5_MEDIA_SOCK_PATH),
            "mediaActive": False,
            "mediaPlaying": False,
            "mediaApp": "",
            "mediaTitle": "",
            "mediaArtist": "",
            "mediaAlbum": "",
        }

        self._media_stop = threading.Event()
        self._init_dbus_loop()
        threading.Thread(target=self._media_poll_loop, daemon=True).start()

    def _emit(self) -> None:
        if pyotherside is not None:
            try:
                pyotherside.send("stateChanged", dict(self.state))
            except Exception:
                pass

    def _init_dbus_loop(self) -> None:
        if not HAS_DBUS_GLIB:
            _log("Init: python3-dbus/GLib unavailable, using CLI + L2CAP SDP + direct RFCOMM mode")
            return
        try:
            dbus.mainloop.glib.threads_init()
            dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
            self._bus = dbus.SystemBus()
            self._glib_loop = GLib.MainLoop()
            self._dbus_thread = threading.Thread(target=self._glib_loop.run, daemon=True)
            self._dbus_thread.start()
            _log("Init: BlueZ D-Bus + GLib loop ready")
        except Exception as exc:
            _log(f"Init: BlueZ D-Bus init failed ({exc}), falling back to CLI + direct RFCOMM")
            self._bus = None

    def _on_profile_fd(self, fd: int, dev_path: str, profile_path: str) -> None:
        with self._lock:
            if profile_path != self._pending_profile_path or self._pending_fd >= 0:
                _log(f"Ignoring stale Profile1 NewConnection for {dev_path} on {profile_path}")
                try:
                    os.close(fd)
                except OSError:
                    pass
                return
            self._pending_fd = fd
            self._pending_fd_event.set()

    def _on_profile_disconnect(self, dev_path: str, profile_path: str) -> None:
        with self._lock:
            if (
                profile_path != self._active_profile_path
                or self._fd < 0
                or self.state.get("connecting")
            ):
                _log(f"Ignoring stale Profile1 RequestDisconnection for {dev_path} on {profile_path}")
                return
            self._conn_gen += 1
            old_fd = self._fd
            self._fd = -1
            self._active_profile_path = ""
            self._active_dev_path = ""
            self._active_profile_uuid = ""
        try:
            os.close(old_fd)
        except OSError:
            pass
        _log(f"Profile1 RequestDisconnection closed active link for {dev_path}")
        self.state["connected"] = False
        self.state["connecting"] = False
        self.state["findMyBuds"] = False
        self.state["statusText"] = "Connection lost (Bluetooth profile disconnected)"
        self._emit()

    def _unregister_profile(self) -> None:
        if not HAS_DBUS_GLIB or self._bus is None:
            return
        prof = self._profile
        path = self._profile_path
        self._profile = None
        self._profile_path = ""
        self._profile_registered_uuid = ""
        if path:
            try:
                mgr = dbus.Interface(
                    self._bus.get_object("org.bluez", "/org/bluez"),
                    "org.bluez.ProfileManager1",
                )
                mgr.UnregisterProfile(path)
            except Exception:
                pass
        if prof is not None:
            try:
                prof.remove_from_connection()
            except Exception:
                pass

    def _ensure_profile(self, uuid: str) -> Tuple[bool, str]:
        if not HAS_DBUS_GLIB or self._bus is None or _BluezSppProfile is None:
            return False, ""
        try:
            mgr = dbus.Interface(
                self._bus.get_object("org.bluez", "/org/bluez"),
                "org.bluez.ProfileManager1",
            )
            # Always register on a fresh unique path when switching UUID or re-registering
            if self._profile is not None:
                self._unregister_profile()

            self._profile_seq += 1
            path = f"{PROFILE_OBJ_PREFIX}_{os.getpid()}_{self._profile_seq}"
            prof = _BluezSppProfile(
                self._bus, path, self._on_profile_fd, self._on_profile_disconnect
            )
            try:
                opts = {
                    "Role": "client",
                    "AutoConnect": dbus.Boolean(False),
                }
                mgr.RegisterProfile(path, uuid, opts)
            except Exception as exc:
                _log(f"RegisterProfile({uuid}) failed: {exc}")
                try:
                    prof.remove_from_connection()
                except Exception:
                    pass
                return False, ""

            self._profile = prof
            self._profile_path = path
            self._profile_registered_uuid = uuid
            return True, path
        except Exception as exc:
            _log(f"_ensure_profile({uuid}) error: {exc}")
            return False, ""

    def list_devices(self, emit: bool = True) -> List[Dict[str, Any]]:
        """Return paired Bluetooth devices from BlueZ, prioritizing Galaxy Buds."""
        devices: List[Dict[str, Any]] = []
        if HAS_DBUS_GLIB and self._bus is not None:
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
            except Exception:
                devices = []

        if not devices:
            devices = _list_devices_cli()

        devices.sort(key=lambda d: (not d["isBuds"], not d["btConnected"], d["name"].lower()))
        self.state["devices"] = devices
        if emit:
            self._emit()
        return devices

    def _close_active_link(self, *, disconnect_profile: bool = False) -> None:
        with self._lock:
            old_fd = self._fd
            self._fd = -1
            dev_path = self._active_dev_path
            prof_uuid = self._active_profile_uuid
            self._active_profile_path = ""
            self._active_dev_path = ""
            self._active_profile_uuid = ""
            self._pending_profile_path = ""
            pending_fd = self._pending_fd
            self._pending_fd = -1

        if old_fd >= 0:
            try:
                if self.state.get("findMyBuds"):
                    pkt = encode_spp_message(MSG_FIND_MY_EARBUDS_STOP, b"")
                    os.write(old_fd, pkt)
            except OSError:
                pass
            try:
                os.close(old_fd)
            except OSError:
                pass

        if pending_fd >= 0:
            try:
                os.close(pending_fd)
            except OSError:
                pass

        if disconnect_profile and HAS_DBUS_GLIB and self._bus is not None and dev_path and prof_uuid:
            try:
                dev_iface = dbus.Interface(
                    self._bus.get_object("org.bluez", dev_path),
                    "org.bluez.Device1",
                )
                dev_iface.DisconnectProfile(prof_uuid, timeout=3)
            except Exception:
                pass

    def connect(self, mac: str = "") -> bool:
        """Connect to the specified (or auto-detected) Galaxy Buds device."""
        with self._lock:
            self._conn_gen += 1
            gen = self._conn_gen
        threading.Thread(target=self._connect_worker, args=(mac, gen), daemon=True).start()
        return True

    def _is_stale(self, gen: int) -> bool:
        with self._lock:
            return gen != self._conn_gen

    def _connect_worker(self, mac: str, gen: int) -> None:
        self._close_active_link(disconnect_profile=True)
        if self._is_stale(gen):
            return

        devices = self.list_devices(emit=False)
        if self._is_stale(gen):
            return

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
        self.state["connected"] = False
        self.state["deviceName"] = target["name"]
        self.state["deviceMac"] = target["address"]
        self.state["statusText"] = f"Connecting to {target['name']}..."
        self._emit()
        _log(
            f"Connect gen={gen} target={target['name']} ({target['address']}) "
            f"btConnected={target['btConnected']} hasSppNew={target['hasSppNew']} dbus={HAS_DBUS_GLIB and self._bus is not None}"
        )

        fd = -1
        initial_pkts: List[Tuple[int, bytes]] = []
        used_profile_path = ""
        used_profile_uuid = ""
        diag_parts: List[str] = []

        # Method 1: BlueZ ProfileManager1 + ConnectProfile (when python3-dbus + GLib are available)
        if HAS_DBUS_GLIB and self._bus is not None:
            try:
                dev_obj = self._bus.get_object("org.bluez", target["path"])
                dev_iface = dbus.Interface(dev_obj, "org.bluez.Device1")
                if not target["btConnected"]:
                    try:
                        dev_iface.Connect(timeout=8)
                        time.sleep(1.2)
                    except Exception as exc:
                        _log(f"Device1.Connect() note: {exc}")

                uuids_to_try = (
                    (UUID_SPP_NEW, UUID_SPP_LEGACY, UUID_SPP_STANDARD)
                    if target.get("hasSppNew") or "buds" in target["name"].lower()
                    else (UUID_SPP_NEW, UUID_SPP_STANDARD, UUID_SPP_LEGACY)
                )
                for uuid in uuids_to_try:
                    if self._is_stale(gen):
                        return
                    ok_prof, prof_path = self._ensure_profile(uuid)
                    if not ok_prof:
                        continue
                    with self._lock:
                        self._pending_fd = -1
                        self._pending_profile_path = prof_path
                        self._pending_fd_event.clear()

                    last_err = ""
                    for attempt in range(2):
                        try:
                            dev_iface.ConnectProfile(uuid, timeout=8)
                            last_err = ""
                            break
                        except Exception as exc:
                            last_err = str(exc)
                            if attempt == 0 and ("AlreadyConnected" in last_err or "InProgress" in last_err):
                                _log(f"ConnectProfile({uuid}) returned {last_err}; resetting profile and retrying")
                                try:
                                    dev_iface.DisconnectProfile(uuid, timeout=4)
                                except Exception:
                                    pass
                                time.sleep(0.5)
                                continue
                            break

                    got_fd = self._pending_fd_event.wait(timeout=3.0)
                    with self._lock:
                        cand_fd = self._pending_fd if got_fd else -1
                        self._pending_fd = -1
                        self._pending_profile_path = ""

                    if cand_fd >= 0:
                        if uuid == UUID_SPP_STANDARD:
                            # Verify generic 0x1101 really speaks Samsung Buds SPP before accepting
                            ok_spp, _rej, pkts = _verify_spp_fd(cand_fd, timeout_sec=1.5, send_handshake=True)
                            if not ok_spp:
                                _log(f"BlueZ ConnectProfile({uuid}) did not speak Samsung SPP; closing")
                                try:
                                    os.close(cand_fd)
                                except OSError:
                                    pass
                                try:
                                    dev_iface.DisconnectProfile(uuid, timeout=3)
                                except Exception:
                                    pass
                                continue
                            initial_pkts = pkts
                        fd = cand_fd
                        used_profile_path = prof_path
                        used_profile_uuid = uuid
                        _log(f"Connected via BlueZ Profile1 ({uuid})")
                        break
                    elif last_err:
                        short_err = last_err.splitlines()[0][:80]
                        _log(f"BlueZ ConnectProfile({uuid}) failed: {short_err}")
                        if uuid == UUID_SPP_NEW:
                            diag_parts.append(f"BlueZ: {short_err}")
            except Exception as exc:
                _log(f"Method 1 error: {exc}")
                diag_parts.append(f"BlueZ: {exc}")
        elif not target["btConnected"]:
            _bt_connect_cli(target.get("path", ""), target["address"])
            # Give ACL/A2DP up to 2.0s to settle before querying SDP/RFCOMM
            for _ in range(5):
                if self._is_stale(gen):
                    return
                time.sleep(0.4)
                refreshed = _list_devices_cli()
                if any(d["address"].upper() == target["address"].upper() and d["btConnected"] for d in refreshed):
                    time.sleep(0.4)
                    break

        if self._is_stale(gen):
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
            return

        # Method 2: Pure-Python L2CAP SDP discovery + verified direct AF_BLUETOOTH RFCOMM
        if fd < 0:
            # Release any unused BlueZ Profile1 registration before opening raw RFCOMM
            self._unregister_profile()
            primary_sdp, secondary_sdp = _sdp_find_spp_channels(target["address"])
            if self._is_stale(gen):
                return

            all_channels = list(range(1, 31))
            probe_channels = primary_sdp + [c for c in secondary_sdp if c not in primary_sdp]
            probe_channels += [c for c in all_channels if c not in probe_channels]
            _log(
                f"Method 2 RFCOMM probe: primary_sdp={primary_sdp}, secondary_sdp={secondary_sdp}, "
                f"total_candidates={len(probe_channels)}"
            )
            fd, initial_pkts, rfcomm_info = _open_rfcomm_verified(
                target["address"],
                probe_channels,
                sdp_confirmed=primary_sdp,
                cancel_check=lambda: self._is_stale(gen),
            )
            if fd < 0 and rfcomm_info != "cancelled":
                sdp_note = f"SDP={primary_sdp or secondary_sdp or 'none'}"
                diag_parts.append(f"{sdp_note}, RFCOMM: {rfcomm_info}")

        if self._is_stale(gen):
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
            return

        if fd < 0:
            diag = "; ".join(diag_parts)
            _log(f"Connect gen={gen} FAILED ({diag})")
            self.state["connecting"] = False
            self.state["connected"] = False
            self.state["statusText"] = (
                f"Could not open SPP channel for {target['name']}. "
                "Make sure the charging case is open or the earbuds are in your ears."
                + (f" [{diag}]" if diag else "")
            )
            self._emit()
            return

        with self._lock:
            if gen != self._conn_gen:
                try:
                    os.close(fd)
                except OSError:
                    pass
                return
            self._fd = fd
            self._active_profile_path = used_profile_path
            self._active_dev_path = target["path"] if used_profile_path else ""
            self._active_profile_uuid = used_profile_uuid

        self.state["connecting"] = False
        self.state["connected"] = True
        self.state["statusText"] = "Connected"
        self._emit()

        for msg_id, payload in initial_pkts:
            self._handle_message(msg_id, payload)

        self._rx_thread = threading.Thread(target=self._rx_loop, args=(gen, fd), daemon=True)
        self._rx_thread.start()

        # Handshake: send MANAGER_INFO (Samsung device type=1, Android SDK 34) + request version
        time.sleep(0.15)
        if not self._is_stale(gen):
            if not initial_pkts:
                self._send(MSG_MANAGER_INFO, bytes([1, 1, 34]))
                time.sleep(0.15)
            self._send(MSG_DEBUG_GET_VERSION)

    def disconnect(self, silent: bool = False) -> None:
        with self._lock:
            self._conn_gen += 1
        self._close_active_link(disconnect_profile=True)
        self._unregister_profile()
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

    def _rx_loop(self, gen: int, fd: int) -> None:
        buf = bytearray()
        reason = ""
        while not self._is_stale(gen):
            try:
                rlist, _, xlist = select.select([fd], [], [fd], 0.5)
                if not rlist and not xlist:
                    continue
                chunk = os.read(fd, 4096)
                if not chunk:
                    reason = "closed by earbuds"
                    break
                buf.extend(chunk)
                for msg_id, payload in decode_spp_stream(buf):
                    self._handle_message(msg_id, payload)
            except OSError as exc:
                if exc.errno in (errno.EINTR, errno.EAGAIN, errno.EWOULDBLOCK):
                    continue
                reason = errno.errorcode.get(exc.errno or 0, str(exc))
                break

        if not self._is_stale(gen):
            _log(f"RX loop gen={gen} ended unexpectedly: {reason}")
            with self._lock:
                if gen != self._conn_gen:
                    return
                self._conn_gen += 1
            self._close_active_link(disconnect_profile=False)
            self.state["connected"] = False
            self.state["connecting"] = False
            self.state["findMyBuds"] = False
            self.state["statusText"] = f"Connection lost ({reason})" if reason else "Connection lost"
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
            prev_in_ear = (1 if self.state.get("placementL") == "In ear" else 0) + (
                1 if self.state.get("placementR") == "In ear" else 0
            )
            self.state["placementL"] = PLACEMENT_LABELS.get(pl_l, "Unknown")
            self.state["placementR"] = PLACEMENT_LABELS.get(pl_r, "Unknown")
            new_in_ear = (1 if self.state["placementL"] == "In ear" else 0) + (
                1 if self.state["placementR"] == "In ear" else 0
            )
            if (
                self.state.get("autoPause")
                and self.state.get("androidMediaControl")
                and self.state.get("mediaPlaying")
                and prev_in_ear > new_in_ear
            ):
                threading.Thread(target=self.media_dispatch, args=("pause",), daemon=True).start()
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

            prev_in_ear = (1 if self.state.get("placementL") == "In ear" else 0) + (
                1 if self.state.get("placementR") == "In ear" else 0
            )
            self.state["placementL"] = PLACEMENT_LABELS.get(pl_l, "Unknown")
            self.state["placementR"] = PLACEMENT_LABELS.get(pl_r, "Unknown")
            new_in_ear = (1 if self.state["placementL"] == "In ear" else 0) + (
                1 if self.state["placementR"] == "In ear" else 0
            )
            if (
                self.state.get("autoPause")
                and self.state.get("androidMediaControl")
                and self.state.get("mediaPlaying")
                and prev_in_ear > new_in_ear
            ):
                threading.Thread(target=self.media_dispatch, args=("pause",), daemon=True).start()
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

        elif msg_id == MSG_TOUCH_UPDATED and len(p) >= 1:
            self.state["touchpadLock"] = bool(p[0])
            changed = True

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

    def _send_touch_lock_state(
        self,
        *,
        locked: Optional[bool] = None,
        single_tap: Optional[bool] = None,
        double_tap: Optional[bool] = None,
        triple_tap: Optional[bool] = None,
        touch_hold: Optional[bool] = None,
    ) -> bool:
        new_locked = self.state.get("touchpadLock", False) if locked is None else bool(locked)
        new_single = self.state.get("singleTapOn", True) if single_tap is None else bool(single_tap)
        new_double = self.state.get("doubleTapOn", True) if double_tap is None else bool(double_tap)
        new_triple = self.state.get("tripleTapOn", True) if triple_tap is None else bool(triple_tap)
        new_hold = self.state.get("touchHoldOn", True) if touch_hold is None else bool(touch_hold)
        payload = bytes([
            0 if new_locked else 1,
            1 if new_single else 0,
            1 if new_double else 0,
            1 if new_triple else 0,
            1 if new_hold else 0,
            1 if self.state.get("doubleTapCallOn", True) else 0,
            1 if self.state.get("touchHoldCallOn", True) else 0,
        ])
        if self._send(MSG_LOCK_TOUCHPAD, payload):
            self.state["touchpadLock"] = new_locked
            self.state["singleTapOn"] = new_single
            self.state["doubleTapOn"] = new_double
            self.state["tripleTapOn"] = new_triple
            self.state["touchHoldOn"] = new_hold
            self._emit()
            return True
        return False

    def set_touch_lock(self, locked: bool) -> None:
        self._send_touch_lock_state(locked=bool(locked))

    def set_single_tap(self, enabled: bool) -> None:
        self._send_touch_lock_state(single_tap=bool(enabled))

    def set_double_tap(self, enabled: bool) -> None:
        self._send_touch_lock_state(double_tap=bool(enabled))

    def set_triple_tap(self, enabled: bool) -> None:
        self._send_touch_lock_state(triple_tap=bool(enabled))

    def set_touch_hold(self, enabled: bool) -> None:
        self._send_touch_lock_state(touch_hold=bool(enabled))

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

    # --- Android & Sailfish Media Control ---

    def _apply_media_status(self, st: Optional[Dict[str, Any]]) -> bool:
        if not st:
            new_vals = {
                "mediaAvailable": os.path.exists(FP5_MEDIA_SOCK_PATH),
                "mediaActive": False,
                "mediaPlaying": False,
                "mediaApp": "",
                "mediaTitle": "",
                "mediaArtist": "",
                "mediaAlbum": "",
            }
        else:
            new_vals = {
                "mediaAvailable": bool(st.get("available", False)),
                "mediaActive": bool(st.get("active", False)),
                "mediaPlaying": bool(st.get("playing", False)),
                "mediaApp": str(st.get("app", "") or ""),
                "mediaTitle": str(st.get("title", "") or ""),
                "mediaArtist": str(st.get("artist", "") or ""),
                "mediaAlbum": str(st.get("album", "") or ""),
            }
        changed = False
        for k, v in new_vals.items():
            if self.state.get(k) != v:
                self.state[k] = v
                changed = True
        if changed:
            self._emit()
        return changed

    def _media_poll_loop(self) -> None:
        while not self._media_stop.is_set():
            try:
                st = _fp5_media_rpc({"cmd": "status"}, timeout=2.5)
                self._apply_media_status(st)
            except Exception:
                pass
            self._media_stop.wait(2.5)

    def refresh_media(self) -> None:
        def _run() -> None:
            st = _fp5_media_rpc({"cmd": "status", "force": True}, timeout=3.0)
            self._apply_media_status(st)

        threading.Thread(target=_run, daemon=True).start()

    def set_android_media_control(self, enabled: bool) -> None:
        val = bool(enabled)
        _write_android_media_enabled(val)
        self.state["androidMediaControl"] = val
        self._emit()

    def media_dispatch(self, key: str) -> None:
        def _run() -> None:
            st = _fp5_media_rpc({"cmd": "dispatch", "key": key}, timeout=4.0)
            if st is not None:
                self._apply_media_status(st)
                return
            mpris_map = {
                "play-pause": "PlayPause",
                "play": "Play",
                "pause": "Pause",
                "next": "Next",
                "previous": "Previous",
                "stop": "Stop",
            }
            if key in mpris_map:
                _mpris_session_cmd(mpris_map[key])

        threading.Thread(target=_run, daemon=True).start()


_CONTROLLER: Optional[GalaxyBudsController] = None


def _ctrl() -> GalaxyBudsController:
    global _CONTROLLER
    if _CONTROLLER is None:
        _CONTROLLER = GalaxyBudsController()
    return _CONTROLLER


def init() -> Dict[str, Any]:
    ctrl = _ctrl()
    ctrl.list_devices()
    return dict(ctrl.state)


def refresh_devices() -> List[Dict[str, Any]]:
    return _ctrl().list_devices()


def connect(mac: str = "") -> bool:
    return _ctrl().connect(mac)


def disconnect() -> None:
    if _CONTROLLER is not None:
        _CONTROLLER.disconnect()


def set_noise_control(mode: int) -> None:
    _ctrl().set_noise_control(mode)


def cycle_noise_control() -> None:
    _ctrl().cycle_noise_control()


def set_ambient_volume(level: int) -> None:
    _ctrl().set_ambient_volume(level)


def set_extra_high_ambient(enabled: bool) -> None:
    _ctrl().set_extra_high_ambient(enabled)


def set_anc_level(high: bool) -> None:
    _ctrl().set_anc_level(high)


def set_anc_one_earbud(enabled: bool) -> None:
    _ctrl().set_anc_one_earbud(enabled)


def set_voice_detect(enabled: bool) -> None:
    _ctrl().set_voice_detect(enabled)


def set_siren_detect(enabled: bool) -> None:
    _ctrl().set_siren_detect(enabled)


def set_equalizer(mode: int) -> None:
    _ctrl().set_equalizer(mode)


def set_touch_lock(locked: bool) -> None:
    _ctrl().set_touch_lock(locked)


def set_single_tap(enabled: bool) -> None:
    _ctrl().set_single_tap(enabled)


def set_double_tap(enabled: bool) -> None:
    _ctrl().set_double_tap(enabled)


def set_triple_tap(enabled: bool) -> None:
    _ctrl().set_triple_tap(enabled)


def set_touch_hold(enabled: bool) -> None:
    _ctrl().set_touch_hold(enabled)


def set_gaming_mode(enabled: bool) -> None:
    _ctrl().set_gaming_mode(enabled)


def set_sidetone(enabled: bool) -> None:
    _ctrl().set_sidetone(enabled)


def set_auto_pause(enabled: bool) -> None:
    _ctrl().set_auto_pause(enabled)


def set_seamless_connection(enabled: bool) -> None:
    _ctrl().set_seamless_connection(enabled)


def set_find_my_buds(active: bool) -> None:
    _ctrl().set_find_my_buds(active)


def set_android_media_control(enabled: bool) -> None:
    _ctrl().set_android_media_control(enabled)


def media_play_pause() -> None:
    _ctrl().media_dispatch("play-pause")


def media_next() -> None:
    _ctrl().media_dispatch("next")


def media_previous() -> None:
    _ctrl().media_dispatch("previous")


def media_refresh() -> None:
    _ctrl().refresh_media()
