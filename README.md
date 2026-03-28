# Presto

Presto is a global hotkey dictation app that lives in your system tray: press Ctrl+Alt+Space to record, press again to stop, and your transcript is inserted into the active app.

## Features

- Tray-first workflow for silent background operation.
- Toggle recording with global hotkey (default Ctrl+Alt+Space).
- Local transcription via faster-whisper with GPU auto-selection and CPU fallback.
- Cloud transcription via Deepgram (Nova-3) and OpenAI (GPT-4o Transcribe).
- Voice activity trimming and audio start/stop beeps.
- Platform-aware text delivery (Linux X11/Wayland and Windows).
- Local SQLite transcription history with retention cleanup.
- English and Spanish UI via JSON i18n catalogs.

## Quick Start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

On first run, the setup wizard guides you through language, backend/model choice, API keys (if cloud), microphone, hotkey, and GPU mode.

Direct UI commands:

```bash
python main.py --settings   # open Settings directly
python main.py --wizard     # re-run Setup Wizard directly
```

## Hotkey Flow

1. Press Ctrl+Alt+Space to start recording.
2. Speak naturally.
3. Press Ctrl+Alt+Space again.
4. Presto transcribes and inserts text at your cursor.

The transcript is also copied to clipboard and saved in local history (if enabled).

## Backends

### Local

- Quick: Whisper Base
- Balanced: Whisper Small (default)
- Accurate: Whisper Medium
- Best: Whisper Large-v3

### Cloud

- Fast Cloud: Deepgram Nova-3
- Accurate Cloud: OpenAI GPT-4o Transcribe

Presto attempts fallback to local backend when a cloud backend fails and local is available.

## Linux Notes

- X11 requires xdotool for keyboard injection.
- Wayland requires wtype.
- On KDE/GNOME Wayland sessions, global hotkey capture can be restricted by the compositor. If the shortcut does not trigger, open settings with `python main.py --settings` and prefer an X11 session for reliable global hotkeys.

Install helpers:

```bash
sudo apt install xdotool wtype
```

## Configuration

- Runtime config path (Linux): ~/.presto/config.json
- Runtime config path (Windows): %APPDATA%\Presto\config.json
- Example template: config.example.json

API keys are local only. Never commit real keys.

## History and Logs

- History DB (Linux): ~/.presto/history.db
- History DB (Windows): %APPDATA%\Presto\history.db
- Log file (Linux): ~/.presto/presto.log
- Log file (Windows): %APPDATA%\Presto\presto.log

Logs rotate at 5 MB and keep 3 backups.

## Build From Source

Linux:

```bash
bash build/build_linux.sh
```

Windows:

```bat
build\build_windows.bat
```

GitHub Actions builds Linux and Windows binaries automatically on tags matching v*.*.*.

## Security Warning

Never commit API keys or local config files. Confirm with:

```bash
git status
```

## Known Limitations

- Local transcription is batch-only (no streaming).
- Large-v3 model download is large (~3.1 GB).
- On CPU, medium/large models can be slow.
- API pricing/accuracy can change over time by provider.

## License

PolyForm Noncommercial 1.0.0. See LICENSE.

## Contributing

Please read CONTRIBUTING.md before opening pull requests.
