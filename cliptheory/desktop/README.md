# Clip Theory — desktop shell (Tauri 2)

A native window around the same editor that runs in the browser. No editor code is
duplicated: `src-tauri/tauri.conf.json` points `frontendDist` at `../../web`, so the
desktop app and the web app are literally the same files.

## Why desktop

- **No browser memory ceiling.** A 4K, hour-long source file that would crash a tab
  loads fine in a native webview.
- **Fully offline.** No network at all after install — including licence checks.
- **Native file dialogs and OS integration** (drag from Finder/Explorer, recent files).
- **A real installer** for people who don't want to keep a tab open.

## Build

```bash
# 1. install the Tauri CLI (Rust toolchain required: https://rustup.rs)
cd desktop
npm install

# 2. dev window
npm run dev

# 3. installers (.dmg/.app, .msi/.exe, .deb/.AppImage)
npm run build
```

Output lands in `src-tauri/target/release/bundle/`.

Icons are already generated (`src-tauri/icons/`). To regenerate them from the master
PNG: `npm run icons`.

## What's in the shell

`src-tauri/src/lib.rs` is deliberately tiny — it just opens the window. That is the
point: the desktop build is the web build plus a webview.

## Known follow-up

On macOS, WKWebView does not always honour `<a download>` for `blob:` URLs, which is
how the web app saves an export. If downloads do nothing on macOS, add the dialog and
fs plugins and swap `downloadBlob()` in `web/js/core/engine.js` for a save dialog:

```bash
cd src-tauri && cargo add tauri-plugin-dialog tauri-plugin-fs
```

```rust
tauri::Builder::default()
    .plugin(tauri_plugin_dialog::init())
    .plugin(tauri_plugin_fs::init())
```

```js
// in the web app, when running inside Tauri:
import { save } from '@tauri-apps/plugin-dialog';
import { writeFile } from '@tauri-apps/plugin-fs';
const path = await save({ defaultPath: filename });
if (path) await writeFile(path, new Uint8Array(await blob.arrayBuffer()));
```

Windows (WebView2) and Linux (WebKitGTK) handle the plain `<a download>` path fine.

## Next desktop-only features (not built yet)

These are the things that justify a desktop install beyond "it's the same app":

1. **Native FFmpeg** — shell out for codecs the webview can't decode (ProRes, DNxHR,
   HEVC 10-bit) and for hardware-accelerated H.265 output.
2. **Batch queue** — drop a folder, export every file with the same recipe.
3. **Watch folders** — a folder that auto-exports anything dropped into it.
4. **Local API / CLI** — `cliptheory clip ./in.mp4 --recipe podcast --out ./clips/`
   for scripted pipelines (this is what the Studio plan's "Local API / CLI access"
   refers to).

None of these need a server, which is why they're cheap to run and safe to promise.
