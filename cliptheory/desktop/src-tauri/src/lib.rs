//! Clip Theory desktop shell.
//!
//! The whole editor is the same static web app that ships to the browser
//! (`../../web`), loaded into a native webview. Nothing here re-implements the
//! editor — the shell only exists to give the web app a native window, native
//! file dialogs and a place to hang desktop-only features.

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("error while running Clip Theory");
}
