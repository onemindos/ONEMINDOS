// SPDX-License-Identifier: Apache-2.0
"use strict";

const { execFileSync } = require("node:child_process");

function lines(png) {
  const table = execFileSync("/usr/bin/tesseract", ["stdin", "stdout", "--psm", "6", "tsv"], {
    input: Buffer.from(png, "base64"), timeout: 5000, stdio: ["pipe", "pipe", "ignore"],
  }).toString();
  const groups = new Map();
  for (const row of table.split("\n").slice(1)) {
    const fields = row.split("\t");
    if (fields[0] !== "5" || !fields[11]?.trim()) continue;
    const key = fields.slice(1, 5).join("/");
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push({ text: fields[11], x: +fields[6], y: +fields[7], w: +fields[8], h: +fields[9] });
  }
  return [...groups.values()].map(words => ({ words, text: words.map(word => word.text).join(" ").toLowerCase() }));
}

function bootBlock(rows) {
  const match = (reason, pattern) => {
    for (const row of rows) {
      const hit = row.text.match(pattern);
      if (!hit) continue;
      const start = row.text.slice(0, hit.index).trim().split(/\s+/).filter(Boolean).length;
      const words = row.words.slice(start, start + hit[0].trim().split(/\s+/).length);
      return { reason, selected: { words } };
    }
  };
  return match("admin-unlock", /^(?:onemind )?admin unlock\b/) ||
    match("dell-boot-menu", /\bonboard nic\s*\(ipv[46]\b|^one[- ]time boot(?: menu| options)?\s*$/) ||
    match("bios-setup", /^(?:dell (?:latitude 5540 )?)?(?:bios setup|system setup)(?:\s|$)/) ||
    (rows.some(row => /\bapply changes\b/.test(row.text)) &&
      match("bios-setup", /^boot configuration\b/));
}

async function readFrame(page) {
  try {
    if (!await page.evaluate(() => desktop?.State === 3)) {
      const connect = page.locator("#connectbutton1h");
      if (await connect.isVisible()) await connect.click({ timeout: 1500 });
      return null;
    }
    const png = await page.locator("#Desk").evaluate(canvas =>
      canvas.width && canvas.height ? canvas.toDataURL().split(",")[1] : null,
    null, { timeout: 2000 });
    return png ? { png, rows: lines(png) } : null;
  } catch (error) {
    if (page.isClosed()) throw error;
    return null;
  }
}

async function screenEvidence(page, name, png, selected, reason) {
  const x = Math.min(...selected.words.map(word => word.x));
  const y = Math.min(...selected.words.map(word => word.y));
  const w = Math.max(...selected.words.map(word => word.x + word.w)) - x;
  const h = Math.max(...selected.words.map(word => word.y + word.h)) - y;
  const crop = await page.evaluate(async ({ png, x, y, w, h }) => {
    const picture = new Image();
    picture.src = "data:image/png;base64," + png;
    await picture.decode();
    const canvas = new OffscreenCanvas(w, h);
    canvas.getContext("2d").drawImage(picture, x, y, w, h, 0, 0, w, h);
    const blob = await canvas.convertToBlob({ type: "image/png" });
    const bytes = new Uint8Array(await blob.arrayBuffer());
    return btoa(Array.from(bytes, b => String.fromCharCode(b)).join(""));
  }, { png, x, y, w, h });
  console.log(JSON.stringify({ name, png: crop, reason }));
}

async function assertBootScreen(page, frame) {
  const blocked = frame && bootBlock(frame.rows);
  if (!blocked) return;
  await screenEvidence(page, "boot-blocked", frame.png, blocked.selected, blocked.reason);
  console.error("Latitude boot needs Zeus: " + blocked.reason);
  throw new Error("Latitude boot blocked by the visible screen");
}

async function watchBoot(page, milliseconds) {
  const deadline = Date.now() + milliseconds;
  let connected = false;
  do {
    const frame = await readFrame(page);
    await assertBootScreen(page, frame);
    connected ||= Boolean(frame);
    await page.waitForTimeout(1000);
  } while (Date.now() < deadline);
  if (!connected) throw new Error("Latitude KVM showed no frame during the boot check");
}

module.exports = { assertBootScreen, readFrame, screenEvidence, watchBoot };
