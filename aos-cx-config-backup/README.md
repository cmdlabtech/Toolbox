# AOS-CX Config Backup Tool

<p align="left">
  <a href="../README.md"><img src="https://img.shields.io/badge/Toolbox-cmdlabtech-181717?style=flat-square&logo=github" alt="Toolbox"/></a>
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-MIT-0A7B3E?style=flat-square" alt="MIT"/></a>
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?style=flat-square&logo=windows&logoColor=white" alt="Windows"/>
  <img src="https://img.shields.io/badge/AOS--CX-10.04%2B-FF8300?style=flat-square" alt="AOS-CX"/>
  <a href="https://cmdlab.tech/donate"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=flat-square&logo=paypal&logoColor=white" alt="Donate"/></a>
</p>

<p align="center">
  <a href="../README.md"><picture><source media="(prefers-color-scheme: dark)" srcset="../branding/cmdlab-logo-horizontal-notagline-fullcolor-for-dark-backgrounds.svg"><img src="../branding/cmdlab-logo-horizontal-notagline-fullcolor.svg" alt="CMDLAB" width="260"></picture></a>
</p>

> **Part of [Toolbox](../README.md)** — open network utilities by **CMDLAB** / [cmdlabtech](https://github.com/cmdlabtech).

## What it does

Automates configuration backups for HPE Aruba AOS-CX switches over the AOS-CX REST API (v10.04+). Run scheduled or on-demand backups from a lightweight Windows system tray app, save locally with automatic retention (up to 5 backups per switch), and optionally upload to GitHub or Wasabi S3.

## Who it is for

Network administrators and MSP engineers managing AOS-CX switches who want unattended, encrypted-credential backups without deploying a heavy NMS platform.

## Requirements

- Windows 10 or Windows 11
- AOS-CX switch firmware `10.04` or newer with REST API access (operator role recommended)
- A CSV file listing the switches to back up (`name`, `ip`)

## Quick start

### 1. Download V3.8

| Build | Download | Notes |
|-------|----------|-------|
| **Single-file EXE** | [Download `AOS-CX.Config.Backup.Tool.exe` (V3.8)](https://github.com/cmdlabtech/AOS-CX-Config-Backup-Tool/releases/download/V3.8/AOS-CX.Config.Backup.Tool.exe) | Run directly; if Windows Defender warns, click **More info** → **Run anyway** |
| **One-folder ZIP** | [Download `AOS-CX.Config.Backup.Tool_V3.8_Windows_folder.zip` (V3.8)](https://github.com/cmdlabtech/AOS-CX-Config-Backup-Tool/releases/download/V3.8/AOS-CX.Config.Backup.Tool_V3.8_Windows_folder.zip) | Extract and run `AOS-CX.Config.Backup.Tool.exe`; use this if antivirus flags the single-file EXE |

All releases and SHA-256 checksums are published on [cmdlabtech/AOS-CX-Config-Backup-Tool/releases](https://github.com/cmdlabtech/AOS-CX-Config-Backup-Tool/releases).

### 2. Create a switch CSV and run

1. Create a CSV file with your switches:

   | name    | ip           |
   |---------|--------------|
   | switch1 | 192.168.1.1  |
   | switch2 | 192.168.1.2  |
   | switch3 | 192.168.1.3  |

2. Launch `AOS-CX.Config.Backup.Tool.exe`.
3. Select your CSV file and choose a local backup directory.
4. Enter REST API credentials (operator role recommended).
5. Optionally enable daily/weekly/custom scheduling and GitHub or Wasabi S3 uploads.
6. Click **Run Now** to verify an immediate backup.

![Screenshot](https://github.com/user-attachments/assets/eeb18fd3-120e-4d2c-a258-9af097163791)

## Details

### Features

- **Scheduled and manual backups** — daily, weekly, custom intervals, or on-demand runs.
- **Local storage** — automatic retention of up to 5 backups per switch.
- **Cloud upload** — optional upload to GitHub repositories or Wasabi S3 buckets.
- **System tray app** — runs in the background without installing a Windows service.
- **Encrypted local credentials** — API credentials and tokens are stored encrypted on the local host (see [SECURITY.md](../SECURITY.md)).
- **Status tracking and log rotation** — per-switch backup status/history and 5 MB rotating logs (3 backups).

### Changelog

- **V3.8** — Build and packaging update (no functional changes): PyInstaller 6.22.3 bootloader compiled from source in CI, Windows version metadata (`CMDLAB LLC`, `3.8.0.0`), and a new one-folder ZIP build to reduce antivirus heuristic false positives.
- **V3.7** — Maintenance release matching the source version in this folder.
- **V3.6** — Background-thread backups (no GUI freeze), thread-safe UI updates, resilient JSON config loading, logout retry fix, broader Git URL parsing, 5 MB log rotation, and GitHub Actions release action v2.
- **V3.4** — Fixed tkinter/DLL launch issues, dark theme, and improved PyInstaller hidden imports.
- **V3.3** — Initial release with scheduling, local backups, and cloud uploads.

## Support & License

Free and open source under the [MIT License](../LICENSE). Copyright © 2026 **CMDLAB LLC**. Optional support: [cmdlab.tech/donate](https://cmdlab.tech/donate).

---

<p align="center">
  <sub>
    <a href="../README.md">Toolbox</a>
    · <a href="../SECURITY.md">Security</a>
    · <a href="https://cmdlab.tech/donate">Donate</a>
    · <a href="https://github.com/cmdlabtech">CMDLAB</a>
  </sub>
</p>
