# ControlD Monitor

<p align="left">
  <a href="../README.md"><img src="https://img.shields.io/badge/Toolbox-cmdlabtech-181717?style=flat-square&logo=github" alt="Toolbox"/></a>
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-MIT-0A7B3E?style=flat-square&logo=MIT" alt="MIT"/></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.1%2B-41BDF5?style=flat-square&logo=home-assistant&logoColor=white" alt="Home Assistant"/>
  <a href="../SECURITY.md"><img src="https://img.shields.io/badge/Security-policy-0B5FFF?style=flat-square" alt="Security"/></a>
  <a href="https://cmdlab.tech/donate"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=flat-square&logo=paypal&logoColor=white" alt="Donate"/></a>
</p>

<p align="center">
  <a href="../README.md"><picture><source media="(prefers-color-scheme: dark)" srcset="../branding/cmdlab-logo-horizontal-notagline-fullcolor-for-dark-backgrounds.svg"><img src="../branding/cmdlab-logo-horizontal-notagline-fullcolor.svg" alt="CMDLAB" width="260"></picture></a>
</p>

> **Part of [Toolbox](../README.md)** — open network utilities by **CMDLAB** / [cmdlabtech](https://github.com/cmdlabtech).

A Home Assistant integration that watches your [ControlD](https://controld.com)
DNS account: is each endpoint online, are the agents healthy, and how much DNS
traffic are you blocking.

It is **monitoring only**. It never changes your ControlD profiles, filters, or
devices. Every call it makes is a read-only `GET`, so a read-only API token is
all you need to give it.

## Why this exists

ControlD doesn't offer an API for aggregate statistics. To get query and block
numbers, this integration downloads ControlD's activity-log CSV and does the
counting itself. Endpoint health and profile state come from the normal API.

The result: useful dashboards and automations without ControlD needing to build
a stats API.

## What you get

**Per-endpoint connectivity** — one binary sensor for each device using
ControlD, each with its own Home Assistant device.

- Devices running the `ctrld` agent are "online" while their last heartbeat is
  under 48 hours old.
- Devices without the agent are judged by their most recent DNS query (online
  if it happened in the last 30 days).
- Each sensor carries details as attributes: profile, client count, resolvers,
  agent version, update status, last heartbeat, and OS.

**Account health** — quick at-a-glance sensors:

- Endpoints online (with a list of which ones are offline)
- Clients configured
- Agents with an update available
- Stale agents (no recent heartbeat)
- Profile count, with filter/rule/service counts per profile

**DNS analytics** (can be turned off in options):

- Queries and blocked requests over the last 24 hours
- Block rate as a percentage
- Queries and blocks per hour (for live dashboards)
- Top queried domains, top blocked domains, top filters, and top clients

The top lists are exposed as sensor **attributes** (capped at 10 entries) rather
than separate entities, so they don't clutter your entity list.

**Reauth handling** — ControlD can invalidate a token while it's still valid on
paper. When that happens, Home Assistant asks you for a new token instead of
silently going dark.

## How the analytics stay lightweight

The 24-hour log can be around 50 MB and 200k rows on a busy account. A naive
approach would choke Home Assistant, so this integration:

- Streams the CSV to a temp file instead of holding it in memory.
- Parses it in a background thread, so the main Home Assistant loop never
  stalls.
- Keeps only counters and short top-N lists, so memory use stays flat no matter
  how big the file is.

It also uses two windows on purpose:

| Window | Size | Feeds | Default refresh |
|---|---|---|---|
| Last 1 hour | ~2 MB | Per-hour rate sensors | 1 hour (down to 10 min) |
| Last 24 hours | ~50 MB | Totals, block rate, top lists | 4 hours (minimum 1 hour) |

The small window refreshes often for live data; the big one refreshes rarely so
you're not re-downloading 50 MB every few minutes.

## Installation

### Marketplace (recommended)

Home Assistant 2026.11 and later include the **Marketplace** (the new name for
HACS) built in. The install repository is
**[cmdlabtech/controld-ha](https://github.com/cmdlabtech/controld-ha)** — the
release mirror of this folder. (Custom repositories require `hacs.json` at the
repository root, which a monorepo subfolder cannot provide, hence the mirror.)

1. Go to **Settings → Marketplace**.
2. Select **Add from link** and paste `https://github.com/cmdlabtech/controld-ha`.
3. Select **Add** (approve the GitHub connection if prompted), install
   **ControlD Monitor**, and restart Home Assistant.

On Home Assistant 2025.x through 2026.10, use HACS instead:
**HACS → Integrations → ⋮ → Custom repositories**, add the same link with type
**Integration**, then install.

### Manual (from this repo)

1. Copy `custom_components/controld/` from this folder into your Home
   Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Setup

1. Create a **read-only** API token in the ControlD dashboard (under My
   Account).
2. In Home Assistant, go to **Settings → Devices & Services → Add Integration**
   and choose **ControlD Monitor**. Paste your token.
3. Optional tuning via the integration's **Configure** button:
   - Endpoint health scan interval (default 60s, minimum 30s)
   - Turn DNS analytics on or off
   - Hourly analytics refresh interval (default 1 hour, minimum 10 minutes)
   - 24-hour totals refresh interval (default 4 hours, minimum 1 hour)

> Note: one ControlD account per Home Assistant instance (a v1 limitation).

## Entities

| Entity | Type | Notes |
|---|---|---|
| `<endpoint> Connectivity` | binary_sensor | One per endpoint, own device |
| Endpoints online | sensor | Attributes: total, offline list |
| Clients configured | sensor | |
| Agents with update available | sensor | Attributes: device list |
| Stale agents | sensor | Attributes: device list, threshold |
| Profiles | sensor | Attributes: per-profile counts |
| DNS queries (24h) | sensor | Attributes: top queried, by action |
| DNS blocked (24h) | sensor | Attributes: top blocked, top filters |
| DNS block rate | sensor (%) | Attributes: top clients |
| DNS queries per hour | sensor | |
| DNS blocked per hour | sensor | |

## Requirements

- Home Assistant 2025.1 or newer
- A ControlD account with a (read-only) API token
- No extra Python packages; it uses only what Home Assistant already ships

## Development

From this folder, run the unit tests (no Home Assistant install needed):

```bash
python3 -m unittest discover -s tests -v
```

Syntax/compile check:

```bash
python3 -m compileall custom_components/controld/
```

## License

MIT © Cameron Dibble / CMDLAB. See the [Toolbox LICENSE](../LICENSE).

ControlD is a trademark of ControlD Inc. This project is not affiliated with or
endorsed by ControlD.