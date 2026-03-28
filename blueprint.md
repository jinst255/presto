# Presto — Full Project Blueprint v2.0
> Global hotkey speech-to-text dictation tool with swappable backends
> Open source · PolyForm Noncommercial License · Linux + Windows
> Supported languages: English · Español

---

## 1. PROJECT OVERVIEW

Presto is a lightweight app that runs silently in the system tray. The user presses `Ctrl+Alt+Space` to start recording, speaks, then presses `Ctrl+Alt+Space` again to stop. The transcribed text is pasted wherever their cursor is. It supports local Whisper inference (GPU/CPU) and two cloud API backends, switchable at any time from the tray menu or settings.

---

## 2. APP NAME

**Working name: Presto**
- Verify no major conflicts on GitHub, PyPI, and app stores before finalizing
- Fallback candidates: Voca, Habla, Dicta

---

## 3. LICENSING & DISTRIBUTION

- **License:** PolyForm Noncommercial License 1.0
  - Free to use, fork, and distribute
  - Blocks commercial use explicitly
  - Compatible with all open source dependencies
- **Distribution:** GitHub Releases via PyInstaller
  - Linux: single binary
  - Windows: single .exe
  - Built automatically via GitHub Actions on each tagged release
- **API Keys:**
  - Always stored in local config file only
  - Never hardcoded anywhere in source
  - `config.json` and `.env` added to `.gitignore` on day one
  - `config.example.json` included with placeholder values
  - `CONTRIBUTING.md` must contain a prominent warning: **NEVER commit your API keys. Always check `git status` before pushing.**

---

## 4. CORE USER FLOW

```
App starts at boot → sits silently in system tray
         ↓
User presses Ctrl+Alt+Space
         ↓
Tray icon turns RED + start beep
         ↓
Audio recording begins (sounddevice)
         ↓
User presses Ctrl+Alt+Space again
         ↓
Stop beep plays
         ↓
Audio sent to active backend (local or API)
         ↓
Text pasted into active window + copied to clipboard
         ↓
Tray icon returns to normal
         ↓
Entry saved to transcript history (auto-deleted after 7 days)
```

---

## 5. BACKENDS

### 5.1 Local Backend (faster-whisper)

**GPU Selection:**
- At startup, Presto scans all available CUDA-capable GPUs
- Automatically selects the most powerful GPU (by VRAM) as default
- If multiple GPUs are present, user can override in Settings → GPU
- If no GPU is detected, falls back to CPU automatically
- User can manually force CPU in Settings → Advanced (useful if GPU VRAM is needed for other tasks)

**Model tiers (local):**

| Friendly Name | Technical Name | Size | Speed | Accuracy | Best For |
|---|---|---|---|---|---|
| ⚡ Quick Mode | Whisper Base | ~150 MB | ██████ | ██░░░░ | Casual notes, simple speech |
| ⚖️ Balanced Mode | Whisper Small | ~500 MB | ████░░ | ████░░ | Everyday use (recommended default) |
| 🎯 Accurate Mode | Whisper Medium | ~1.5 GB | ███░░░ | █████░ | Technical terms, complex speech |
| 🏆 Best Mode | Whisper Large-v3 | ~3.1 GB | █░░░░░ | ██████ | Maximum accuracy, powerful GPU required |

> Note: On CPU (no GPU), recommended maximum is Balanced Mode. Accurate Mode and Best Mode will be very slow on CPU.

**VAD (Voice Activity Detection):**
- Uses `silero-vad` to detect silence after the user stops speaking
- Triggers transcription immediately without waiting for the hotkey
- Gives the feel of near-instant results without sacrificing accuracy
- **No streaming on local backend** — Whisper requires full audio context for accuracy

### 5.2 Cloud Backends (API)

No streaming — batch only (send full audio when recording stops). Streaming removed from all user-facing features.

| Friendly Name | Technical Name | Provider | Speed | Accuracy | Price/min | Best For |
|---|---|---|---|---|---|---|
| 🚀 Fast Cloud | Nova-3 | Deepgram | ██████ <300ms | █████░ | $0.0043 | Speed, everyday use |
| 🎯 Accurate Cloud | GPT-4o Transcribe | OpenAI | █████░ ~500ms | ██████ | $0.006 | Technical speech, maximum accuracy |

**Accuracy note (for blueprint implementer):**
Independent benchmarks (Artificial Analysis, Jarvis Labs) currently rank OpenAI GPT-4o-Transcribe at ~2.46% WER, the best available commercially. Deepgram Nova-3 offers sub-300ms response and is the cheapest option. These rankings shift frequently — consider making "Accurate Cloud" provider swappable in a future version via config.

### 5.3 Backend Interface (code architecture)

All backends implement the same abstract interface:

```python
class BaseBackend:
    def transcribe(self, audio_data: np.ndarray, sample_rate: int, language: str) -> str:
        raise NotImplementedError

    def is_available(self) -> bool:
        """Check if backend is ready (API key set, model loaded, etc.)"""
        raise NotImplementedError

    def get_friendly_name(self) -> str:
        raise NotImplementedError
```

Concrete implementations:
- `LocalBackend(BaseBackend)` — faster-whisper
- `DeepgramBackend(BaseBackend)` — Deepgram Nova-3
- `OpenAIBackend(BaseBackend)` — GPT-4o Transcribe

---

## 6. TEXT DELIVERY

### Standard (all backends)
- Short results (< 100 chars): type directly into active window
  - Linux X11: `xdotool type --clearmodifiers --delay 0 "{text}"`
  - Linux Wayland: `wtype "{text}"` (auto-detected via `WAYLAND_DISPLAY` env var)
  - Windows: `pyperclip.copy(text)` + `pyautogui.hotkey("ctrl", "v")`
- Long results (≥ 100 chars): clipboard + auto-paste on all platforms
- Always append trailing space so user can keep typing naturally
- Always also copy result to clipboard regardless of delivery method

---

## 7. ERROR HANDLING

Every failure must be caught, logged, and surfaced to the user gracefully. The app must **never crash silently.**

### Error categories and responses:

| Error | User-facing response | Recovery |
|---|---|---|
| No microphone found | Tray notification + Settings opens to Audio tab | User selects mic |
| Recording too short (<0.5s) | Silent discard, no notification | None needed |
| Local model not downloaded | Tray notification with "Download Now" button | Wizard-style download flow |
| Local model load failure | Notification + offer to re-download | Delete and re-download |
| GPU out of memory | Auto-fall back to smaller model or CPU, notify user | Notification with explanation |
| API key missing | Tray notification + Settings opens to Backend tab | User enters key |
| API key invalid | Notification: "Key didn't work — check Settings" | User corrects key |
| API timeout / no internet | Notification + auto-fall back to local if available | Notify user of fallback |
| API rate limit hit | Notification: "Usage limit reached, try again shortly" | Wait and retry |
| Paste/type failure | Copy to clipboard only, notify user | User pastes manually |
| Config file corrupt | Reset to defaults, notify user, offer to re-run wizard | Re-run wizard |
| xdotool / wtype not installed | Notification with install instructions | User installs tool |
| Transcription result empty | Silent discard | None needed |
| Unknown / unexpected exception | Log full traceback to `~/.presto/presto.log`, show generic error notification | User can report issue |

### Logging:
- All errors written to `~/.presto/presto.log` (Linux) or `%APPDATA%\Presto\presto.log` (Windows)
- Log rotates at 5MB, keeps last 3 files
- Log level configurable in Settings → Advanced
- Log path shown in Settings → Advanced → "Open Log File"

### Fallback chain:
If active backend fails: attempt → if cloud fails with no internet → fall back to local if loaded → if local not loaded → notify user and abort gracefully.

---

## 8. HOTKEY

- **Default:** `Ctrl+Alt+Space`
- Toggle mode: press once to start, press again to stop
- Implemented with `pynput` (cross-platform, no root required on Linux)
- Fully remappable in Settings → General
- Current hotkey always displayed in tray tooltip and Settings window
- Hotkey conflict detection: warn user if chosen combo is known to conflict with common apps

---

## 9. SYSTEM TRAY

Built with `pystray` (cross-platform).

**Tray icon states:**
- Idle: microphone icon, neutral color
- Recording: microphone icon, red
- Loading/transcribing: microphone icon, yellow (spinner if possible)
- Error state: microphone icon, grey with warning badge

**Right-click menu:**
```
🔴 Listening... (Ctrl+Alt+Space to stop)    ← only while recording, non-clickable
─────────────────────────────────────────
Model: ⚖️ Balanced Mode
  On My Computer →
    ⚡ Quick Mode
  ✓ ⚖️ Balanced Mode
    🎯 Accurate Mode
    🏆 Best Mode
  ─────────────────
  🚀 Fast Cloud (Deepgram)
  🎯 Accurate Cloud (OpenAI)
─────────────────────────────────────────
Recent Transcriptions →
  "the quick brown fox jumps ov..." — 2 min ago
  "hey can you send me the file..." — 1 hr ago
  "import numpy as np and then..." — yesterday
  ─────────────────
  View All Transcriptions...
─────────────────────────────────────────
⚙️ Settings...
─────────────────────────────────────────
❌ Quit Presto
```

---

## 10. AUDIO

- Library: `sounddevice`
- Format: 16kHz mono WAV (native Whisper input format)
- Default: system default input device
- User-selectable in Settings → Audio (dropdown of all detected devices)
- Mic test: record 3 seconds, play back immediately

---

## 11. GPU CONFIGURATION

### Detection logic:
```python
import torch

def get_best_device():
    if not torch.cuda.is_available():
        return "cpu", None
    
    best_gpu = max(
        range(torch.cuda.device_count()),
        key=lambda i: torch.cuda.get_device_properties(i).total_memory
    )
    return "cuda", best_gpu
```

### Settings → GPU tab (only shown when multiple GPUs detected):
- Radio buttons listing each GPU with VRAM shown
- "Auto (Recommended)" option always at top, pre-selected
- CPU option always available as a manual override
- Changes take effect on next recording (model reload required — notify user)

---

## 12. TRANSCRIPT HISTORY

- Storage: SQLite at `~/.presto/history.db` (Linux) or `%APPDATA%\Presto\history.db` (Windows)
- Schema:
  ```sql
  CREATE TABLE transcriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    text TEXT NOT NULL,
    backend_used TEXT,
    language TEXT,
    duration_seconds REAL
  );
  ```
- Auto-deletes entries older than 7 days on app startup
- Last 5 shown in tray submenu
- Full history viewer with search bar
- User-configurable retention (7 days default)
- Never transmitted anywhere — fully local

---

## 13. AUDIO FEEDBACK

- Start beep: 800Hz, 100ms, gentle fade-in
- Stop beep: 500Hz, 100ms, gentle fade-out
- Generated programmatically with `numpy` + `sounddevice` — no audio files bundled
- Both independently toggleable in Settings → Audio

---

## 14. FILE STRUCTURE

```
presto/
├── main.py                    # Entry point, startup logic
├── config.py                  # Config read/write (config.json)
├── hotkey.py                  # pynput global hotkey listener
├── recorder.py                # sounddevice audio capture
├── vad.py                     # silero-vad silence detection
├── paste.py                   # Platform-aware text delivery
├── tray.py                    # pystray tray icon + menu
├── history.py                 # SQLite transcript history
├── gpu.py                     # GPU detection and selection logic
├── logger.py                  # Logging setup and rotation
├── i18n.py                    # Internationalization (EN/ES string loader)
├── strings/
│   ├── en.json                # All English UI strings
│   └── es.json                # All Spanish UI strings
├── wizard.py                  # First-run setup wizard (tkinter)
├── settings_window.py         # Full settings GUI (tkinter)
├── history_window.py          # Transcript history viewer (tkinter)
├── backends/
│   ├── base.py                # BaseBackend abstract class
│   ├── local.py               # faster-whisper local backend
│   ├── deepgram.py            # Deepgram Nova-3
│   └── openai.py              # OpenAI GPT-4o Transcribe
├── audio/
│   └── beep.py                # Programmatic beep generation
├── config.example.json        # Template config (no real keys, committed to git)
├── requirements.txt
├── build/
│   ├── build_linux.sh         # PyInstaller Linux build
│   └── build_windows.bat      # PyInstaller Windows build
├── .github/
│   └── workflows/
│       └── release.yml        # GitHub Actions auto-build on version tag
├── .gitignore                 # Includes: config.json, .env, *.key, *.log, models/
├── LICENSE                    # PolyForm Noncommercial 1.0
├── README.md
└── CONTRIBUTING.md            # API key warning prominent at top
```

---

## 15. DEPENDENCIES

```
faster-whisper        # Local Whisper inference (CTranslate2 optimized)
torch                 # GPU detection
sounddevice           # Audio recording
numpy                 # Audio processing + beep generation
pynput                # Global hotkey listener
pystray               # Cross-platform system tray
pillow                # Tray icon image handling
pyperclip             # Clipboard access
pyautogui             # Paste on Windows
silero-vad            # Voice activity detection
deepgram-sdk          # Deepgram API client
openai                # OpenAI API client
tkinter               # GUI (stdlib, no install needed)
pyinstaller           # Build tool (dev dependency only)
```

**Linux only (external system packages):**
- `xdotool` — X11 text typing (`sudo apt install xdotool`)
- `wtype` — Wayland text typing (`sudo apt install wtype`)

---

## 16. BUILD & DISTRIBUTION

### GitHub Actions (`release.yml`)
Triggered on version tags (`v*.*.*`):
1. Ubuntu runner → PyInstaller → Linux binary → attach to GitHub Release
2. Windows runner → PyInstaller → .exe → attach to GitHub Release

### PyInstaller notes:
- Whisper models are NOT bundled (too large) — downloaded at runtime
- Windows .exe may trigger antivirus false positive — document workaround in README
- Include `--icon` flag with Presto microphone icon

---

## 17. INSTALLER / UNINSTALLER

### Linux
- No separate installer — app is a single binary
- First-run wizard handles all setup
- Auto-start: creates `~/.config/autostart/presto.desktop`
- Uninstall: `presto --uninstall` CLI flag OR Settings → Uninstall Presto

### Windows
- Single `.exe`, double-click to run
- Auto-start: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\Presto`
- Uninstall: Settings → Uninstall Presto OR Windows Add/Remove Programs (register entry)

### Uninstall flow (both platforms):
- Remove autostart entry
- Offer to delete: config, history, downloaded models (each as separate checkbox)
- Downloaded models are large (~150MB–3.1GB) — always call out size when offering deletion

---

## 18. INTERNATIONALIZATION (i18n)

All user-facing strings live in `strings/en.json` and `strings/es.json`.
Never hardcode display strings in Python — always reference by key.

Language detection order:
1. Saved in `config.json` (user's explicit choice)
2. System locale (`locale.getdefaultlocale()`)
3. Fallback: English

Language can be changed:
- During first-run wizard (Screen 1)
- In Settings → General → App Language

---

## 19. COMPLETE UI TEXT — ENGLISH & SPANISH

> All text below is production-ready copy for the app.
> Implement via i18n key-value system. Keys shown in [brackets].

---

### WIZARD — Screen 1: Language Selection

**[wizard.language.title]**
EN: What language would you like to use?
ES: ¿En qué idioma quieres usar Presto?

**[wizard.language.detected]**
EN: We detected your system language as: {language}
ES: Detectamos que el idioma de tu sistema es: {language}

**[wizard.language.prompt]**
EN: You can change this at any time in Settings.
ES: Puedes cambiarlo en cualquier momento desde Configuración.

**[wizard.language.btn.english]**
EN: English
ES: English

**[wizard.language.btn.spanish]**
EN: Español
ES: Español

---

### WIZARD — Screen 2: Welcome

**[wizard.welcome.title]**
EN: Welcome to Presto!
ES: ¡Bienvenido a Presto!

**[wizard.welcome.body]**
EN: Presto lets you speak and have your words instantly typed anywhere on your computer — in emails, documents, code editors, chat apps, anywhere.

Here's how it works:
  • Press Ctrl+Alt+Space to start listening
  • Speak naturally
  • Press Ctrl+Alt+Space again — your words appear instantly

Setup takes about 2 minutes. Let's get started.

🔒 Presto is free, open source, and your audio never leaves your computer unless you choose a cloud option.

ES: Presto te permite hablar y que tus palabras se escriban instantáneamente en cualquier lugar de tu computadora — en correos, documentos, editores de código, aplicaciones de chat, donde sea.

Así funciona:
  • Presiona Ctrl+Alt+Space para empezar a escuchar
  • Habla con naturalidad
  • Vuelve a presionar Ctrl+Alt+Space — tus palabras aparecen al instante

La configuración toma unos 2 minutos. Empecemos.

🔒 Presto es gratuito, de código abierto, y tu audio nunca sale de tu computadora a menos que elijas una opción en la nube.

**[wizard.welcome.btn.start]**
EN: Get Started
ES: Comenzar

---

### WIZARD — Screen 3: Choose Your Model

**[wizard.model.title]**
EN: How should Presto transcribe your speech?
ES: ¿Cómo quieres que Presto transcriba tu voz?

**[wizard.model.toggle.simple]**
EN: Simple View
ES: Vista simple

**[wizard.model.toggle.advanced]**
EN: Advanced View
ES: Vista avanzada

**[wizard.model.section.local]**
EN: 🖥️ On My Computer (No internet required)
ES: 🖥️ En mi computadora (Sin internet)

**[wizard.model.local.tip]**
EN: 💡 Not sure? Pick Balanced Mode — it works great for most people.
ES: 💡 ¿No sabes cuál elegir? Elige Modo Equilibrado — funciona bien para la mayoría.

**--- SIMPLE VIEW: Local Models ---**

**[model.quick.name]**
EN: ⚡ Quick Mode
ES: ⚡ Modo Rápido

**[model.quick.description]**
EN: Best for: Casual notes, simple sentences
ES: Ideal para: Notas rápidas, frases simples

**[model.quick.speed_label]** Speed / Velocidad: ██████
**[model.quick.accuracy_label]** Accuracy / Precisión: ██░░░░

**[model.balanced.name]**
EN: ⚖️ Balanced Mode ★ Recommended
ES: ⚖️ Modo Equilibrado ★ Recomendado

**[model.balanced.description]**
EN: Best for: Everyday use, mixed vocabulary
ES: Ideal para: Uso diario, vocabulario variado

**[model.balanced.speed_label]** Speed / Velocidad: ████░░
**[model.balanced.accuracy_label]** Accuracy / Precisión: ████░░

**[model.accurate.name]**
EN: 🎯 Accurate Mode
ES: 🎯 Modo Preciso

**[model.accurate.description]**
EN: Best for: Technical terms, complex speech
ES: Ideal para: Términos técnicos, habla compleja

**[model.accurate.speed_label]** Speed / Velocidad: ███░░░
**[model.accurate.accuracy_label]** Accuracy / Precisión: █████░

**[model.best.name]**
EN: 🏆 Best Mode
ES: 🏆 Modo Óptimo

**[model.best.description]**
EN: Best for: Maximum accuracy — powerful computer required
ES: Ideal para: Máxima precisión — requiere una computadora potente

**[model.best.speed_label]** Speed / Velocidad: █░░░░░
**[model.best.accuracy_label]** Accuracy / Precisión: ██████

**[model.best.warning]**
EN: ⚠️ Requires downloading 3.1 GB. Make sure you're on Wi-Fi — do not use mobile data.
ES: ⚠️ Requiere descargar 3.1 GB. Asegúrate de estar en Wi-Fi — no uses datos móviles.

**--- ADVANCED VIEW: Local Models (additional info shown) ---**

**[model.advanced.quick]**
EN: Technical name: Whisper Base · Size: ~150 MB · VRAM required: <1 GB · CPU compatible: Yes · Transcription time: ~0.5s (GPU) / ~2s (CPU)
ES: Nombre técnico: Whisper Base · Tamaño: ~150 MB · VRAM necesaria: <1 GB · Compatible con CPU: Sí · Tiempo de transcripción: ~0.5s (GPU) / ~2s (CPU)

**[model.advanced.balanced]**
EN: Technical name: Whisper Small · Size: ~500 MB · VRAM required: ~1 GB · CPU compatible: Yes · Transcription time: ~1s (GPU) / ~4–6s (CPU)
ES: Nombre técnico: Whisper Small · Tamaño: ~500 MB · VRAM necesaria: ~1 GB · Compatible con CPU: Sí · Tiempo de transcripción: ~1s (GPU) / ~4–6s (CPU)

**[model.advanced.accurate]**
EN: Technical name: Whisper Medium · Size: ~1.5 GB · VRAM required: ~2 GB · CPU compatible: Slow · Transcription time: ~2s (GPU) / ~15s (CPU)
ES: Nombre técnico: Whisper Medium · Tamaño: ~1.5 GB · VRAM necesaria: ~2 GB · Compatible con CPU: Lento · Tiempo de transcripción: ~2s (GPU) / ~15s (CPU)

**[model.advanced.best]**
EN: Technical name: Whisper Large-v3 · Size: ~3.1 GB · VRAM required: ~5 GB · CPU compatible: Very slow (not recommended) · Transcription time: ~2–3s (GPU) / ~60s+ (CPU)
ES: Nombre técnico: Whisper Large-v3 · Tamaño: ~3.1 GB · VRAM necesaria: ~5 GB · Compatible con CPU: Muy lento (no recomendado) · Tiempo de transcripción: ~2–3s (GPU) / ~60s+ (CPU)

**--- Cloud Models ---**

**[wizard.model.section.cloud]**
EN: ☁️ Use the Internet (requires an account with the provider)
ES: ☁️ Usar internet (requiere una cuenta con el proveedor)

**[model.fast_cloud.name]**
EN: 🚀 Fast Cloud
ES: 🚀 Nube Rápida

**[model.fast_cloud.description]**
EN: Best for: Everyday use, fastest possible results. Works on any computer.
ES: Ideal para: Uso diario, resultados al instante. Funciona en cualquier computadora.

**[model.fast_cloud.speed_label]** Speed / Velocidad: ██████ (<300ms)
**[model.fast_cloud.accuracy_label]** Accuracy / Precisión: █████░

**[model.fast_cloud.advanced]**
EN: Provider: Deepgram · Model: Nova-3 · Latency: <300ms · Price: ~$0.0043/min · WER: ~8.1% (English)
ES: Proveedor: Deepgram · Modelo: Nova-3 · Latencia: <300ms · Precio: ~$0.0043/min · WER: ~8.1% (inglés)

**[model.accurate_cloud.name]**
EN: 🎯 Accurate Cloud
ES: 🎯 Nube Precisa

**[model.accurate_cloud.description]**
EN: Best for: Technical or professional speech where accuracy is critical. Works on any computer.
ES: Ideal para: Habla técnica o profesional donde la precisión es clave. Funciona en cualquier computadora.

**[model.accurate_cloud.speed_label]** Speed / Velocidad: █████░ (~500ms)
**[model.accurate_cloud.accuracy_label]** Accuracy / Precisión: ██████

**[model.accurate_cloud.advanced]**
EN: Provider: OpenAI · Model: GPT-4o Transcribe · Latency: ~500ms · Price: ~$0.006/min · WER: ~2.5% (English, independent benchmark)
ES: Proveedor: OpenAI · Modelo: GPT-4o Transcribe · Latencia: ~500ms · Precio: ~$0.006/min · WER: ~2.5% (inglés, benchmark independiente)

**[wizard.model.cloud.pricing_note]**
EN: 💡 Cloud models charge based on how much you use them. For normal dictation use, most people spend less than $2/month.
ES: 💡 Los modelos en la nube cobran según cuánto los uses. Para uso normal de dictado, la mayoría de las personas gasta menos de $2/mes.

---

### WIZARD — Screen 4: Download Warning (local model only)

**[wizard.download.title]**
EN: Before we download your model
ES: Antes de descargar tu modelo

**[wizard.download.body]**
EN: The model you selected ({model_name}) is {size}.

  📶 Please make sure you're on Wi-Fi — do not use mobile data.
  ⏱️ Download time: roughly {time_estimate} depending on your internet speed.
  💾 It will be saved to your computer so you only download it once.

ES: El modelo que seleccionaste ({model_name}) ocupa {size}.

  📶 Asegúrate de estar conectado a Wi-Fi — no uses datos móviles.
  ⏱️ Tiempo de descarga: aproximadamente {time_estimate} según tu velocidad de internet.
  💾 Se guardará en tu computadora para que solo lo descargues una vez.

**[wizard.download.btn.proceed]**
EN: I'm on Wi-Fi — Download Now
ES: Estoy en Wi-Fi — Descargar ahora

**[wizard.download.btn.change_model]**
EN: Choose a Different Model
ES: Elegir otro modelo

**[wizard.download.btn.skip]**
EN: Skip for Now
ES: Saltar por ahora

**[wizard.download.progress.title]**
EN: Downloading Presto model...
ES: Descargando modelo de Presto...

**[wizard.download.progress.subtitle]**
EN: Please don't close the app. This only happens once.
ES: No cierres la aplicación. Esto solo ocurre una vez.

**[wizard.download.progress.status]**
EN: {percent}% — {downloaded} of {total}
ES: {percent}% — {downloaded} de {total}

---

### WIZARD — Screen 5: API Key (cloud model only)

**[wizard.apikey.title]**
EN: Almost there — you'll need an API key
ES: Casi listo — necesitarás una clave API

**[wizard.apikey.body]**
EN: Think of an API key like a password that connects Presto to the transcription service. It takes about 2 minutes to get one.
ES: Una clave API es como una contraseña que conecta Presto al servicio de transcripción. Conseguirla toma unos 2 minutos.

**[wizard.apikey.howto.btn]**
EN: 🔑 How do I get an API key?
ES: 🔑 ¿Cómo consigo una clave API?

**--- Expandable "How to get API key" sections ---**

**[wizard.apikey.howto.deepgram]**
EN:
  1. 👉 Click here to create a free Deepgram account → https://console.deepgram.com/signup
  2. Once logged in, click "API Keys" in the left menu
  3. Click "Create a new API key"
  4. Copy the key and paste it in the box below

  💳 Deepgram offers free credits to get started — no credit card required.

ES:
  1. 👉 Haz clic aquí para crear una cuenta gratuita en Deepgram → https://console.deepgram.com/signup
  2. Una vez que hayas iniciado sesión, haz clic en "API Keys" en el menú de la izquierda
  3. Haz clic en "Create a new API key"
  4. Copia la clave y pégala en el campo de abajo

  💳 Deepgram ofrece créditos gratuitos para comenzar — no se requiere tarjeta de crédito.

**[wizard.apikey.howto.openai]**
EN:
  1. 👉 Click here to create an OpenAI account → https://platform.openai.com/signup
  2. Once logged in, go to "API Keys" in the left menu
  3. Click "Create new secret key"
  4. Copy the key and paste it in the box below

  ⚠️ OpenAI requires a payment method on file, but charges are very small — typically less than $2/month for normal use.

ES:
  1. 👉 Haz clic aquí para crear una cuenta en OpenAI → https://platform.openai.com/signup
  2. Una vez que hayas iniciado sesión, ve a "API Keys" en el menú de la izquierda
  3. Haz clic en "Create new secret key"
  4. Copia la clave y pégala en el campo de abajo

  ⚠️ OpenAI requiere un método de pago registrado, pero los cargos son muy pequeños — normalmente menos de $2/mes para uso normal.

**[wizard.apikey.input.placeholder]**
EN: Paste your API key here
ES: Pega tu clave API aquí

**[wizard.apikey.security_note]**
EN: 🔒 Your key is stored only on your computer and is never shared with anyone.
ES: 🔒 Tu clave solo se guarda en tu computadora y nunca se comparte con nadie.

**[wizard.apikey.btn.verify]**
EN: Verify Key
ES: Verificar clave

**[wizard.apikey.btn.later]**
EN: I'll do this later
ES: Lo haré después

**[wizard.apikey.verify.success]**
EN: ✅ Key verified! You're good to go.
ES: ✅ ¡Clave verificada! Todo listo.

**[wizard.apikey.verify.fail]**
EN: ❌ That key didn't work. Double-check that you copied the full key with no extra spaces.
ES: ❌ Esa clave no funcionó. Verifica que copiaste la clave completa sin espacios adicionales.

**[wizard.apikey.verify.fail.btn]**
EN: Try Again
ES: Intentar de nuevo

**[wizard.apikey.skip.warning]**
EN: ⚠️ You won't be able to use cloud transcription until you add a key. You can add it anytime in Settings → Backend.
ES: ⚠️ No podrás usar la transcripción en la nube hasta que agregues una clave. Puedes hacerlo cuando quieras en Configuración → Backend.

**[wizard.apikey.skip.warning.btn.ok]**
EN: That's fine
ES: Está bien

**[wizard.apikey.skip.warning.btn.addnow]**
EN: Add Key Now
ES: Agregar clave ahora

---

### WIZARD — Screen 6: Microphone

**[wizard.mic.title]**
EN: Which microphone should Presto use?
ES: ¿Qué micrófono debe usar Presto?

**[wizard.mic.auto_label]**
EN: 🎙️ {device_name} — Auto-selected ✅ (Recommended)
ES: 🎙️ {device_name} — Selección automática ✅ (Recomendado)

**[wizard.mic.tip]**
EN: Not sure which to pick? Leave it on the auto-selected option. You can change this anytime in Settings → Audio.
ES: ¿No sabes cuál elegir? Deja la opción seleccionada automáticamente. Puedes cambiarlo en Configuración → Audio.

**[wizard.mic.btn.test]**
EN: Test Microphone (3 second recording)
ES: Probar micrófono (grabación de 3 segundos)

**[wizard.mic.test.recording]**
EN: 🔴 Recording... speak now
ES: 🔴 Grabando... habla ahora

**[wizard.mic.test.playing]**
EN: 🔊 Playing back...
ES: 🔊 Reproduciendo...

**[wizard.mic.test.done]**
EN: Did you hear yourself? If yes, you're all set!
ES: ¿Te escuchaste? Si es así, ¡todo está listo!

---

### WIZARD — Screen 7: Hotkey

**[wizard.hotkey.title]**
EN: Your activation shortcut
ES: Tu atajo de activación

**[wizard.hotkey.body]**
EN: Press this combination to start and stop recording:
ES: Presiona esta combinación para iniciar y detener la grabación:

**[wizard.hotkey.current]**
EN: Ctrl + Alt + Space
ES: Ctrl + Alt + Espacio

**[wizard.hotkey.btn.change]**
EN: Change Shortcut
ES: Cambiar atajo

**[wizard.hotkey.change.prompt]**
EN: Press your desired key combination now...
ES: Presiona ahora la combinación de teclas que deseas...

**[wizard.hotkey.change.conflict]**
EN: ⚠️ That combination may conflict with {app_name}. Are you sure you want to use it?
ES: ⚠️ Esa combinación puede entrar en conflicto con {app_name}. ¿Seguro que quieres usarla?

**[wizard.hotkey.tip]**
EN: 💡 You can change this anytime in Settings → General.
ES: 💡 Puedes cambiarlo en cualquier momento en Configuración → General.

---

### WIZARD — Screen 8: Auto-Start

**[wizard.autostart.title]**
EN: Start Presto automatically when your computer turns on?
ES: ¿Iniciar Presto automáticamente cuando enciendas tu computadora?

**[wizard.autostart.checkbox]**
EN: ☑️ Yes, start Presto at login (Recommended)
ES: ☑️ Sí, iniciar Presto al iniciar sesión (Recomendado)

**[wizard.autostart.explanation]**
EN: ✅ Recommended — Presto runs silently in the background and is always ready when you need it. You won't even notice it's there until you press your shortcut.
ES: ✅ Recomendado — Presto se ejecuta silenciosamente en segundo plano y siempre está listo cuando lo necesitas. Ni siquiera notarás que está ahí hasta que presiones tu atajo.

**[wizard.autostart.warning]** (shown when user unchecks)
EN: ⚠️ Heads up — If auto-start is off, you'll need to manually open Presto each time you restart your computer before the shortcut will work. You can re-enable this anytime in Settings → General.
ES: ⚠️ Atención — Si el inicio automático está desactivado, tendrás que abrir Presto manualmente cada vez que reinicies tu computadora antes de que funcione el atajo. Puedes reactivarlo en cualquier momento en Configuración → General.

---

### WIZARD — Screen 9: GPU Selection (shown only if GPU detected)

**[wizard.gpu.title]**
EN: We found a graphics card on your computer
ES: Encontramos una tarjeta gráfica en tu computadora

**[wizard.gpu.body]**
EN: Presto can use your graphics card (GPU) to transcribe much faster than using just the processor (CPU). We've automatically selected your most powerful one.
ES: Presto puede usar tu tarjeta gráfica (GPU) para transcribir mucho más rápido que usando solo el procesador (CPU). Seleccionamos automáticamente la más potente.

**[wizard.gpu.auto]**
EN: 🟢 Auto — {gpu_name} ({vram} GB VRAM) — Recommended
ES: 🟢 Auto — {gpu_name} ({vram} GB VRAM) — Recomendado

**[wizard.gpu.cpu_option]**
EN: Use CPU only (slower, but frees up your graphics card for other tasks)
ES: Usar solo CPU (más lento, pero libera tu tarjeta gráfica para otras tareas)

**[wizard.gpu.tip]**
EN: 💡 You can change this anytime in Settings → GPU.
ES: 💡 Puedes cambiarlo en cualquier momento en Configuración → GPU.

---

### WIZARD — Screen 10: All Set!

**[wizard.done.title]**
EN: 🎉 Presto is ready!
ES: 🎉 ¡Presto está listo!

**[wizard.done.body]**
EN: Here's a quick reminder of how it works:

  • Press {hotkey} → Presto starts listening (you'll hear a beep)
  • Speak naturally
  • Press {hotkey} again → your words are typed instantly (you'll hear a second beep)

Presto is now running in your system tray. Look for the 🎙️ icon near your clock.

You can right-click the tray icon anytime to change settings, switch models, or view recent transcriptions.

ES: Un recordatorio rápido de cómo funciona:

  • Presiona {hotkey} → Presto empieza a escuchar (escucharás un pitido)
  • Habla con naturalidad
  • Vuelve a presionar {hotkey} → tus palabras se escriben al instante (escucharás otro pitido)

Presto ahora se está ejecutando en la bandeja del sistema. Busca el ícono 🎙️ cerca de tu reloj.

Puedes hacer clic derecho en el ícono de la bandeja en cualquier momento para cambiar la configuración, cambiar de modelo o ver transcripciones recientes.

**[wizard.done.btn]**
EN: Start Using Presto
ES: Empezar a usar Presto

---

### SYSTEM TRAY

**[tray.tooltip.idle]**
EN: Presto — Ready ({hotkey} to record)
ES: Presto — Listo ({hotkey} para grabar)

**[tray.tooltip.recording]**
EN: Presto — Listening... (press {hotkey} to stop)
ES: Presto — Escuchando... (presiona {hotkey} para detener)

**[tray.tooltip.transcribing]**
EN: Presto — Transcribing...
ES: Presto — Transcribiendo...

**[tray.menu.recording_active]**
EN: 🔴 Listening... (press {hotkey} to stop)
ES: 🔴 Escuchando... (presiona {hotkey} para detener)

**[tray.menu.model_label]**
EN: Model: {model_name}
ES: Modelo: {model_name}

**[tray.menu.recent_transcriptions]**
EN: Recent Transcriptions
ES: Transcripciones recientes

**[tray.menu.view_all]**
EN: View All Transcriptions...
ES: Ver todas las transcripciones...

**[tray.menu.settings]**
EN: ⚙️ Settings...
ES: ⚙️ Configuración...

**[tray.menu.quit]**
EN: ❌ Quit Presto
ES: ❌ Salir de Presto

---

### NOTIFICATIONS

**[notif.transcribed]**
EN: 🎙️ Presto — Transcription pasted
ES: 🎙️ Presto — Transcripción pegada

**[notif.no_api_key]**
EN: ⚠️ No API key set. Open Settings to add one, or switch to On My Computer mode.
ES: ⚠️ No hay clave API configurada. Abre Configuración para agregar una, o cambia al modo En mi computadora.

**[notif.no_internet]**
EN: ⚠️ Can't reach {provider}. Check your internet connection. Presto fell back to local mode for this transcription.
ES: ⚠️ No se puede conectar con {provider}. Verifica tu conexión a internet. Presto usó el modo local para esta transcripción.

**[notif.model_loading]**
EN: ⏳ Presto is loading your model for the first time. This may take up to 30 seconds. You'll hear a beep when it's ready.
ES: ⏳ Presto está cargando tu modelo por primera vez. Esto puede tardar hasta 30 segundos. Escucharás un pitido cuando esté listo.

**[notif.transcription_failed]**
EN: ❌ Something went wrong. Presto couldn't transcribe your audio. Try again, or switch models in Settings.
ES: ❌ Algo salió mal. Presto no pudo transcribir tu audio. Vuelve a intentarlo o cambia de modelo en Configuración.

**[notif.api_key_invalid]**
EN: ⚠️ Your API key didn't work. Check Settings → Backend.
ES: ⚠️ Tu clave API no funcionó. Revisa Configuración → Backend.

**[notif.gpu_fallback]**
EN: ⚠️ GPU memory full. Presto switched to a smaller model automatically.
ES: ⚠️ Memoria de GPU llena. Presto cambió automáticamente a un modelo más pequeño.

**[notif.no_mic]**
EN: ⚠️ No microphone found. Check Settings → Audio.
ES: ⚠️ No se encontró micrófono. Revisa Configuración → Audio.

---

### SETTINGS WINDOW

**[settings.title]**
EN: Presto Settings
ES: Configuración de Presto

**[settings.tab.general]**
EN: General
ES: General

**[settings.tab.transcription]**
EN: Transcription
ES: Transcripción

**[settings.tab.backend]**
EN: Backend
ES: Backend

**[settings.tab.audio]**
EN: Audio
ES: Audio

**[settings.tab.history]**
EN: History
ES: Historial

**[settings.tab.gpu]**
EN: GPU
ES: GPU

**[settings.tab.advanced]**
EN: Advanced
ES: Avanzado

**--- General Tab ---**

**[settings.general.hotkey.label]**
EN: Activation Shortcut
ES: Atajo de activación

**[settings.general.hotkey.current]**
EN: Current shortcut: {hotkey}
ES: Atajo actual: {hotkey}

**[settings.general.hotkey.btn.change]**
EN: Change
ES: Cambiar

**[settings.general.hotkey.change.prompt]**
EN: Press your desired key combination...
ES: Presiona la combinación de teclas que deseas...

**[settings.general.autostart.label]**
EN: Start Presto at login
ES: Iniciar Presto al iniciar sesión

**[settings.general.autostart.warning]**
EN: ⚠️ Without auto-start, Presto won't be available until you open it manually after each restart.
ES: ⚠️ Sin inicio automático, Presto no estará disponible hasta que lo abras manualmente después de cada reinicio.

**[settings.general.language.label]**
EN: App Language
ES: Idioma de la aplicación

**[settings.general.language.restart_note]**
EN: Restart Presto to apply language changes.
ES: Reinicia Presto para aplicar los cambios de idioma.

**--- Transcription Tab ---**

**[settings.transcription.punctuation.label]**
EN: Add punctuation automatically
ES: Agregar puntuación automáticamente

**[settings.transcription.trailing_space.label]**
EN: Add a space after each transcription
ES: Agregar un espacio después de cada transcripción

**[settings.transcription.formatting.label]**
EN: Text formatting
ES: Formato de texto

**[settings.transcription.formatting.plain]**
EN: Plain text
ES: Texto sin formato

**[settings.transcription.formatting.punctuated]**
EN: Punctuated (recommended)
ES: Con puntuación (recomendado)

**[settings.transcription.formatting.smart]**
EN: Smart — capitalize sentences and add line breaks
ES: Inteligente — capitaliza frases y agrega saltos de línea

**[settings.transcription.language.label]**
EN: Transcription language
ES: Idioma de transcripción

**[settings.transcription.language.auto]**
EN: Auto-detect
ES: Detectar automáticamente

**--- Backend Tab ---**

**[settings.backend.active_model.label]**
EN: Active model
ES: Modelo activo

**[settings.backend.apikeys.title]**
EN: API Keys
ES: Claves API

**[settings.backend.apikeys.deepgram.label]**
EN: Deepgram (Fast Cloud)
ES: Deepgram (Nube Rápida)

**[settings.backend.apikeys.openai.label]**
EN: OpenAI (Accurate Cloud)
ES: OpenAI (Nube Precisa)

**[settings.backend.apikeys.btn.verify]**
EN: Verify
ES: Verificar

**[settings.backend.apikeys.status.valid]**
EN: ✅ Valid
ES: ✅ Válida

**[settings.backend.apikeys.status.invalid]**
EN: ❌ Invalid
ES: ❌ Inválida

**[settings.backend.apikeys.status.unchecked]**
EN: — Not verified
ES: — No verificada

**[settings.backend.apikeys.howto.btn]**
EN: 🔑 How do I get an API key?
ES: 🔑 ¿Cómo consigo una clave API?

**--- Audio Tab ---**

**[settings.audio.mic.label]**
EN: Microphone
ES: Micrófono

**[settings.audio.mic.btn.test]**
EN: Test
ES: Probar

**[settings.audio.beep_start.label]**
EN: Play sound when recording starts
ES: Reproducir sonido al iniciar grabación

**[settings.audio.beep_stop.label]**
EN: Play sound when recording stops
ES: Reproducir sonido al detener grabación

**--- History Tab ---**

**[settings.history.enable.label]**
EN: Save transcription history
ES: Guardar historial de transcripciones

**[settings.history.retention.label]**
EN: Auto-delete after
ES: Eliminar automáticamente después de

**[settings.history.retention.days]**
EN: {n} days
ES: {n} días

**[settings.history.btn.view]**
EN: View Full History
ES: Ver historial completo

**[settings.history.btn.clear]**
EN: Clear All History
ES: Borrar todo el historial

**[settings.history.clear.confirm]**
EN: Are you sure? This cannot be undone.
ES: ¿Estás seguro? Esto no se puede deshacer.

**[settings.history.clear.btn.yes]**
EN: Yes, Delete
ES: Sí, eliminar

**[settings.history.clear.btn.cancel]**
EN: Cancel
ES: Cancelar

**--- GPU Tab (shown only if GPU detected) ---**

**[settings.gpu.title]**
EN: Graphics Card (GPU)
ES: Tarjeta gráfica (GPU)

**[settings.gpu.auto]**
EN: 🟢 Auto — {gpu_name} ({vram} GB VRAM) — Recommended
ES: 🟢 Auto — {gpu_name} ({vram} GB VRAM) — Recomendado

**[settings.gpu.cpu_only]**
EN: CPU only (no GPU)
ES: Solo CPU (sin GPU)

**[settings.gpu.tip]**
EN: Presto automatically picks your most powerful GPU. Only change this if you have a specific reason to.
ES: Presto selecciona automáticamente tu GPU más potente. Solo cambia esto si tienes una razón específica.

**[settings.gpu.reload_warning]**
EN: ⚠️ Changing the GPU requires reloading the model. Your next transcription may be slower.
ES: ⚠️ Cambiar la GPU requiere recargar el modelo. Tu próxima transcripción puede ser más lenta.

**--- Advanced Tab ---**

**[settings.advanced.whisper_prompt.label]**
EN: Vocabulary hint (Whisper context prompt)
ES: Sugerencia de vocabulario (contexto para Whisper)

**[settings.advanced.whisper_prompt.placeholder]**
EN: Example: Python, NumPy, asynchronous, API, constructor
ES: Ejemplo: Python, NumPy, asíncrono, API, constructor

**[settings.advanced.whisper_prompt.tip]**
EN: Hint Presto toward specific words or technical terms it should expect. Helps with unusual vocabulary.
ES: Ayuda a Presto a reconocer palabras específicas o términos técnicos que esperas usar. Útil para vocabulario inusual.

**[settings.advanced.display_server.label]**
EN: Display server (Linux only)
ES: Servidor de pantalla (solo Linux)

**[settings.advanced.display_server.auto]**
EN: Auto-detect
ES: Detección automática

**[settings.advanced.log.label]**
EN: Log file
ES: Archivo de registro

**[settings.advanced.log.btn.open]**
EN: Open Log File
ES: Abrir archivo de registro

**[settings.advanced.log.level.label]**
EN: Log level
ES: Nivel de registro

**[settings.advanced.wizard.btn]**
EN: 🔄 Re-run Setup Wizard
ES: 🔄 Volver a ejecutar el asistente de configuración

**[settings.btn.save]**
EN: Save
ES: Guardar

**[settings.btn.cancel]**
EN: Cancel
ES: Cancelar

**[settings.btn.uninstall]**
EN: Uninstall Presto...
ES: Desinstalar Presto...

---

### HISTORY WINDOW

**[history.title]**
EN: Presto — Transcription History
ES: Presto — Historial de transcripciones

**[history.search.placeholder]**
EN: 🔍 Search transcriptions...
ES: 🔍 Buscar transcripciones...

**[history.section.today]**
EN: Today
ES: Hoy

**[history.section.yesterday]**
EN: Yesterday
ES: Ayer

**[history.empty]**
EN: No transcriptions yet. Start speaking with {hotkey}!
ES: Aún no hay transcripciones. ¡Empieza a hablar con {hotkey}!

**[history.btn.clear]**
EN: Clear All History
ES: Borrar todo el historial

**[history.btn.close]**
EN: Close
ES: Cerrar

---

### UNINSTALLER

**[uninstall.title]**
EN: Uninstall Presto
ES: Desinstalar Presto

**[uninstall.body]**
EN: Are you sure you want to uninstall Presto?

We're sorry to see you go. 😢

What would you like to delete?

ES: ¿Seguro que quieres desinstalar Presto?

Lamentamos verte partir. 😢

¿Qué deseas eliminar?

**[uninstall.option.config]**
EN: ☑️ Delete my settings and configuration
ES: ☑️ Eliminar mi configuración

**[uninstall.option.history]**
EN: ☑️ Delete my transcription history
ES: ☑️ Eliminar mi historial de transcripciones

**[uninstall.option.models]**
EN: ☐ Delete downloaded AI models ({size} will be freed)
ES: ☐ Eliminar modelos de IA descargados (se liberarán {size})

**[uninstall.warning]**
EN: ⚠️ Deleted data cannot be recovered.
ES: ⚠️ Los datos eliminados no se pueden recuperar.

**[uninstall.btn.confirm]**
EN: Uninstall Presto
ES: Desinstalar Presto

**[uninstall.btn.cancel]**
EN: Cancel
ES: Cancelar

**[uninstall.done.title]**
EN: ✅ Presto has been uninstalled.
ES: ✅ Presto ha sido desinstalado.

**[uninstall.done.models_kept]**
EN: Your downloaded models were kept at:
{models_path}
(Delete this folder manually if you want to free up disk space.)
ES: Tus modelos descargados se conservaron en:
{models_path}
(Elimina esta carpeta manualmente si quieres liberar espacio en disco.)

**[uninstall.done.thanks]**
EN: Thank you for using Presto. 👋
ES: Gracias por usar Presto. 👋

**[uninstall.done.btn.close]**
EN: Close
ES: Cerrar

---

### GENERAL ERROR DIALOGS

**[error.generic.title]**
EN: Something went wrong
ES: Algo salió mal

**[error.generic.body]**
EN: Presto encountered an unexpected error. The details have been saved to the log file.
ES: Presto encontró un error inesperado. Los detalles se guardaron en el archivo de registro.

**[error.generic.btn.open_log]**
EN: Open Log File
ES: Abrir archivo de registro

**[error.generic.btn.close]**
EN: Close
ES: Cerrar

**[error.no_mic.title]**
EN: No microphone found
ES: No se encontró micrófono

**[error.no_mic.body]**
EN: Presto couldn't find a microphone. Please connect one and check Settings → Audio.
ES: Presto no encontró un micrófono. Conecta uno y revisa Configuración → Audio.

**[error.xdotool_missing.title]**
EN: Missing tool: xdotool
ES: Herramienta faltante: xdotool

**[error.xdotool_missing.body]**
EN: Presto needs xdotool to type text on your system. Install it with:

  sudo apt install xdotool

Then restart Presto.
ES: Presto necesita xdotool para escribir texto en tu sistema. Instálalo con:

  sudo apt install xdotool

Luego reinicia Presto.

---

## 20. RECOMMENDED BUILD ORDER

1. `recorder.py` + `paste.py` — get audio in, text out, test manually
2. `backends/local.py` — working local transcription, GPU/CPU detection
3. `hotkey.py` — toggle recording with Ctrl+Alt+Space
4. `tray.py` — basic tray icon with quit, color change on recording
5. `beep.py` — start/stop audio feedback
6. `history.py` — SQLite logging
7. `i18n.py` + `strings/en.json` + `strings/es.json` — wire up all text
8. `wizard.py` — first-run setup wizard
9. `settings_window.py` + `history_window.py`
10. `vad.py` — wire in silence detection for snappy local transcription
11. `backends/deepgram.py` + `backends/openai.py`
12. `logger.py` — error logging + rotation
13. Full error handling pass (every try/catch, every notification)
14. PyInstaller build scripts + GitHub Actions
15. README, CONTRIBUTING.md, config.example.json

---

## 21. README CHECKLIST

- [ ] One-paragraph description of what Presto does
- [ ] Download links (GitHub Releases)
- [ ] Screenshot of tray icon + model selection
- [ ] First-run walkthrough
- [ ] Supported backends + pricing table
- [ ] Hotkey instructions
- [ ] How to switch models / add API keys
- [ ] How to build from source
- [ ] License summary (PolyForm Noncommercial — free, non-commercial)
- [ ] How to report bugs (GitHub Issues)

---

## 22. KNOWN LIMITATIONS (document in README)

- Local streaming not supported (accuracy degrades without full audio context)
- Wayland requires `wtype` installed separately
- Large-v3 model is ~3.1 GB (download once, stored locally)
- PyInstaller .exe may trigger antivirus false positive on Windows (known issue — workaround: whitelist the app)
- On CPU without GPU, Accurate Mode and Best Mode are too slow for practical use
- API accuracy benchmarks change frequently — Accurate Cloud provider may be updated in future versions

---

*Blueprint version 2.0 — complete, production-ready*
*All UI strings bilingual (EN/ES) — implement via i18n key-value system*
