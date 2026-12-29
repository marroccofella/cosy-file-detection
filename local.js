"use strict";

const chosen = new Map();
let busy = false;
for (const id of ["choose", "sample", "download"]) el(id).hidden = true;
el("audit").hidden = false;
document.body.classList.add("local");
document.querySelector(".intro").textContent = "Worker files, review archives and local media · previews stay on this PC.";
el("evidence").add(new Option("Log reference", "linked"));
el("evidence").add(new Option("Name only", "unlinked"));
el("evidence").add(new Option("Error or interruption", "error"));
el("evidence").add(new Option("Eligible for review", "eligible"));
el("clear").onclick = () => {
    window.clearWorkerSelection();
    for (const box of el("canvas").querySelectorAll("input:checked")) box.checked = false;
};

function selection() {
    el("review").disabled = busy || !chosen.size || chosen.size > 12;
    el("selection").textContent = chosen.size + " selected · " + byteLabel([...chosen.values()].reduce((n, v) => n + v, 0)) + " · maximum 12";
}
window.clearWorkerSelection = () => { chosen.clear(); selection(); };
window.workerCheckbox = (item, cell) => {
    const box = document.createElement("input");
    box.type = "checkbox";
    box.setAttribute("aria-label", "Select " + item.name);
    box.checked = chosen.has(item.id);
    box.onchange = () => {
        if (box.checked) chosen.set(item.id, item.size);
        else chosen.delete(item.id);
        selection();
    };
    cell.prepend(box);
};

async function post(action, payload) {
    const response = await fetch(action, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
    if (!response.ok) throw new Error();
    return response.json();
}

async function refresh(ids = []) {
    if (busy) return;
    busy = true;
    el("refresh").disabled = true;
    el("markers").textContent = "";
    el("result").textContent = "";
    show([], ids.length ? "Review the Windows confirmation." : "Reading local inventory…");
    try {
        if (ids.length) {
            try {
                const result = await post("review", ids);
                el("result").textContent = result.cancelled ? "Cancelled." :
                    result.gone + " paths verified gone · " + result.unverified + " skipped or unverified.";
            } catch {
                el("result").textContent = "Review expired or result unavailable. Verify by rescanning.";
            }
        }
        const data = await post("gallery", {});
        const a = data.audit;
        el("markers").textContent = a.starts + " starts · " + a.completedMarkers + " marked 100% · " + a.errors +
            " error/interruption segments · " + a.mixed + " with both · " + data.checked + " logs read · " + data.skipped + " skipped";
        el("selection-bar").hidden = !data.enabled;
        el("policy").textContent = data.enabled ?
            "Only supported, log-referenced outputs older than 24 hours can be selected. Changing filters clears selection. Stop the worker and verify ownership and storage independently. Permanent removal bypasses the Recycle Bin and cannot guarantee erasure." :
            "Read-only. Windows cleanup requires a separate launch in cleanup mode.";
        const rows = data.items.map(row => {
            const file = CosySearch.detect({name: row.name, size: row.size, lastModified: Date.parse(row.date), webkitRelativePath: row.folder});
            return file && {...file, worker: row.cosy, referenced: row.referenced, id: row.id, preview: row.preview,
                group: row.kind === "archive" ? "archive" : row.cosy ? row.kind : "other",
                marked: row.marked, error: row.error, reason: row.reason};
        }).filter(Boolean);
        show(rows, (data.missing.length ? "Missing " + data.missing.join(", ") + " · " : "") +
            data.errors + " folder/file errors · " + (data.items.length - rows.length) + " unsupported · " +
            rows.filter(row => row.referenced).length + " matching log names.");
    } catch {
        show([], "Inventory unavailable. Reopen the local app or rescan.");
    } finally {
        el("refresh").disabled = busy = false;
        selection();
    }
}
el("refresh").onclick = () => refresh();
el("review").onclick = () => refresh([...chosen.keys()]);
void refresh();
