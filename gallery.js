"use strict";

// The same virtual gallery handles File objects in the browser and opaque local scan IDs.
window.gallery = (() => {
    const view = el("viewport"), canvas = el("canvas"), viewer = el("viewer");
    let group = "all", list = false, paged = false, recent = false, privateMode = false;
    let begin = 0, end = 0, columns = 1, height = 0, previous = "";
    let queue = [], running = 0, active = 0, previewURL, request;
    const workerOutput = item => item.group === "output" && item.referenced;
    const nexusLabels = new Map([
        ["candidate-receipt", "Nexus candidate · receipt recorded"],
        ["candidate-no-receipt", "Nexus candidate · receipt field blank"],
        ["no-candidate", "Nexus · no matching report candidate"]
    ]);
    const live = new Map();
    const pressed = (button, value) => button.setAttribute("aria-pressed", String(value));
    const make = (tag, cls, text) => {
        const node = document.createElement(tag);
        node.className = cls;
        if (text) node.textContent = text;
        return node;
    };
    function classify(item) {
        if (item.group) return item.group;
        if (/(^|\/)cosy_review_[^/]*\//i.test(item.path)) return "archive";
        if (item.evidence === "other") return "other";
        return item.evidence === "input" || /(^|\/)input\//i.test(item.path) ? "input" : "output";
    }
    function include(item) {
        const age = Date.now() - item.modified;
        const selected = group === "remote" ? item.remote || workerOutput(item) : group === "linked" ? item.referenced :
            group === "all" || group === classify(item);
        return selected && (!window.attemptFilter || window.attemptFilter(item))
            && (!recent || (age >= 0 && age <= 172800000));
    }
    function sync() {
        for (const b of el("sources").children) pressed(b, b.dataset.group === group);
        pressed(el("grid"), !list);
        pressed(el("list"), list);
        pressed(el("paged"), paged);
        pressed(el("all-mode"), !paged);
        pressed(el("recent-only"), recent);
        pressed(el("privacy"), privateMode);
        el("privacy").textContent = privateMode ? "Show thumbnails" : "Hide thumbnails";
    }
    function reset() { group = "all"; recent = false; window.clearAttempt?.(); sync(); }

    async function media(item, signal) {
        if (item.size > 128 * 1024 * 1024) throw new Error("Large file");
        if (item.file) return item.file;
        if (!item.preview) throw new Error("Unavailable");
        const response = await fetch("preview", {method:"POST", signal, cache:"no-store",
            headers:{"Content-Type":"application/json"}, body:JSON.stringify(item.preview)});
        if (!response.ok) throw new Error("Rescan");
        const blob = await response.blob();
        const ext = {jpg:"jpeg", mp3:"mpeg", m4a:"mp4", mov:"quicktime", m4v:"mp4",
            mkv:"x-matroska", avi:"x-msvideo", tif:"tiff"}[item.extension] || item.extension;
        return blob.slice(0, blob.size, item.kind === "unknown" ? "" : item.kind + "/" + ext);
    }

    // Only decode two pictures at a time. Keep a small canvas, never the source URL.
    async function thumbnail({item, button, controller}) {
        const {signal} = controller;
        let image;
        try {
            const blob = await media(item, signal);
            if (signal.aborted) return;
            image = await createImageBitmap(blob);
            if (signal.aborted) return;
            const tile = make("canvas", "picture");
            const scale = Math.min(1, 460 / Math.max(image.width, image.height));
            tile.width = Math.max(1, Math.round(image.width * scale));
            tile.height = Math.max(1, Math.round(image.height * scale));
            tile.getContext("2d").drawImage(image, 0, 0, tile.width, tile.height);
            button.replaceChildren(tile);
        } catch {
            if (!signal.aborted) button.textContent = "No thumbnail";
        } finally { image?.close(); }
    }
    function drain() {
        while (running < 2 && queue.length) {
            const job = queue.shift();
            if (job.controller.signal.aborted) continue;
            running++;
            thumbnail(job).finally(() => { running--; drain(); });
        }
    }
    function evidence(item) {
        const markers = (item.marked ? " · 100%" : "") + (item.error ? " · Error" : "");
        if (item.remote) return "Remote · " + (item.receipt ? "receipt recorded" : "no receipt recorded") + markers;
        if (workerOutput(item)) return "Worker output · requester unverified" + markers;
        if (item.error) return "Error / interruption";
        if (item.referenced) return "Log reference" + (item.marked ? " · 100%" : "");
        return item.worker ? "Name only" : labels[item.evidence];
    }
    function card(index) {
        const item = matches[index], node = make("article", "tile");
        const controller = new AbortController();
        const canShow = (item.preview || item.file) && item.extension !== "svg";
        const text = item.kind === "audio" ? "♫  Audio" : item.kind === "video" ? "▶  Video" :
            privateMode ? "Hidden" : (item.extension || "Input").toUpperCase();
        const button = make("button", "thumb", text);
        button.type = "button";
        button.setAttribute("aria-label", "Preview " + item.name);
        button.onclick = () => open(index);
        const info = make("div", "tile-info");
        const title = make("button", "filename", item.name);
        title.tabIndex = -1;
        title.title = item.name;
        title.onclick = button.onclick;
        info.append(title, make("div","facts", (item.date || "Undated") + " · " + byteLabel(item.size)),
            make("div",item.error ? "flag error" : "flag",evidence(item)));
        if (nexusLabels.has(item.nexusComparison)) info.append(make("div","flag",nexusLabels.get(item.nexusComparison)));
        if (item.reason) info.append(make("div","facts",item.reason));
        node.append(button, info);
        if (item.id) window.workerCheckbox(item, node);
        if (!privateMode && canShow && ["image","unknown"].includes(item.kind) && item.size <= 32 * 1024 * 1024)
            queue.push({item, button, controller});
        live.set(index, {node, controller});
        return node;
    }
    function discard(index) {
        const entry = live.get(index);
        entry.controller.abort();
        entry.node.remove();
        live.delete(index);
    }
    function render() {
        if (view.hidden) return;
        const width = view.clientWidth;
        columns = list ? 1 : Math.max(1, Math.floor((width + 12) / 229));
        height = list ? 118 : 284;
        const rows = Math.ceil((end - begin) / columns);
        canvas.style.height = rows * height + "px";
        const first = Math.max(0, Math.floor(view.scrollTop / height) - 1);
        const from = begin + first * columns;
        const to = Math.min(end, begin + (Math.ceil((view.scrollTop + view.clientHeight) / height) + 1) * columns);
        const range = [width,from,to].join("/");
        if (range === previous) return;
        previous = range;
        for (const i of live.keys()) if (i < from || i >= to) discard(i);
        queue = queue.filter(job => !job.controller.signal.aborted);
        for (let i = from; i < to; i++) {
            const tile = live.get(i)?.node || card(i);
            const offset = i - begin;
            tile.style.width = (width + 12) / columns - 12 + "px";
            tile.style.left = offset % columns * (width + 12) / columns + "px";
            tile.style.top = Math.floor(offset / columns) * height + "px";
            if (!tile.parentNode) canvas.append(tile);
        }
        drain();
    }
    function paint() {
        window.refreshLog?.();
        if (viewer.open) viewer.close();
        for (const index of live.keys()) discard(index);
        previous = "";
        queue = [];
        const pages = Math.max(1, Math.ceil(matches.length / pageSize));
        page = Math.min(page, pages);
        begin = paged ? (page - 1) * pageSize : 0;
        end = paged ? Math.min(matches.length, begin + pageSize) : matches.length;
        const countLabel = matches.length.toLocaleString() + (matches.length === 1 ? " file" : " files");
        const verified = group === "remote" ? matches.filter(item => item.remote).length : 0;
        el("match-count").textContent = countLabel + " · " +
            byteLabel(matches.reduce((sum, item) => sum + item.size, 0)) + (group === "remote" ?
                " · " + verified.toLocaleString() + " verified · " + (matches.length - verified).toLocaleString() + " requester unverified" : "");
        el("pager").hidden = !paged || pages === 1;
        el("prev").disabled = page <= 1;
        el("next").disabled = page >= pages;
        el("page").textContent = page + " of " + pages;
        el("empty").hidden = !!matches.length;
        el("empty").textContent = scanning ? "Scanning…" : hasInput ?
            (group === "remote" ? "No verified remote files or worker-linked outputs match these filters." :
                "No files in this view. Try another collection or reset your filters.") : "Choose a folder to begin.";
        view.hidden = !matches.length;
        view.classList.toggle("list", list);
        view.scrollTop = 0;
        sync();
        render();
    }

    function release() {
        request?.abort();
        el("stage").replaceChildren();
        if (previewURL) URL.revokeObjectURL(previewURL);
        previewURL = null;
    }
    async function open(index) {
        const item = matches[index];
        if (!item) return;
        release();
        active = index;
        request = new AbortController();
        const signal = request.signal;
        el("viewer-title").textContent = item.name;
        el("position").textContent = (index + 1) + " / " + matches.length;
        el("back").disabled = index === 0;
        el("forward").disabled = index === matches.length - 1;
        el("caption").textContent = [item.path, item.date, byteLabel(item.size), evidence(item), item.reason,
            window.logDescription?.(item), nexusLabels.get(item.nexusComparison), item.nexusComparison ?
                "Exact Nexus output link and requester charges unverified" : ""].filter(Boolean).join(" · ");
        if (!viewer.open) viewer.showModal();
        const stage = el("stage");
        stage.textContent = "Loading preview…";
        if (item.extension === "svg" || !(item.file || item.preview)) {
            stage.textContent = "Metadata only · no preview available";
            return;
        }
        try {
            const blob = await media(item, signal);
            if (signal.aborted) return;
            const type = ["audio","video"].includes(item.kind) ? item.kind : "img";
            const player = document.createElement(type);
            if (type === "img") player.alt = item.name;
            else player.controls = true;
            player.onerror = () => { if (!signal.aborted) stage.textContent = "Unsupported or unreadable media."; };
            previewURL = URL.createObjectURL(blob);
            stage.replaceChildren(player);
            player.src = previewURL;
        } catch {
            if (!signal.aborted) stage.textContent = item.size > 128 * 1024 * 1024 ?
                "Preview exceeds the 128 MiB limit." : "File unavailable or changed. Rescan to refresh.";
        }
    }
    viewer.addEventListener("close", release);
    document.addEventListener("keydown", e => {
        if (!viewer.open || e.target.matches?.("video,audio")) return;
        if (e.key === "ArrowLeft") open(active - 1);
        if (e.key === "ArrowRight") open(active + 1);
    });
    el("close").onclick = () => viewer.close();
    el("back").onclick = () => open(active - 1);
    el("forward").onclick = () => open(active + 1);
    for (const b of el("sources").children) b.onclick = () => {
        window.clearAttempt?.();
        group = b.dataset.group;
        filter();
    };
    el("grid").onclick = () => { list = false; paint(); };
    el("list").onclick = () => { list = true; paint(); };
    el("paged").onclick = () => { paged = true; page = 1; paint(); };
    el("all-mode").onclick = () => { paged = false; page = 1; paint(); };
    el("recent-only").onclick = () => { recent = !recent; filter(); };
    el("privacy").onclick = () => { privateMode = !privateMode; paint(); };
    view.addEventListener("scroll", render, {passive:true});
    new ResizeObserver(render).observe(view);
    return {include, paint, reset, isWorkerOutput: workerOutput};
})();
