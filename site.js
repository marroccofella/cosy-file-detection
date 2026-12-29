"use strict";

const el = id => document.getElementById(id);
const chunkSize = 500;
const pageSize = 35;
const labels = { input: "Input-style name", queue: "Queue-style name", prefix: "Cosy prefix", other: "Other media" };
const demo = [
    ["cosy_abcdef0123456789abcdef0123456789_4_file", "ComfyUI/input", 732945, "2025-01-21"],
    ["cosy_0123456789abcdef0123456789abcdef_1_00001_.png", "ComfyUI-output", 840512, "2025-01-18"],
    ["cosy_01234567-89ab-cdef-0123-456789abcdef_2_00007_.mp4", "ComfyUI-output/video", 4063400, "2025-01-19"],
    ["cosy_worker_demo.flac", "ComfyUI-output/audio", 3982000, "2025-01-20"],
    ["personal landscape.png", "ComfyUI-output", 510014, "2025-01-18"],
    ["studio preview.wav", "ComfyUI-output/audio", 402200, "2025-01-17"],
    ["portrait draft.jpg", "ComfyUI-output", 134000, "2025-01-20"],
];
const nameOrder = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
let items = [];
let matches = [];
let page = 1;
let operation = 0;
let hasInput = false;
let scanning = false;
let searchDelay;

function byteLabel(value) {
    const units = ["B", "KiB", "MiB", "GiB", "TiB"];
    let exponent = 0;
    while (value >= 1024 && exponent < units.length - 1) {
        value /= 1024;
        exponent++;
    }
    return value.toLocaleString(undefined, { maximumFractionDigits: 2 }) + " " + units[exponent];
}

function paint() {
    const pages = Math.max(1, Math.ceil(matches.length / pageSize));
    page = Math.min(page, pages);
    const visible = matches.slice((page - 1) * pageSize, page * pageSize);
    el("match-count").textContent = matches.length.toLocaleString() + (matches.length === 1 ? " match" : " matches")
        + " · " + byteLabel(matches.reduce((sum, row) => sum + row.size, 0));
    el("empty").hidden = visible.length > 0;
    el("empty").textContent = scanning ? "Scanning…" : hasInput ? "No files match the current filters." : "Choose a folder to start scanning.";
    el("file-table").hidden = !visible.length;
    el("pager").hidden = pages === 1;
    el("page").textContent = page + " of " + pages;
    el("prev").disabled = page <= 1;
    el("next").disabled = page >= pages;

    const result = document.createDocumentFragment();
    for (const item of visible) {
        const row = result.appendChild(document.createElement("tr"));
        const title = row.insertCell();
        title.textContent = item.name;
        if (item.path !== item.name) {
            const path = title.appendChild(document.createElement("small"));
            path.className = "file-path";
            path.textContent = item.path;
        }
        const evidence = row.insertCell();
        evidence.textContent = item.worker ? (item.referenced ? "Log reference" : "Name only") : labels[item.evidence];
        if (item.worker) {
            const state = evidence.appendChild(document.createElement("small"));
            state.className = "file-path";
            state.textContent = (item.marked ? "100% marker · " : "") + (item.reason || "Review required");
        }
        if (item.id) window.workerCheckbox(item, title);
        evidence.dataset.candidate = String(item.evidence !== "other");
        row.insertCell().textContent = item.date || "—";
        row.insertCell().textContent = byteLabel(item.size);
    }
    el("rows").replaceChildren(result);
}

function filter() {
    clearTimeout(searchDelay);
    if (typeof window !== "undefined") window.clearWorkerSelection?.();
    const wanted = CosySearch.compile(el("search").value);
    const evidence = el("evidence").value;
    const kind = el("kind").value;
    const since = el("since").value;
    matches = items.filter(item => wanted(item)
        && (!since || item.date >= since)
        && (kind === "all" || item.kind === kind)
        && (evidence === "all" || evidence === item.evidence || (evidence === "cosy" && item.evidence !== "other")
            || (evidence === "linked" && item.referenced) || (evidence === "unlinked" && item.worker && !item.referenced)));
    const sorts = {
        recent: (a, b) => (b.modified ?? -Infinity) - (a.modified ?? -Infinity),
        name: (a, b) => nameOrder.compare(a.name, b.name),
        size: (a, b) => b.size - a.size,
    };
    matches.sort(sorts[el("sort").value]);
    page = 1;
    paint();
}

function resetFilters() {
    el("search").value = el("since").value = "";
    el("evidence").value = el("kind").value = "all";
    el("sort").value = "recent";
}

function show(inventory, message) {
    items = inventory;
    hasInput = true;
    scanning = false;
    let count = 0;
    let bytes = 0;
    for (const item of items) {
        if (item.evidence === "other") continue;
        count++;
        bytes += item.size;
    }
    el("media-count").textContent = items.length.toLocaleString();
    el("cosy-count").textContent = count.toLocaleString();
    el("cosy-size").textContent = byteLabel(bytes);
    const inputs = items.filter(item => item.evidence === "input").length;
    el("scan-status").textContent = message + " " + inputs.toLocaleString() + " input-style names.";
    filter();
}

async function scan(files) {
    const current = ++operation;
    const inventory = [];
    resetFilters();
    show([], "Scanning…");
    scanning = true;
    el("empty").textContent = "Scanning…";
    try {
        for (let position = 0; position < files.length; position += chunkSize) {
            const end = Math.min(position + chunkSize, files.length);
            for (let i = position; i < end; i++) {
                const item = CosySearch.detect(files[i]);
                if (item) inventory.push(item);
            }
            el("scan-status").textContent = "Scanning " + end.toLocaleString() + " of " + files.length.toLocaleString() + " files…";
            await new Promise(resolve => setTimeout(resolve, 0));
            if (current !== operation) return;
        }
        show(inventory, "Folder scan complete · " + files.length.toLocaleString() + " files checked.");
    } catch {
        if (current === operation) show([], "Scan failed. Choose the folder again to retry.");
    }
}

el("choose").addEventListener("click", () => el("folder").click());
el("folder").addEventListener("change", event => {
    const source = event.currentTarget;
    const files = Array.from(source.files ?? []);
    source.value = "";
    if (files.length) void scan(files);
});
el("sample").addEventListener("click", () => {
    operation++;
    resetFilters();
    show(demo.map(([name, folder, size, date]) => CosySearch.detect({
        name, size, webkitRelativePath: folder + "/" + name, lastModified: Date.parse(date + "T12:00:00"),
    })), "Synthetic demo · " + demo.length + " files.");
});
el("reset").addEventListener("click", () => { resetFilters(); filter(); });
el("search").addEventListener("input", () => {
    clearTimeout(searchDelay);
    searchDelay = setTimeout(filter, 100);
});
for (const id of ["evidence", "kind", "sort", "since"]) el(id).addEventListener("change", filter);
el("prev").addEventListener("click", () => { page--; paint(); });
el("next").addEventListener("click", () => { page++; paint(); });

