// SPDX-License-Identifier: Apache-2.0
"use strict";

const fs = require("node:fs");
const { chromium } = require("/opt/mesh-proof-browser/node_modules/playwright-core");
const WebSocket = require("/opt/meshcentral/node_modules/ws");

const [operation, device] = process.argv.slice(2);
const token = fs.readFileSync(3, "utf8").trim();
const powerCommands = { on: 302, off: 308, cycle: 310, "pxe-boot": 316 };
let stage = "minting the local MeshCentral login";

async function power() {
  stage = "querying the configured AMT device";
  const socket = new WebSocket("wss://127.0.0.1/control.ashx?auth=" + encodeURIComponent(token),
    { rejectUnauthorized: false });
  let sequence = 0;
  async function request(action, fields = {}) {
    const responseid = "labgrid" + sequence++;
    return new Promise((resolve, reject) => {
      function receive(raw) {
        const message = JSON.parse(raw);
        if (message.responseid !== responseid) return;
        clearTimeout(timer);
        socket.off("message", receive);
        resolve(message);
      }
      const timer = setTimeout(() => {
        socket.off("message", receive);
        reject(new Error("MeshCentral reply timed out"));
      }, 5000);
      socket.on("message", receive);
      socket.send(JSON.stringify({ action, responseid, ...fields }));
    });
  }
  async function state() {
    const reply = await request("nodes");
    const node = Object.values(reply.nodes).flat().find(item => item._id === device);
    if (node?.name !== "Latitude 5540" || node.intelamt?.tls !== 1) throw new Error("Device mismatch");
    if (![1, 2, 3, 4, 5, 6, 8].includes(node.pwr)) throw new Error("Unknown power state");
    return node.pwr;
  }
  const isOff = value => [5, 6, 8].includes(value);
  try {
    await new Promise((resolve, reject) => {
      socket.once("open", resolve);
      socket.on("error", reject);
    });
    const before = await state();
    if (operation === "status") {
      console.log(before === 1 ? "on" : isOff(before) ? "off" : "sleep");
      return;
    }
    if ((operation === "on" && before === 1) || (operation === "off" && isOff(before))) return;
    stage = "requesting the Latitude AMT power transition";
    const actiontype = operation === "pxe-boot" && isOff(before) ? 315 :
      operation === "cycle" && before !== 1 ? 302 : powerCommands[operation];
    const reply = await request("poweraction", { nodeids: [device], actiontype });
    if (reply.result !== "ok") throw new Error("AMT power request rejected");
    const expected = actiontype === 308 ? isOff : value => value === 1;
    if ([302, 308, 315].includes(actiontype)) {
      for (let attempt = 0; attempt < 15; attempt++) {
        await new Promise(resolve => setTimeout(resolve, 2000));
        if (expected(await state())) return;
      }
      throw new Error("AMT did not confirm the new power state");
    }
  } finally {
    socket.terminate();
  }
}

async function run() {
  if (!/^[a-zA-Z0-9@$=]{60,250}$/.test(token)) {
    throw new Error("No login token");
  }
  if (operation === "status" || Object.hasOwn(powerCommands, operation)) {
    await power();
    return;
  }
  stage = "opening MeshCentral on loopback";
  const browser = await chromium.launch({
    executablePath: "/bin/chromium-headless-shell",
    args: ["--disable-dev-shm-usage", "--disable-background-networking", "--disable-gpu"],
  });
  for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"]) {
    process.once(signal, () => void browser.close());
  }
  try {
    const page = await browser.newPage({ ignoreHTTPSErrors: true });
    await page.goto("https://127.0.0.1/?login=" + encodeURIComponent(token), {
      waitUntil: "domcontentloaded",
    });
    await page.evaluate(() => history.replaceState(null, "", "/"));
    stage = "identifying the configured AMT device";
    try {
      await page.waitForFunction(id =>
        typeof nodes !== "undefined" &&
        nodes.some(node => node._id === id),
      device, { timeout: 45000 });
    } catch {
      const state = await page.evaluate(id => ({
        connected: typeof meshserver !== "undefined" && meshserver?.State === 2,
        devices: typeof nodes !== "undefined" && Array.isArray(nodes) ? nodes.length : 0,
        matched: typeof nodes !== "undefined" && Array.isArray(nodes) && nodes.some(node => node._id === id),
      }), device);
      console.error(`MeshCentral browser connected=${state.connected} visible_devices=${state.devices} latitude_matched=${state.matched}`);
      throw new Error("Pinned Latitude unavailable");
    }

    if (operation === "install" || operation === "install-probe") {
      stage = "running the Latitude nightly installer";
      const closeOnEof = () => void browser.close().catch(() => {});
      process.stdin.resume();
      process.stdin.once("end", closeOnEof);
      try {
        await require("./nightly-installer.cjs").install(page, device, operation === "install-probe");
      } finally {
        process.stdin.off("end", closeOnEof);
        process.stdin.pause();
      }
      return;
    }
    if (operation === "boot-preflight" || operation === "boot-check") {
      stage = "checking for a blocked Latitude boot";
      await page.evaluate(id => gotoDevice(id, 11), device);
      await require("./boot-screen.cjs").watchBoot(page, operation === "boot-preflight" ? 12000 : 35000);
      return;
    }
    if (operation === "screenshot") {
      stage = "opening the Latitude AMT KVM";
      await page.evaluate(id => gotoDevice(id, 11), device);
      await page.locator("#connectbutton1h").click({ timeout: 8000 });
      await page.waitForFunction(() => typeof desktop !== "undefined" && desktop?.State === 3,
        null, { timeout: 12000 });
      // Wait for a drawn frame after redirection connects.
      stage = "capturing the AMT framebuffer";
      await page.waitForFunction(() => {
        const canvas = document.getElementById("Desk");
        if (!canvas || !canvas.width || !canvas.height) return false;
        const sample = new OffscreenCanvas(32, 32);
        const context = sample.getContext("2d");
        context.drawImage(canvas, 0, 0, 32, 32);
        const pixels = context.getImageData(0, 0, 32, 32).data;
        return pixels.some((pixel, index) => index % 4 !== 3 && pixel > 12);
      }, null, { polling: 300, timeout: 12000 });
      const base64 = await page.locator("#Desk").evaluate(canvas => canvas.toDataURL().split(",")[1]);
      process.stdout.write(Buffer.from(base64, "base64"));
      return;
    }
    if (operation === "sol") {
      stage = "opening the Latitude AMT serial port";
      await page.exposeFunction("labgridReadSerial", data => new Promise(resolve => {
        process.stdout.write(Buffer.from(data, "latin1"), resolve);
      }));
      await page.evaluate(id => {
        gotoDevice(id, 12);
        connectTerminal(null, 2);
        // Forward the original byte stream before the browser renders it.
        terminal.m.ProcessData = data => void window.labgridReadSerial(data);
      }, device);
      await page.waitForFunction(() => terminal?.State === 3, null, { timeout: 12000 });
      process.stderr.write("Latitude AMT SOL connected\n");
      // This is a read-only console. Keep the viewer open while SSH has input.
      process.stdin.resume();
      await Promise.race([
        new Promise(resolve => process.stdin.once("end", resolve)),
        page.waitForFunction(() => !terminal || terminal.State === 0, null, { timeout: 0 }),
      ]);
      process.stdin.pause();
      return;
    }
  } finally {
    await browser.close();
  }
}

run().catch(() => {
  // Browser errors can include the login URL. Keep those out of the console.
  console.error(`Latitude ${operation} failed while ${stage}`);
  process.exitCode = 1;
});
