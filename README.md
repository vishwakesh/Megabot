# Discord Mega Bot

Python (discord.py 2.x) Discord slash-command bot with SQLite storage, crypto market tools,
AI integrations, media utilities, moderation, reminders, and a server-local virtual economy.

## Setup

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in your keys below
python3 main.py
```

## Getting your keys (all free tier)

| Key | Where to get it |
|---|---|
| `BOT_TOKEN` | discord.com/developers/applications → New Application → Bot → Reset Token |
| `OWNER_IDS` | Discord → enable Developer Mode → right-click yourself → Copy User ID |
| `GROQ_API_KEY` | console.groq.com → API Keys (free, fast) |
| `NVIDIA_API_KEY` | build.nvidia.com → API Catalog → Get API Key |
| `OPENROUTER_API_KEY` | openrouter.ai → Keys (free `:free` models, no card needed) |
| `IMAGE_API_URL` / `IMAGE_API_KEY` | Optional OpenAI-compatible image-generation endpoint for `/imagine` |
| `SEPOLIA_RPC_URL` | An Ethereum Sepolia RPC endpoint from your provider; keep any embedded API key private |
| `BLOCKCHAIR_API_KEY` | Optional Blockchair API key for Bitcoin, Litecoin, or Ethereum `/txstatus` lookups |
| `ETHERSCAN_API_KEY` | Optional etherscan.io API key for `/gasfee` |
| `NGROK_AUTHTOKEN` | Optional ngrok auth token for `/host` |

**Bot permissions needed when inviting:** Kick/Ban Members, Moderate Members, Manage Messages,
Manage Channels, Read Message History, Send Messages, Embed Links, Attach Files. Grant the
`applications.commands` OAuth scope. Message Content Intent is not required.

## External wallet tools

The premium `/wallet` command group supports an explicitly non-custodial, bot-only flow:
`/wallet connect` creates a short-lived personal-sign challenge, and `/wallet verify` links
the address only after verifying its signature. `/wallet dashboard`, `/wallet balance`,
`/wallet receive`, and `/wallet disconnect` are available for the connected address(es).
All wallet replies are ephemeral. The bot stores public addresses, one-time challenges,
and short-lived public balance cache entries; it never asks for keys or seed phrases.

Configure `SEPOLIA_RPC_URL` to enable native ETH balance lookups. Wallet replies are ephemeral.
The bot never requests or stores seed phrases or private keys. Wallet access is limited to owners
and users with an existing Premium entitlement.

## Slash command inventory

The startup loader enables seven slash-focused cogs and registers exactly 50 executable commands:

- **Crypto (11):** `/cryptohelp`, `/cryptoprice`, `/marketcap`, `/cryptoconvert`, `/cryptonews`,
  `/gasfee`, `/pricealert`, `/alerts`, `/removealert`, `/txstatus`, `/payments`.
- **Wallet (6):** `/wallet connect`, `/wallet verify`, `/wallet dashboard`, `/wallet balance`,
  `/wallet receive`, `/wallet disconnect`.
- **AI (4):** `/ask`, `/summarize`, `/translate`, `/imagine`.
- **Utilities (7):** `/userinfo`, `/serverinfo`, `/poll`, `/remind`, `/calc`, `/ping`, `/help`.
- **Media (4):** `/download`, `/audio`, `/optimize`, `/host`.
- **Moderation (11):** `/kick`, `/ban`, `/timeout`, `/untimeout`, `/purge`, `/slowmode`, `/lock`,
  `/unlock`, `/warn`, `/warnings`, `/clearwarnings`.
- **Server economy (7):** `/economy balance`, `/economy daily`, `/economy work`,
  `/economy deposit`, `/economy withdraw`, `/economy pay`, `/economy leaderboard`. These are
  virtual server coins and have no blockchain value.

Run `/help` or `/cryptohelp` and select a category. Market prices are cached briefly. Image
generation requires an OpenAI-compatible endpoint in `IMAGE_API_URL` and `IMAGE_API_KEY`.
Video processing requires `ffmpeg`; `/host` also needs `NGROK_AUTHTOKEN`. `/download` is limited
to HTTPS YouTube/Vimeo links and files no larger than Discord's 8 MB baseline. Upload processing
is capped at 50 MB; public host links expire after six hours. Install FFmpeg, for example with
`apt install ffmpeg`, and allow the bot to bind `MEDIA_HOST_PORT` on localhost.

The older prefix-based cogs remain in the repository but are not loaded. The current `/wallet`
is non-custodial and Sepolia-read-only. **No custodial key storage, 15-network wallet generation,
crypto deposit tracking, production withdrawals, or on-chain crypto tips are implemented.**
`/txstatus` supports only Bitcoin, Litecoin, and Ethereum Blockchair lookups; `/payments` is
history for the existing bot subscription-payment table, not a deposit tracker.

SQLite schema initialization creates the alert and reminder tables without deleting existing data.
