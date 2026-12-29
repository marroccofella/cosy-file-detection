# ◆ Cosy File Detection

Identify likely Cosy worker outputs in a Promptus or ComfyUI media folder. Search file metadata locally and review the naming evidence.

[Open the browser app](https://marroccofella.github.io/cosy-file-detection/) · [MIT license](LICENSE)

## Scan a folder

1. Open the app in a current desktop browser with folder picker support.
2. Select **Choose output folder** and choose the Promptus **Comfy Output** folder or another output folder. The scan covers files in its subfolders as well.
3. Filter by evidence or media type. Try a path fragment, a quoted phrase, `ext:png`, `type:video`, or `date:2025-01`.

**Load demo** shows six synthetic entries. The scanner reads names, relative paths, sizes, and modification dates. It performs no uploads, reads no media contents, and offers no deletion controls. The page has no analytics or third-party runtime dependencies.

A filename beginning with `cosy_` marks a candidate. Queue-style names also contain an identifier and numbered suffix. Names alone cannot establish job ownership, delivery, or billing.

## Run locally

Open `index.html` in a browser, or serve the repository from a local static server. Run the search and folder scan tests with `node --test`.

Part of the [42.uk universe](https://42.uk/). **RELAX. IT'S ALREADY OVER.**

