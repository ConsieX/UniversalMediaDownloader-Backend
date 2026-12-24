# Universal Media Downloader — Linux Backend

This is the desktop companion for Universal Media Downloader (UMD), a browser extension that lets you preview and save media you own or are authorized to download. It runs locally, without a UMD cloud service, and provides format selection, progress, notifications and download history through the extension.

**Install the companion in addition to the Firefox add-on.** The browser add-on alone cannot launch yt-dlp or FFmpeg until its native messaging host is registered.

## Compatibility

- Desktop Linux with Python 3.10 or later, yt-dlp and FFmpeg.
- Firefox 142+ (stable add-on ID: `universal-media-downloader@umd.local`).
- The same native messaging protocol is compatible with UMD for current Chrome/Chromium and Opera GX. See the optional registration steps below. These browsers are not distributed through this repository.
- Tested by the developer with the preceding UMD build on Arch Linux, in Firefox, Chrome and Opera GX. Other distributions are intended to work with their native browser packages but have not been live-browser tested. Flatpak/Snap browser packages may require sandbox-specific native messaging support and are not currently supported.
- Windows, macOS, Android, iOS and Safari are not supported by this Linux companion.

## Installation

### 1. Install dependencies

Choose the commands for **your distribution**. The Python helper itself has no third-party Python imports.

Arch Linux / EndeavourOS:

```bash
sudo pacman -S --needed python yt-dlp ffmpeg xdg-utils
```

Debian / Ubuntu / Linux Mint (supported releases with these packages available):

```bash
sudo apt install python3 yt-dlp ffmpeg xdg-utils
```

Fedora:

```bash
sudo dnf install python3 yt-dlp ffmpeg-free xdg-utils
```

Fedora's FFmpeg package has limited codec support. Some formats may require a compatible FFmpeg build from your distribution's supported repositories. Older distributions may provide outdated yt-dlp versions, which can cause site errors even when installation succeeds. Follow the [official yt-dlp installation instructions](https://github.com/yt-dlp/yt-dlp/wiki/installation) if you need a more recent version. User-local programs in `~/.local/bin` are also searched by UMD. Regularly update dependencies through their original installation method.

### 2. Obtain the backend

From this GitHub repository, select **Code → Download ZIP**, extract it, and keep the extracted directory somewhere permanent, such as `~/Applications/UniversalMediaDownloader-Backend`. Alternatively, clone this repository with Git using its HTTPS URL.

Open a terminal in that directory (for example, right-click inside the directory in Dolphin and choose Open Terminal Here).

```bash
bash install.sh
```

This registers the Firefox add-on's fixed ID automatically. **No sudo is needed for the companion installer.** It writes the native host manifest at `~/.mozilla/native-messaging-hosts/local.umd.json`. The manifest references the helper inside the extracted or cloned directory, so do not move or delete that directory while using UMD.

### 3. Install and use the browser add-on

Install **Universal Media Downloader** from Firefox Add-ons when its public listing is available. The package in this repository is only the native companion, not the browser add-on.

Open the extension. Its connection status should say **Local ready**. If it is already open, close and reopen the popup, or restart Firefox.

1. Open a video you have permission to save, or paste its URL into the extension.
2. Optionally preview metadata and available resolutions.
3. Choose a resolution and output format, then select Download media.
4. Inspect progress or finished jobs in the Activity tab.

The output formats depend on the available source and installed FFmpeg codecs. UMD uses the source's available media; it does not remove embedded watermarks, bypass DRM, extract browser login cookies or circumvent private access. Only download content (including any audio) that you own or have permission to save.

## Files and history

- Downloads: `~/Downloads/UniversalMediaDownloader/`
- Filename: local date, time, nine-digit random serial (for example `2026-12-24_21-09-25_419101542.mp4`).
- Local history, preview cache and job logs: `~/.local/state/universal-media-downloader/` (or `$XDG_STATE_HOME/universal-media-downloader/`).
- The native helper starts only when the extension requests it; downloads can continue independently after closing the popup. There is no always-on UMD service.

Read [Privacy](PRIVACY.md) for the data handling details.

## Verify the connection

From the backend directory:

```bash
python3 check.py
```

This checks the Firefox registration, launches the registered helper and verifies its native protocol response and dependencies. It does not fetch any media.

If the popup reports a missing native host, verify that the browser is a native Linux package, the helper directory is still present, and that the registered helper path exists. Re-run the installer after updating/moving the backend. If the manifest points to a different installation, the installer intentionally refuses to replace it. If you already use UMD, update the helper in its existing directory and re-run its installer, or remove the old registration with the original installer before using a different directory. The new release authorizes only the new Firefox add-on ID for that helper. Earlier private Firefox add-ons need to be replaced by the new public add-on; the download folder and job history remain unchanged.

## Optional: register an existing UMD extension for another browser

The Firefox installer does not change existing Chromium registrations. Users who already have an unpacked UMD extension for Chromium, Chrome, or Opera GX can register the ID displayed on the browser's extensions page:

```bash
bash install.sh YOUR_CHROMIUM_EXTENSION_ID
```

Replace the placeholder with the actual 32-character extension ID. The installer merges previously authorized IDs for the same helper and refuses to overwrite an unrelated installation. It also has registration paths for other Chromium browsers; these have not been live-browser tested.

## Update or uninstall

For a Git checkout, update with `git pull`. If using a ZIP, obtain the new release and replace the companion files in the same directory after active jobs finish. Run `bash install.sh` again if needed. Updates retain the download folder, local state and previous protocol compatibility.

To remove the native registration, run:

```bash
bash uninstall.sh
```

Then remove the add-on using Firefox's add-ons manager. The uninstaller removes only manifests that reference this companion, not downloads, history or third-party dependencies. Delete the companion directory if no longer needed.

## Development and testing

The local helper communicates with a WebExtension over native messaging using length-prefixed UTF-8 JSON on standard input/output. It accepts only the UMD actions supported by the companion, avoids shell command construction and stores job data locally.

```bash
python3 tests/test_native.py
```

The tests use temporary home directories and mocked dependencies, exercising message framing, preview/download states, file naming, error handling, registration, checking and uninstallation. No external media is downloaded. See [review instructions](REVIEW.md) for browser-side testing. The native wire protocol remains 0.2.0 for compatibility; this companion release is 0.3.2.

## Third-party software

UMD requires [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org/) and Python. These are installed separately using your system's package manager or the relevant official distribution method; their own licenses apply. No third-party binaries are bundled here.
