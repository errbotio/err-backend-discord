# Discord backend for Errbot

This is the Discord backend for [Errbot](https://errbot.io).

## Installation

### Using `pip` (entry point package)

Inside your Errbot directory (and your virtual environment), run:

```bash
pip install err-backend-discord
```

Errbot will automatically discover the backend via the `errbot.backend_plugins` entry point.

### Using `BOT_EXTRA_BACKEND_DIR`

Clone this repository, install the runtime dependencies, and point Errbot at the cloned directory:

```bash
git clone https://github.com/errbotio/err-backend-discord.git
pip install discord.py
```

Then set `BOT_EXTRA_BACKEND_DIR` in your `config.py`:

```python
BOT_EXTRA_BACKEND_DIR = "/path/to/err-backend-discord"
```

## Quick Setup

### 1. Create Discord App & Invite Bot

1. Go to the [Discord Developer Portal](https://discord.com/developers/applications) and create a **New Application**.
2. Go to the **Bot** tab, scroll to **Privileged Gateway Intents**, and toggle **ON**:
   - `SERVER MEMBERS INTENT`
   - `MESSAGE CONTENT INTENT`
3. Click **Reset Token** (or **Copy**) to get your bot token.
4. Invite the bot to your server using this URL template (replace `YOUR_CLIENT_ID` with the ID from the **General Information** tab):
   `https://discord.com/oauth2/authorize?scope=bot&permissions=0&client_id=YOUR_CLIENT_ID`

### 2. Basic Configuration

Add this to your `config.py`:

```python
BACKEND = "Discord"

BOT_IDENTITY = {
    "token": "YOUR_BOT_TOKEN_HERE",
    "initial_intents": "default",
    "intents": ["members", "message_content"],
}

BOT_ADMINS = ("@YourDiscordUsername",)  # Note the @ prefix
```

### 3. Start Errbot

```bash
errbot
```

## Documentation

Visit the [official documentation](https://err-backend-discord.readthedocs.io/) where you'll find detailed information on:

- Installation
- Configuration
- User Guide
- Developer Guide

## Testing & Development

Requires Python 3.12 or newer.

1. Create a virtual environment and install the backend with development dependencies:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install ".[dev]"
   ```

2. Run the test suite:

   ```bash
   pytest -v
   ```

3. Run linting, import sorting, and formatting checks (or install the git pre-commit hook):

   ```bash
   ruff check .
   ruff format --check .
   ```

   To run checks automatically before every commit:

   ```bash
   pre-commit install
   pre-commit run --all-files
   ```
