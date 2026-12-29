# ◆ Cosy File Detection

Version 2.1 combines the media gallery, folder scanner, local delivery audit and optional Windows cleanup in one workspace. No sign-in, production database, analytics or external API is needed.

## Media gallery

Switch between Gallery and List, then choose View all or Page by page. The gallery loads nearby rows only. Select a thumbnail to inspect a picture, play supported video or audio, or step through filtered results with the arrow keys. Escape closes the viewer. Hide thumbnails when sharing a screen. Filenames remain visible.

The local app groups supported files in the active ComfyUI input and output directories, including subfolders and review archives named `cosy_review_*`. It loads nearby image thumbnails without selecting a file. Subfolders, review archives and Non-Cosy are browse-only. Only top-level worker files are matched to logs. File names and local log evidence cannot prove ownership. Review only material you have permission to access.

Previews read local media on demand. No thumbnail files are written by the app. Supported raster thumbnails up to 32 MiB load automatically. Full previews are limited to 128 MiB and depend on browser codecs. SVG and linked files have no local preview. Browser and operating system caches are outside the app's control.

[Open the browser app](https://marroccofella.github.io/cosy-file-detection/) · [MIT license](LICENSE)

## Local delivery audit

1. [Download the ZIP](https://github.com/marroccofella/cosy-file-detection/archive/refs/heads/main.zip) and extract it to a trusted local folder. On Windows run **Start-Cosy.cmd** as your ordinary user and choose **A**. It tries the bundled Promptus Python first, then the system Python. Python 3.10+ is recommended. Keep the console open. The temporary loopback URL is private. Press Ctrl+C to stop the app.
2. The local app checks the current profile's PromptusAI Cosy ComfyUI input and output folders and roaming CWorker server logs. For custom locations or other operating systems run `python -B local_app.py --comfy-root "path/to/ComfyUI" --logs "path/to/servers"`. Use trusted local directories only. Other platforms support read-only review.
3. Review top-level `cosy_` files, including extensionless inputs. **Log reference** means that a matching filename occurred within a segment beginning with its queue identifier. Up to 12 CWorker logs of at most 32 MiB each are inspected in memory. Missing, rotated, interleaved or incomplete logs can affect matches. Progress and error counts are per start segment. They cannot establish server storage, customer receipt, ownership or charges. This is the local portion of a delivery audit. No private P-Dash reports or connections are included.
4. For authorized Windows cleanup only, stop the worker first. Relaunch and choose **C** (or add `--cleanup`). Verify remote ownership, job closure and a recoverable server copy independently. Only supported numbered outputs over 24 hours old with a log reference are eligible. This age threshold is a precaution only. Inputs, personal media without that evidence, fresh or locked files, and ambiguous names stay outside cleanup. Check up to 12 files, review count and logical size, then check every name in the Windows prompt. Cancel if uncertain. Selection resets on filter changes and rescans.
5. Confirmed removal bypasses the Recycle Bin. The app checks file identity again, verifies path absence and rescans. Logical bytes can differ from space recovered. It cannot guarantee forensic erasure or clear backups and caches. Never share session URLs, media, logs, identifiers or screenshots.

The audit resolves the specified installation and log roots before scanning. Folders redirected underneath them are skipped. A log reference can enable review only where every observed matching segment contains a 100% marker and none contains an execution error or interruption. This additional check cannot prove safe deletion.

## Scan a folder in the read-only browser app

1. Open the app in a current desktop browser with folder picker support.
2. Select **Choose folder**. Check the active ComfyUI **input** and **output** folders separately, or their parent to include both. The parent can include large models and unrelated media. Each new scan replaces the previous results.
3. Filter by evidence, type or local modification date. Try a path fragment, a quoted phrase, `ext:png`, `type:video`, or `date:2025-01`. **Input-style name** includes queue IDs followed by a numbered `_file` or `_image` suffix.
4. After authorized cleanup, choose the same folder again and check remaining candidates. A zero count only covers supported names in the selected folder. Check logs, caches, history, thumbnails and other installations separately.

**Load demo** shows seven synthetic entries. The scanner reads names, relative paths, sizes, and modification dates. It performs no uploads, previews selected media locally, and offers no deletion controls. The page has no analytics or third-party runtime dependencies.

A filename beginning with `cosy_` marks a candidate. Queue-style names also contain an identifier and numbered suffix. Names alone cannot establish job ownership, delivery, or billing.

## Run locally

Open `index.html` in a browser for the standalone scanner. Run the tests with `node --test` and `python -B -m unittest discover -s tests`. The deletion tests use disposable synthetic files in a temporary directory.

Part of the [42.uk universe](https://42.uk/). **RELAX. IT'S ALREADY OVER.**

