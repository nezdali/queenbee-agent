# Discord adapter

The optional adapter uses Discord slash commands and does not require the
message-content intent, a public webhook, or a Telegram bot token.

## Create a bot

1. Create an application in the [Discord Developer Portal](https://discord.com/developers/applications).
2. Privately store its bot token. Do not put credentials in chat, logs, or Git.
3. Configure guild installation with `bot` and `applications.commands` scopes
   and only the permissions needed for slash commands. Leave the privileged
   message-content intent disabled.
4. Invite the bot to a private server and use Discord Developer Mode to copy
   the numeric ID of each authorized user.

Configure a private `.env` file owned by the service account, mode `600`:

```env
DISCORD_BOT_TOKEN=<your-bot-token>
OPENAI_API_KEY=<your-api-key>
DISCORD_USER_MAP={"<discord-user-id>":123456789}
QB_ADMIN_USER_ID=123456789
USER_ROLES=123456789:admin
PROMPT_LOG_ENABLED=false
```

Each map value is a Queen Bee internal user ID. Mapping a Discord user to
`QB_ADMIN_USER_ID` grants that user administrator privileges. Existing roles
are looked up by the mapped ID. Use distinct IDs for different people and
avoid sharing role-store files with another deployment unless that is intended.
Set the mapped administrator's `USER_ROLES` entry as shown so role-restricted
tools also appear in the model's tool list.
If desired, set `DISCORD_GUILD_ID` to a test server ID for faster command sync.
Without it, global slash-command updates may take time to appear.

Install dependencies and run:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python discord_app.py
```

Run production deployments as a dedicated unprivileged user with a separate
working directory and credentials. `/help`, `/chat`, and `/clear` are available
to mapped users; replies are ephemeral. An administrator can use `>>` inside
`/chat`, inspect code with `/qbcode`, and use `/qbsave` with the full SHA-256
hash or `/qbdiscard`. Pending code is lost on restart.
Discord reminders and Telegram-only delivery features are not supported; the
adapter rejects `task_notifier` calls rather than creating undeliverable jobs.
Strava's built-in cross-user tools are unavailable on Discord.

## Secret storage

The adapter reads credentials from the environment or a private `.env` file.
Queen Bee does not connect directly to a cloud secret store. See the
[secret storage and migration guidance](../README.md#secret-storage) for
deployments previously using Azure Key Vault.

## Security limitations

Only explicitly mapped Discord accounts can use the adapter. Tool generation is
restricted to the mapped administrator, and generated code must pass static
checks and a model review before a human inspects and confirms its full hash.
These checks do **not** make generated Python safe. It is not sandboxed and
runs with the process's files, credentials, cloud identity, and network access.
Use trusted administrators, least-privilege credentials, and a dedicated
unprivileged service account. Do not expose generation to untrusted users.
The adapter does not test generated tools before saving.

Messages and tool arguments may be sent to the configured model provider.
Ephemeral Discord replies are not a substitute for credential protection.
Service logs can also contain tool arguments. See [SECURITY.md](../SECURITY.md).
