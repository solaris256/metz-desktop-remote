<div align="center">

<img src="assets/icon.png" width="96" height="96" alt="Metz Desktop Remote 图标" />

# Metz 美兹电视电脑版遥控器

**专为德系 Metz Classic（美兹经典系列）OLED / LED 电视打造的 Windows 局域网桌面遥控器。**

[English](README.md) | **简体中文**

![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=flat-square&logo=windows)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![UI](https://img.shields.io/badge/UI-Edge%20WebView2-e11d48?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)

</div>

---

## 项目简介

把 **Metz Classic** OLED 电视接在电脑上当 4K 120Hz 大屏显示器或家庭影院时，原装红外遥控器不仅指向性强、手感一般，每次调音量、切 HDMI、息屏防烧屏或切换画质预设都很麻烦。

**Metz TV Desktop Remote** 通过局域网直接调用美兹电视原生协议控制电视——延迟仅 ~25ms、零卡顿、支持顶栏 **中 / EN 实时双语切换**，采用黑曜石金属质感 + Windows 11 原生 WebView2 渲染，可固定在任务栏一键呼出。

> **适用型号说明**
> 适用于支持官方 *Metz Remote* 手机 App（`de.metz.android.mecaremote`，开放 `49200` SOAP 与 `1938` 端口）的德系 **Metz Classic** 机型（如 Lunis、Topas、Aurus、Fineo、Planea 等）。
> 不适用于采用 Android TV / 酷开系统的 **Metz Blue** 机型。

---

## 核心特性

- **工业风无边框质感界面**：黑曜石磨砂金属渐变 + 美兹绯红指示灯，基于 Windows 原生 Edge WebView2 渲染（4K 高分屏矢量锐利、Win11 原生圆角、专属高清图标、支持窗口置顶悬浮）。
- **内置实时中英双语（`中 / EN`）**：自动识别系统语言，点击顶栏即可零重启无缝切换中文 / 英文界面与状态提示。
- **开箱自动发现电视**：首次启动自动通过 SSDP + 局域网段扫描发现美兹电视并保存 IP 与 MAC 地址。
- **专为电脑大屏精简优化**：
  - **分段式 HDMI 1–4 直切条**：实时高亮当前激活信号源，一点直切。
  - **OLED 一键纯黑息屏**（`1938` 端口原生功能 `#22`）：仅关闭 OLED 面板发光以防烧屏，**不断电、Wi-Fi 不掉线**，按任意键秒亮。
  - **一键画质预设切换**（`PC显示 / 游戏 / 影院 / 电影人 / 虚拟HDR / 节能 / 照片 / 自定义`）：提供 **稳妥菜单模式**（支持 SDR / HDR10、调过亮度永不偏格）与 **浮层秒切模式**，支持右键任意预设 1 秒校准状态。
  - **圆形精密方向环 + 竖向音量拨杆**：方向键与音量支持鼠标长按连发，在音量条上直接**滚动鼠标滚轮**即可调音量。
  - **隐藏看电视台冗余按键**：频道 +/-、EPG 节目单、0–9 数字键、红绿黄蓝四色键、F1–F3、模拟信号源与电脑发字/推网址全部收纳进底部可折叠抽屉，主界面极简清爽。
- **智能电源与多网卡 Wake-on-LAN**：电视在线时发送待机键，检测到深度待机时自动绑定本机所有物理网卡广播 WOL 唤醒包（避免 VMware / VPN 虚拟网卡劫持广播）。
- **完整键盘快捷键**（窗口聚焦时生效）：
  - `↑ ↓ ← →` 方向导航 · `Enter` / `空格` 确定 · `Backspace` / `Esc` 返回 · `Shift+Esc` 退出菜单
  - `+` / `=` / `-` 音量加减 · `M` 静音 · `H` 主页 · `Tab` 菜单

---

## 电视端准备工作

1. 确保美兹电视与电脑处于**同一个局域网（同一路由器下）**。
2. 在电视上进入 **`菜单 (Menu) → 网络 (Network) → 本地服务 (Local Services)`**，开启 **允许 MetzRemote 应用（Allow MetzRemote）**。
3. *（可选：如需待机后远程开机）* 在同一菜单中打开 **Wake-on-LAN**，并建议给电视接**有线网线**（多数 Metz Classic 机型在 Wi-Fi 深度待机时会给无线网卡断电）。

---

## 快速开始

### 方式一：直接下载 Windows 独立版（推荐）
1. 前往 [Releases](https://github.com/solaris256/metz-desktop-remote/releases) 页面下载 `MetzRemote-Windows-x64.zip` 并解压。
2. 双击运行 **`MetzRemote.exe`**（首次启动会自动扫描局域网里的美兹电视，并将配置保存在同目录的 `config.json` 中）。
3. 在任务栏右键该图标 → **固定到任务栏**，随时一键呼出。

### 方式二：从源码运行
需要 Windows 10/11 与 Python 3.10+（Windows 11 已自带 Edge WebView2 运行时）。

```powershell
git clone https://github.com/solaris256/metz-desktop-remote.git
cd metz-desktop-remote
pip install -r requirements.txt
python remote_app.py
```

也可以直接双击 **`launch.vbs`** 无黑框静默启动。

### 方式三：自行打包 `MetzRemote.exe`

```powershell
pip install -r requirements-build.txt
.\build.ps1
```

打包完成后，可执行文件位于 `dist\MetzRemote\MetzRemote.exe`。

---

## 美兹局域网底层协议说明

项目内置零外部依赖的纯 Python 协议库 [`metz_api.py`](metz_api.py)，完整实现了美兹两套局域网接口，方便二次开发或接入 Home Assistant：

1. **端口 `49200` — UPnP / SOAP（`urn:metz.de:service:RCRService:1`）**
   - 接口路径：`POST /services/rcr/control/RCRService`
   - 核心动作：`SendKeyCode`（`KeyCode`、`DestinationDevice`、`ButtonHold`）、`GetDeviceList`、`GetActiveDevice`、`GetPowerState`、`SendText`（`MessageType=0` 文字、`5` 网址）。
   - 信号源直切：发送 `KeyCode=255`，配合 `DestinationDevice` = `0x00`（TV）、`0x10~0x13`（HDMI 1–4）、`0x14`（AV）、`0x15`（音频）。
2. **端口 `1938` — 二进制 `mecari`（`NetworkControlServer`）**
   - 11 字节帧头 TCP 协议（`>I total_len` + `0x01 0x47 0x00 seq 0x01` + `>H cmd` + `payload`）。
   - `cmd 0x006D`：查询当前电视支持的全部原生功能 ID 列表。
   - `cmd 0x006C`：执行电视原生直达功能（`>I func_id`），例如 `39` = 画质快捷浮层、`22` = OLED 纯黑息屏、`9` = 画面比例、`28` = 音效设置、`43` = 开关内置扬声器、`11` = 睡眠定时。

---

## 常见问题

- **为什么连 Wi-Fi 待机后用「唤醒」叫不醒？**
  受欧洲节能规范影响，多数 Metz Classic 机型在 Wi-Fi 深度待机后会给无线模块断电。插一根有线网线并在本软件点一次右上角 **扫描** 更新有线 MAC 即可随时 WOL 开机；如果暂时不方便拉网线，平时推荐直接用本软件的 **「纯黑息屏」**，关掉 OLED 屏幕但不掉网，按任意键秒亮。
- **画质预设切换如果出现偏差怎么办？**
  右键点击电视当前实际所处的预设即可 1 秒校准状态（不向电视发键）。若不同年份美兹固件的底部横栏预设顺序略有差异，直接修改 `remote_app.py` 顶部的 `PICTURE_PROFILES` 列表顺序即可。

---

## 开源协议

基于 [MIT](LICENSE) 协议开源。
