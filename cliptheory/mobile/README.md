# Clip Theory — mobile shell (Capacitor)

The same editor, wrapped for iOS and Android. `capacitor.config.json` points
`webDir` at `../web`, so `cap sync` copies the web app into the native projects and
there is still only one codebase.

## Why mobile

- **Share-sheet import.** "Share → Clip Theory" from Photos, Files or any camera app
  puts the video straight into the editor.
- **Camera capture.** Record and clip without leaving the app.
- **Export into the platform apps.** The share sheet hands the finished file to
  TikTok, Instagram, Facebook or YouTube already installed on the phone.
- **Background-safe export** (keep the screen awake while rendering — see below).

## Build

```bash
cd mobile
npm install

# one-time, per platform
npx cap add ios        # macOS + Xcode required
npx cap add android    # Android Studio required

# every time the web app changes
npx cap sync
npx cap open ios       # or: npx cap open android
```

Then run from Xcode / Android Studio as usual.

## Native share

`web/js/core/publish.js` tries, in order:

1. `navigator.share({ files })` — works in mobile Safari/Chrome and most desktop browsers.
2. **Capacitor Share + Filesystem** — used automatically when the app is running inside
   the native shell, because WKWebView does not implement `navigator.share` with files.
   The clip is written to the app cache and handed to the OS share sheet as a `file://` URI.
3. Download + open the platform's upload page — the last-resort path on desktop.

Nothing needs configuring: the adapter checks for `window.Capacitor` and the plugin
bridge at call time and falls back cleanly if they're missing.

## Mobile-specific notes

- **Permissions.** Android needs no storage permission for the share path (the file
  lives in the app cache). iOS needs nothing extra for `Share.share({ files })`.
- **Keep the screen awake during export.** MediaRecorder stops when the screen locks.
  Add `@capacitor-community/keep-awake` and call `KeepAwake.keepAwake()` around
  `exportVideo()` — a five-line change in `web/js/editor.js` (`doExport`).
- **Large files.** iOS Safari/WebKit caps canvas size and memory harder than desktop.
  A 4K source on an older iPhone should be trimmed before export; the editor already
  caps preview at a 540px short edge, so only the export canvas is large.
- **App Store review.** Video editing with no accounts, no tracking and no upload is a
  straightforward 4.3/5.1.1 case — just make sure the subscription copy matches
  `web/js/core/licensing.js` (StoreKit is required if you sell inside the app; the web
  checkout is the alternative).
