# J-Team HQ

The J-Team as four AI agents you chat with in one app, each with its own screen on one cloud computer. Built on [Bot HQ](https://github.com/nickvasilescu/bot-hq) (MIT), imported at upstream commit `decf9a2`. The original README is kept as [docs/UPSTREAM-README.md](docs/UPSTREAM-README.md).

![Create New Bot with the J-Team presets](assets/screenshots/j-team-create.png)

## What is different from upstream

| Change | Where |
|---|---|
| **The roster.** Hermes (front door and courier) is the first bot. Duet (judgement and independent check), Jippity (evidence and execution) and Spark (research and second opinion) are one-click presets in **Create New Bot**, each with its job, description and standing instructions. | `server/src/team.ts`, `web/src/components/modals/CreateBotModal.tsx` |
| **J-TEAM OS in every prompt.** The six rules, the verdict words and the lessons list are added to every bot's instructions on every turn, text and voice. | `server/src/team.ts`, `server/src/agent/prompt.ts`, `server/src/voice.ts` |
| **No "Always allow".** Approval cards offer only Allow and Don't allow, and stored always-allow policies for write actions are ignored. `STANDING_APPROVALS=1` brings the button back. | `server/src/agent/tools.ts`, `server/src/agent/loop.ts`, `web/src/components/cards/Cards.tsx` |
| Name and sign-in screen say J-Team HQ. | `web/index.html`, `web/src/components/SignIn.tsx` |

To change who is on the team or what the rules say, edit `server/src/team.ts` and rebuild. Keep that file de-identified: no client names, health details or business figures.

## What rule 6 does and does not cover here

"Nothing sends without Jason" is enforced by the app only for **connected-app actions** (Composio: Gmail, Slack, Calendar and so on). Those wait on an approval card every time.

It is **not** enforced for what a bot does in its own browser or shell. A bot that is signed in to a site in its Chrome can click Send there without a card. The rule is in the prompt, which is a request, not a lock. Until that changes:

- Do not sign a bot's browser in to anything that can reach a client (EverFit, the business inbox, social accounts). Connect those as apps so they go through approvals, or leave them out.
- Approve is one click here, not the two-step Approve then Send from the protocol.
- All bots share one computer and can read each other's files on it.

## What you need before it runs

| Thing | Why |
|---|---|
| An [Orgo](https://orgo.ai) Linux computer with Hermes Agent running on it, API server on | The bots live there. Four screens per computer, so four bots |
| `ORGO_API_KEY`, `ORGO_COMPUTER_ID` | The computer and its screens |
| `COMPOSIO_API_KEY` | Connected apps and Google sign-in |
| `XAI_API_KEY` | Voice and X search. The server will not start without it |
| A model for each bot | Chosen in the bot's Engine panel: a subscription sign-in or an API key |

## Install

On your machine:

```bash
npm ci && scripts/pack.sh hq-app.tgz
```

Copy `hq-app.tgz` and `scripts/install-on-computer.sh` to the computer, create a public URL for port `8787` in Orgo, then on the computer as root:

```bash
PUBLIC_URL=https://<name>.orgo.dev ORGO_COMPUTER_ID=<uuid> ALLOWED_EMAILS=<your email> \
KEYS_FILE=/root/keys.txt bash install-on-computer.sh hq-app.tgz
python3 /opt/hq/app/scripts/add-hq-to-hermes.py     # gives Hermes the app's tools
```

`KEYS_FILE` holds `XAI_API_KEY=`, `COMPOSIO_API_KEY=` and `ORGO_API_KEY=` lines and is deleted after the first install. Set `ALLOWED_EMAILS`; leaving it empty lets anyone with the URL sign in. Then open the URL, sign in, and add Duet, Jippity and Spark from **Create New Bot**. Pick each one's model in its Engine panel.

Full detail, local development and removal steps are in [docs/UPSTREAM-README.md](docs/UPSTREAM-README.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Develop

```bash
cp .env.example .env    # fill in the keys
npm run dev             # API on :8787, app on :5173
npm run typecheck && npm run build
```

## License and artwork

Code is MIT (see [LICENSE](LICENSE)); copyright stays with the upstream author for the imported code. The bot shapes and some icons come from Grok Bot's design and are **not** covered by that license (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)). Fine for an internal tool; replace them before showing this to clients or selling it.
