# QueenBee Agent

**A self-extending AI agent for Telegram and Discord. Describe a new tool in plain English; QueenBee writes it, security-reviews it, and installs it at runtime.**

For Discord bot setup, authorization, and secret storage, see
[Discord adapter](docs/DISCORD.md).

Most "Telegram + GPT" bots are a thin wrapper:

```text
message → LLM → response
```

QueenBee adds an agent and tool layer:

```text
message → LLM → tool selection → execution → response
```

The unusual part is that the tool registry is **not fixed**. Users can describe a new capability in plain English, and QueenBee can generate the Python implementation, run security checks, route it through approval, persist it, and make it callable from the next conversation turn.

## See it in 25 seconds

The core loop is simple:

```text
You:
>> create a tool that gets the current Euribor rate

QueenBee:
Generating euribor_rate...
Static security checks passed.
Security review passed.
Tool installed.

You:
What's the current Euribor?

QueenBee:
Running euribor_rate...
3-month Euribor: ...
```

**That is the product:** QueenBee can turn a plain-English capability request into a reviewed runtime tool and use it on the next turn — no restart, no hand-written integration.

A launch/demo recording script is included in [docs/LAUNCH_KIT.md](docs/LAUNCH_KIT.md).

## Why QueenBee?

The interesting part is not the Telegram interface. The agent can extend its own capabilities while it is running.

For example:

```text
You:
>> create a tool that gets the current Euribor rate

QueenBee:
Generating tool...
✓ Code generated
✓ Static security checks passed
✓ Security review passed
✓ Waiting for admin approval

Admin:
[ Approve ] [ Reject ]

QueenBee:
✓ Tool "euribor_rate" installed

You:
What's the current Euribor?

QueenBee:
<runs euribor_rate automatically>
```

A tool request can go through this flow:

1. Validate the requested capability.
2. Ask the LLM to generate an `async def run(context) -> str` Python module.
3. Scan the generated code for forbidden operations.
4. Run an additional LLM security review for non-admin users.
5. Send the tool to an administrator for approval.
6. Persist the approved module under `tools/`.
7. Register it in the RBAC-aware tool registry.
8. Make it available without restarting the bot.

## Features

- **Runtime tool generation** — create new capabilities from natural-language descriptions.
- **LLM function calling** — the model decides when a tool should be used.
- **Security review** — static checks + LLM review + admin approval for generated tools.
- **Per-user RBAC** — expose tools based on roles and permissions.
- **Multiple LLM providers** — works with OpenAI-compatible APIs and local models.
- **Local model support** — use Ollama or another OpenAI-compatible endpoint.
- **Scheduled monitors** — execute tools periodically and push results back to Telegram.
- **Tool iteration** — test, debug, fix, edit, and save generated tools from Telegram.
- **Streaming responses, image input, and group-chat support.**
- **~30 example tools included.**

## Tool dispatch

QueenBee can invoke tools in four ways:

1. **LLM function calling** — the model selects the appropriate tool.
2. **Explicit command** — `/runtool <name> [args...]`.
3. **Keyword dispatch** — the first word of a message matches a tool's `trigger_keywords`.
4. **Intent dispatch** — QueenBee proposes a likely tool and asks the user to confirm.

## Included tools

The repository contains around 30 example tools demonstrating external APIs, web data, smart-home control, and personal automation, including:

- CoinGecko / Bitcoin price
- Euribor
- Weather
- Estonia fuel and cosmetics prices
- Amazon.de search
- Google Shopping search
- Booking.com
- Spotify
- Duolingo
- Strava
- Football / snooker data
- eWeLink smart-home control
- Huum
- Cozytouch
- yt-dlp
- TLDR summarization

Each tool is a small self-contained Python module exposing:

```python
async def run(context: dict) -> str:
    ...
```

> [!WARNING]
> Generated tools currently execute **in-process and are not sandboxed**. QueenBee applies static checks, LLM security review, RBAC, and administrator approval, but generated code should still be treated as potentially unsafe. See [Security](#security) before exposing tool generation to untrusted users.

---

## Prerequisites

Before you start, get these three things:

### 1. An LLM API key

The bot talks to any **OpenAI-compatible Chat Completions endpoint**, so you
can pick whichever provider you prefer:

| Provider | Get a key at | `OPENAI_BASE_URL` to set |
|---|---|---|
| **OpenAI** (default) | <https://platform.openai.com/api-keys> | leave unset (defaults to `https://api.openai.com/v1`) |
| **Anthropic Claude** | <https://console.anthropic.com/settings/keys> | `https://api.anthropic.com/v1/` (use [Anthropic's OpenAI-compatible endpoint](https://docs.anthropic.com/en/api/openai-sdk)) |
| **Google Gemini** | <https://aistudio.google.com/apikey> | `https://generativelanguage.googleapis.com/v1beta/openai/` |
| **Mistral / Groq / Together / OpenRouter / local Ollama** | their respective dashboards | their OpenAI-compatible base URL |

Whatever provider you choose, put the key in `OPENAI_API_KEY` and (if needed)
set `OPENAI_BASE_URL` in `.env`. You can also override the default model with
`OPENAI_DEFAULT_MODEL` (e.g. `gpt-4o-mini`, `claude-3-5-sonnet-latest`,
`gemini-2.0-flash`, `llama-3.3-70b-versatile`, …).

### 2. A Telegram bot token + your Telegram user ID

- Get a bot token from [@BotFather](https://t.me/BotFather)
  (`/newbot` → follow prompts → copy the token).
- Get your own numeric Telegram ID from [@userinfobot](https://t.me/userinfobot).

### 3. A machine to run the bot on

The bot is a long-running Python process — it has to stay online to receive
Telegram updates. For local testing your laptop is fine; for production you
want a small always-on VM.

Any tiny Linux VM works (1 vCPU / 1 GB RAM is plenty). Cheapest options:

| Provider | Smallest tier | Approx. cost | Quick create |
|---|---|---|---|
| **Azure** | `Standard_B1s` Ubuntu 22.04 | ~$8/mo | `az vm create -g rg -n tgbot --image Ubuntu2204 --size Standard_B1s --admin-username azureuser --generate-ssh-keys` |
| **AWS EC2** | `t4g.nano` Ubuntu 22.04 (arm64) | ~$3/mo | `aws ec2 run-instances --image-id ami-0... --instance-type t4g.nano --key-name mykey` |
| **GCP Compute Engine** | `e2-micro` Ubuntu 22.04 | free tier eligible (US regions) | `gcloud compute instances create tgbot --machine-type=e2-micro --image-family=ubuntu-2204-lts --image-project=ubuntu-os-cloud` |
| **Hetzner / DigitalOcean / Vultr / Linode** | shared-CPU 1 GB | ~$4-5/mo | use their web console |
| **Raspberry Pi / home server** | any | $0 if you already own one | `ssh pi@<ip>` |

Once the VM is up:

```bash
ssh user@<vm-ip>
sudo apt update && sudo apt install -y python3.11 python3.11-venv git
git clone https://github.com/nezdali/queenbee-agent.git
cd queenbee-agent
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && nano .env   # paste your tokens
python bot.py                       # smoke-test
```

To keep the bot running after you log out, create a systemd unit
(`/etc/systemd/system/queenbee-agent.service`):

```ini
[Unit]
Description=QueenBee Agent
After=network.target

[Service]
Type=simple
User=youruser
WorkingDirectory=/home/youruser/queenbee-agent
EnvironmentFile=/home/youruser/queenbee-agent/.env
ExecStart=/home/youruser/queenbee-agent/.venv/bin/python bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now queenbee-agent
journalctl -u queenbee-agent -f      # follow logs
```

---

## Quick start

```bash
git clone https://github.com/nezdali/queenbee-agent.git
cd queenbee-agent
python -m venv .venv
source .venv/bin/activate          # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env
# Edit .env: set TELEGRAM_BOT_TOKEN, OPENAI_API_KEY, QB_ADMIN_USER_ID
python bot.py
```

Get a bot token from [@BotFather](https://t.me/BotFather). Get your own
Telegram numeric user ID from [@userinfobot](https://t.me/userinfobot) and put
it in `QB_ADMIN_USER_ID`.

---

## Architecture

```
bot.py                       — entry point: registers handlers, starts polling
config.py                    — environment and .env configuration
tool_utils.py                — fetch_json/text/html/rendered helpers for tools
core/
  tool_factory.py            — Queen Bee: generate / edit / run tools
  tool_match.py              — keyword scoring for auto-dispatch
  agent_tools.py             — built-in LLM tools (list_tools, fetch_url, run_tool)
  conversation.py            — per-user history + model preference
  output_safety.py           — global output sanitiser
  tool_registry.py           — RBAC-aware tool registry
  user_roles.py              — persistent JSON user→roles store
handlers/
  core.py                    — /start, /help, /clear, /model, handle_message
  queen_bee.py               — >>, /tools, /runtool, /qbtest, /qbsave, ...
  admin_users.py             — /adduser, /deluser, /listusers, /setrole, ...
  tool_dispatch.py           — thinking phrases + translation helper
  strava_handlers.py         — /stravaconnect, /stravaauth, /stravahelp
  group.py                   — auto-leave non-allowed groups
  utils.py                   — shared helpers, ConversationManager
services/
  llm_service.py             — OpenAI API wrapper (streaming + tool-calling)
  model_router.py            — picks chat / codex / vision model per task
  strava_service.py          — Strava OAuth + REST wrapper (per-user tokens)
tools/                       — 30 pre-built tools + your own generated ones
                               (see tools/README.md for the list)
```

---

## Queen Bee Tool Factory

In a private chat with the bot:

```
>> fetch the current Bitcoin price from CoinGecko and format it nicely
```

The bot will:

1. Validate the request against a forbidden-intent regex list (file listing,
   shell exec, secret extraction, etc.) — admin users bypass this.
2. Ask the LLM to generate an `async def run(context: dict) -> str` Python module.
3. Scan the generated code for forbidden patterns (`subprocess`, `os.system`,
   `eval`, file deletion, etc.) — admin users bypass this.
4. For non-admin users: save the tool as `pending_review`, fire an async LLM
   security review, and present the admin with **Approve / Reject** buttons.
5. Once approved, the tool is callable via:
   - `/runtool <name>` — explicit
   - First-word keyword match (each tool has `trigger_keywords`)
   - The LLM itself, via the `run_tool` tool (RBAC-filtered per user)

### Managing tools

| Command | Purpose |
|---|---|
| `/tools` | List saved tools |
| `/toolhelp` | Comprehensive how-to + descriptions of every tool |
| `/toolhelp <name>` | Full detail for one tool |
| `/newtool` | Walkthrough on how to create a new tool |
| `/runtool <name>` | Run a tool explicitly |
| `/deltool <name>` (admin) | Delete a tool |
| `/edittool <name> <instruction>` | Ask the LLM to modify an existing tool |
| `/qbtest <description>` | Generate + run a tool without saving |
| `/qbsave` | Save the last test-generated tool |
| `/qbdiscard` | Throw it away |
| `/qbfix <bug description>` | Ask the LLM to fix the last test tool |
| `/qbdebug` | Show the last generated code |

---

## RBAC

Roles live in `config.ROLE_PERMISSIONS`:

```python
ROLE_PERMISSIONS = {
    "admin":  ["*"],          # everything
    "public": ["public"],     # default
}
```

Add your own (`finance`, `email`, `ops`, ...) and assign them to users via:

```
/adduser 123456789 finance,email @alice
/setrole my_tool finance       # only users with the `finance` role may run it
```

Built-in tools (`list_tools`, `fetch_url`, `run_tool`) are all `public`.
Generated tools default to `public`; the admin can promote them via `/setrole`.

---

## Adding your own domain tools

To wire a custom tool (e.g. a banking API) into the LLM orchestrator, register
it in `core/tool_registry.py` with a schema + handler + permission label:

```python
# In your module's init
import core.tool_registry as tr

tr.register(
    "my_tool",
    schema={"type": "function", "function": {"name": "my_tool", "description": "...", "parameters": {...}}},
    handler=async_handler,
    permission="finance",   # only users with a role mapping to 'finance' see it
)
```

The LLM will only see tools the calling user has permission for.

---

## Security

- Generated tools run in-process with `importlib`; they are NOT sandboxed.
  The defences are:
  - intent regex (pre-LLM) + code regex (post-LLM) for non-admin users
  - background LLM security review with admin approval
  - `pending_review` and `rejected` statuses block execution
  - 90-second hard timeout on every tool invocation
- The forbidden lists are in `core/tool_factory.py`
  (`_FORBIDDEN_INTENT_PATTERNS`, `_FORBIDDEN_PATTERNS`).
- Never set `QB_ADMIN_USER_ID` to a user you don't fully trust — admins bypass
  all checks and their generated code runs unverified.
- Telegram tokens, OpenAI keys, etc. are read from environment only. The
  `.gitignore` excludes `.env`, all `*token*.json`, all `*credentials*.json`,
  and all `*.pem`/`*.key` files.
- See [SECURITY.md](./SECURITY.md) for the security model, deployment guidance,
  and vulnerability reporting instructions.

---

## Optional Integrations

The repo ships with a handful of tools and handlers that talk to third-party
services. **All of them are off by default** — leave the matching env vars
blank and the integration is silently skipped. Set them to enable.

| Integration | What you get | Env vars |
| --- | --- | --- |
| Strava | `/stravaconnect`, `/stravaauth`, plus 4 LLM tools (athlete, activities, single activity zones, kudos) | `STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET` |
| Spotify | `spotify_lookup_tool` (track / artist / album lookup) | `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REDIRECT_URI` |
| Duolingo | `duolingo_stats_tool` (public profile lookup — no auth) | — |
| eWeLink | `ewelink_smart_home` tool (control Sonoff devices) | `EWELINK_EMAIL`, `EWELINK_PASSWORD`, `EWELINK_REGION` |
| Huum sauna | `huum_sauna` tool (status / heat-on / heat-off) | `HUUM_USERNAME`, `HUUM_PASSWORD` |
| Cozytouch heat pump | `cozytouch_heatpump` tool (temperature & mode) | `COZYTOUCH_USERNAME`, `COZYTOUCH_PASSWORD` |
| TMDB | `movie_search` tool (movie metadata) | `TMDB_API_KEY` |
| SerpAPI | `amazon_search`, `google_shopping_search`, `booking_com_search` | `SERPAPI_KEY` |
| OpenAI usage | `openai_api_usage_status` tool (cost report) | `OPENAI_ADMIN_API_KEY` |
| ElevenLabs | optional TTS in `media_creator` | `ELEVENLABS_API_KEY` |
| Yandex translate | optional translation helpers | `YANDEX_API_KEY` |

### Strava — connect a user

1. Go to <https://www.strava.com/settings/api> → **Create & Manage Your App**.
2. Set the **Authorization Callback Domain** to `localhost`.
3. Copy your Client ID + Client Secret into `.env`:
   ```env
   STRAVA_CLIENT_ID=12345
   STRAVA_CLIENT_SECRET=...
   ```
4. Restart the bot and run `/stravaconnect` in Telegram.
5. **Open the link in an external browser** (Telegram's in-app browser is
   blocked by Strava). Authorize, then copy the `code=` value from the
   resulting URL and run:
   ```
   /stravaauth <code>
   ```
6. The token is saved as `strava_token_<your_uid>.json` (location is
   overridable with `STRAVA_TOKEN_DIR`).

Once connected, ask the LLM things like *"how was my last ride?"* or
*"how much time did I spend in power zone 5 yesterday?"*. The LLM picks
the right Strava tool automatically.

To let users ask about each other (*"how was Alice's last ride?"*), populate
the `KNOWN_USERS` env var:

```env
KNOWN_USERS=alice:123456789;al:123456789;bob:987654321
```

### Spotify

1. Create an app at <https://developer.spotify.com/dashboard>.
2. Add a redirect URI (e.g. `http://localhost:8888/callback`).
3. Fill in:
   ```env
   SPOTIFY_CLIENT_ID=...
   SPOTIFY_CLIENT_SECRET=...
   SPOTIFY_REDIRECT_URI=http://localhost:8888/callback
   ```
4. Run the `spotify_lookup_tool` once — it will print an authorization URL
   and walk you through pasting the redirect URL back.

### eWeLink (Sonoff)

Use the same email/password you use for the eWeLink mobile app:

```env
EWELINK_EMAIL=you@example.com
EWELINK_PASSWORD=...
EWELINK_REGION=eu      # one of: us | eu | as | cn
# Optional: phone-based login instead of email
# EWELINK_PHONE=+3725551234
```

### Huum sauna

```env
HUUM_USERNAME=you@example.com
HUUM_PASSWORD=...
```

The tool queries Huum's REST API; same credentials as the Huum mobile app.

### Atlantic / Cozytouch heat pump

```env
COZYTOUCH_USERNAME=you@example.com
COZYTOUCH_PASSWORD=...
```

Uses the Atlantic / Cozytouch IO portal; same credentials as the mobile app.

### Duolingo

No auth — the tool uses Duolingo's public profile API:

```
duolingo <username>
```

### TMDB (movie_search tool)

Get a free v3 API key at <https://www.themoviedb.org/settings/api> and set:

```env
TMDB_API_KEY=...
```

YouTube trailer extraction uses `yt-dlp` if it's on `$PATH`; optionally drop a
`youtube_cookies.txt` file alongside `bot.py` to bypass bot-detection.

### OpenAI usage report

Generate a separate **Admin API key** at
<https://platform.openai.com/settings/organization/admin-keys> (org-scoped,
needed for the `/v1/organization/usage/*` endpoints) and set:

```env
OPENAI_ADMIN_API_KEY=sk-admin-...
```

---

## Secret storage

Queen Bee reads settings from environment variables or a local `.env` file.
Existing environment variables take precedence over `.env`. Keep `.env` out
of Git and restrict its ownership and permissions to the service account (for
example, mode `600` on Linux). A deployment may inject environment variables
from its own secret manager, but Queen Bee does not connect to one directly.
Avoid putting secret values in command arguments, chat, or logs.

Role mappings and Strava tokens are stored in local files. Protect those files
and their backups with restrictive access, and arrange secure backups yourself.

### Migrating from Azure Key Vault

Built-in Key Vault reads and backups have been removed. Before upgrading,
privately transfer needed credentials into the service environment or `.env`.
Restore role data, if needed, from the `USER-ROLES-JSON` vault secret to
`USER_ROLES_FILE` (default `~/.local/share/telegram_bot/user_roles.json`).
Restore Strava token JSON, if needed, from `STRAVA-TOKEN-JSON` to
`STRAVA_TOKEN_FILE` (default `strava_token.json`), and each
`STRAVA-TOKEN-<user_id>-JSON` to `strava_token_<user_id>.json` in
`STRAVA_TOKEN_DIR` (default current directory). Preserve per-user isolation.
Then remove `AZURE_KEYVAULT_URL` and `AZURE_KEYVAULT_SECRET_NAMES` from the
environment and `.env`; startup fails while either is set to avoid silently
ignoring an old configuration. The application no longer backs up these files
to Key Vault.

---

## License

MIT — see [LICENSE](./LICENSE).
