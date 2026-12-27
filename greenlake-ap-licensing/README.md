# GreenLake × Aruba Central — AP Licensing Report

<p align="left">
  <a href="../README.md"><img src="https://img.shields.io/badge/Toolbox-cmdlabtech-181717?style=flat-square&logo=github" alt="Toolbox"/></a>
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-MIT-0A7B3E?style=flat-square" alt="MIT"/></a>
  <img src="https://img.shields.io/badge/Stack-Python%20%7C%20Cloudflare%20Workers-F38020?style=flat-square" alt="Stack"/>
  <a href="https://ap-license-report.admin2655.workers.dev/"><img src="https://img.shields.io/badge/Hosted-Live-0A7B3E?style=flat-square" alt="Live"/></a>
  <a href="https://cmdlab.tech/donate"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=flat-square&logo=paypal&logoColor=white" alt="Donate"/></a>
</p>

<p align="center">
  <a href="../README.md"><picture><source media="(prefers-color-scheme: dark)" srcset="../branding/cmdlab-logo-horizontal-notagline-fullcolor-for-dark-backgrounds.svg"><img src="../branding/cmdlab-logo-horizontal-notagline-fullcolor.svg" alt="CMDLAB" width="260"></picture></a>
</p>

> **Part of [Toolbox](../README.md)** — open network utilities by **CMDLAB** / [cmdlabtech](https://github.com/cmdlabtech).

## What it does

Bridges HPE GreenLake subscription data with Aruba Central AP status (both **New Central** and **Classic Central**). It pulls devices and subscriptions from GreenLake, pulls AP up/down status from Central, joins them on serial number (MAC address fallback), and generates a **single self-contained HTML report** with searchable, sortable, CSV-exportable tables showing:

- Which APs are licensed or unlicensed
- Which **Down** APs still hold a subscription seat and are detach candidates
- Which subscription key is attached to each AP, with seat counts and expiration dates
- Inventory drift (devices present in GreenLake but never seen by Central)

## Who it is for

Network administrators and MSP engineers auditing HPE Aruba AP subscriptions across GreenLake workspaces and Central tenants.

## Requirements

- **Hosted web app:** any modern browser; no install required.
- **Local web UI or CLI:** Python 3 with `pip install -r requirements.txt`.
- **Live data:** HPE GreenLake API credentials (Observer role for reporting; Operator role or higher to use in-app **Detach**) plus Central credentials when using Classic Central.

## Quick start

### Hosted app (no install)

Open **[ap-license-report.admin2655.workers.dev](https://ap-license-report.admin2655.workers.dev/)**. Try **Demo data** without credentials, or enter your own credentials—they stay in your browser's `localStorage` and are never stored on the server. Source for the hosted app is in [`worker/`](worker/).

### Local web UI

```bash
cd greenlake-ap-licensing
pip install -r requirements.txt
python app.py          # open http://localhost:8321
```

Enter credentials in the browser (click **?** in the top-right for setup steps), choose New Central or Classic Central, and view or download the HTML report. The server binds to `127.0.0.1`.

### Command line

```bash
cd greenlake-ap-licensing
pip install -r requirements.txt

# Preview with sample data (no credentials needed)
python run_report.py --demo
open ap_license_report.html

# Run against live data
cp config.example.ini config.ini   # fill in credentials
python run_report.py
```

## Details

### In-app actions & instances (web UI)

- **Detach** (*Action needed* tab, in-app only) — removes the subscription assignment in GreenLake after confirmation (`PATCH /devices/v1/devices` with an empty subscription list; processed asynchronously; requires Operator role or higher).
- **Ignore** (*Action needed* tab) — marks a temporarily down AP as ignored for the current instance so it is excluded from detach candidates until unignored.
- **Instances sidebar** — saves one credential set per customer, workspace, or region in browser `localStorage` (unencrypted on your machine, never on the server).

### Which Central do I have?

| | **New Central** (GreenLake-native) | **Classic Central** |
|---|---|---|
| Login | GreenLake portal (`common.cloud.hpe.com`) | `central.arubanetworks.com` |
| API base URL | `https://<cluster>.api.central.arubanetworks.com` (us1, eu1, de1…) | `https://apigw-…central.arubanetworks.com` |
| AP status API | `GET /network-monitoring/v1/aps` | `GET /monitoring/v2/aps` |
| Auth | GreenLake platform tokens (reuses GreenLake credentials) | Central access/refresh tokens |
| `config.ini` | `mode = new` | `mode = classic` |

### Credentials

- **HPE GreenLake:** In your workspace go to **Manage Workspace → API → Create Credentials**, and copy the **Client ID** and **Client Secret** into `[greenlake]` (Observer role for read-only reporting).
- **New Central:** Set `mode = new` and `base_url` to your cluster (e.g., `https://us1.api.central.arubanetworks.com`). Reuses the GreenLake client ID/secret by default, or use a dedicated New Central API client (**Global Settings → API**).
- **Classic Central:** Set `mode = classic` and `base_url` to your regional API gateway (**Organization → Platform Integration → REST API**). Use either a short-lived token (**API Gateway → System Apps & Tokens**, ~2 hours) as `access_token`, or an app (**API Gateway → My Apps & Tokens**) with `client_id`, `client_secret`, and `refresh_token` (auto-refreshed and cached in gitignored `.central_token.json`, chmod 600).

### How the join works

1. `GET /devices/v1/devices` (GreenLake) — serial, MAC, device type, and attached subscription key(s).
2. `GET /subscriptions/v1/subscriptions` (GreenLake) — key, tier, quantity, available seats, start/end dates.
3. `GET /monitoring/v2/aps` (Classic Central) or `GET /network-monitoring/v1/aps` (New Central) — AP name, status (Up/Down), site, group, model, IP, last-seen.
4. Central APs match GreenLake devices by **serial number**, falling back to **normalized MAC address**. Unmatched GreenLake devices appear in **Mismatches**.

### Notes

- Both APIs reject cross-origin browser requests (CORS), which is why `app.py` (local) or `worker/` (hosted) proxies API calls. Put `app.py` behind HTTPS + authentication if hosting for a team.
- If a GreenLake field comes back empty due to tenant payload differences, run `python run_report.py --dump-json raw.json` to inspect the raw response.

## Support & License

Free and open source under the [MIT License](../LICENSE). Copyright © 2026 **CMDLAB LLC**. Optional support: [cmdlab.tech/donate](https://cmdlab.tech/donate).

---

<p align="center">
  <sub>
    <a href="../README.md">Toolbox</a>
    · <a href="worker/">Worker docs</a>
    · <a href="../SECURITY.md">Security</a>
    · <a href="https://cmdlab.tech/donate">Donate</a>
    · <a href="https://github.com/cmdlabtech">CMDLAB</a>
  </sub>
</p>
