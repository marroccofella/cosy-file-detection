const { test } = require("node:test");
const assert = require("node:assert/strict");
const { compile, detect } = require("../search.js");
const date = Date.UTC(2025, 0, 15, 1);

const media = (name, folder = "output") => ({
    name, size: 1024, webkitRelativePath: folder + "/" + name, lastModified: date,
});

test("queue patterns, prefix matches and unrelated files are separate", () => {
    assert.equal(detect(media("Cosy_0123456789abcdef0123456789abcdef_4_00001_.PNG")).evidence, "queue");
    assert.equal(detect(media("cosy_01234567-89ab-cdef-0123-456789abcdef_2_00007_.mp4")).evidence, "queue");
    assert.equal(detect(media("cosy_example.png")).evidence, "prefix");
    assert.equal(detect(media("old_cosy_example.png")).evidence, "other");
    assert.equal(detect(media("cosy_notes.txt")), null);
});

test("search matches multiple terms, folders, quotes and typed filters", () => {
    const item = detect(media("Wide landscape.PNG", "Shared/Example"));
    assert.equal(compile('example "wide landscape" ext:.PNG date:2025-01 type:image')(item), true);
    assert.equal(compile('example "wide landscape" ext:jpg')(item), false);
    assert.equal(compile('shared date:2024')(item), false);
    assert.equal(compile('landscape type:video')(item), false);
    assert.equal(compile(' " " ')({ name: "Example" }), true);
});

test("the same matcher works with the local gallery metadata", () => {
    const row = { name: "Studio_01.flac", mime: "audio/flac", date: "2026-12-01T09:30:00+00:00" };
    assert.equal(compile("studio ext:flac type:audio date:2026-12-01")(row), true);
    const archive = { name: "Image 001", mime: "image/png", date: "2026-11-30", kind: "compact" };
    assert.equal(compile("type:image 001")(archive), true);
});

