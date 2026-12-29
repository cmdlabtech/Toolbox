# Security Policy

<p align="left">
  <a href="README.md"><img src="https://img.shields.io/badge/Toolbox-cmdlabtech-181717?style=flat-square&logo=github" alt="Toolbox"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0A7B3E?style=flat-square" alt="MIT"/></a>
  <a href="https://cmdlab.tech/donate"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=flat-square&logo=paypal&logoColor=white" alt="Donate"/></a>
</p>

<p align="center">
  <a href="README.md"><picture><source media="(prefers-color-scheme: dark)" srcset="branding/cmdlab-logo-horizontal-notagline-fullcolor-for-dark-backgrounds.svg"><img src="branding/cmdlab-logo-horizontal-notagline-fullcolor.svg" alt="CMDLAB" width="260"></picture></a>
</p>

> Security policy for **[Toolbox](README.md)** by **CMDLAB** / [cmdlabtech](https://github.com/cmdlabtech).

This document describes what is (and is not) in the public Toolbox repository, and how each tool handles credentials.

## What is in this repository

- **Source code, templates, and synthetic sample data only.**
- No API keys, OAuth client secrets, passwords, private keys, or live customer/tenant inventories are stored in git.
- Runtime config files (`config.ini`, `.env`, `.netwatch.conf`, `backup_config.json`, `encryption_key.key`, `.central_token*.json`, `secrets.yaml`, etc.) are listed in [`.gitignore`](.gitignore).

> **Note:** A normal `git clone` or GitHub **Download ZIP** only includes tracked files. Runtime secrets created on your machine stay local and are ignored by git.

## How each tool handles credentials

| Tool | Where credentials live | Network scope |
|------|------------------------|---------------|
| **NetWatch** | Local `~/.netwatch.conf` (chmod 600) for optional AI API keys | Localhost web UI (`127.0.0.1`); outbound only to user-configured ping targets and optional Anthropic / xAI APIs |
| **AOS-CX Config Backup** | Encrypted locally on the user’s Windows host (`encryption_key.key`, `backup_config.json`) | User’s AOS-CX switches + optional user GitHub / Wasabi S3 |
| **GreenLake AP Licensing (local Flask)** | Browser `localStorage` for UI instances; optional `config.ini` for CLI (gitignored) | API calls to HPE GreenLake / Aruba Central from localhost |
| **GreenLake AP Licensing (hosted Worker)** | Browser `localStorage` only; Worker does not persist credentials | Browser → Worker (HTTPS) → HPE/Aruba; credentials used per request then discarded |
| **Central Topology** | Browser `sessionStorage` by default (optional `localStorage` if "Remember on this device" is checked); never in URLs or server storage | Browser → HPE GreenLake token endpoint; read-only GET relay via stateless Cloudflare Worker (`Cache-Control: no-store`); see [`central-topology/TOKEN-RISK.md`](central-topology/TOKEN-RISK.md) |
| **ClearPass Endpoint Console** | In-memory only for the browser tab (reload clears) | Direct browser calls to the user’s CPPM API (or their CORS proxy) |
| **Iris BOM skill (`iris-bom-skill`)** | No credentials used; reads local Intangi Iris catalog files (and optional local price list) only; never reads `user.mod`, `deploy.mod`, or `systems/` | Fully local (no outbound network calls) |
| **Home Assistant Ask Grok Bot (`ha-ask-grok-bot`)** | Placeholder templates only; user stores their own webhook URL and `Bearer` key in local Home Assistant `secrets.yaml` / `configuration.yaml` | Home Assistant → user’s Grok Bot webhook routine (HTTPS) |
| **ControlD Monitor (`ha-controld-monitor`)** | Read-only ControlD API token stored in the Home Assistant config entry; nothing else | Home Assistant → ControlD API and analytics endpoints (HTTPS, GET only) |

## Hosted Cloudflare Workers

- **GreenLake AP Licensing:** `https://ap-license-report.admin2655.workers.dev/`
- **Central Topology (preview):** `https://central-topology-preview.pages.dev/` (API: `https://central-topology-preview.admin2655.workers.dev/api/health`)

Both Workers are stateless relays:
- You supply **your own** GreenLake / Central credentials in the browser.
- Credentials are **not** stored on the server (no KV, D1, R2, Durable Objects, or server-side credential logs).
- Anyone who finds a public Worker URL can use it as a relay with **their own** credentials. Rate limiting or Cloudflare Access is recommended when deploying for a team (see `greenlake-ap-licensing/worker/README.md` and `central-topology/TOKEN-RISK.md`).

## Reporting a vulnerability or secret leak

If you believe a secret was committed or a vulnerability exists:

1. **Do not** open a public issue with the secret value.
2. Contact the maintainer via GitHub: [@cmdlabtech](https://github.com/cmdlabtech).
3. If a credential was exposed, **rotate it immediately** in GreenLake, Central, ClearPass, Home Assistant / Grok Bot, Anthropic, xAI, GitHub, or Wasabi as applicable.

## Maintainer checklist (before commit / release)

- [ ] No `config.ini`, `.env`, `.netwatch.conf`, `encryption_key.key`, `backup_config.json`, or `secrets.yaml`
- [ ] No real serial numbers, customer names, or live MAC inventories in samples
- [ ] No `node_modules/`, `.venv/`, `dist/`, or binaries
- [ ] Sample data uses placeholders (`example.com`, `DEMO…` serials)
- [ ] GitHub Actions only use `GITHUB_TOKEN` / documented public downloads (no personal PATs in workflows)

---

<p align="center">
  <sub>
    <a href="README.md">Toolbox</a>
    · <a href="LICENSE">License</a>
    · <a href="https://cmdlab.tech/donate">Donate</a>
  </sub>
</p>
