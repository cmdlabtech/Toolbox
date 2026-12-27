# Home Assistant Ask Grok Bot Voice Bridge

<p align="left">
  <a href="../README.md"><img src="https://img.shields.io/badge/Toolbox-cmdlabtech-181717?style=flat-square&logo=github" alt="Toolbox"/></a>
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-MIT-0A7B3E?style=flat-square" alt="MIT"/></a>
  <img src="https://img.shields.io/badge/Type-Integration-555?style=flat-square" alt="Integration"/>
  <img src="https://img.shields.io/badge/Home%20Assistant-Voice-18BCF2?style=flat-square&logo=homeassistant&logoColor=white" alt="Home Assistant"/>
  <a href="https://cmdlab.tech/donate"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=flat-square&logo=paypal&logoColor=white" alt="Donate"/></a>
</p>

<p align="center">
  <a href="../README.md"><picture><source media="(prefers-color-scheme: dark)" srcset="../branding/cmdlab-logo-horizontal-notagline-fullcolor-for-dark-backgrounds.svg"><img src="../branding/cmdlab-logo-horizontal-notagline-fullcolor.svg" alt="CMDLAB" width="260"></picture></a>
</p>

> **Part of [Toolbox](../README.md)**, open network utilities by **CMDLAB** / [cmdlabtech](https://github.com/cmdlabtech).

Bridge a **Home Assistant Voice Preview Edition** satellite that runs a Grok Assist pipeline to your Grok Bots through an asynchronous webhook routine. The satellite hands off the spoken request right away, and your Home Assistant bot speaks the answer back on the satellite once it is ready.

This folder is **configuration plus documentation**, not an add-on. All values are placeholders. Bring your own webhook URL and key.

---

## Files

| File | Purpose |
|------|---------|
| [`secrets.yaml.example`](secrets.yaml.example) | Placeholder for the webhook `Authorization` value stored in Home Assistant `secrets.yaml` |
| [`configuration.yaml`](configuration.yaml) | `shell_command:` snippet that POSTs the request to your Grok Bot webhook |
| [`scripts.yaml`](scripts.yaml) | `ask_grok_bot` script snippet exposed to Assist |

---

## How it works

1. **Speak.** You talk to the Voice Preview Edition satellite, and the Grok Assist pipeline (`conversation.grok`, `stt.grok_xai_stt`, `tts.grok_xai_tts`) calls the exposed `script.ask_grok_bot` with `{ text }`.
2. **Send.** `script.ask_grok_bot` calls `shell_command.ha_ask_grok_bot`, which POSTs `{"text": "<request>", "source": "voice-satellite"}` to your Grok Bot webhook routine.
3. **Hand off.** The webhook is asynchronous, so the script returns a `response_variable` (`stop:` plus `response_variable: result`). The Assist LLM then tells you the request was handed off instead of saying that no data came back.
4. **Reply.** Your hub bot processes or routes the request and messages your Home Assistant bot with a concise spoken reply. The Home Assistant bot announces it back on the satellite with `assist_satellite.announce`.

---

## Setup

1. Create a webhook routine for your hub bot in Grok Bot and copy its webhook URL and key. Treat both as secrets.
2. Add the line from [`secrets.yaml.example`](secrets.yaml.example) to your Home Assistant `secrets.yaml`, replacing `<your-webhook-key>` with your real key. Keep the `Bearer ` prefix.
3. Merge [`configuration.yaml`](configuration.yaml) into your `configuration.yaml` and replace `<your-routine-webhook-id>` with your webhook ID.
4. Add [`scripts.yaml`](scripts.yaml) to your `scripts.yaml`, or create the script from the UI.
5. Expose `script.ask_grok_bot` to Assist (`conversation: true`) so the conversation agent can call it.
6. Add an instruction to your Assist pipeline prompt so the agent calls `Ask Grok Bot` for requests meant for your Grok Bots, and reads back the handoff message.
7. Reload without restarting Home Assistant Core: run a configuration check, then call `shell_command.reload` and `script.reload`.
8. Configure your Home Assistant bot to speak replies on the satellite with `assist_satellite.announce`.

---

## Security

- Never commit a real `secrets.yaml`, webhook URL, webhook ID, or key. The samples here contain placeholders only.
- **`!secret` in `scripts.yaml`:** Home Assistant's script config API can return resolved `!secret` values. If you want to avoid that, keep the webhook URL and secret in `configuration.yaml` or in an external script instead of referencing `!secret` from `scripts.yaml`.
- Anyone who has the webhook URL and key can send requests to your hub bot. Rotate the key if it leaks.

See also [Toolbox SECURITY.md](../SECURITY.md).

---

## Safety

- **Never approve destructive or gated actions over voice.** Commits, deploys, purchases, deletes, sends, and other gated actions still need your explicit approval in a channel you trust.

---

## Support

If this bridge made your voice assistant more useful, consider supporting continued Toolbox development:

[![Donate with PayPal](https://img.shields.io/badge/Donate_with-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white)](https://cmdlab.tech/donate)

## License

MIT. See the [Toolbox LICENSE](../LICENSE).

---

<p align="center">
  <sub>
    <a href="../README.md">Toolbox</a>
    · <a href="../SECURITY.md">Security</a>
    · <a href="https://cmdlab.tech/donate">Donate</a>
    · <a href="https://github.com/cmdlabtech">CMDLAB</a>
  </sub>
</p>
