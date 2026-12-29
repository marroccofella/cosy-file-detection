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
    runInNewContext(code + "\nshow = (inventory, message) => report({ inventory, message });", {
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
