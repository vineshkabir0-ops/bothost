# 🖥️ Telegram VPS Access Manager Bot

A **production-ready**, fully secure Telegram bot that creates temporary isolated Docker sandbox
environments on demand. Users get SSH credentials to a disposable container — **your real VPS
is never touched**.

---

## 🔐 Security Architecture

| Threat | Mitigation |
|---|---|
| Real VPS exposure | Containers only — host SSH never modified |
| Root access | `PermitRootLogin no` inside containers |
| Sudo abuse | No sudo installed in sandbox image |
| Token in code | `.env` + Pydantic validation, `.gitignore` |
| SQL injection | Parameterised queries throughout |
| Command injection | Docker SDK only — `shell=True` never used |
| Flood / spam | Sliding-window flood middleware |
| Brute force | `MaxAuthTries 3` in container sshd |
| Unlimited containers | Per-user + global caps enforced |
| Privilege escalation | `no-new-privileges:true`, all caps dropped |
| Container escape | Non-privileged, all dangerous caps removed |
| Log leakage | Passwords scrubbed before any log write |
| Orphaned containers | Startup cleanup + 5-minute expiry scheduler |

---

## 🚀 Quick Deployment

### Prerequisites
- VPS with Docker + Docker Compose installed
- Python 3.12+ (for local dev) or just Docker
- A Telegram bot token from [@BotFather](https://t.me/BotFather)

### Step 1 — Clone and configure

```bash
git clone <your-repo>
cd tgvpsbot

cp .env.example .env
nano .env          # Fill in BOT_TOKEN, OWNER_ID, SESSION_SECRET_KEY
```

**Minimum required `.env` values:**
```env
BOT_TOKEN=123456789:ABCdef...          # From @BotFather
OWNER_ID=987654321                     # Your Telegram user ID
SESSION_SECRET_KEY=<random 32+ chars>  # Run: python3 -c "import secrets; print(secrets.token_hex(32))"
```

### Step 2 — Build the sandbox image

This is the Docker image used for every user's container:

```bash
docker compose --profile build up sandbox-builder
```

### Step 3 — Start the bot

```bash
docker compose up -d
```

### Step 4 — Verify

```bash
docker compose logs -f bot
```

You should see:
```
bot.startup
docker.healthy
startup_cleanup.done
bot.polling_start
```

---

## 📁 Project Structure

```
tgvpsbot/
├── bot.py                    # Entry point
├── config/
│   └── settings.py           # Pydantic settings + validation
├── handlers/
│   ├── basic.py              # /start /help
│   ├── gen.py                # /gen — container creation
│   ├── containers.py         # /mycontainers /delete
│   └── admin.py              # /admin /stats /ban /unban /logs
├── database/
│   ├── db.py                 # aiosqlite connection + schema
│   └── repository.py         # All SQL queries (parameterised)
├── services/
│   ├── container_service.py  # Business logic for container lifecycle
│   └── cooldown_service.py   # Rate limiting / daily limits
├── docker_manager/
│   ├── manager.py            # Docker SDK wrapper
│   ├── Dockerfile.sandbox    # Sandbox image definition
│   └── sandbox-entrypoint.sh # Container setup script
├── middlewares/
│   ├── auth.py               # Ban check + user upsert
│   └── flood_protection.py   # Sliding window flood control
├── filters/
│   └── permissions.py        # IsOwner, IsAdmin, IsSubscribed
├── utils/
│   ├── credentials.py        # secrets-module credential generation
│   ├── logging_setup.py      # structlog + rotating file handler
│   └── validators.py         # Input validation
├── data/                     # SQLite DB (gitignored)
├── logs/                     # Rotating log files (gitignored)
├── Dockerfile                # Bot container
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## 🤖 Bot Commands

| Command | Access | Description |
|---|---|---|
| `/start` | All | Welcome message |
| `/help` | All | Command reference |
| `/gen` | All (subscribed) | Create sandbox container |
| `/mycontainers` | All | List your active containers |
| `/delete <name>` | All | Delete your container |
| `/admin` | Admin | Admin panel |
| `/stats` | Admin | Bot statistics |
| `/ban <uid> [reason]` | Admin | Ban a user |
| `/unban <uid>` | Admin | Unban a user |
| `/logs [uid]` | Admin | View recent logs |
| `/addadmin <uid>` | Owner | Grant admin role |
| `/removeadmin <uid>` | Owner | Revoke admin role |
| `/listadmins` | Admin | List all admins |

---

## ⚙️ Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `BOT_TOKEN` | required | Telegram bot token |
| `OWNER_ID` | required | Your Telegram user ID |
| `FORCE_SUB_CHANNEL` | (disabled) | Require channel membership |
| `DATABASE_URL` | `sqlite:///data/bot.db` | Database path |
| `MAX_CONTAINERS_PER_USER` | `2` | Max active containers per user |
| `MAX_TOTAL_CONTAINERS` | `50` | Global container cap |
| `CONTAINER_EXPIRY_HOURS` | `1` | Auto-delete after N hours |
| `CONTAINER_CPU_LIMIT` | `0.5` | CPU cores per container |
| `CONTAINER_MEM_LIMIT` | `256m` | RAM per container |
| `CONTAINER_PIDS_LIMIT` | `50` | Max processes per container |
| `GEN_COOLDOWN_SECONDS` | `300` | Cooldown between /gen calls |
| `DAILY_GEN_LIMIT` | `3` | Max /gen per user per day |
| `FLOOD_MAX_MESSAGES` | `5` | Max messages per window |
| `FLOOD_WINDOW_SECONDS` | `10` | Flood detection window |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `SESSION_SECRET_KEY` | required | 32+ char random key |

---

## 🛡️ Container Security Details

Each sandbox container is launched with:

- `--cap-drop ALL` — all Linux capabilities removed
- `--cap-add CHOWN,DAC_OVERRIDE,FOWNER,SETUID,SETGID` — only bare minimum added back
- `--security-opt no-new-privileges:true` — prevents privilege escalation
- `--privileged false` — never privileged
- `--pids-limit 50` — process count capped
- `--memory 256m --memory-swap 256m` — no swap allowed
- `--cpus 0.5` — CPU hard limit
- `--network bridge` — isolated network namespace
- SSH bound to `127.0.0.1` only (no external exposure unless you port-forward)
- `PermitRootLogin no` in container sshd
- `MaxAuthTries 3` brute-force protection
- Non-root user auto-created with random credentials

---

## 📊 Database Schema

```sql
users        — user records, abuse scores, ban flag
admins       — admin role assignments
containers   — active/expired container records (no passwords stored)
logs         — immutable audit log
bans         — ban records with reason
cooldowns    — per-user command rate limiting
settings     — key-value bot settings
```

---

## 🔄 Logs

| File | Contents |
|---|---|
| `logs/bot.log` | All events in JSON (rotating, 10MB × 5) |
| `logs/security.log` | WARNING+ events only |

Passwords are **never** logged (scrubbed by `_scrub_secrets` processor).

---

## 🐛 Troubleshooting

**Bot won't start — "Docker not available"**
```bash
sudo systemctl start docker
sudo usermod -aG docker $USER
```

**"Sandbox image not found"**
```bash
docker compose --profile build up sandbox-builder
```

**Permission denied on Docker socket**
```bash
sudo chmod 660 /var/run/docker.sock
```

---

## 📜 License

MIT — use freely, but **never expose your real VPS credentials**.
