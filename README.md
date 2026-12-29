# Project Hermanos - Free Fire 1.25.3 (OB12) Private Server

A self-hosted private server, side-by-side Android client (`com.freefire.projecthermanos`), APK host patcher, and OBB/asset decryptor for Free Fire 1.25.3 (OB12).

---

## Note: Download only from the releases, don't download from anywhere else!. Project Hermanos does NOT have an official discord server. If you see any, probably a skid. Beware of skidders.

## Table of Contents

- [Project Structure](#project-structure)
- [Requirements](#requirements)
- [1. Starting the Server](#1-starting-the-server)
- [2. Patching the APK for LAN or VPS](#2-patching-the-apk-for-lan-or-vps)
- [3. Installing on Android or Emulator](#3-installing-on-android-or-emulator)
- [4. Emulator and Localhost Troubleshooting (adb reverse)](#4-emulator-and-localhost-troubleshooting-adb-reverse)
- [5. OBB Decryptor and Reverse Engineering](#5-obb-decryptor-and-reverse-engineering)
- [Opening Issues](#opening-issues)

---

## Project Structure

- `freefire-projecthermanos.apk` - Pre-patched APK (available on [GitHub Releases](https://github.com/walterwhite-69/ProjectHermanos/releases)) with embedded OBB, custom Project Hermanos login/register WebView, and `com.freefire.projecthermanos` package ID (installs alongside the original game).
- `Server/` - Auth, Lobby HTTP, Lobby TCP, Battle UDP/RUDP server, SQLite player storage (`Server/config/players.sqlite`), modular bot AI (`Server/bots/`), and static game assets (`Server/assets/`).
- `Patcher/` - Self-contained APK patcher (`Patcher/patch.py`) and graphics unlocker (`Patcher/graphics.py`), bundled with `apktool_2.12.1.jar` and keystore (`Patcher/keys/freefire-local-guest.p12`).
- `Decryptor/` - Standalone OBB/APK extractor, decompressor, and DES-CBC config/CSV decryptor (`Decryptor/decrypt_obb.py`).
- `dump.cs` - Il2CppDumper class and packet reference for Free Fire 1.25.3.

---

## Requirements

- **Server**: Python 3.10+ (`pycryptodome` required for `Decryptor/decrypt_obb.py`)
- **APK Patcher**: Python 3.10+ and Java JDK (`java` and `jarsigner` in `PATH` or `JAVA_HOME`). On **Android Termux**, also install native `aapt2` (`pkg install python openjdk-21 which aapt2 -y`) so Apktool uses Termux's ARM64 `aapt2` instead of its bundled binary.
- **Client**: Android device or emulator (e.g., Nox, BlueStacks, LDPlayer)

---

## 1. Starting the Server

Run the server from the repository root or inside `Server/`:

```bash
python Server/Server.py
```

The server binds to `0.0.0.0` on the following ports:

| Service | Port | Protocol |
| --- | --- | --- |
| Auth & Embedded Login | `18787` | TCP (HTTP) |
| Lobby API | `18788` | TCP (HTTP) |
| Lobby Realtime / Chat / Matchmaking | `18789` | TCP |
| Battle Arena | `18790` | UDP / RUDP |

If hosting on a LAN PC or VPS, ensure your firewall allows inbound TCP `18787-18789` and UDP `18790`.

---

## 2. Patching the APK for LAN or VPS

Download `freefire-projecthermanos.apk` from [GitHub Releases](https://github.com/walterwhite-69/ProjectHermanos/releases), then use `Patcher/patch.py` to point the APK to your LAN IPv4 address, hostname, or VPS IP:

```bash
python Patcher/patch.py
```

You can also pass arguments directly:

```bash
python Patcher/patch.py --apk freefire-projecthermanos.apk --host YOUR_IP_OR_DOMAIN
```

The patcher automatically:

1. Detects your platform (Windows, Linux, macOS, or Android Termux) and selects native `aapt2`/`aapt` when available (required on Termux).
2. Unpacks the APK using `Patcher/tools/apktool_2.12.1.jar`.
3. Updates `assets/localConfig.json` (`18788`), `SDKConstants.smali` (`18787`), and `ServerProtocol.smali` (`18787`) to use your host.
4. Rebuilds, signs with `Patcher/keys/freefire-local-guest.p12`, and verifies the APK signature.

Optional flags: `--out`, `--aapt2`, `--java`, `--jarsigner`, `--keystore`, `--alias`, `--keep-temp`, `--verbose`.

### Patching on Android (Termux)

Install dependencies in Termux first:

```bash
pkg update && pkg upgrade -y
pkg install python git openjdk-21 which aapt2 -y
termux-setup-storage
```

Then run the patcher as normal:

```bash
python Patcher/patch.py --apk ~/storage/downloads/freefire-projecthermanos.apk --host YOUR_IP_OR_DOMAIN --out ~/storage/downloads/freefire-patched.apk
```

Note: Unpacking, rebuilding, and signing the APK (~760 MB with embedded OBB) takes several minutes depending on your CPU.

---

## 3. Installing on Android or Emulator

Download the pre-patched `freefire-projecthermanos.apk` from [GitHub Releases](https://github.com/walterwhite-69/ProjectHermanos/releases) (or use your own patched output from step 2) and install it via ADB or directly on your device/emulator:

```bash
adb install -r freefire-projecthermanos-YOUR_HOST.apk
```

Because the OBB is embedded inside the APK and the package name is `com.freefire.projecthermanos`, no separate OBB setup is required and it will not overwrite an existing `com.dts.freefireth` installation.

---

## 4. Emulator and Localhost Troubleshooting (adb reverse)

If you patched the APK with your PC's LAN IPv4 and the game still fails to connect inside an Android emulator, or if you are running a **localhost (`127.0.0.1`)** server:

- **When `adb reverse` IS needed**: Only when running the server on the same PC as an emulator/USB-connected device using `127.0.0.1` (localhost). Run:

```bash
adb reverse tcp:18787 tcp:18787
adb reverse tcp:18788 tcp:18788
adb reverse tcp:18789 tcp:18789
```

For Nox Player, use `nox_adb.exe` (located in your Nox `bin/` folder) instead of `adb`.

- **When `adb reverse` is NOT needed**: If your server is hosted on a **VPS / remote server** (or accessed over LAN by a real phone using your PC's IPv4), do **not** use `adb reverse`. Simply patch the APK with the VPS IP/domain or LAN IPv4 and ensure the server ports (`18787-18789` TCP and `18790` UDP) are open.

---

## 5. OBB Decryptor and Reverse Engineering

To inspect game configs, CSVs, and asset bundles:

```bash
python Decryptor/decrypt_obb.py --input path/to/main.obb
```

The decryptor extracts the archive, decompresses GZIP/LZMA blobs, parses `UnityFS` and `SerializedFile` `TextAsset` objects, and decrypts `ResEncryption` blobs into readable `.csv` and `.txt` files.

---

## Opening Issues

Please **read this README carefully before opening an issue**.

When opening an issue, keep it brief and include:

1. **Current Behavior**: What actually happened (include relevant server console logs or `adb logcat` errors).
2. **Expected Behavior**: What you expected to happen instead.
3. **Environment & Steps**: Hosting mode (`localhost` / `LAN` / `VPS`), device or emulator used, and exact steps to reproduce.
