# Toolbox

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="branding/cmdlab-logo-horizontal-notagline-fullcolor-for-dark-backgrounds.svg"><img src="branding/cmdlab-logo-horizontal-notagline-fullcolor.svg" alt="CMDLAB" width="320"></picture>
</p>

<p align="center">
  <strong>CMDLAB Toolbox</strong><br/>
  <sub>Open-source network operations, HPE Aruba / ClearPass / GreenLake utilities, agent skills, and Home Assistant integrations</sub>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0A7B3E?style=flat-square" alt="MIT License"/></a>
  <a href="https://github.com/cmdlabtech/Toolbox"><img src="https://img.shields.io/badge/GitHub-cmdlabtech%2FToolbox-181717?style=flat-square&logo=github" alt="Repository"/></a>
  <a href="SECURITY.md"><img src="https://img.shields.io/badge/Security-policy-0B5FFF?style=flat-square" alt="Security"/></a>
  <a href="https://cmdlab.tech/donate"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=flat-square&logo=paypal&logoColor=white" alt="Donate with PayPal"/></a>
</p>

---

## What it is

**CMDLAB Toolbox** is a collection of small, self-contained utilities built for network engineers, MSPs, and lab operators. Each tool lives in its own folder, runs independently, and keeps **your credentials on your machine or in your browser**—never in a third-party SaaS account. See [SECURITY.md](SECURITY.md) for how each tool handles secrets.

---

## Catalog

| Category | Tool | What it does | Start here |
|----------|------|--------------|------------|
| Switch & network operations | **[NetWatch](netwatch/)** | Continuous ICMP loss monitoring, automatic packet capture, and optional Claude/Grok root-cause analysis | `cd netwatch && python3 netwatch.py` · [Docs](netwatch/) · [Releases](https://github.com/cmdlabtech/Netwatch/releases) |
| Switch & network operations | **[AOS-CX&nbsp;Config&nbsp;Backup](aos-cx-config-backup/)** | Scheduled AOS-CX switch config backups from a Windows tray app (local, GitHub, or Wasabi S3) | [Download V3.8 EXE](https://github.com/cmdlabtech/AOS-CX-Config-Backup-Tool/releases/download/V3.8/AOS-CX.Config.Backup.Tool.exe) · [Docs](aos-cx-config-backup/) |
| ClearPass | **[ClearPass&nbsp;Endpoint&nbsp;Console](clearpass-endpoint-console/)** | Browser-based bulk CSV and manual MAC import into Policy Manager endpoints and Guest devices | `open clearpass-endpoint-console/index.html` · [Docs](clearpass-endpoint-console/) |
| Licensing & topology | **[GreenLake&nbsp;AP&nbsp;Licensing](greenlake-ap-licensing/)** | Joins HPE GreenLake subscriptions with Classic or New Central AP status into one searchable HTML report | **[Launch hosted app](https://ap-license-report.admin2655.workers.dev/)** · [Docs](greenlake-ap-licensing/) |
| Licensing & topology | **[Central Topology](central-topology/)** | Draws New Central switch topologies in 8 layouts with SVG, PNG, and JSON export; credentials stay in the browser | **[Launch preview (mock data)](https://central-topology-preview.pages.dev/)** · [Docs](central-topology/) |
| Agent skills | **[Iris&nbsp;BOM&nbsp;skill](iris-bom-skill/)** | Unofficial agent skill that builds Intangi Iris-style BOM exports (`.xlsx`/`.csv`) and optional `.isf` project files using your local Iris install | Copy the Grok Bot setup prompt in [iris-bom-skill/README.md](iris-bom-skill/) |
| Home automation | **[Home Assistant Ask Grok Bot Voice Bridge](ha-ask-grok-bot/)** | Bridges a Home Assistant Voice Preview Edition satellite to your Grok Bots over an async webhook | Merge the YAML snippets in [ha-ask-grok-bot/README.md](ha-ask-grok-bot/) |
| Home automation | **[ControlD Monitor](ha-controld-monitor/)** | Monitoring and DNS analytics for ControlD: per-endpoint connectivity, agent health, and 24h query/block stats computed from the activity log | [Docs](ha-controld-monitor/) |

---

## Quick start

```bash
git clone https://github.com/cmdlabtech/Toolbox.git
cd Toolbox
```

Pick a tool from the catalog above and follow its folder README. Every tool runs independently—no monorepo-wide install is required.

---

## Design principles & standalone repos

- **No account required** for Toolbox itself; supply vendor API credentials only when a tool needs them.
- **Local-first** — NetWatch and the GreenLake local UI bind to `127.0.0.1`; browser tools keep tokens in browser storage or memory only.
- **Source-focused repo** — prebuilt binaries ship via GitHub Releases; sample data is synthetic ([SECURITY.md](SECURITY.md)).

| Tool | Standalone release repo |
|------|-------------------------|
| NetWatch | [cmdlabtech/Netwatch](https://github.com/cmdlabtech/Netwatch) |
| AOS-CX Config Backup | [cmdlabtech/AOS-CX-Config-Backup-Tool](https://github.com/cmdlabtech/AOS-CX-Config-Backup-Tool) |

This monorepo is the **central public home**. Prefer issues and pull requests here unless you are updating a standalone release pipeline.

---

## Contributing & License

1. Keep each tool self-contained under its folder.
2. Do not commit secrets, `config.ini`, virtualenvs, `node_modules`, or built binaries.
3. Prefer small, focused PRs with a short note on the environment you tested (OS, firmware, API type).

Distributed under the [MIT License](LICENSE). Copyright © 2026 **CMDLAB LLC**.

---

<p align="center">
  <sub>
    <picture><source media="(prefers-color-scheme: dark)" srcset="branding/cmdlab-wordmark-fullcolor-for-dark-backgrounds.svg"><img src="branding/cmdlab-wordmark-fullcolor.svg" alt="CMDLAB" width="110"></picture><br/><br/>
    <a href="https://github.com/cmdlabtech/Toolbox">Toolbox</a>
    · <a href="SECURITY.md">Security</a>
    · <a href="branding/">Branding</a>
    · <a href="https://cmdlab.tech/donate">Donate</a>
    · <a href="https://github.com/cmdlabtech">cmdlabtech</a>
  </sub>
</p>
