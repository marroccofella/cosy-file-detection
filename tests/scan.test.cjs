const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const CosySearch = require("../search.js");

test("the folder picker passes all files to the chunked scan", async () => {
    let change;
    const field = { addEventListener() {} };
    const input = { addEventListener(_, listener) { change = listener; } };
    const document = { getElementById(id) { return id === "folder" ? input : field; } };
    const { promise, resolve } = Promise.withResolvers();
    const code = readFileSync(require.resolve("../site.js"), "utf8");
    runInNewContext(code + "\nshow = (inventory, message) => { if (message.includes('complete')) report({ inventory, message }); };", {
        document, CosySearch, setTimeout, clearTimeout, report: resolve,
    });

    const files = Array.from({ length: 501 }, (_, i) => ({
        name: `cosy_fixture_${i}.png`, lastModified: Date.UTC(2025, 0, 1), size: 64,
    }));
    let timer;
    try {
        change({ currentTarget: { files, set value(_) { files.length = 0; } } });
        const result = await Promise.race([
            promise,
            new Promise((_, reject) => { timer = setTimeout(() => reject(new Error("No scan result")), 450); }),
        ]);
        assert.equal(result.inventory.length, 501);
        assert.match(result.message, /501 files checked/);
    } finally {
        clearTimeout(timer);
    }
});

test("input names and extensionless queue files survive a folder scan", () => {
    const prefix = "cosy_0123456789abcdef0123456789abcdef_";
    const inspect = name => CosySearch.detect({ name, size: 42, lastModified: 0 });
    assert.equal(inspect(prefix+"9_file").evidence, "input");
    assert.equal(inspect(prefix+"9_image").kind, "unknown");
    assert.equal(inspect(prefix+"9").evidence, "queue");
    assert.equal(inspect(prefix+"9.png").evidence, "prefix");
    assert.equal(inspect(prefix+"9_file.mp4").kind, "video");
    assert.equal(inspect("cosy_personal_file"), null);
    assert.equal(inspect(prefix+"9_file.txt"), null);
});

test("a fresh scan resets old filters and a local calendar cutoff includes the boundary", () => {
    const fields = {};
    const document = { getElementById(id) {
        return fields[id] ??= { value: "", addEventListener() {} };
    }};
    const code = readFileSync(require.resolve("../site.js"), "utf8");
    const result = runInNewContext(code + `
        paint = () => {};
        el("search").value = "stale";
        resetFilters();
        show([{name:"a.png", size:1, date:"2025-01-01",evidence:"prefix"},
              {name:"undated.png", size:4, date:"",evidence:"prefix"},
              {name:"b.png", size:2, date:"2025-01-02",evidence:"prefix"}], "ok");
        const all = matches.length;
        el("since").value = "2025-01-02";
        filter();
        [all, matches.length, matches[0].name].join(",");
    `, { document, CosySearch, clearTimeout });
    assert.equal(result, "3,1,b.png");
});
