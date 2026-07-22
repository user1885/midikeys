# MidiKeys

Desktop Windows app that maps input from a MIDI device (keyboard, controller, or pedals) to regular keyboard key presses.

## Features

- Select a MIDI input from the list and connect or disconnect at runtime.
- **Profiles**: multiple mapping sets that can be switched in the window, from the tray icon menu, or with `Ctrl+Tab`.
- **Themes**: dark, light, and pink through the **View** menu or `Ctrl+1...3`.
- Mappings for **note**, **controller (CC)**, **Program Change**, and **pitch wheel** events.
- MIDI channel filter (specific channel or any channel) and velocity threshold.
- Two modes: **Hold** (the key stays down while the note is held) and **Tap** (short key press).
- Key combinations such as `ctrl + shift + a` and `alt + f4`.
- MIDI learn: click **Learn from MIDI**, play a note, and the fields fill themselves.
- Key recording: click **Record** and press the required key or combination on the keyboard.
- **Panic** button (and **F12** in the app window) releases all held keys.
- **Background mode**: closing the window hides the app in the notification area and translation keeps running.
- Incoming MIDI message monitor in the log.
- Media keys: `playpause`, `nexttrack`, `prevtrack`, `volumeup`, `volumedown`, `volumemute`, `stopmedia`.
- Settings are saved to `%APPDATA%\midikeys\config.json`; JSON import and export are available.

Key presses are sent through `SendInput` as **scan codes**, so they work not only in regular apps but also in games that use DirectInput or Raw Input.

## Install And Run

```powershell
# Dependencies are already installed in the project's .venv; reinstall if needed:
.venv\Scripts\python.exe -m pip install PyQt6 mido python-rtmidi

.venv\Scripts\python.exe main.py
```

The UI uses PyQt6 with the Fusion style.

To run without a console window, use `.venv\Scripts\pythonw.exe main.py`.

## Usage

1. Connect a MIDI device, click **Refresh**, select it, and click **Connect**.
2. Click **Add**, then in the dialog click **Learn from MIDI** and play the required note.
3. Click **Record** and press a key or combination on the keyboard. Recording ends when all keys are released.
4. Choose the mode (Hold or Tap) and save.
5. Click **Enable translation**. Key presses are sent to the active window, so switch to the target game or app and play.

Useful notes:

- If the target app runs as administrator, MidiKeys must also run as administrator; otherwise Windows blocks input through UIPI.
- Translation state is saved. If you quit while enabled, the next launch connects to the same device and enables translation.
- MIDI learn works even when translation is disabled, which makes setup easier.

## Structure

| File | Purpose |
| --- | --- |
| `main.py` | entry point |
| `midikeys/gui.py` | window, mapping dialog, tray icon, single instance (PyQt6) |
| `midikeys/icon.py` | app and tray icon drawn in code |
| `midikeys/theme.py` | theme palettes: dark, light, pink |
| `midikeys/engine.py` | MIDI receiving and mapping application |
| `midikeys/keysend.py` | keyboard emulation through `SendInput` |
| `midikeys/keynames.py` | key-name and virtual-key-code tables |
| `midikeys/config.py` | mapping model and settings persistence |
| `build.ps1` | exe build script (PyInstaller) |
| `midikeys.spec` | build specification |
| `tools/make_ico.py` | .ico generation for the exe |

## Themes

The **View** menu offers **Dark** (`Ctrl+1`, default), **Light** (`Ctrl+2`), and **Pink** (`Ctrl+3`). The theme applies immediately and is stored in the config as `"theme": "dark" | "light" | "pink"`.

Palettes are defined explicitly in `midikeys/theme.py`, so the window looks the same regardless of the Windows dark-mode setting. To add a custom theme, add an entry to `THEMES`; those colors are used for both Qt palette roles and the stylesheet.

## Profiles

A profile is a named set of mappings. The active profile is shown in the window title, in the dropdown above the table, and in the tray icon tooltip.

- **Switching**: use the list above the table, the **Profile** submenu in the tray icon menu, or `Ctrl+Tab`. Switching releases all held keys.
- **Create** makes an empty profile, **Copy** duplicates the current profile with all mappings, **Rename** changes the name, and **Delete** removes a profile. The last profile cannot be deleted.
- Duplicate names are disambiguated automatically: `Game` becomes `Game (2)`.
- New mappings are added only to the active profile.
- **Export** saves all profiles into one JSON file; **Import** adds profiles from a file to the existing ones and switches to the last imported profile.

On first launch, MidiKeys creates three starter profiles:

| Profile | What it does |
| --- | --- |
| **Game (WASD)** | C4-C5 -> `w a s d`, `space`, `shift`, `e`, `r` in Hold mode |
| **Media** | C4-A4 -> previous/play-pause/next track, volume down, volume up, mute toggle |
| **Presentation** | C4-F4 -> `left`, `right`, `F5`, `Esc` for slides |

Starter profiles are regular mappings: edit, delete, and add your own as needed.

## Build Exe

```powershell
.\build.ps1                  # dist\MidiKeys.exe, single file (~37 MB)
.\build.ps1 -OneDir          # dist\MidiKeys\ folder, starts faster
.\build.ps1 -Console         # dist\MidiKeys-debug.exe with console for tracebacks
.\build.ps1 -Run             # build and run immediately
```

The script installs PyInstaller into `.venv` if missing, generates `build_assets\midikeys.ico` from `tools\make_ico.py`, and builds using `midikeys.spec`.

The resulting exe is self-contained: Python, PyQt6, mido, and rtmidi are bundled. Settings are stored in the same place as source runs: `%APPDATA%\midikeys\config.json`.

Things to know:

- **Single file vs folder.** A one-file exe is convenient to distribute, but each run extracts it into a temporary folder. Cold start usually takes 2-5 seconds, and the first run after a build can take longer while antivirus scans the fresh file. `-OneDir` starts almost instantly and is better for autostart.
- **SmartScreen.** The file is unsigned, so Windows may show a warning on first launch. Choose **More info** and then **Run anyway**.
- **MIDI check in the bundled exe:** `MidiKeys.exe --devices` shows which backend loaded and which inputs are visible. In a windowed build it shows a dialog; with `-Console` it prints to the console.
- `MidiKeys.exe --minimized` starts directly in the tray.

## Background Mode

The app is designed to stay in the background while you play.

- Closing or minimizing the window hides MidiKeys in the notification area. The icon is under the `^` hidden-icons button on the right side of the taskbar; you can drag it to the visible taskbar area.
- Double-click the tray icon to show or hide the window. Right-click opens a menu with **Show window**, **Translation**, **Panic**, and **Exit**.
- Icon color shows state: green means translation is active, gray means disabled, and light gray means no device is connected. The tooltip repeats the status.
- To quit completely, use **Exit** in the tray menu or `Ctrl+Q` in the window. The close button does not quit while **Minimize to tray** is enabled.
- Launching again does not create another copy; it shows the existing instance window.

### Start Minimized

`main.py --minimized` starts directly in the tray without showing a window. For Windows autostart, put a shortcut in the Startup folder (`Win+R` -> `shell:startup`):

```text
C:\...\midikeys\dist\MidiKeys\MidiKeys.exe --minimized
C:\...\midikeys\.venv\Scripts\pythonw.exe C:\...\midikeys\main.py --minimized
```

Use `pythonw.exe` to avoid opening a console window. If the config contains `"start_minimized": true`, the flag is not needed. With `"autostart": true`, MidiKeys starts, connects to the last device, and begins working automatically.

## Window Shortcuts

| Keys | Action |
| --- | --- |
| `Ctrl+N` | new mapping |
| `Ctrl+O` / `Ctrl+S` | import / export JSON |
| `Ctrl+Shift+N` | new profile |
| `Ctrl+Tab` | next profile |
| `Ctrl+1` / `Ctrl+2` / `Ctrl+3` | theme: dark / light / pink |
| `F12` | panic: release all keys |
| `Ctrl+H` | minimize to tray |
| `Ctrl+Q` | exit |

## Limitations

- Windows only (`user32.SendInput` is used).
- Shortcuts work when the MidiKeys window is active; there is no global hotkey hook.
