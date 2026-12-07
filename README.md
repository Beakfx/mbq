# MBQ Viewer + Wedge Node for ComfyUI

Image viewer and parameter sweep tool for ComfyUI workflows.

[![MBQ Viewer showing a Flux workflow...](assets/screenshot.png)](assets/screenshot.png)

**MBQ Viewer** is a standalone desktop app that reads the prompt data embedded in
every ComfyUI PNG and displays it in a clean, colour-coded panel right alongside
the image — models, prompts, sampler params, all readable without digging into JSON.
Works on any PNG saved by ComfyUI's SaveImage node, not just MBQ Wedge outputs.
ComfyUI doesn't need to be running.

**MBQ Wedge** is a family of three companion ComfyUI nodes that sweep a parameter across a range, queuing one image per value from a single click. Each PNG gets the swept value embedded, so the viewer labels every image automatically. Lock your zoom to a crop and flip through the whole sweep at pixel level.

| Node | Sweeps |
|---|---|
| **MBQ Wedge** | Numeric range (float / int) — steps, CFG, denoise, … |
| **MBQ Wedge Sampler** | All available sampler names |
| **MBQ Wedge Scheduler** | All or a named subset of scheduler names |

**The loop:** get a result you like in ComfyUI → freeze the seed → add an MBQ Wedge node and sweep the parameter you're uncertain about → open the output folder in MBQ Viewer → flip through results with the swept value labelled on every image, zoomed in to the exact detail you care about.

---

## MBQ Wedge — ComfyUI node

### Install

**Via ComfyUI-Manager:** search for "MBQ Wedge" and install — also listed on the
[Comfy Registry](https://registry.comfy.org).

**Manual:** clone (or copy/symlink) this repo into your ComfyUI custom nodes directory and
restart ComfyUI:

```
ComfyUI/custom_nodes/mbq/
```

All three nodes appear under **MBQ** in the node list.

### How it works

Each node intercepts the Queue button and expands one click into N separate jobs — one per swept value. Every output PNG has the **exact swept value embedded** in its ComfyUI prompt chunk. MBQ Viewer reads it directly — no guessing, no positional inference. Seeds advance correctly across jobs (randomize / increment / decrement / fixed all work as configured).

**MBQ Wedge (numeric)** — wire one output to any numeric input:

| Output | Connect to |
|--------|-----------|
| `int_value` | Any INT input (steps, width, …) |
| `float_value` | Any FLOAT input (CFG, guidance, denoise, …) |

Set `start`, `stop`, and `increment`. The node shows **will produce → N iterations** live as you adjust the range, plus a cosmetic **current → X.XX** readout that tracks `start`.

**MBQ Wedge Sampler / Scheduler** — wire the output directly to `sampler_name` or `scheduler` on a KSampler. The output type matches the COMBO exactly so ComfyUI accepts the link. Values come from `comfy.samplers.KSampler.SAMPLERS` / `.SCHEDULERS` — the same live registry ComfyUI uses, so any samplers or schedulers added by other custom nodes are included automatically.

**MBQ Wedge Sampler / Scheduler** both have an optional **filter** field: leave blank to sweep all values, or list names (one per line, or space-separated) to sweep only those. Invalid names (not in your ComfyUI's registry) are silently skipped. The label updates live to show the actual count.

**Only one wedge can drive a sweep at a time.** If more than one MBQ Wedge node is connected to a real parameter at once, MBQ shows a warning and gets out of the way entirely — it queues a single normal job instead of guessing which one should win. The render uses whatever each connected wedge's widget is currently showing, exactly as if MBQ weren't installed. Disconnect the extra wedge(s) to resume sweeping.

### Example — sweep steps 4 → 12

```
parameter_name = "steps"   (auto-filled when you connect the output)
start          = 4
stop           = 12
increment      = 1
```

Wire `int_value` → BasicScheduler `steps`. Click Queue → 9 jobs, 9 PNGs, each labelled `steps: 4` through `steps: 12` in MBQ Viewer.

### Example — sweep all samplers

Add **MBQ Wedge Sampler** → connect `sampler_name` output → KSampler `sampler_name`. Click Queue → one job per sampler, each PNG labelled `sampler_name: euler` etc.

### Example — sweep a scheduler subset

Add **MBQ Wedge Scheduler** → connect `scheduler` output → KSampler `scheduler`. In the filter field, type one scheduler name per line — or just paste a list, since spaces work as delimiters too (handy for pasting straight out of MBQ Viewer's metadata panel without reformatting). Node label shows **3 of 9 schedulers → 3 images**. Click Queue → 3 jobs.

---

## MBQ Viewer — desktop viewer

### Install

**Windows:** Option A or B · **Linux:** Option D · **Mac:** Option C

**Option A — Windows installer**

Download `MBQViewer-Setup-1.2.0.exe` from the **[Releases page](https://github.com/Beakfx/mbq/releases)** and run it. Installs to `Program Files\MBQ Viewer`, adds a Start Menu entry, and optionally a desktop shortcut. Uninstall via Windows Settings → Apps.

> **Windows SmartScreen:** MBQ Viewer is not yet code-signed, so Windows may show a "Windows protected your PC" dialog. Click **More info → Run anyway**. This is normal for unsigned indie software.

**Option B — portable exe (Windows)**

Download `MBQViewer.exe` from the **[Releases page](https://github.com/Beakfx/mbq/releases)**. No install required — just run it from anywhere. Startup is a few seconds slower than the installer version because it unpacks itself to a temp folder on each launch.

> Same SmartScreen note applies.

**Option C — run from source (Mac / Windows)**

**Requirements:** Python 3.11+

```bash
git clone https://github.com/Beakfx/mbq.git
cd mbq
pip install -r viewer/requirements.txt
python viewer/mbq_viewer.py
```

On Linux, use Option D instead — it does the same thing inside its own venv, so nothing lands in system Python.

**Option D — Linux launcher**

**Requirements:** Python 3.11+

Clone somewhere permanent (the `mbq-viewer` command runs straight from the clone), then install:

```bash
git clone https://github.com/Beakfx/mbq.git
mbq/viewer/mbq_viewer.sh --install
mbq-viewer [image-or-folder]
```

`--install` builds a private venv in `~/.local/share/mbq-viewer/venv` (a one-time download of about 300 MB, mostly Qt), adds an `mbq-viewer` command to `~/.local/bin`, and an **MBQ Viewer** entry to the app menu (also offered under "Open With" for images and folders).

- **Updating:** `git pull` in the clone. Code changes apply on the next launch; the venv rebuilds itself if `viewer/requirements.txt` changes.
- **Uninstalling:** `mbq/viewer/mbq_viewer.sh --uninstall` removes the command, menu entry and venv. Then delete the clone.
- **Without installing:** `mbq/viewer/mbq_viewer.sh [image-or-folder]` builds the venv on first run and launches — no command or menu entry added.
- **`mbq-viewer: command not found`:** `~/.local/bin` isn't on your `PATH` yet. Open a new terminal, or add `export PATH="$HOME/.local/bin:$PATH"` to `~/.bashrc`.
- **Python version:** the launcher uses the newest `python3.13`/`3.12`/`3.11` it finds. On RHEL/Rocky 8 the default `python3` is 3.6, so `sudo dnf install python3.11` first.
- **DCC workstations (Flame etc.):** the launcher never touches system Python and clears `PYTHONPATH`/`QT_PLUGIN_PATH` before starting, so a shell that sourced a DCC's environment can't leak its own PySide into the viewer.
- **`Could not load the Qt platform plugin "xcb"`:** install `xcb-util-cursor` (RHEL/Rocky/Fedora) or `libxcb-cursor0` (Debian/Ubuntu).

Once running: drag images in from your file manager or ComfyUI, and drag thumbnails out to either.

### Canvas

- OpenGL-accelerated — smooth pan (left-drag), scroll-wheel zoom anchored at cursor
- Middle-click to reset zoom to 100%
- **Zoom Lock (`Z`)** — preserves the exact pan and zoom position when flipping between images, so you can inspect the same crop across an entire sweep. Images of different resolutions are matched by on-screen size, so a 1k image and its 2× upscale line up on the same crop (the Zoom readout shows each one's real zoom)
- **Fit Lock (`F`)** — auto-fits every image to the window; persists through window resizes and fullscreen toggle
- **Reset (`R`)** — 100% zoom, clears both locks
- **Full Screen (`F11`)** — canvas-only view, all chrome hidden; `Esc` or `F11` to exit

### Compare (Before / wipe)

Pin one image as the **Before** and compare every other image against it:

- **`B`** pins the current image as Before (its filmstrip thumbnail gets a blue outline). Press `B` on another image to pin that one instead, or on the pinned image to unpin it.
- **`W`** turns the wipe on and off. Pinning turns it on for you; pressing `W` with nothing pinned pins the current image.
- With the wipe on, a blue bar splits the frame: Before on the left, the current image on the right. **Drag the bar** with the left mouse anywhere along it: the green handle jumps to where you grab and follows the pointer, so you can park it out of the way; left-drag anywhere else still pans. The bar keeps its place across the image as you step through images, zoom and pan.
- **Hold the right mouse button** to see the whole Before; let go to come back. Works with the wipe on or off.
- The Before is fitted to the current image's width, so a 1k Before lines up with its 2× upscale.
- The Before stays pinned when you change folders. **View → Clear Before** unpins it.

### Workflow panel

Reads the prompt JSON embedded by ComfyUI's SaveImage node and displays it in a colour-coded panel:

- **Tier 1** — models, prompts, sampler params (the things you usually care about)
- **Tier 2** — other scalar values
- **Tier 3** — plumbing nodes (expandable, hidden by default). This includes any node whose output isn't plugged into anything: ComfyUI saves the whole graph, so an unplugged prompt or a spare sampler lands here instead of posing as part of the recipe. Display-only nodes (Preview, Image Comparer) land here too; writers (SaveImage, video and EXR writers, anything with a `filename_prefix`) stay in the main panel so the output name is in view.

Colour coding: cyan node headers · yellow keys · near-white values

**Copy Summary** — plain-text summary for notes or sharing  
**Copy Workflow** — raw LiteGraph JSON for direct re-import into ComfyUI

**Scroll Freeze (`S`)** — locks the workflow panel's scroll position when flipping between images, so the same section of the metadata stays in view across an entire sweep.

### MBQ Wedge integration

When a swept image is loaded, MBQ Viewer:
- Lights the **Wedge bulb** (blue) in the status bar
- Overlays the swept parameter and value on the canvas corner: `steps: 6` or `sampler_name: euler`
- Highlights the swept value in the Workflow panel's wedge node entry

Works with all three wedge node types. The overlay is fixed to the canvas corner — unaffected by zoom, pan, or fullscreen mode.

### Culling images

Press `Delete` (or the **Delete** button in the toolbar) to move the current image to the OS trash — Recycle Bin on Windows, Trash on macOS, XDG trash on Linux. The viewer advances to the next image automatically.

**Multi-select:** Shift-click a thumbnail in the filmstrip to select a range, or Ctrl-click to toggle individual thumbnails in or out of the selection (in any order). Pressing `Delete` with multiple thumbnails selected deletes all of them at once (with a confirmation).

Press `Ctrl+Z` (or **Edit → Restore Deleted**) to restore the last deleted image — or the entire last batch, if you deleted a multi-selection. Multiple undo levels are supported within the same folder session. If you switch folders and then undo, the file is still restored on disk — navigate back to that folder to find it.

> **Network shares:** if the file is on a network share or filesystem that doesn't support trash, MBQ Viewer will ask before permanently deleting. Undo is not available for permanent deletes.

### Keyboard shortcuts

| Key | Action |
|-----|--------|
| `Ctrl+O` | Open image |
| `← / →` | Previous / next image |
| `Delete` | Move current image to Recycle Bin / Trash |
| `Ctrl+Z` | Restore last deleted image |
| `F5` | Refresh folder |
| `Z` | Toggle zoom lock |
| `F` | Toggle fit lock |
| `R` | Reset zoom to 100%, clear locks |
| `S` | Toggle scroll freeze |
| `M` | Fold / show the workflow panel |
| `B` | Pin current image as Before (again to unpin) |
| `W` | Compare wipe on / off |
| Right mouse (hold) | Show the whole Before |
| `Ctrl+=` / `Ctrl+-` | Larger / smaller text (also `Ctrl`+mouse wheel) |
| `Ctrl+0` | Reset text size |
| `F11` | Enter / exit full screen |
| `Esc` | Exit full screen |
| `Ctrl+Q` | Quit |

The **Search** box above the workflow panel highlights all matching text across the workflow panel. The search term persists when flipping between images — useful for comparing the same parameter across a sweep. Scroll Freeze is respected: if active, the panel won't jump to the first match.

### Text size and panel fold

**View → Text Size** (or `Ctrl+=` / `Ctrl+-` / `Ctrl+0`, or `Ctrl`+mouse wheel anywhere in the window) scales all the viewer's text from 80% to 200%: menus, buttons, the workflow panel and the canvas overlays. Plain mouse wheel over the image still zooms the image.

The small arrow between the image and the workflow panel (or `M`, or **View → Fold Workflow Panel**) folds the panel away so the image gets the full width; click it again to bring the panel back.

Both settings are remembered between sessions in a plain ini file: `~/.config/MBQViewer.ini` on Linux and macOS, `%APPDATA%\MBQViewer.ini` on Windows. Nothing goes in the registry; delete the file to reset.

---

## Status bulbs

| Bulb | Colour | Meaning |
|------|--------|---------|
| Wedge | Blue | MBQ Wedge sweep detected in this image (any of the three node types) |
| Zoom | Green | Zoom Lock active |
| Fit | Teal | Fit Lock active |
| Scroll | Green | Scroll Freeze active |
| Wipe | Blue | Compare wipe active (hover for the pinned Before's name) |
| UnComfy | Amber | Workflow data may not be trustworthy — see below |

**Zoom**, **Fit**, **Scroll** and **Wipe** are buttons as well as indicators: click one to toggle it, the same as its key. **Wedge** and **UnComfy** are status only.

**UnComfy** lights when MBQ Viewer has reason to doubt the workflow panel reflects what
actually generated the image. Possible causes: the file is not a ComfyUI PNG at all,
it was renamed (breaking the embedded path), it's a preview save rather than a final
output, or the `prompt` chunk parsed but looked structurally odd. It's a prompt to be
sceptical, or 'uncomfortable' — the image is shown as-is, but treat any displayed parameters with caution.

---

## File map

Repo root doubles as the ComfyUI node package (so ComfyUI-Manager's git-clone install
works directly against it); the viewer lives in `viewer/`.

| File | Role |
|------|------|
| `__init__.py` | Node registration |
| `mbq_wedge.py` | All three MBQ Wedge node classes |
| `js/mbq_wedge.js` | JS extension: widgets, queue intercept, seed handling |
| `viewer/mbq_viewer.py` | Main window — layout, menus, navigation, metadata display, filmstrip |
| `viewer/mbq_functions.py` | `ImageCanvas` (OpenGL view), `ImageFolder`, `WorkflowCache` |
| `viewer/mbq_parser.py` | PNG chunk extraction, ComfyUI prompt graph parsing, three-tier node classification |
| `viewer/requirements.txt` | Viewer's Python dependencies (PySide6-Essentials, Send2Trash) |
| `viewer/mbq_viewer.sh` | Linux launcher — venv setup, `--install` / `--uninstall` |

---

## Notes

- **ComfyUI only.** MBQ reads the `prompt` chunk written by ComfyUI's SaveImage node. A1111, NovelAI, InvokeAI, and other tools are not supported.
- **Soft-fail.** If a PNG has no prompt chunk, MBQ shows the image and leaves the workflow panel blank — it never crashes or shows garbage.
- **No ComfyUI runtime dependency.** MBQ Viewer reads PNG files directly; ComfyUI does not need to be running.
- **Cross-platform.** Developed on Windows; tested on Linux (Rocky 8, KDE). Mac support is untested.

---

**[github.com/Beakfx/mbq](https://github.com/Beakfx/mbq)**
