# CMDLAB branding (Brand v1.1)

Official visual identity for **CMDLAB** / [cmdlabtech](https://github.com/cmdlabtech) projects in this monorepo, sourced from the CMDLAB Brand v1.1 kit (locked 2026-10-09). Do not redraw, retype, or recolor any asset.

## Assets

| File | Use |
|------|-----|
| [`cmdlab-logo-horizontal-notagline-fullcolor.svg`](cmdlab-logo-horizontal-notagline-fullcolor.svg) | Default horizontal lockup for light backgrounds (white or Mist) |
| [`cmdlab-logo-horizontal-notagline-fullcolor-for-dark-backgrounds.svg`](cmdlab-logo-horizontal-notagline-fullcolor-for-dark-backgrounds.svg) | Default horizontal lockup for dark backgrounds (Night / GitHub dark mode) |
| [`cmdlab-wordmark-fullcolor.svg`](cmdlab-wordmark-fullcolor.svg) | Wordmark-only for compact light UI headers |
| [`cmdlab-wordmark-fullcolor-for-dark-backgrounds.svg`](cmdlab-wordmark-fullcolor-for-dark-backgrounds.svg) | Wordmark-only for compact dark UI headers |
| [`cmdlab-icon-fullcolor.svg`](cmdlab-icon-fullcolor.svg) | Bracket-chevron icon for square spaces and favicons (light) |
| [`cmdlab-icon-fullcolor-for-dark-backgrounds.svg`](cmdlab-icon-fullcolor-for-dark-backgrounds.svg) | Bracket-chevron icon for square spaces (dark) |

## Palette & typography

| Token | Hex | Use |
|-------|-----|-----|
| **Ink** | `#2A2F3A` | Brackets, wordmark, and body text |
| **Cobalt** | `#2E62F0` | Chevron, links, and single highlights (use sparingly) |
| **Night** | `#161A22` | Dark backgrounds |
| **Mist** | `#EEF0F4` | Light panels and logo on dark |
| **Slate Gray** | `#5B606B` | Secondary text |

- **Headings:** Unbounded Medium (500), or Light (300) for large display lines.
- **Body:** Inter Regular (400).
- **Tagline:** Brand v1.1 has no tagline lockups. Do not add a tagline.

## Usage guidelines

1. **GitHub READMEs:** Always swap `-fullcolor` and `-fullcolor-for-dark-backgrounds` with `<picture>` and `prefers-color-scheme: dark`.
2. **Minimum sizes:** Horizontal lockup at least 24 px tall (~160 px wide); wordmark at least 100 px wide; icon at least 16 px.
3. **Clear space:** Leave at least one X (cap height) on every side, or one-quarter of the icon width around the icon alone.
4. **No modifications:** Never recolor, stretch, add shadows, or retype the custom CMDLAB wordmark.

## In this monorepo

| Surface | Asset |
|---------|-------|
| Hub, `SECURITY.md`, & tool READMEs | `<picture>` swap using `branding/cmdlab-logo-horizontal-notagline-fullcolor*.svg` |
| Central Topology | `central-topology/site/brand/cmdlab-wordmark-fullcolor*.svg` + E-Icon favicons |
| GreenLake local Flask | `greenlake-ap-licensing/static/branding/cmdlab-wordmark-fullcolor*.svg` served at `/branding/...` |
| GreenLake hosted Worker | `greenlake-ap-licensing/worker/public/branding/cmdlab-wordmark-fullcolor*.svg` served at `/branding/...` |
| ClearPass Endpoint Console | `clearpass-endpoint-console/branding/cmdlab-wordmark-fullcolor.svg` (light UI) |
| NetWatch UI | `netwatch/branding/cmdlab-wordmark-fullcolor-for-dark-backgrounds.svg` (dark UI) |

## Credit line

Use **CMDLAB** as the public product brand, **CMDLAB LLC** on legal notices, and **cmdlabtech** for the GitHub organization URL:

```text
CMDLAB · https://github.com/cmdlabtech
```
