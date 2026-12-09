"""Metz TV Desktop Remote — Native Windows WebView2 Edition (Bilingual ZH/EN).

Uses a tiny local ThreadingHTTPServer on 127.0.0.1 + native Edge WebView2 window so
JS fetch() calls never block or deadlock the WinForms UI thread.
"""
import ctypes
import json
import locale
import os
import queue
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import webview

from metz_api import KEYS, TV_FUNCTIONS, MetzError, MetzTV, discover, mac_from_arp, wake_on_lan

if getattr(sys, "frozen", False):
    RESOURCE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    DATA_DIR = os.path.dirname(sys.executable)
else:
    RESOURCE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR = RESOURCE_DIR

CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
UI_PATH = os.path.join(RESOURCE_DIR, "ui", "index.html")
ICON_PATH = os.path.join(RESOURCE_DIR, "ui", "metz_remote.ico")

# Exact ordered SDR picture profiles in the Metz bottom horizontal ribbon (verified live)
PICTURE_PROFILES = [
    ("Virtual HDR", "虚拟HDR", "Virtual HDR"),
    ("Eco", "节能", "Eco"),
    ("Television", "电视", "Television"),
    ("Sport", "体育", "Sport"),
    ("Cinema", "影院", "Cinema"),
    ("Filmmaker", "电影人", "Filmmaker"),
    ("Photo", "照片", "Photo"),
    ("Gaming", "游戏", "Gaming"),
    ("PC monitor", "PC显示", "PC Monitor"),
    ("Users", "自定义", "Users"),
]
PROFILE_IDS = [p[0] for p in PICTURE_PROFILES]
PROFILE_LABELS_ZH = {p[0]: p[1] for p in PICTURE_PROFILES}
PROFILE_LABELS_EN = {p[0]: p[2] for p in PICTURE_PROFILES}

DEFAULT_DEVICE_NAMES = {
    0x00: "TV",
    0x10: "HDMI 1",
    0x11: "HDMI 2",
    0x12: "HDMI 3",
    0x13: "HDMI 4",
    0x14: "AV",
    0x15: "Audio",
}


def detect_system_lang():
    try:
        if sys.platform == "win32":
            # Primary language ID 0x04 = Chinese
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "zh" if (lang_id & 0x3FF) == 0x04 else "en"
        loc = locale.getlocale()[0] or ""
        return "zh" if loc.lower().startswith("zh") else "en"
    except Exception:
        return "en"


def load_config():
    cfg = {
        "ip": "",
        "mac": "",
        "lang": "auto",
        "topmost": False,
        "current_profile": "PC monitor",
        "switch_mode": "menu",
        "hdr_mode": "SDR",
    }
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def set_app_user_model_id():
    """Give Windows 11 taskbar a dedicated AppUserModelID so it never groups under Python."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Metz.DesktopRemote.1")
    except Exception:
        pass


def apply_win11_style(title):
    if sys.platform != "win32":
        return
    try:
        u = ctypes.windll.user32
        hwnd = u.FindWindowW(None, title)
        if not hwnd:
            return
        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
        dark = ctypes.c_int(1)  # DWMWA_USE_IMMERSIVE_DARK_MODE
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        if os.path.exists(ICON_PATH):
            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x0010
            WM_SETICON = 0x0080
            u.LoadImageW.restype = ctypes.c_void_p
            h_small = u.LoadImageW(None, ICON_PATH, IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
            h_big = u.LoadImageW(None, ICON_PATH, IMAGE_ICON, 64, 64, LR_LOADFROMFILE)
            if h_small:
                u.SendMessageW(hwnd, WM_SETICON, 0, ctypes.c_void_p(h_small))
            if h_big:
                u.SendMessageW(hwnd, WM_SETICON, 1, ctypes.c_void_p(h_big))
    except Exception:
        pass


class RemoteController:
    def __init__(self):
        self.cfg = load_config()
        self.ip = (self.cfg.get("ip") or "").strip()
        self.mac = (self.cfg.get("mac") or "").strip()
        lang_cfg = self.cfg.get("lang", "auto")
        self.lang = lang_cfg if lang_cfg in ("zh", "en") else detect_system_lang()
        self.topmost = bool(self.cfg.get("topmost", False))
        cur = self.cfg.get("current_profile", "PC monitor")
        self.current_profile = cur if cur in PROFILE_IDS else "PC monitor"
        self.switch_mode = self.cfg.get("switch_mode", "menu")
        if self.switch_mode not in ("menu", "overlay"):
            self.switch_mode = "menu"
        self.hdr_mode = self.cfg.get("hdr_mode", "SDR")

        self.tv = MetzTV(self.ip, timeout=2.5) if self.ip else None
        self.online = False
        self.active_device = 19
        self.device_names = dict(DEFAULT_DEVICE_NAMES)
        self.profile_bar_until = 0.0
        self.window = None

        self._lock = threading.Lock()
        self._msg_seq = 0
        self._last_msg = self._t("就绪 · 正在连接美兹电视...", "Ready · Connecting to Metz TV...")
        self._last_tone = ""

        self._q = queue.Queue()
        self._stop = threading.Event()
        threading.Thread(target=self._worker_loop, daemon=True).start()
        threading.Thread(target=self._poll_loop, daemon=True).start()

    def attach(self, window):
        self.window = window

    def _t(self, zh, en):
        return zh if self.lang == "zh" else en

    def _prof_name(self, pid):
        return (PROFILE_LABELS_ZH if self.lang == "zh" else PROFILE_LABELS_EN).get(pid, pid)

    def _set_msg(self, msg, tone=""):
        with self._lock:
            self._msg_seq += 1
            self._last_msg = msg
            self._last_tone = tone

    def snapshot(self):
        return {
            "ip": self.ip,
            "mac": self.mac,
            "lang": self.lang,
            "online": self.online,
            "active_device": self.active_device,
            "active_device_name": self.device_names.get(self.active_device, "METZ"),
            "current_profile": self.current_profile,
            "switch_mode": self.switch_mode,
            "hdr_mode": self.hdr_mode,
            "topmost": self.topmost,
        }

    def state_payload(self):
        with self._lock:
            return {
                "state": self.snapshot(),
                "seq": self._msg_seq,
                "msg": self._last_msg,
                "tone": self._last_tone,
            }

    def _require_tv(self):
        if not self.tv or not self.ip:
            raise MetzError(self._t("未配置电视 IP，请点击右上角扫描", "No TV IP configured — click Scan"))
        return self.tv

    def _worker_loop(self):
        while not self._stop.is_set():
            try:
                task = self._q.get(timeout=0.5)
            except queue.Empty:
                continue
            if task is None:
                return
            try:
                task()
            except Exception as e:
                self._set_msg(self._t(f"操作出错: {e}", f"Error: {e}"), "err")

    def _poll_loop(self):
        time.sleep(1.2)
        if not self.ip:
            self._scan_sync()
        while not self._stop.is_set():
            if self._q.empty() and self.ip:
                self._refresh_sync(silent=True)
            for _ in range(30):
                if self._stop.is_set():
                    return
                time.sleep(0.5)

    def _scan_sync(self):
        self._set_msg(self._t("正在扫描局域网中的美兹电视...", "Scanning LAN for Metz TV..."), "warn")
        found = discover()
        if not found:
            self._set_msg(
                self._t("✕ 未扫描到 Metz 电视，请确认已开机且在同一局域网", "✕ No Metz TV found on LAN (ensure TV is on & MetzRemote enabled)"),
                "err",
            )
            return
        ip = next(iter(found.keys()))
        mac = mac_from_arp(ip) or self.mac
        self.ip = ip
        self.mac = mac
        self.tv = MetzTV(ip, timeout=2.5)
        self.cfg["ip"] = ip
        self.cfg["mac"] = mac
        save_config(self.cfg)
        self._refresh_sync(silent=False)

    def _refresh_sync(self, silent=True):
        if not self.ip:
            self.online = False
            if not silent:
                self._scan_sync()
            return
        try:
            devices, active_id, _ = self.tv.get_status()
            if devices:
                for did, raw in devices:
                    self.device_names[did] = (
                        raw.replace("Metz-TV", "TV")
                        .replace("Analog audio", "Audio")
                        .replace("Analog ", "")
                    )
            if active_id is not None:
                self.active_device = active_id
            mac = mac_from_arp(self.ip)
            if mac and mac != self.mac:
                self.mac = mac
                self.cfg["mac"] = mac
                save_config(self.cfg)
            self.online = True
            if not silent:
                self._set_msg(self._t("✓ 已连接美兹电视 · 就绪", "✓ Connected to Metz TV · Ready"), "ok")
        except MetzError:
            self.online = False
            if not silent:
                self._set_msg(
                    self._t("电视离线或待机中（可点“唤醒”或“扫描”）", "TV offline or in standby (try Wake or Scan)"),
                    "warn",
                )

    def _set_profile(self, pid):
        self.current_profile = pid
        self.cfg["current_profile"] = pid
        save_config(self.cfg)

    def _open_profile_bar_sync(self):
        tv = self._require_tv()
        tv.send_key(KEYS["exit"])
        time.sleep(0.22)
        if self.switch_mode == "overlay":
            tv.execute_function("picture_settings")
            time.sleep(0.45)
            return
        tv.send_key(KEYS["menu"])
        time.sleep(0.55)
        tv.send_key(KEYS["ok"])
        time.sleep(0.55)
        tv.send_key(KEYS["right"])
        time.sleep(0.26)
        tv.send_key(KEYS["right"])
        time.sleep(0.26)
        if self.hdr_mode == "HDR10":
            for _ in range(2):
                tv.send_key(KEYS["down"])
                time.sleep(0.22)
        tv.send_key(KEYS["ok"])
        time.sleep(0.55)

    # ---------- HTTP API dispatch ----------
    def handle(self, action, body):
        if action == "refresh_status":
            self._q.put(lambda: self._refresh_sync(silent=False))
            return {"ok": True, "state": self.snapshot()}

        if action == "toggle_lang":
            self.lang = "en" if self.lang == "zh" else "zh"
            self.cfg["lang"] = self.lang
            save_config(self.cfg)
            msg = self._t("✓ 已切换为简体中文", "✓ Switched to English")
            self._set_msg(msg, "ok")
            return {"ok": True, "msg": msg, "state": self.snapshot()}

        if action == "win_minimize":
            if self.window:
                threading.Thread(target=self.window.minimize, daemon=True).start()
            return {"ok": True}

        if action == "win_close":
            self._stop.set()
            if self.window:
                threading.Thread(target=self.window.destroy, daemon=True).start()
            return {"ok": True}

        if action == "resize_to":
            if self.window:
                w = max(360, int(round(body.get("width", 384))))
                h = max(600, min(int(round(body.get("height", 740))), 920))
                threading.Thread(target=self.window.resize, args=(w, h), daemon=True).start()
            return {"ok": True}

        if action == "toggle_topmost":
            self.topmost = not self.topmost
            self.cfg["topmost"] = self.topmost
            save_config(self.cfg)
            if self.window:
                val = self.topmost
                threading.Thread(target=setattr, args=(self.window, "on_top", val), daemon=True).start()
            msg = (
                self._t("✓ 已置顶悬浮", "✓ Always on top enabled")
                if self.topmost
                else self._t("✓ 已取消置顶", "✓ Always on top disabled")
            )
            self._set_msg(msg, "ok")
            return {"ok": True, "msg": msg, "state": self.snapshot()}

        if action == "toggle_switch_mode":
            self.switch_mode = "overlay" if self.switch_mode == "menu" else "menu"
            self.cfg["switch_mode"] = self.switch_mode
            save_config(self.cfg)
            self.profile_bar_until = 0.0
            msg = (
                self._t("✓ 稳妥菜单模式（调过亮度也永不偏格）", "✓ Reliable Menu mode (zero drift)")
                if self.switch_mode == "menu"
                else self._t("✓ 浮层秒切模式（极速无闪屏）", "✓ Fast Overlay mode (instant, no menu flash)")
            )
            self._set_msg(msg, "ok")
            return {"ok": True, "msg": msg, "state": self.snapshot()}

        if action == "toggle_hdr_mode":
            self.hdr_mode = "HDR10" if self.hdr_mode == "SDR" else "SDR"
            self.cfg["hdr_mode"] = self.hdr_mode
            save_config(self.cfg)
            msg = self._t(f"✓ 预设目标已切换为 {self.hdr_mode}", f"✓ Preset target: {self.hdr_mode}")
            self._set_msg(msg, "ok")
            return {"ok": True, "msg": msg, "state": self.snapshot()}

        if action == "save_settings":
            ip = (body.get("ip") or "").strip()
            mac = (body.get("mac") or "").strip()
            if not ip:
                return {"ok": False, "msg": self._t("请填写有效的电视 IP", "Please enter a valid TV IP")}
            self.ip = ip
            self.mac = mac
            self.tv = MetzTV(self.ip, timeout=2.5)
            self.cfg["ip"] = ip
            self.cfg["mac"] = mac
            save_config(self.cfg)
            msg = self._t(f"正在重连 {ip}...", f"Connecting to {ip}...")
            self._set_msg(msg, "warn")
            self._q.put(lambda: self._refresh_sync(silent=False))
            return {"ok": True, "warn": True, "msg": msg, "state": self.snapshot()}

        if action == "scan_tv":
            threading.Thread(target=self._scan_sync, daemon=True).start()
            return {"ok": True, "warn": True, "msg": self._t("正在扫描局域网...", "Scanning LAN...")}

        if action == "send_key":
            key_name = body.get("key")
            label = body.get("label") or key_name
            code = KEYS.get(key_name)
            if code is None:
                return {"ok": False, "msg": f"Unknown key: {key_name}"}
            if key_name in ("back", "exit", "home", "ok", "av", "power"):
                self.profile_bar_until = 0.0

            def job():
                t0 = time.time()
                try:
                    self._require_tv().send_key(code)
                    ms = int((time.time() - t0) * 1000)
                    self.online = True
                    self._set_msg(f"✓ {label} · {ms}ms", "ok")
                except MetzError as e:
                    self.online = False
                    self._set_msg(self._t(f"✕ {label} 失败: {e}", f"✕ {label} failed: {e}"), "err")

            self._q.put(job)
            return {"ok": True}

        if action == "tv_func":
            fn = body.get("func")
            label = body.get("label") or str(fn)
            fid = TV_FUNCTIONS.get(fn, fn)

            def job():
                t0 = time.time()
                try:
                    self._require_tv().execute_function(fid)
                    ms = int((time.time() - t0) * 1000)
                    self.online = True
                    self._set_msg(f"✓ {label} · {ms}ms", "ok")
                except MetzError as e:
                    self._set_msg(self._t(f"✕ {label} 失败: {e}", f"✕ {label} failed: {e}"), "err")

            self._q.put(job)
            return {"ok": True}

        if action == "select_source":
            did = int(body.get("id", 19))
            disp = body.get("label") or self.device_names.get(did, str(did))

            def job():
                t0 = time.time()
                try:
                    self._require_tv().select_source(did)
                    ms = int((time.time() - t0) * 1000)
                    self.active_device = did
                    self.online = True
                    self._set_msg(self._t(f"✓ 已切换至 {disp} · {ms}ms", f"✓ Switched to {disp} · {ms}ms"), "ok")
                    time.sleep(0.6)
                    self._refresh_sync(silent=True)
                except MetzError as e:
                    self._set_msg(self._t(f"✕ 切换 {disp} 失败: {e}", f"✕ Switch to {disp} failed: {e}"), "err")

            self._q.put(job)
            return {"ok": True}

        if action == "send_text":
            txt = (body.get("text") or "").strip()
            is_url = bool(body.get("is_url", False))
            if not txt:
                return {"ok": False, "msg": self._t("内容不能为空", "Input cannot be empty")}

            def job():
                try:
                    tv = self._require_tv()
                    if is_url:
                        tv.open_url(txt)
                        self._set_msg(self._t(f"✓ 已推送网址: {txt[:26]}", f"✓ Sent URL: {txt[:26]}"), "ok")
                    else:
                        tv.send_text(txt)
                        self._set_msg(self._t(f"✓ 已发送文字: {txt[:26]}", f"✓ Sent text: {txt[:26]}"), "ok")
                except MetzError as e:
                    self._set_msg(self._t(f"✕ 发送失败: {e}", f"✕ Send failed: {e}"), "err")

            self._q.put(job)
            return {"ok": True}

        if action == "smart_power":
            self.profile_bar_until = 0.0

            def job():
                t0 = time.time()
                try:
                    self._require_tv().send_key(KEYS["power"])
                    ms = int((time.time() - t0) * 1000)
                    self._set_msg(self._t(f"✓ 电源 / 待机 · {ms}ms", f"✓ Power / Standby · {ms}ms"), "ok")
                    time.sleep(1.5)
                    self._refresh_sync(silent=True)
                except MetzError:
                    if self.mac.strip():
                        try:
                            wake_on_lan(self.mac.strip(), ip_hint=self.ip or None)
                            self._set_msg(
                                self._t("⚡ 电视已待机，已发送 WOL 唤醒包", "⚡ TV in standby — sent Wake-on-LAN packet"),
                                "warn",
                            )
                            time.sleep(4)
                            self._refresh_sync(silent=False)
                            return
                        except MetzError as e:
                            self._set_msg(self._t(f"✕ 唤醒失败: {e}", f"✕ Wake failed: {e}"), "err")
                            return
                    self._set_msg(
                        self._t("✕ 电视已深度待机（Wi-Fi 待机将断网）", "✕ TV in deep standby (WOL requires Ethernet)"),
                        "err",
                    )

            self._q.put(job)
            return {"ok": True}

        if action == "wake_wol":
            if not self.mac.strip():
                return {"ok": False, "msg": self._t("未填写电视 MAC 地址", "TV MAC address not set")}

            def job():
                try:
                    wake_on_lan(self.mac.strip(), ip_hint=self.ip or None)
                    self._set_msg(self._t(f"⚡ 已发送 WOL 唤醒包 ({self.mac})", f"⚡ Sent WOL magic packet ({self.mac})"), "warn")
                    time.sleep(4)
                    self._refresh_sync(silent=False)
                except MetzError as e:
                    self._set_msg(self._t(f"✕ 唤醒失败: {e}", f"✕ Wake failed: {e}"), "err")

            self._q.put(job)
            return {"ok": True}

        if action == "sync_profile":
            pid = body.get("pid")
            if pid not in PROFILE_IDS:
                return {"ok": False, "msg": self._t("无效预设", "Invalid preset")}
            self._set_profile(pid)
            nm = self._prof_name(pid)
            msg = self._t(f"✓ 已校准当前画质: {nm}（未发键）", f"✓ Synced current preset: {nm} (no key sent)")
            self._set_msg(msg, "ok")
            return {"ok": True, "msg": msg, "state": self.snapshot()}

        if action == "open_profile_bar":
            def job():
                self._set_msg(self._t("正在打开画质预设条...", "Opening picture profile bar..."), "warn")
                try:
                    self._open_profile_bar_sync()
                    self.profile_bar_until = time.time() + (7.5 if self.switch_mode == "overlay" else 18.0)
                    self._set_msg(
                        self._t("✓ 已打开预设条（点 ◀ / ▶ 或预设名切换）", "✓ Profile bar open (click Prev/Next or a preset)"),
                        "ok",
                    )
                except MetzError as e:
                    self.profile_bar_until = 0.0
                    self._set_msg(self._t(f"✕ 打开预设条失败: {e}", f"✕ Failed to open bar: {e}"), "err")

            self._q.put(job)
            return {"ok": True}

        if action == "step_profile":
            d = 1 if int(body.get("dir", 1)) > 0 else -1

            def job():
                try:
                    if time.time() > self.profile_bar_until:
                        self._set_msg(self._t("正在打开预设条并切换...", "Opening bar & stepping..."), "warn")
                        self._open_profile_bar_sync()
                    self._require_tv().send_key(KEYS["right"] if d > 0 else KEYS["left"])
                    self.profile_bar_until = time.time() + (7.5 if self.switch_mode == "overlay" else 18.0)
                    cur_i = PROFILE_IDS.index(self.current_profile)
                    new_pid = PROFILE_IDS[(cur_i + d) % len(PROFILE_IDS)]
                    self._set_profile(new_pid)
                    nm = self._prof_name(new_pid)
                    self._set_msg(
                        self._t(f"✓ 已移至: {nm}（点 ✓ 确认退出）", f"✓ Selected: {nm} (click Confirm)"),
                        "ok",
                    )
                except MetzError as e:
                    self.profile_bar_until = 0.0
                    self._set_msg(self._t(f"✕ 切换失败: {e}", f"✕ Step failed: {e}"), "err")

            self._q.put(job)
            return {"ok": True}

        if action == "confirm_profile_bar":
            def job():
                try:
                    tv = self._require_tv()
                    if self.switch_mode == "menu":
                        tv.send_key(KEYS["ok"])
                        time.sleep(0.32)
                    tv.send_key(KEYS["exit"])
                    self.profile_bar_until = 0.0
                    nm = self._prof_name(self.current_profile)
                    self._set_msg(self._t(f"✓ 已确认画质: {nm}", f"✓ Confirmed preset: {nm}"), "ok")
                except MetzError as e:
                    self._set_msg(self._t(f"✕ 确认失败: {e}", f"✕ Confirm failed: {e}"), "err")

            self._q.put(job)
            return {"ok": True}

        if action == "switch_profile":
            pid = body.get("pid")
            if pid not in PROFILE_IDS:
                return {"ok": False, "msg": self._t("未知画质预设", "Unknown preset")}

            def job():
                t0 = time.time()
                cur_i = PROFILE_IDS.index(self.current_profile)
                tgt_i = PROFILE_IDS.index(pid)
                delta = tgt_i - cur_i
                nm = self._prof_name(pid)
                if delta == 0 and time.time() > self.profile_bar_until:
                    self._set_msg(
                        self._t(f"✓ 当前已是 {nm}（如不符请右键实际预设校准）", f"✓ Already on {nm} (right-click actual preset to sync)"),
                        "ok",
                    )
                    return
                self._set_msg(self._t(f"正在切换画质 → {nm}...", f"Switching preset → {nm}..."), "warn")
                try:
                    if time.time() > self.profile_bar_until:
                        self._open_profile_bar_sync()
                    tv = self._require_tv()
                    step_key = KEYS["right"] if delta > 0 else KEYS["left"]
                    for _ in range(abs(delta)):
                        tv.send_key(step_key)
                        time.sleep(0.22)
                    time.sleep(0.24)
                    if self.switch_mode == "menu":
                        tv.send_key(KEYS["ok"])
                        time.sleep(0.35)
                    tv.send_key(KEYS["exit"])
                    self.profile_bar_until = 0.0
                    self._set_profile(pid)
                    ms = int((time.time() - t0) * 1000)
                    self._set_msg(self._t(f"✓ 已切换至 {nm} · {ms}ms", f"✓ Switched to {nm} · {ms}ms"), "ok")
                except MetzError as e:
                    self.profile_bar_until = 0.0
                    self._set_msg(self._t(f"✕ 切换画质失败: {e}", f"✕ Preset switch failed: {e}"), "err")

            self._q.put(job)
            return {"ok": True}

        return {"ok": False, "msg": f"Unknown endpoint: {action}"}


def start_local_server(ctrl):
    html_bytes = open(UI_PATH, "rb").read()
    ico_bytes = open(ICON_PATH, "rb").read() if os.path.exists(ICON_PATH) else b""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def _send_json(self, obj, code=200):
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/" or self.path.startswith("/?"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(html_bytes)
            elif self.path == "/favicon.ico" and ico_bytes:
                self.send_response(200)
                self.send_header("Content-Type", "image/x-icon")
                self.send_header("Content-Length", str(len(ico_bytes)))
                self.end_headers()
                self.wfile.write(ico_bytes)
            elif self.path == "/api/state":
                self._send_json(ctrl.state_payload())
            else:
                self.send_error(404)

        def do_POST(self):
            if not self.path.startswith("/api/"):
                self.send_error(404)
                return
            action = self.path[5:]
            n = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(n) if n > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                body = {}
            self._send_json(ctrl.handle(action, body))

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


def main():
    set_app_user_model_id()
    ctrl = RemoteController()
    srv, port = start_local_server(ctrl)
    title = "METZ Remote"

    win = webview.create_window(
        title=title,
        url=f"http://127.0.0.1:{port}/",
        width=384,
        height=728,
        min_size=(360, 600),
        frameless=True,
        easy_drag=False,
        on_top=ctrl.topmost,
        background_color="#0b0c10",
    )
    ctrl.attach(win)

    def on_shown():
        time.sleep(0.25)
        apply_win11_style(title)

    try:
        webview.start(on_shown, gui="edgechromium")
    finally:
        ctrl._stop.set()
        srv.shutdown()


if __name__ == "__main__":
    main()
