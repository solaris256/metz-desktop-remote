"""Metz Classic TV LAN control (same protocol as the official "Metz Remote" app).

SOAP over HTTP to port 49200, service urn:metz.de:service:RCRService:1.
Key codes were taken from the official app (ButtonLayout.rcViewMap).
"""
import re
import socket
import struct
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from xml.sax.saxutils import escape

PORT = 49200
MECARI_PORT = 1938
NS = "urn:metz.de:service:RCRService:1"
CONTROL_PATH = "/services/rcr/control/RCRService"
SSDP_ST = "urn:metz.de:device:RemoteControlReceiver:1"

# ---- port 1938 native TV functions (from Metz Remote 4.0.1 FunctionKeyItem) ----
TV_FUNCTIONS = {
    "picture_settings": 39,  # Picture quick overlay
    "picture_format": 9,     # Aspect ratio / format
    "screen_off": 22,        # OLED pure-black screen off (keeps LAN/Wi-Fi alive)
    "sound_settings": 28,    # Sound settings
    "speakers_toggle": 43,   # Toggle internal speakers
    "sleep_timer": 11,       # Sleep timer
    "equalizer": 31,         # Equalizer
    "picture_demo": 44,      # Picture demo split mode
}

# ---- key codes (from Metz Remote 4.0.1) ----
KEYS = {
    "power": 11, "off": 51,
    "0": 1, "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10,
    "f1": 12, "f2": 13, "f3": 14,
    "blue": 18, "yellow": 19, "portal": 20, "green": 21, "red": 22,
    "up": 23, "down": 24, "left": 25, "right": 26,
    "vol_up": 27, "vol_down": 28, "help": 29, "pip": 30,
    "back": 33, "pause": 34, "mute": 35, "text": 36, "epg": 37, "menu": 38,
    "ok": 39, "exit": 40, "rewind": 41, "forward": 42, "play": 43, "stop": 44,
    "record": 45, "ch_up": 46, "ch_down": 47, "home": 48, "av": 49,
}
KEY_SELECT_SOURCE = 255  # with DestinationDevice = source id

MSG_TEXT = 0
MSG_WEBLINK = 5


class MetzError(Exception):
    pass


class MetzTV:
    def __init__(self, ip, timeout=3.0):
        self.ip = ip
        self.timeout = timeout
        self._msg_id = int(time.time()) % 100000

    # ---------- low level ----------
    def _soap(self, action, args=""):
        body = ('<?xml version="1.0" encoding="utf-8"?>'
                '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                f'<u:{action} xmlns:u="{NS}">{args}</u:{action}>'
                '</s:Body></s:Envelope>').encode("utf-8")
        head = (f"POST {CONTROL_PATH} HTTP/1.1\r\n"
                f"Host: {self.ip}:{PORT}\r\n"
                f'SOAPAction: "{NS}#{action}"\r\n'
                'Content-Type: text/xml; charset="utf-8"\r\n'
                f"Content-Length: {len(body)}\r\n"
                "Connection: close\r\n\r\n").encode("ascii")
        try:
            with socket.create_connection((self.ip, PORT), timeout=self.timeout) as s:
                s.sendall(head + body)
                data = b""
                while True:
                    chunk = s.recv(8192)
                    if not chunk:
                        break
                    data += chunk
                    if b"</s:Envelope>" in data:
                        break
        except OSError as e:
            raise MetzError(f"Connection failed: {e}") from e
        text = data.decode("utf-8", "ignore")
        if " 200 " not in text.split("\r\n", 1)[0]:
            raise MetzError(text.split("\r\n", 1)[0] or "No response from TV")
        return text

    @staticmethod
    def _field(xml, name):
        m = re.search(rf"<{name}>(.*?)</{name}>", xml, re.S)
        return m.group(1).strip() if m else None

    # ---------- commands ----------
    def send_key(self, code, dest=0, hold=0):
        self._soap("SendKeyCode",
                   f"<KeyCode>{int(code)}</KeyCode>"
                   f"<DestinationDevice>{int(dest)}</DestinationDevice>"
                   f"<ButtonHold>{int(hold)}</ButtonHold>")

    def key(self, name):
        self.send_key(KEYS[name])

    def select_source(self, device_id):
        self.send_key(KEY_SELECT_SOURCE, dest=device_id)

    def send_text(self, text, msg_type=MSG_TEXT):
        self._msg_id += 1
        self._soap("SendText",
                   f"<Message>{escape(text)}</Message>"
                   f"<MessageID>{self._msg_id}</MessageID>"
                   f"<MessageType>{int(msg_type)}</MessageType>")

    def open_url(self, url):
        self.send_text(url, MSG_WEBLINK)

    # ---------- port 1938 (mecari native TV functions) ----------
    @staticmethod
    def _recv_exact(sock, n):
        buf = b""
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                raise MetzError("TV closed port 1938 connection")
            buf += chunk
        return buf

    def _mecari_call(self, cmd, payload=b"", service=1):
        try:
            with socket.create_connection((self.ip, MECARI_PORT), timeout=self.timeout) as s:
                s.settimeout(self.timeout)
                total = len(payload) + 7
                pkt = (
                    struct.pack(">I", total)
                    + b"\x01\x47\x00\x00"
                    + bytes([service])
                    + struct.pack(">H", cmd)
                    + payload
                )
                s.sendall(pkt)
                ack_len = struct.unpack(">I", self._recv_exact(s, 4))[0]
                ack = self._recv_exact(s, ack_len)
                if len(ack) < 2 or ack[1] != 0xFD:
                    raise MetzError(f"Port 1938 NACK (0x{ack[1]:02x})" if len(ack) >= 2 else "Port 1938 missing ACK")
                rsp_len = struct.unpack(">I", self._recv_exact(s, 4))[0]
                return self._recv_exact(s, rsp_len)
        except OSError as e:
            raise MetzError(f"Port 1938 connection failed: {e}") from e

    def get_available_functions(self):
        """Return list of native TV function IDs supported on port 1938."""
        rsp = self._mecari_call(0x006D)
        if len(rsp) < 9:
            return []
        n = (len(rsp) - 9) // 4
        return list(struct.unpack(f">{n}I", rsp[9:9 + 4 * n]))

    def execute_function(self, func_id):
        """Execute a native Metz TV function via port 1938 (e.g., 39=Picture Settings, 22=Screen Off)."""
        if isinstance(func_id, str):
            func_id = TV_FUNCTIONS[func_id]
        self._mecari_call(0x006C, struct.pack(">I", int(func_id)))

    def run_sequence(self, steps):
        """Run a macro sequence of actions like [('func', 39), ('wait', 0.35), ('key', 'down'), ('key', 'ok')]."""
        for kind, val in steps:
            if kind == "wait":
                time.sleep(float(val))
            elif kind == "func":
                self.execute_function(val)
            elif kind == "key":
                code = KEYS[val] if isinstance(val, str) else int(val)
                self.send_key(code)
            elif kind == "source":
                self.select_source(int(val))

    # ---------- state ----------
    def get_active_device(self):
        v = self._field(self._soap("GetActiveDevice"), "ActiveDevice")
        return int(v) if v and v.lstrip("-").isdigit() else None

    def get_power_state(self):
        v = self._field(self._soap("GetPowerState"), "PowerState")
        return int(v) if v and v.lstrip("-").isdigit() else None

    def get_device_list(self):
        """Returns ([(id, name), ...], active_id)."""
        devices, active_id, _ = self.get_status()
        return devices, active_id

    def get_status(self):
        """Single SOAP call returning ([(id, name), ...], active_id, power_state)."""
        xml = self._soap("GetDeviceList")
        raw = self._field(xml, "DeviceList") or ""
        parts = [p for p in raw.split(";") if p != ""]
        devices = []
        for i in range(0, len(parts) - 1, 2):
            try:
                devices.append((int(parts[i], 0), parts[i + 1]))
            except ValueError:
                pass
        act = self._field(xml, "ActiveDevice")
        pwr = self._field(xml, "PowerState")
        return (
            devices,
            int(act) if act and act.lstrip("-").isdigit() else None,
            int(pwr) if pwr and pwr.lstrip("-").isdigit() else None,
        )


# ---------- discovery / helpers ----------
def local_ipv4s():
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:  # the interface used for the default route
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return [ip for ip in ips if not ip.startswith(("127.", "169.254."))]


def discover_ssdp(timeout=2.5):
    found = {}
    msgs = [
        ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
         f'MAN: "ssdp:discover"\r\nMX: 2\r\nST: {st}\r\n\r\n').encode()
        for st in (SSDP_ST, "ssdp:all")
    ]
    socks = []
    for ip in local_ipv4s():
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
            s.bind((ip, 0))
            s.settimeout(0.25)
            for msg in msgs:
                s.sendto(msg, ("239.255.255.250", 1900))
            socks.append(s)
        except OSError:
            pass
    end = time.time() + timeout
    while time.time() < end and socks:
        for s in socks:
            try:
                data, addr = s.recvfrom(65535)
            except OSError:
                continue
            txt = data.decode("utf-8", "ignore")
            if (SSDP_ST in txt or f":{PORT}/" in txt) and ("metz" in txt.lower() or f":{PORT}/" in txt):
                udn = re.search(r"(?i)uuid:([0-9A-F-]+)", txt)
                found[addr[0]] = udn.group(1) if udn else ""
    for s in socks:
        s.close()
    return found


def discover_scan():
    """Fallback: scan each local /24 for port 49200."""
    cands = []
    for ip in local_ipv4s():
        pre = ip.rsplit(".", 1)[0] + "."
        cands += [pre + str(i) for i in range(1, 255) if pre + str(i) != ip]

    def probe(ip):
        try:
            socket.create_connection((ip, PORT), timeout=0.6).close()
            return ip
        except OSError:
            return None

    with ThreadPoolExecutor(128) as ex:
        hits = [h for h in ex.map(probe, cands) if h]
    tvs = {}
    for ip in hits:
        try:
            MetzTV(ip, 1.5).get_active_device()
            tvs[ip] = ""
        except MetzError:
            pass
    return tvs


def discover():
    return discover_ssdp() or discover_scan()


def mac_from_arp(ip):
    try:
        raw = subprocess.run(
            ["arp", "-a", ip],
            capture_output=True,
            timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout or b""
        out = raw.decode("latin-1", errors="ignore")
    except Exception:
        return None
    m = re.search(rf"{re.escape(ip)}\s+([0-9a-fA-F]{{2}}(?:[-:][0-9a-fA-F]{{2}}){{5}})", out)
    return m.group(1).replace("-", ":").lower() if m else None


def wake_on_lan(mac, ip_hint=None):
    hexmac = re.sub(r"[^0-9a-fA-F]", "", mac or "")
    if len(hexmac) != 12:
        raise MetzError("Invalid MAC address")
    packet = b"\xff" * 6 + bytes.fromhex(hexmac) * 16
    targets = ["255.255.255.255"]
    if ip_hint:
        targets.insert(0, ip_hint.rsplit(".", 1)[0] + ".255")
        targets.append(ip_hint)
    # Bind to each real local IPv4 interface so Windows doesn't route broadcast into VMware/VPN adapters.
    bind_ips = local_ipv4s() or ["0.0.0.0"]
    sent = 0
    for lip in bind_ips:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                s.bind((lip, 0))
                local_bcast = lip.rsplit(".", 1)[0] + ".255"
                dests = list(dict.fromkeys([local_bcast] + targets))
                for _ in range(3):
                    for t in dests:
                        for port in (9, 7):
                            try:
                                s.sendto(packet, (t, port))
                                sent += 1
                            except OSError:
                                pass
        except OSError:
            pass
    if sent == 0:
        raise MetzError("Failed to broadcast Wake-on-LAN packet")
