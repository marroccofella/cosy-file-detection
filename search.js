"use strict";

const CosySearch = (() => {
    const normalize = value => String(value ?? "").normalize("NFKC").toLowerCase();
    const mediaKinds = {
        image: "png jpg jpeg webp gif bmp avif tif tiff svg",
        video: "mp4 m4v mov webm mkv avi",
        audio: "wav mp3 flac ogg m4a aac opus",
    };
    const extensions = new Map(Object.entries(mediaKinds).flatMap(([kind, list]) =>
        list.split(" ").map(extension => [extension, kind])
    ));
    const extensionOf = name => normalize(name).match(/\.([a-z0-9]+)$/)?.[1] ?? "";

    function compile(query) {
        const tokens = normalize(query).match(/(?:[^\s"]|"[^"]*(?:"|$))+/g) ?? [];
        const terms = tokens.map(token => {
            const field = token.match(/^(ext|type|date):/);
            return {
                field: field?.[1],
                value: (field ? token.slice(field[0].length) : token).replaceAll('"', "").trim(),
            };
        }).filter(term => term.value);

        if (!terms.length) return () => true;
        return item => {
            const extension = item.extension ?? extensionOf(item.name);
            const kind = item.mime?.split("/")[0] ?? item.kind ?? extensions.get(extension);
            const date = item.date?.slice(0, 10) ?? "";
            const text = normalize([item.name, item.path, date, kind, extension].filter(Boolean).join(" "));
            return terms.every(({ field, value }) => {
                switch (field) {
                    case "ext": return extension === value.replace(/^\./, "");
                    case "type": return kind === value;
                    case "date": return date.startsWith(value);
                    default: return text.includes(value);
                }
            });
        };
    }

    function detect(file) {
        const extension = extensionOf(file.name);
        const filename = normalize(file.name);
        const candidate = filename.startsWith("cosy_");
        const tail = filename.match(/^cosy_(?:[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})_(\d+(?:_\d+_?|_image|_file)?)(?:\.[a-z0-9]+)?$/)?.[1];
        const input = tail && /_(image|file)$/.test(tail);
        const queue = tail && (!extension || /^\d+_\d+_?$/.test(tail));
        const kind = extensions.get(extension) || (tail && !extension ? "unknown" : null);
        if (!kind) return null;
        const stamp = new Date(file.lastModified);
        const modified = stamp.getTime();
        const validDate = Number.isFinite(modified);
        const twoDigits = number => String(number).padStart(2, "0");
        return {
            name: file.name,
            path: file.webkitRelativePath || file.name,
            size: file.size,
            date: validDate ? [String(stamp.getFullYear()).padStart(4, "0"), twoDigits(stamp.getMonth() + 1), twoDigits(stamp.getDate())].join("-") : "",
            modified: validDate ? modified : null,
            kind,
            extension,
            evidence: input ? "input" : queue ? "queue" : candidate ? "prefix" : "other",
        };
    }

    return { compile, detect };
})();
if (typeof module !== "undefined") module.exports = CosySearch;

