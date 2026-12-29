const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const { detect } = require("../search.js");

const make = (name, lastModified) => ({ name, lastModified, size: 16 });
test("an invalid timestamp does not abort a folder inventory", () => {
    assert.equal(detect(make("sample.png", NaN)).date, "");
});

test("sorting uses the full modification timestamp", () => {
    const early = detect(make("early.png", Date.UTC(2025, 2, 2, 10)));
    const late = detect(make("late.png", Date.UTC(2025, 2, 2, 11)));
    const script = readFileSync(require.resolve("../site.js"), "utf8");
    const start = script.indexOf("    const sorts = {");
    const end = script.indexOf("    page = 1;", start);
    const names = runInNewContext(script.slice(start, end) + "\nmatches.map(item => item.name).join(',')", {
        matches: [early, late], el: () => ({ value: "recent" }),
    });
    assert.equal(names, "late.png,early.png");
});
