import assert from "node:assert/strict";
import { readFile, stat } from "node:fs/promises";
import { test } from "node:test";

test("Next static export contains the application shell without a server", async () => {
  const html = await readFile(
    new URL("../out/index.html", import.meta.url),
    "utf8",
  );
  assert.match(html, /Spine Platform/);
  assert.match(html, /<html lang="en"/);
  await stat(new URL("../out/404.html", import.meta.url));
  assert.doesNotMatch(html, /AKIA[A-Z0-9]{16}|-----BEGIN .*PRIVATE KEY-----/);
});
