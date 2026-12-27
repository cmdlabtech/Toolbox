# Central Topology — Architecture & Internals

Technical reference for `central-topology/`. For user setup and layouts, see [README.md](README.md).

## Directory layout

- `site/` — Static frontend with no build step, hosted on Cloudflare Pages.
- `worker/` — Stateless, read-only pass-through Cloudflare Worker. Holds no credentials, no KV/D1/R2/Durable Object bindings, and no Cache API state.
- `tests/` — Run with `node --test`. Covers Worker merge against fixtures, role inference, management-IP choice, override parsing, layout placement, and the credential model (no server-side storage/logging; unauthenticated requests get mock data or `401`). `structured.test.mjs` checks zero link crossings on the mock tenant, large sample, and 1–14 synthetic buildings. `stencil.test.mjs` runs when `CT_STENCIL_FILE` points to a local stencil file (skipped otherwise).
- `docs/API-NOTES.md` — Every New Central call with doc links, unverified items, auth flow, CORS check, and management-IP resolution.
- `TOKEN-RISK.md` — Credential model (browser-held) and residual risks.

## Data flow & rendering pipeline

1. **Worker merge (`/api/topology`):**
   - Lists sites (`sites-health`) and fetches `topology/{site-id}` for each site, merging devices and links across sites.
   - Queries switch detail for each switch's part number (`jNumber`) to match Visio stencils and resolve home sites for switches appearing in multiple sites.
   - Folds stack members (`conductorSerial`, sibling links) into one switch on the conductor; uplinks from different members merge into one link listing every member port. Stacks draw with a `×N` pill and offset cards, with member details in the tooltip.
   - If the switch graph is still disconnected, fills gaps from LLDP (`neighbours/{serial}`), matching stack members, MACs, or unique switch names. **Download link check** exports those rows and match results (without IPs) as JSON in the browser.
   - Adds VLAN SVI and OOBM/loopback IPs as management-IP candidates.
   - Fetches device group names via one read-only `GET /network-monitoring/v1/device-inventory` (`items[].deviceGroupName` matched on `items[].serialNumber`).
   - When topology `name` is only a serial or stack ID, falls back to switch detail `deviceName`, then inventory `deviceName`; real hostnames are never replaced. JSON records `centralName`, `nameSource`, and `nameFrom`.
2. **Role inference (`site/js/model.js`):**
   - District core is the highest-degree switch unless overridden.
   - Building comes from site assignment.
   - Each building core is the switch closest to the district core by BFS hops.
   - Remaining switches are access; ambiguous switches (no site, cross-building link, multi-homed, or no path to core) are flagged.
3. **Browser state (`localStorage`):**
   - `ct-overrides` — district core, building, role, and switch renames (keyed by serial).
   - `ct-layout` — active layout ID from `LAYOUTS` in `site/js/layout.js`.
   - `ct-positions` — per-layout pinned node coordinates.
   - `ct-ports` — `Show ports` toggle.
4. **Rendering & export (`site/js/layout.js`, `site/js/render.js`):**
   - `layout.js` computes coordinates for all 8 layouts (`hub`, `tree-tb`, `tree-lr`, `radial`, `sites`, `groups`, `force`, `structured`).
   - Small networks open fitted at or above the 11px card-name floor; larger Hub-and-spoke, Grouped-by-site, and Grouped-by-group views open at the 11px floor centered on the district core.
   - `render.js` emits a self-contained SVG using `theme.css` tokens. PNG export draws the SVG onto a 2× canvas; JSON export includes the model, chosen management IPs, layout ID, pinned positions, and overrides.

## Worker endpoints

Data routes are `GET` only. Live requests require `Authorization: Bearer <token>` and `X-Central-Base: https://<cluster>.api.central.arubanetworks.com`. Without them, the Worker returns mock data (`MOCK=1`) or `401` (`MOCK=0`). Every response sets `Cache-Control: no-store` and `X-Data-Source: mock|live`. Query-string credentials are ignored.

| Route | New Central call(s) |
|-------|---------------------|
| `POST /api/token` | Fallback token exchange: accepts JSON `{clientId, clientSecret}`, calls the GreenLake token endpoint, returns `{access_token, expires_in}`, stores nothing |
| `GET /api/health` | None |
| `GET /api/sites` | `GET /network-monitoring/v1/sites-health` |
| `GET /api/sites/:siteId/topology` | `GET /network-monitoring/v1/topology/{site-id}` |
| `GET /api/switches/:serial/neighbors` | `GET /network-monitoring/v1/neighbours/{serial-number}` |
| `GET /api/switches/:serial/vlans` | `GET /network-monitoring/v1/switches/{serial-number}/vlans` |
| `GET /api/switches/:serial/interfaces` | `GET /network-monitoring/v1/switches/{serial-number}/interfaces` |
| `GET /api/topology?include=vlans,interfaces` | `sites-health`, `device-inventory`, per-site `topology`, switch detail, `neighbours`, `vlans`, and `interfaces` |

## Worker configuration

| Name | Kind | Notes |
|------|------|-------|
| `MOCK` | var | `"1"` (default) serves fixtures when unauthenticated; `"0"` returns `401` |
| `ALLOWED_ORIGINS` | var | Comma-separated CORS allowlist (Pages origin) |

`site/config.js` maps the page hostname to its Worker URL; on any other host (including `wrangler dev`) the page calls `/api/*` on its own origin.

## Hosted preview deployment

| Component | Name | URL |
|-----------|------|-----|
| Page (Cloudflare Pages) | `central-topology-preview` | https://central-topology-preview.pages.dev/ |
| API (Cloudflare Worker) | `central-topology-preview` | https://central-topology-preview.admin2655.workers.dev/api/health |

Defined under `[env.preview]` in `worker/wrangler.toml` with `MOCK=1` and no secrets or storage bindings.
