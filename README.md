# Inline Image Paste (`inline-image-paste`)

An **Antigravity CLI (`agy`)** plugin + Linux X11 clipboard helper that lets you paste images **inline inside text** using `Ctrl + Alt + V` — similar to Claude Code's inline `[Image #1]` workflow:

```text
> Hello [@/home/<user>/.gemini/antigravity-cli/cache/inline-images/<session>/001.png] world [@/home/<user>/.gemini/antigravity-cli/cache/inline-images/<session>/002.jpg]
```

Each `agy` terminal window/tab/session gets its own isolated cache directory and numbers images sequentially starting from **`001`** (`001.<ext>`, `002.<ext>`, ...).

> **Platform Support:** Linux **X11** desktops (tested on Linux Mint Cinnamon). Wayland sessions are not supported by `xclip`/`xdotool`.

---

## Features

- **Inline `text [@/path] text [@/path]` ordering:** Paste multiple screenshots or images right at your cursor between sentences.
- **Per-session `001` numbering:** Every `agy` session/tab/window starts fresh at `001.<ext>`, `002.<ext>`, `003.<ext>`.
- **Multi-format support:** Works with raw clipboard images (screenshots, browser "Copy Image") and copied image files (`text/uri-list` from Nemo/Files) across `png`, `jpg`, `jpeg`, `pjp`, `pjpeg`, `gif`, `webp`, `bmp`, `tif`, `tiff`, and `svg`.
- **Automatic cleanup:** Cached images older than **24 hours** are automatically pruned so your disk does not fill up.
- **Safe shortcut registration:** Preserves all existing Cinnamon custom keybindings (such as Flameshot `Print`) and updates idempotently.

---

## How It Works

Antigravity plugins cannot intercept live terminal keystrokes inside `agy`'s TUI input bar. To provide an inline paste experience, this plugin pairs an **X11 global shortcut** with **Antigravity lifecycle hooks & rules**:

```mermaid
flowchart TD
    A["1. Start agy session"] --> B["SessionStart hook records conversationId"]
    C["2. Copy image to clipboard"] --> D["Press Ctrl + Alt + V"]
    D --> E["agy-paste-image.sh detects active window/tab session key"]
    E --> F["clipboard_to_file.py reads MIME or file URI via xclip"]
    F --> G{"Needs conversion?"}
    G -- "png / jpg / jpeg / gif / webp" --> H["Save as .../&lt;session-key&gt;/001.&lt;ext&gt;"]
    G -- "pjp / bmp / tif / tiff / svg" --> I["Normalize via ImageMagick convert to .jpg/.png"]
    I --> H
    H --> J["xdotool types [@/abs/path/to/001.&lt;ext&gt;] at cursor"]
    J --> K["3. Submit prompt in agy"]
    K --> L["PreInvocation hook extracts [@/path/...] tokens in order"]
    L --> M["rules/AGENTS.md + systemMessage instruct agy to call read_file"]
```

1. **Session tracking (`SessionStart`):** When a new `agy` session begins, [hooks/session_start.py](hooks/session_start.py) saves the `conversationId` to `.active_session.json`.
2. **Inline paste (`Ctrl + Alt + V`):**
   - Cinnamon triggers `~/.local/bin/agy-paste-image` ([scripts/agy-paste-image.sh](scripts/agy-paste-image.sh)).
   - It computes a `<session-key>` from the active X11 window ID + window title (falling back to `conversationId` for default-titled sessions).
   - [scripts/clipboard_to_file.py](scripts/clipboard_to_file.py) reads the clipboard via `xclip` (prioritizing lossless formats first), normalizes exotic formats via `convert`, prunes cache files >24h old, saves `~/.gemini/antigravity-cli/cache/inline-images/<session-key>/001.<ext>`, and prints `[@/abs/path/to/001.<ext>]`.
   - `xdotool type --clearmodifiers --delay 2 --file -` types the token + trailing space right at your terminal cursor.
3. **Deterministic image reading (`PreInvocation` + `AGENTS.md`):**
   - On turn start (`invocationNum == 0`), [hooks/pre_invocation_images.py](hooks/pre_invocation_images.py) parses every `[@/abs/path/to/image.<ext>]` token in left-to-right order, checks whether each file exists, deduplicates repeated references, and injects a `systemMessage` telling `agy` which paths to inspect with `read_file` (and never to call `read_file` on missing paths).

---

## 1. Prerequisites & System Check

Check which required tools are already installed on your machine:

```bash
which xdotool xclip python3 convert ffmpeg notify-send
```

| Tool | Required? | Purpose |
| :--- | :--- | :--- |
| `xdotool` | **Yes** | Types the `[@/path/...]` token at your cursor and reads active window/tab title |
| `xclip` | **Yes** | Reads image MIME data or copied file URIs from the X11 clipboard |
| `python3` | **Yes** | Runs the clipboard extractor and `agy` lifecycle hooks |
| `convert` (ImageMagick) | **Yes** | Normalizes `.pjp`/`.pjpeg`, `.bmp`, `.tif`/`.tiff`, and `.svg` into `.jpg`/`.png` |
| `notify-send` | Optional | Displays desktop notifications when clipboard has no image or a tool is missing |
| `ffmpeg` | Optional | General media toolkit checked during system verification |

Install missing packages on Linux Mint / Ubuntu:

```bash
sudo apt update
sudo apt install -y xdotool xclip imagemagick ffmpeg libnotify-bin
```

---

## 2. Install the Plugin

Install directly from GitHub using `agy`:

```bash
agy plugin install https://github.com/<your-username>/<repo-name>
```

Verify the plugin is installed, enabled, and valid:

```bash
agy plugin list
agy plugin validate ~/.gemini/config/plugins/inline-image-paste --strict
```

---

## 3. Set Up Shortcut (`Ctrl + Alt + V`)

1. Ensure executable permissions and run the shortcut installer:

```bash
chmod +x ~/.gemini/config/plugins/inline-image-paste/scripts/*.sh \
         ~/.gemini/config/plugins/inline-image-paste/scripts/*.py \
         ~/.gemini/config/plugins/inline-image-paste/hooks/*.py

~/.gemini/config/plugins/inline-image-paste/scripts/install-shortcut.sh
```

What this does:
- Creates `~/.local/bin/agy-paste-image` symlinked to `scripts/agy-paste-image.sh`.
- On **Linux Mint / Cinnamon**, registers `Ctrl + Alt + V` (`<Primary><Alt>v`) in the next free `customN` slot without touching existing custom shortcuts (safe to re-run).
- On **Ubuntu GNOME / XFCE / other X11 desktops**, open your desktop **Keyboard Shortcuts** settings and bind **`Ctrl + Alt + V`** to `/home/<your-user>/.local/bin/agy-paste-image` (use the full path, not `~`).
- Ensure `~/.local/bin` is in your `$PATH` (default on Ubuntu/Linux Mint).

2. **Restart `agy`** so it loads the plugin (`1 rule, 1 hook`).

---

## 4. Usage

1. Copy any image:
   - Screenshot tool (e.g., Flameshot `Print` → **Copy** / `Ctrl + C`)
   - Browser (**Right-click → Copy Image**)
   - File manager (copy a `.png`, `.jpg`, `.gif`, `.pjp`, `.webp`, etc. file in Nemo/Files)
2. Type text in your `agy` terminal prompt, then press **`Ctrl + Alt + V`**.
3. Your prompt becomes:
   ```text
   > Check this error [@/home/<user>/.gemini/antigravity-cli/cache/inline-images/<session-key>/001.png] 
   ```
4. Keep typing and press **`Ctrl + Alt + V`** again to insert `002.<ext>`, `003.<ext>`, etc.
5. Press `Enter` to send—`agy` automatically reads each verified image via `read_file` in exact inline order.

> **Note about `agy`'s `@`-mention popup:** Typing `@` after `[` can open `agy`'s `@` path autocomplete dropdown while `xdotool` types. If the dropdown stays open after the trailing `] `, press `Esc` once to close the dropdown before pressing `Enter` to submit.

---

## 5. Supported Image Formats

| Source | Input Format / MIME | Output Format |
| :--- | :--- | :--- |
| Clipboard / File URI | `png` (`image/png`, `image/x-png`) | Saved directly as `.png` |
| Clipboard / File URI | `jpg`, `jpeg` (`image/jpeg`, `image/jpg`) | Saved directly as `.jpg` |
| Clipboard / File URI | `gif` (`image/gif`) | Saved directly as `.gif` |
| Clipboard / File URI | `webp` (`image/webp`) | Saved directly as `.webp` |
| Clipboard / File URI | `pjp`, `pjpeg` (`image/pjpeg`) | Normalized via `convert` → `.jpg` |
| Clipboard / File URI | `bmp` (`image/bmp`, `image/x-bmp`, `image/x-ms-bmp`) | Normalized via `convert` → `.png` |
| Clipboard / File URI | `tif`, `tiff` (`image/tiff`) | First frame `[0]` converted via `convert` → `.png` |
| Clipboard / File URI | `svg` (`image/svg+xml`) | Rasterized via `convert -background none` → `.png` |

---

## 6. Repository Structure

```text
inline-image-paste/
├── .gitignore
├── plugin.json                      # Antigravity plugin manifest
├── hooks.json                       # Registers SessionStart & PreInvocation hooks
├── README.md
├── hooks/
│   ├── session_start.py             # Tracks conversationId per new session
│   └── pre_invocation_images.py     # Resolves [@/path/...] tokens before model call
├── rules/
│   └── AGENTS.md                    # Agent rules for reading inline image tokens
├── scripts/
│   ├── clipboard_to_file.py         # X11 clipboard extractor, converter & 001 counter
│   ├── agy-paste-image.sh           # Shortcut entrypoint (session key + xdotool type)
│   └── install-shortcut.sh          # Symlink & Cinnamon Ctrl+Alt+V installer
└── tests/
    ├── test_manifest.py
    ├── test_clipboard_to_file.py
    ├── test_hooks.py
    ├── test_x11_scripts.py
    └── test_integration.py
```

---

## 7. Cache Retention & Environment Variables

- **Cache directory:** `~/.gemini/antigravity-cli/cache/inline-images/<session-key>/`
- **Automatic deletion:** Images older than **24 hours** are deleted automatically whenever a new image is pasted (to prevent disk bloat, unlike Claude Code which embeds temporary screenshots inside conversation `.jsonl` transcripts).
- **Optional overrides:**
  - `AGY_PASTE_DELAY_SEC` (default `0.2`): Delay in seconds before `xdotool` types after `Ctrl + Alt + V` is pressed.
  - `AGY_SESSION_KEY`: Force a custom session folder name instead of auto-detecting from the active window/tab.
  - `--max-age-hours` (CLI flag on `clipboard_to_file.py`, default `24`): Adjust retention hours in `scripts/agy-paste-image.sh` (e.g. `168` for 7 days).

---

## 8. Running Tests, Updating & Uninstall

### Run the Test Suite
```bash
python3 -m unittest discover -s ~/.gemini/config/plugins/inline-image-paste/tests -v
```

### Update the Plugin
Re-run install from the repository and re-apply script permissions if needed:
```bash
agy plugin install https://github.com/<your-username>/<repo-name>
chmod +x ~/.gemini/config/plugins/inline-image-paste/scripts/*.sh \
         ~/.gemini/config/plugins/inline-image-paste/scripts/*.py \
         ~/.gemini/config/plugins/inline-image-paste/hooks/*.py
```

### Uninstall
```bash
agy plugin uninstall inline-image-paste
rm -f ~/.local/bin/agy-paste-image
rm -rf ~/.gemini/antigravity-cli/cache/inline-images
```
*(To also remove the Cinnamon shortcut, open **System Settings → Keyboard → Shortcuts → Custom Shortcuts** and delete `agy-inline-image-paste`.)*

---

## 9. Troubleshooting

- **`Missing 'xdotool'` error:** Install it with `sudo apt install -y xdotool`.
- **`No supported image found in clipboard`:** Ensure your clipboard holds an image or copied image file (not plain text). If using Flameshot on X11, ensure `useJpgForClipboard=false` and `useX11LegacyScreenshot=true` in Flameshot's config (`~/.var/app/org.flameshot.Flameshot/config/flameshot/flameshot.ini` for Flatpak, or `~/.config/flameshot/flameshot.ini` for native).
- **Typing drops characters or triggers shortcuts:** Increase `AGY_PASTE_DELAY_SEC` (e.g. `0.35`) if modifier keys are held longer when pressing `Ctrl + Alt + V`.
- **`agy` didn't load the plugin:** Restart `agy` and verify `agy plugin list` displays `inline-image-paste (enabled, 1.0.0)`.

---

## 10. Credits

- **Developed by:** Dipak Prajapati
- **Company:** Logicrays Technologies Pvt. Ltd.
