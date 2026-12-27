# Central Topology

<p align="left">
  <a href="../README.md"><img src="https://img.shields.io/badge/Toolbox-cmdlabtech-181717?style=flat-square&logo=github" alt="Toolbox"/></a>
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-MIT-0A7B3E?style=flat-square" alt="MIT"/></a>
  <a href="https://central-topology-preview.pages.dev/"><img src="https://img.shields.io/badge/Preview-Live%20(mock)-0A7B3E?style=flat-square" alt="Hosted Preview"/></a>
  <a href="https://cmdlab.tech/donate"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=flat-square&logo=paypal&logoColor=white" alt="Donate"/></a>
</p>

> **Part of [Toolbox](../README.md)** — open network utilities by **CMDLAB** / [cmdlabtech](https://github.com/cmdlabtech).

## What it does

Draws an interactive switch topology diagram for an HPE GreenLake **New Central** tenant. A layout picker draws the same switches **eight ways**, with **Hub and spoke** as the default (district core in the middle, building cores as hubs, access switches as spokes). Each node shows its name and a chosen management IP, and you can export the diagram as **SVG**, **PNG**, or **JSON**.

**Hosted preview (mock data):** [central-topology-preview.pages.dev](https://central-topology-preview.pages.dev/)

![Central Topology with mock data](shots/central-topology-mock.png)

![Structured (sections) layout with mock data, plain faceplates](shots/central-topology-structured.png)

## Who it is for

Network engineers and architects who want clean, exportable New Central switch diagrams—including optional Visio switch faceplates—without storing API credentials on a server.

## Requirements

- **To try it immediately:** any modern browser (the hosted preview loads synthetic mock data with no login).
- **For live tenant data:** read-only **New Central** personal API client credentials (or a New Central / GLP bearer token), entered in the browser.
- **To run locally or self-host:** Node.js and Wrangler (`npx wrangler`).

## Quick start

### Option 1: Use the hosted preview

Open [central-topology-preview.pages.dev](https://central-topology-preview.pages.dev/). Without credentials, it renders a synthetic district. To load a live tenant, click **Credentials**, pick your New Central cluster, and enter either:

- **New Central personal API client** (Client ID + Client Secret from HPE GreenLake → *Manage Workspace → Personal API clients*, scoped to your New Central service), or
- **Bearer token** (also supports tokens from the GreenLake platform token endpoint, which last 15 minutes).

Credentials stay in your browser (`sessionStorage` by default, or `localStorage` if you check **Remember on this device**; **Forget** clears both) and never appear in URLs or server storage. See [TOKEN-RISK.md](TOKEN-RISK.md).

### Option 2: Run locally (mock data)

```sh
cd central-topology/worker
npm install
npx wrangler dev
```

### Option 3: Deploy your own Cloudflare Worker + Pages

```sh
cd central-topology/worker
npm install
npx wrangler pages project create <pages-project> --production-branch main
# Edit [env.preview] in worker/wrangler.toml (name, ALLOWED_ORIGINS = your Pages origin)
# and the host map in ../site/config.js (your Pages host -> your Worker URL).
npx wrangler deploy --env preview
npx wrangler pages deploy ../site --project-name <pages-project> --branch main
```

Set `MOCK = "0"` in `worker/wrangler.toml` if requests without credentials should return `401` instead of mock data.

## Details

### The 8 layouts

Use the toolbar **Layout** picker to redraw the current switches and links. Drag any node to pin it (pins are saved per layout in `localStorage`); double-click to unpin.

1. **Hub and spoke (default)** — District core in the center, each building packed into a compact block around it, with switch-to-switch port labels and collapsible access-layer LLDP neighbor chips.
2. **Tiered tree, top-down** — District core as root, with each hop placed on a lower tier.
3. **Tiered tree, left to right** — Same hop tiers laid out left to right for wide viewports.
4. **Radial rings** — Concentric rings for district core, building cores, and access switches; each building shares an arc.
5. **Grouped by site** — Labelled site boxes with intra-site links in the side gutter and inter-site links in the upper lane.
6. **Grouped by group** — Same grid grouped by New Central device group (`Ungrouped` if unset).
7. **Force-directed** — Fixed-seed spring simulation that settles into a deterministic, centered graph.
8. **Structured (sections)** — Crossing-free sectioned layout with switch faceplates (plain by default, or matched to imported Visio stencils).

### Overrides, port labels, and Visio stencils

- **Overrides:** Rename switches in the sidebar card or override district core, building, and role. Overrides save in `localStorage` (`ct-overrides`) and can be exported/imported as JSON. Nothing is written back to Central.
- **Port labels:** Toggle **Show ports** in the header (on by default) to display switch-to-switch interfaces and LAG member ports (e.g., `lag1 (1/1/49-50)`).
- **Visio stencils:** Click **Import stencils** and drop one or more `.vssx` files (or a `.zip` of them, such as HPE Aruba stencils from VisioCafe) to render switch faceplates in the Structured layout. Parsed art stays in your browser's IndexedDB; nothing is uploaded and no stencil art ships with this repo.

### Architecture, API notes, and tests

Implementation internals—including Worker endpoints, stack/LLDP merge behavior, BFS role inference, `site/config.js`, and test suites—live in [ARCHITECTURE.md](ARCHITECTURE.md) and [docs/API-NOTES.md](docs/API-NOTES.md).

## Support & License

Free and open source under the [MIT License](../LICENSE). Copyright © 2026 **CMDLAB LLC**. Optional support: [cmdlab.tech/donate](https://cmdlab.tech/donate).

---

<p align="center">
  <sub>
    <a href="../README.md">Toolbox</a>
    · <a href="ARCHITECTURE.md">Architecture</a>
    · <a href="TOKEN-RISK.md">Token Risk</a>
    · <a href="../SECURITY.md">Security</a>
    · <a href="https://cmdlab.tech/donate">Donate</a>
    · <a href="https://github.com/cmdlabtech">CMDLAB</a>
  </sub>
</p>
