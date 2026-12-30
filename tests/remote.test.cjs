const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

test("Remote jobs shows recent worker outputs even when the requester audit is older", () => {
    const elements = new Map();
    const el = id => {
        if (!elements.has(id)) elements.set(id, { children: [], addEventListener() {} });
        return elements.get(id);
    };
    const remote = { dataset: { group: "remote" } };
    el("sources").children.push(remote);
    const window = {};
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../gallery.js"), "utf8"), {
        el, window, filter() {}, document: {addEventListener() {}},
        ResizeObserver: class { observe() {} },
    });
    remote.onclick();
    el("recent-only").onclick();

    const now = Date.now();
    const recent = { modified: now - 3600000 };
    assert.ok(window.gallery.include({ group: "output", referenced: true, ...recent }));
    assert.ok(window.gallery.include({ group: "output", remote: true, ...recent }));
    assert.ok(!window.gallery.include({ group: "output", remote: true, modified: now - 3 * 86400000 }));
    for (const group of ["input", "scratch", "archive", "other"]) {
        assert.ok(!window.gallery.include({ group, referenced: true, ...recent }));
    }
    assert.ok(!window.gallery.include({ group: "output", referenced: false, ...recent }));
});

test("evidence filtering partitions the remote collection without counting an output twice", () => {
    const fields = {};
    const now = Date.now();
    const cases = [
        { name: "verified", group: "output", remote: true, referenced: true, marked: true },
        { name: "awaiting", group: "output", referenced: true, error: true, nexusComparison: "candidate-receipt" },
        { name: "input", group: "input", referenced: true },
        { name: "name-only", group: "output" }
    ].map(item => ({ modified: now, ...item }));
    const output = [];
    const document = { getElementById(id) {
        return fields[id] ??= { value: "", addEventListener() {} };
    }};
    const selected = item => item.group === "output" && item.referenced;
    const window = { gallery: { isWorkerOutput: selected, include: item => item.remote || selected(item), reset() {} }};
    const code = fs.readFileSync(path.join(__dirname, "../site.js"), "utf8");
    vm.runInNewContext(code + `
        paint = () => output.push(matches.map(item => item.name).join(" "));
        items = cases;
        resetFilters();
        for (const evidence of ["all", "verified-remote", "unverified-requester", "nexus-reviewed"]) {
            el("evidence").value = evidence;
            filter();
        }
    `, { document, window, cases, output, clearTimeout, CosySearch: require("../search.js") });
    assert.deepEqual(output, ["verified awaiting", "verified", "awaiting", "awaiting"]);
});
