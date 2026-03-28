# Contributing to Presto

## Security Warning (Read First)

NEVER commit your API keys. Always check git status before pushing.

This repository must never contain real credentials in tracked files.

## Development Setup

1. Create a virtual environment.
2. Install dependencies from requirements.txt.
3. Copy config.example.json to your local config location and add your own keys only on your machine.

Example:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Pull Request Checklist

1. Verify no secrets are included.
2. Run syntax checks and basic app startup locally.
3. Confirm i18n strings are added to both en and es files for new UI text.
4. Keep platform compatibility for Linux and Windows.

## Code Style

1. Prefer small, focused modules.
2. Keep user-facing text in the i18n JSON files.
3. Handle errors gracefully and log tracebacks.

## Reporting Issues

Use GitHub Issues with:

1. Platform details (Linux/Windows).
2. Backend and model used.
3. Relevant log excerpt from presto.log.

