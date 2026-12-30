"use strict";

const chosen = new Map();
let attempts = [];
let logPage = 0, lastMatches = null;
el("scratch").hidden = false;
el("remote").hidden = el("worker-files").hidden = false;
window.clearAttempt = () => {
    window.attemptFilter = null;
    el("focused-run").hidden = true;
};
function focusRun(run) {
    resetFilters();
    window.attemptFilter = item => item.links.includes(run.index);
    el("focused-run").textContent = "Attempt " + run.queue + " · Clear ×";
    el("focused-run").hidden = false;
    el("activity").open = false;
    filter();
}
el("focused-run").onclick = () => { window.clearAttempt(); filter(); };
const eventLabel = run => [run.error, run.oom ? "memory error" : "",
    run.drops ? run.drops + " progress drops" : "", run.done && !run.declared ? "100% without output declaration" : ""]
    .filter(Boolean).join(" · ") || "—";
const progressLabel = run => run.done ? "100% seen" : run.last == null ? "—" : run.last + "%";
window.logDescription = item => item.nested ? "Outside log matching · metadata only for scratch files" : item.links.map(index => {
    const run = attempts[index];
    if (!run) return "Attempt no longer available";
    return [run.start, run.log + " #" + run.line, run.declared + " declared", progressLabel(run), eventLabel(run)].join(" · ");
}).join(" / ") || "No matching filename in scanned logs";
window.refreshLog = () => {
    if (!el("activity").open) return;
    const subset = el("attempt-type").value;
    const ids = new Set(matches.flatMap(item => item.links));
    const rows = attempts.filter(run => ({
        all:true, error:run.error, mixed:run.error && run.done, drops:run.drops,
        missing:!run.files, linked:run.files, current:ids.has(run.index)
    })[subset]).sort((a,b) => Date.parse(b.start) - Date.parse(a.start));
    if (lastMatches !== matches) { logPage = 0; lastMatches = matches; }
    const start = 50 * logPage;
    const visible = rows.slice(start, start + 50);
    el("activity-count").textContent = (rows.length ? (start + 1) + "–" + (start + visible.length) + " of " : "") +
        rows.length + " attempts · " + rows.filter(run => ids.has(run.index)).length + " of these linked to gallery results";
    el("log-prev").disabled = logPage === 0;
    el("log-next").disabled = start + 50 >= rows.length;
    const result = document.createDocumentFragment();
    for (const run of visible) {
        const tr = result.appendChild(document.createElement("tr"));
        for (const value of [run.start, run.queue, run.declared, progressLabel(run), eventLabel(run), run.log + " #" + run.line])
            tr.insertCell().textContent = value;
        const cell = tr.insertCell();
        if (run.files) {
            const button = cell.appendChild(document.createElement("button"));
            button.textContent = "Show " + run.files;
            button.onclick = () => focusRun(run);
        } else cell.textContent = "No link";
    }
    el("activity-body").replaceChildren(result);
};
el("activity").ontoggle = window.refreshLog;
el("attempt-type").onchange = () => { logPage = 0; window.refreshLog(); };
el("log-prev").onclick = () => { logPage--; window.refreshLog(); };
el("log-next").onclick = () => { logPage++; window.refreshLog(); };
let busy = false;
for (const id of ["choose", "sample", "download"]) el(id).hidden = true;
el("audit").hidden = false;
document.body.classList.add("local");
document.querySelector(".intro").textContent = "Worker files, review archives and local media · previews stay on this PC.";
el("evidence").add(new Option("Log reference", "linked"));
el("evidence").add(new Option("Name only", "unlinked"));
el("evidence").add(new Option("Error or interruption", "error"));
el("evidence").add(new Option("Eligible for review", "eligible"));
el("evidence").add(new Option("Verified remote requester", "verified-remote"));
el("evidence").add(new Option("Worker output · requester unverified", "unverified-requester"));
el("evidence").add(new Option("Nexus comparison · reviewed", "nexus-reviewed"));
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
    window.clearAttempt();
    attempts = [];
    el("activity-body").replaceChildren();
    el("origin-info").textContent = el("markers").textContent = "";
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
        attempts = data.attempts;
        el("markers").textContent = a.starts + " starts · " + a.completedMarkers + " marked 100% · " + a.errors +
            " error/interruption segments · " + a.mixed + " with both · " + data.checked + " logs read · " + data.skipped + " skipped";
        el("selection-bar").hidden = !data.enabled;
        el("policy").textContent = data.enabled ?
            "Only supported, log-referenced outputs older than 24 hours can be selected. Changing filters clears selection. Stop the worker and verify ownership and storage independently. Permanent removal bypasses the Recycle Bin and cannot guarantee erasure." :
            "Read-only. Windows cleanup requires a separate launch in cleanup mode.";
        const rows = data.items.map(row => {
            const metadata = {name: row.name, size: row.size, lastModified: Date.parse(row.date), webkitRelativePath: row.folder};
            const file = CosySearch.detect(metadata) || (row.kind === "scratch" && {
                ...CosySearch.detect({...metadata, name: row.name.replace(/_(audio|sample)$/i, "_file")}),
                name: row.name
            });
            return file && {...file, worker: row.cosy, referenced: row.referenced, id: row.id, preview: row.preview,
                group: row.kind === "archive" ? "archive" : row.cosy ? row.kind : "other",
                remote: row.remote, receipt: row.receipt, links: row.links, nested: row.nested,
                nexusComparison: row.nexusComparison,
                marked: row.marked, error: row.error, reason: row.reason};
        }).filter(Boolean);
        const remote = rows.filter(row => row.remote);
        el("origin-info").textContent = (data.hasAudit ?
            remote.length + " remote files matched by path, size and SHA-256 · " +
            remote.filter(row => !row.receipt).length + " without a receipt in the saved audit · " +
            data.auditStats.compared + " Nexus comparisons linked to local files · " +
            data.auditStats.records + " audit records, " + data.auditStats.mismatch + " unverified and " +
            data.auditStats.other + " other or absent paths. " :
            "No private requester audit loaded. Remote attribution unavailable. ") +
            "Remote jobs also shows worker-linked outputs awaiting verification. Only audited evidence identifies the requester.";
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
