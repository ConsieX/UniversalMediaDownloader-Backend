# Privacy — Universal Media Downloader

The browser extension and native companion operate locally. There is no UMD-operated server, telemetry, analytics or ad service.

- When the popup is opened or "Use current tab" is pressed, the browser reads the active tab's address to populate the URL field.
- Only when you select Preview or Download does the extension send the selected URL to the locally installed native helper over native messaging. The helper runs yt-dlp, which contacts the relevant source website and associated media delivery servers to obtain metadata and media. Those services have their own privacy practices and may receive ordinary network information such as your IP address.
- The extension may request a remote HTTPS thumbnail from the media source when displaying preview or history data, with referrer information disabled.
- There is no browser-cookie extraction. URLs with embedded username/password credentials are rejected.
- Browser storage holds format/resolution choices, preview IDs/URLs, recent job information and notification bookkeeping. The companion stores job records, submitted URLs, metadata, cached previews and processing logs in the user's local state directory. Downloads remain on disk in the user's download folder.
- The Activity tab's Clear history action removes completed/failed job records and associated logs without deleting media. Cached previews can remain separately; old preview records are pruned during preview requests.
- The installer registers the fixed Firefox add-on ID (and any explicitly supplied Chromium IDs). It does not upload user files or install services. Uninstalling the native registration leaves downloads and history on disk, so users can retain or manually remove them.

Use only media you own or have permission to save. This document describes the current desktop Linux companion and compatible browser extension.
