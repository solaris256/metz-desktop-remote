<div align="center">

<img src="assets/icon.png" width="96" height="96" alt="Metz Desktop Remote Icon" />

# Metz TV Desktop Remote

**A sleek, hardware-inspired Windows desktop remote for Metz Classic OLED & LED TVs over LAN.**

**English** | [简体中文](README.zh-CN.md)

![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=flat-square&logo=windows)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![UI](https://img.shields.io/badge/UI-Edge%20WebView2-e11d48?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)

</div>

---

## Why This Exists

If you use a **Metz Classic** OLED/LED TV as a 4K 120Hz PC monitor or home theater display, pointing the sluggish IR remote every time you want to adjust volume, switch HDMI inputs, blank the OLED panel, or toggle picture presets gets old fast.

**Metz TV Desktop Remote** speaks the **native Metz LAN control protocols** directly from your PC — fast (~25ms latency), lightweight, bilingual (**EN / 中文** live switch), and styled like a precision German anodized-metal remote.

> **Compatibility Note**
> Works with **Metz Classic** TVs that support the official *Metz Remote* mobile app (`de.metz.android.mecaremote`, UPnP/SOAP port `49200` + `mecari` port `1938` — e.g., Lunis, Topas, Aurus, Fineo, Planea, etc.).
> Not intended for **Metz Blue** Android TV / Google TV models.

---

## Features

- **Hardware-Inspired Frameless UI**: Obsidian anodized-metal aesthetic powered by native Windows 11 Edge WebView2 (4K HiDPI crisp, native rounded corners, custom high-DPI app icon, always-on-top pin).
- **Live Bilingual UI (`EN / 中`)**: Auto-detects system language and switches instantly between English and Simplified Chinese from the top bar.
- **Zero-Config LAN Discovery**: Automatically scans via SSDP + subnet fallback on first run to discover your TV's IP and MAC address.
- **PC-Monitor-First Layout**:
  - **One-click HDMI 1–4** segmented switcher with live active input badge.
  - **OLED Pure-Black Screen Off** (`port 1938` native `func 22`) — turns off the OLED panel to prevent burn-in while keeping the TV powered & Wi-Fi connected (press any key to wake instantly).
  - **One-click Picture Presets** (`PC Monitor`, `Gaming`, `Cinema`, `Filmmaker`, `Virtual HDR`, `Eco`, `Photo`, `Users`) with both **Reliable Menu Mode** (zero drift, supports SDR & HDR10) and **Fast Overlay Mode**, plus right-click instant sync.
  - **Circular D-Pad Ring & Vertical Volume Rocker**: Supports press-and-hold auto-repeat and **mouse wheel volume control**.
  - **Broadcast Clutter Hidden**: Channel +/-, EPG, 0–9 numpad, color keys, F1–F3, analog inputs, and text/URL push are neatly tucked inside a collapsible bottom drawer.
- **Smart Power & Multi-NIC Wake-on-LAN**: Sends standby toggle when reachable and automatically falls back to broadcasting WOL magic packets across all real physical NICs (avoids VMware/VPN adapter routing traps).
- **Full Keyboard Shortcuts** (when window is focused):
  - `↑ ↓ ← →` Navigate · `Enter` / `Space` OK · `Backspace` / `Esc` Back · `Shift+Esc` Exit
  - `+` / `=` / `-` Volume · `M` Mute · `H` Home · `Tab` Menu

---

## Prerequisites on Your Metz TV

1. Connect your Metz TV and PC to the **same local network**.
2. On the TV, open **Menu → Network → Local Services** and enable **Allow MetzRemote App**.
3. *(Optional, for Wake-on-LAN from deep standby)* Enable **Wake-on-LAN** in the same menu and connect the TV via **wired Ethernet** (most Metz Classic chassis power down Wi-Fi in deep standby).

---

## Quick Start

### Option 1: Download Prebuilt Windows Executable (Recommended)
1. Download `MetzRemote-Windows-x64.zip` from the [Releases](https://github.com/solaris256/metz-desktop-remote/releases) page and extract it.
2. Double-click **`MetzRemote.exe`** (it automatically discovers your TV on the first run and saves `config.json` in the same folder).
3. Right-click the taskbar icon → **Pin to taskbar** for instant access.

### Option 2: Run from Source
Requires Python 3.10+ on Windows 10/11 (Edge WebView2 Runtime is built into Windows 11).

```powershell
git clone https://github.com/solaris256/metz-desktop-remote.git
cd metz-desktop-remote
pip install -r requirements.txt
python remote_app.py
```

Or double-click **`launch.vbs`** to launch silently without a console window.

### Option 3: Build `MetzRemote.exe` Yourself

```powershell
pip install -r requirements-build.txt
.\build.ps1
```

The standalone executable will be generated at `dist\MetzRemote\MetzRemote.exe`.

---

## Metz Classic LAN Protocol Reference

This project includes a clean, zero-dependency Python client ([`metz_api.py`](metz_api.py)) implementing both Metz Classic LAN protocols:

1. **Port `49200` — UPnP / SOAP (`urn:metz.de:service:RCRService:1`)**
   - Endpoint: `POST /services/rcr/control/RCRService`
   - Actions: `SendKeyCode` (`KeyCode`, `DestinationDevice`, `ButtonHold`), `GetDeviceList`, `GetActiveDevice`, `GetPowerState`, `SendText` (`MessageType=0` text, `5` URL).
   - Direct source switching: `SendKeyCode` with `KeyCode=255` and `DestinationDevice` = `0x00` (TV), `0x10..0x13` (HDMI 1–4), `0x14` (AV), `0x15` (Audio).
2. **Port `1938` — Binary `mecari` (`NetworkControlServer`)**
   - 11-byte framed TCP protocol (`>I total_len` + `0x01 0x47 0x00 seq 0x01` + `>H cmd` + `payload`).
   - `cmd 0x006D`: Query available native TV function IDs (`>I` array).
   - `cmd 0x006C`: Execute native TV function (`>I func_id`), e.g. `39` = Picture Quick Overlay, `22` = Screen Off, `9` = Aspect Ratio, `28` = Sound Settings, `43` = Toggle Speakers, `11` = Sleep Timer.

---

## FAQ

- **Why didn't Wake-on-LAN wake my TV over Wi-Fi?**
  Metz Classic hardware typically cuts power to the Wi-Fi module during deep standby to meet European ErP power regulations. Connect an **Ethernet cable** and click **Scan** so the app records your wired MAC address. For Wi-Fi users, use the **Screen Off** button instead to blank the OLED panel without disconnecting from LAN.
- **A picture preset landed one slot off?**
  Right-click whichever preset your TV is actually showing to re-sync without sending keys. If your TV firmware uses a different horizontal preset order, edit `PICTURE_PROFILES` in `remote_app.py`.

---

## License

[MIT](LICENSE)
