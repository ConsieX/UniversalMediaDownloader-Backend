# Review and test instructions

UMD consists of a browser add-on and this separate Linux desktop companion. Firefox's nativeMessaging permission is necessary to send the selected URL and download/preview commands to the local helper and receive progress and history. activeTab reads the selected page URL when the user opens the popup. Storage remembers local settings and job references. Alarms and notifications support completion notifications and badge updates. The companion is not installed automatically by the add-on.

## Functional test (desktop Linux)

1. Use a native Firefox desktop package, version 142 or later.
2. Install Python 3.10+, yt-dlp, FFmpeg and optionally xdg-utils using the commands in README.md.
3. Download/extract this repository to a permanent location, then run `bash install.sh` without sudo.
4. Run `python3 check.py` to verify the registered host and its dependencies.
5. Install the add-on under review. Its fixed Gecko ID is `universal-media-downloader@umd.local`.
6. Open the popup and check Local ready. For an authorized media URL, click Preview media, choose an available resolution and MP4, and download. The Activity tab shows job status. The completed file should appear in the user's UMD download folder with a date/time/random-serial filename.
7. Clear history if desired; downloaded files must remain in place.

No credentials or external UMD service are required. Only use an authorized test asset. Offline integration tests use mocked tools, so reviewers can also verify helper functionality without sending a media URL over the network.

## Review source

The native companion source is `native/host.py`; installation scripts are `install.sh`, `register.py` and `uninstall.sh`. No compiled binary or obfuscated code is used. The browser extension itself is a separate package with readable HTML, CSS and JavaScript. The companion uses Linux-specific fcntl locking, /proc process checks, desktop launcher and Linux native manifest paths; it is not supported on non-Linux platforms.
