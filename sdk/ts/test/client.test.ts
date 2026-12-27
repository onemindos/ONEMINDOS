// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import {
  AmbiguousResultError, ExpiredError, NetworkError, NotFoundError, OneMind, OneMindError, PermissionDeniedError, normalizeHubUrl,
  needsUpdate, PROTOCOL_HEADER, PROTOCOL_MAX_HEADER, PROTOCOL_MIN_HEADER, PROTOCOL_VERSION, protocolRange,
  UnexpectedResponseError, UpgradeRequiredError, type OneMindEvent,
} from "../src/index.js";

const TOKEN = "test-token-0123456789abcdef";
type Handler = (url: string, init: RequestInit) => Response | Promise<Response>;

function client(h: Handler, extra: Partial<ConstructorParameters<typeof OneMind>[0]> = {}) {
  const calls: { url: string; init: RequestInit }[] = [];
  const om = new OneMind({
    baseUrl: "http://localhost:8080/",
    token: TOKEN,
    sleep: async () => {},
    fetch: (async (url: string, init: RequestInit) => {
      calls.push({ url, init });
      return h(url, init);
    }) as typeof fetch,
    ...extra,
  });
  return { om, calls };
}

const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });

const action = (state: string, decidedBy?: string) => ({
  id: "a1", type: "app.install", params: { app_id: "x" }, state, idempotency_key: "k",
  requested_by: { id: "hermes", kind: "agent", role: "agent" }, created_at: "t", updated_at: "t", expires_at: "t",
  decided_by: decidedBy ? { id: decidedBy, kind: "person", role: "owner" } : null, decided_at: null, result: null, version: 2,
});

describe("actions.request", () => {
  it("reuses expires_at for one idempotency key even when the hub clock moves on", async () => {
    let tick = 0;
    const bodies: { idempotency_key: string; expires_at: string }[] = [];
    const { om } = client((url, init) => {
      const headers = { date: new Date(Date.now() + 5000 * ++tick).toUTCString() };
      if (url.endsWith("/v1/instance")) return json(200, { name: "x", version: "0", hub_node_id: null }, headers);
      bodies.push(JSON.parse(String(init.body)));
      return json(201, action("awaiting_approval"), headers);
    });
    await om.actions.request({ type: "app.install", appId: "x", idempotencyKey: "k1" });
    await om.actions.request({ type: "app.install", appId: "x", idempotencyKey: "k1" });
    await om.actions.request({ type: "app.install", appId: "x", idempotencyKey: "k2" });
    await om.actions.request({ type: "app.install", appId: "x" });
    await om.actions.request({ type: "app.install", appId: "x" });
    expect(bodies[0]!.expires_at).toBe(bodies[1]!.expires_at);
    expect(bodies[2]!.expires_at).not.toBe(bodies[0]!.expires_at);
    expect(bodies[3]!.idempotency_key).not.toBe(bodies[4]!.idempotency_key);
  });
});

describe("transport", () => {
  it("retries GET on 503 and maps typed errors", async () => {
    let n = 0;
    const { om, calls } = client((url) => {
      if (url.endsWith("/v1/nodes")) return ++n < 3 ? new Response("", { status: 503 }) : json(200, [{ node_id: "a" }]);
      if (url.endsWith("/v1/nodes/x")) return json(404, { error: "not_found", message: "no such node" });
      if (url.endsWith("/v1/instance")) return new Response("<html>", { status: 200 });
      return json(418, { error: "brand_new", message: "newer gateway" });
    });
    expect(await om.nodes.list()).toEqual([{ node_id: "a" }]);
    expect(n).toBe(3);
    expect((calls[0]!.init.headers as Record<string, string>).Authorization).toBe(`Bearer ${TOKEN}`);
    expect(new Headers(calls[0]!.init.headers).get("OneMind-Errors")).toBe("2");
    await expect(om.nodes.get("x")).rejects.toBeInstanceOf(NotFoundError);
    await expect(om.instance.get()).rejects.toBeInstanceOf(UnexpectedResponseError);
    const e = await om.apps.list().catch((x) => x);
    expect(e).toBeInstanceOf(OneMindError);
    expect(e.code).toBe("brand_new");
  });

  it("never prints the token", async () => {
    const { om } = client(() => {
      throw new TypeError(`connect failed ${TOKEN}`);
    }, { retries: 1 });
    expect(String(om)).toBe("OneMind(hub=http://localhost:8080, principal=?)");
    const e = await om.healthz().catch((x) => x);
    expect(e).toBeInstanceOf(NetworkError);
    expect(String(e)).not.toContain(TOKEN);
  });

  it("warns once for plain http to a non-local hub", async () => {
    const warnings: string[] = [];
    const { om } = client(() => json(200, { ok: true }), { baseUrl: "hub.example:8080", onWarning: (m) => warnings.push(m) });
    await om.healthz();
    await om.healthz();
    expect(om.baseUrl).toBe("http://hub.example:8080");
    expect(warnings).toHaveLength(1);
    expect(normalizeHubUrl("https://hub.local/")).toBe("https://hub.local");
    expect(() => normalizeHubUrl("ftp://x")).toThrow();
  });
});

describe("actions", () => {
  it("reuses one idempotency key across retries and uses the hub clock", async () => {
    const keys: string[] = [];
    const hubAhead = new Date(Date.now() + 3600_000).toUTCString();
    const { om } = client((url, init) => {
      if (url.endsWith("/v1/instance")) return json(200, { name: "x", version: "0", hub_node_id: null }, { date: hubAhead });
      const b = JSON.parse(String(init.body));
      keys.push(b.idempotency_key);
      if (keys.length === 1) return new Response("", { status: 502 });
      expect(Date.parse(b.expires_at) - Date.now()).toBeGreaterThan(24 * 3600_000 + 50 * 60_000);
      return json(201, { ...action("awaiting_approval"), idempotency_key: b.idempotency_key });
    });
    const a = await om.actions.request({ type: "app.install", appId: "ntfy" });
    expect(a.state).toBe("awaiting_approval");
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBe(keys[1]);
  });

  it("approve is never retried blindly and is confirmed only by read-back", async () => {
    for (const [principal, decidedBy, ok] of [["owner", "owner", true], ["owner", "other", false], [undefined, "owner", false]] as const) {
      let posts = 0;
      const { om } = client((_u, init) => {
        if (init.method === "POST") {
          posts++;
          return new Response("", { status: 502 });
        }
        return json(200, action("succeeded", decidedBy));
      }, { principal });
      const res = await om.actions.approve("a1").catch((x) => x);
      expect(posts).toBe(1);
      if (ok) expect(res.state).toBe("succeeded");
      else {
        expect(res).toBeInstanceOf(AmbiguousResultError);
        expect(res.action.state).toBe("succeeded");
      }
    }
    const { om } = client(() => json(409, { error: "expired", message: "too late" }));
    await expect(om.actions.deny("a1")).rejects.toBeInstanceOf(ExpiredError);
  });

  it("wait polls until terminal", async () => {
    const states = ["awaiting_approval", "accepted", "succeeded"];
    let i = 0;
    const { om } = client(() => json(200, action(states[Math.min(i++, 2)]!, "owner")));
    const seen: string[] = [];
    const a = await om.actions.wait("a1", { onChange: (x) => seen.push(x.state) });
    expect(a.state).toBe("succeeded");
    expect(seen).toEqual(states);
  });
});

describe("events", () => {
  it("parses SSE, resumes with Last-Event-ID and stops when the handler throws", async () => {
    const seenLast: string[] = [];
    let conn = 0;
    const transport = async function* (_url: string, headers: Record<string, string>) {
      expect(new Headers(headers).get("OneMind-Errors")).toBe("2");
      seenLast.push(headers["Last-Event-ID"] ?? "");
      conn++;
      if (conn === 1) {
        yield "retry: 10\n\n: keepalive\n\nid: 7\nevent: action.requested\ndata: {\"id\":\"7\",\"type\":\"action.requested\",\"subject\":{\"action_id\":\"a1\"}}\n";
        yield "\n";
        return;
      }
      yield "id: 8\r\nevent: action.state_changed\r\ndata: {\"id\":\"8\",\"type\":\"action.state_changed\",\"data\":{\"to\":\"accepted\"}}\r\n\r\n";
    };
    const { om } = client(() => json(200, {}));
    const got: OneMindEvent[] = [];
    const stop = new Error("enough");
    const err = await om.events
      .subscribe({ types: ["action.*"], transport }, (e) => {
        got.push(e);
        if (got.length === 2) throw stop;
      })
      .catch((x) => x);
    expect(err).toBe(stop);
    expect(got.map((e) => e.id)).toEqual(["7", "8"]);
    expect(seenLast).toEqual(["", "7"]);
  });

  it("reads a real fetch stream and rejects on 404", async () => {
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(new TextEncoder().encode("id: 1\nevent: audit.appended\ndata: {\"id\":\"1\",\"type\":\"audit.appended\"}\n\n"));
        c.close();
      },
    });
    let n = 0;
    const { om } = client(() => (n++ === 0 ? new Response(body, { status: 200 }) : json(404, { error: "not_found", message: "x" })));
    const got: string[] = [];
    await expect(om.events.subscribe({}, (e) => void got.push(e.type))).rejects.toBeInstanceOf(NotFoundError);
    expect(got).toEqual(["audit.appended"]);
  });
});

describe("legacy", () => {
  const headers = { "content-type": "application/x-ndjson; charset=utf-8" };
  const chat = { allow_action_request: false, intent: "chat", timezone: "UTC" } as const;
  const bytes = (s: string) => new TextEncoder().encode(s);
  const line = (type: string, fields: object) => JSON.stringify({ type, ...fields }) + "\n";

  it("yields a complete line before the response ends and preserves split UTF-8 characters", async () => {
    let source!: ReadableStreamDefaultController<Uint8Array>;
    const body = new ReadableStream<Uint8Array>({ start: (c) => { source = c; } });
    const { om, calls } = client(() => new Response(body, { headers }));
    const stream = om.legacy.turn({ ...chat, prompt: "Review" }, "turn-key")[Symbol.asyncIterator]();
    const chunk = bytes(line("text", { text: "Résumé" }));
    const split = chunk.indexOf(0xc3) + 1;
    const next = stream.next();
    source.enqueue(chunk.subarray(0, split));
    source.enqueue(chunk.subarray(split));
    expect(await next).toEqual({ done: false, value: { type: "text", text: "Résumé" } });
    expect(calls[0]?.url).toBe("http://localhost:8080/v1/legacy/turns");
    expect(calls[0]?.init.method).toBe("POST");
    expect(JSON.parse(String(calls[0]?.init.body))).toEqual({ ...chat, prompt: "Review" });
    const requestHeaders = new Headers(calls[0]?.init.headers);
    expect(requestHeaders.get("accept")).toBe("application/x-ndjson");
    expect(requestHeaders.get("authorization")).toBe(`Bearer ${TOKEN}`);
    expect(requestHeaders.get("idempotency-key")).toBe("turn-key");
    expect(requestHeaders.get(PROTOCOL_HEADER)).toBe(String(PROTOCOL_VERSION));
    source.enqueue(bytes(line("done", { conversation_id: "chat-1" })));
    expect(await stream.next()).toEqual({ done: false, value: { type: "done", conversation_id: "chat-1" } });
    expect(await stream.next()).toEqual({ done: true, value: undefined });
    expect(body.locked).toBe(false);
  });

  it("releases the stream if the consumer stops after the first event", async () => {
    let cancelled = false;
    const body = new ReadableStream<Uint8Array>({
      start: (source) => source.enqueue(bytes(line("text", { text: "Hi" }))),
      cancel: () => { cancelled = true; },
    });
    const { om, calls } = client(() => new Response(body, { headers }));
    for await (const event of om.legacy.turn({ ...chat, prompt: "Hello" }, "turn-key")) {
      expect(event.type).toBe("text");
      break;
    }
    expect(cancelled).toBe(true);
    expect(body.locked).toBe(false);
    expect(calls[0]?.init.signal?.aborted).toBe(true);
  });

  it("aborts an outstanding read and releases its reader", async () => {
    let cancelled = false;
    const body = new ReadableStream<Uint8Array>({
      start: (source) => source.enqueue(bytes(line("text", { text: "Hi" }))),
      cancel: () => { cancelled = true; },
    });
    const stop = new AbortController();
    const { om } = client(() => new Response(body, { headers }));
    const stream = om.legacy.turn({ ...chat, prompt: "Hello" }, "turn-key", stop.signal)[Symbol.asyncIterator]();
    expect((await stream.next()).value).toEqual({ type: "text", text: "Hi" });
    const next = stream.next();
    const reason = new DOMException("Cancelled", "AbortError");
    stop.abort(reason);
    await expect(next).rejects.toBe(reason);
    expect(cancelled).toBe(true);
    expect(body.locked).toBe(false);
  });

  it("discards buffered events when the caller aborts between yields", async () => {
    const stop = new AbortController();
    const body = line("text", { text: "first" }) + line("text", { text: "second" });
    const { om } = client(() => new Response(body, { headers }));
    const stream = om.legacy.turn({ ...chat, prompt: "Hello" }, "turn-key", stop.signal)[Symbol.asyncIterator]();
    expect((await stream.next()).value).toEqual({ type: "text", text: "first" });
    stop.abort();
    await expect(stream.next()).rejects.toMatchObject({ name: "AbortError" });
  });

  it("maps a gateway refusal and an incomplete turn to the SDK's errors", async () => {
    const refused = client(() => json(403, { error: "permission_denied", message: "Legacy is disabled" }));
    await expect(refused.om.legacy.turn({ ...chat, prompt: "Hello" }, "turn-key")[Symbol.asyncIterator]().next())
      .rejects.toBeInstanceOf(PermissionDeniedError);
    expect(refused.calls).toHaveLength(1);

    const interrupted = client(() => new Response(line("text", { text: "Hi" }), { headers }));
    const stream = interrupted.om.legacy.turn({ ...chat, prompt: "Hello" }, "turn-key")[Symbol.asyncIterator]();
    expect((await stream.next()).value).toEqual({ type: "text", text: "Hi" });
    await expect(stream.next()).rejects.toBeInstanceOf(NetworkError);
    expect(interrupted.calls).toHaveLength(1);
  });

  it("refreshes once after a 401 and keeps the turn key on the second request", async () => {
    let token = "previous";
    let refreshes = 0;
    const { om, calls } = client((_url, init) => {
      if (new Headers(init.headers).get("authorization") === "Bearer previous") {
        return json(401, { error: "unauthenticated", message: "Sign in again" });
      }
      return new Response(line("error", { error: "legacy_unavailable", message: "Model unavailable" }), { headers });
    }, {
      token: {
        token: () => token,
        onUnauthenticated: async () => { refreshes++; token = "refreshed"; return true; },
      },
    });
    const events = [];
    for await (const event of om.legacy.turn({ ...chat, prompt: "Hello" }, "turn-key")) events.push(event);
    expect(events).toEqual([{ type: "error", error: "legacy_unavailable", message: "Model unavailable" }]);
    expect(refreshes).toBe(1);
    expect(calls.map(({ init }) => new Headers(init.headers).get("idempotency-key"))).toEqual(["turn-key", "turn-key"]);
  });

  it("encodes the caller's briefing timezone", async () => {
    const { om, calls } = client(() => json(200, { text: "Good morning" }));
    expect(await om.legacy.briefing("America/New_York")).toEqual({ text: "Good morning" });
    expect(calls[0]?.url).toBe("http://localhost:8080/v1/legacy/briefing?timezone=America%2FNew_York");
  });

  it("asks Legacy to word the brief only when the caller says so", async () => {
    const { om, calls } = client(() => json(200, { text: "Good evening" }));
    await om.legacy.briefing(undefined, { words: "legacy" });
    await om.legacy.briefing();
    expect(calls.map(({ url }) => url)).toEqual([
      "http://localhost:8080/v1/legacy/briefing?words=legacy",
      "http://localhost:8080/v1/legacy/briefing",
    ]);
  });
});

describe("legacy speak", () => {
  it("posts the text and returns the WAV audio, and turns a refusal into a typed error", async () => {
    const { om, calls } = client(() => new Response("RIFFxxxxWAVE", { status: 200, headers: { "content-type": "audio/wav" } }));
    const audio = await om.legacy.speak("All quiet.");
    expect(audio.type).toBe("audio/wav");
    expect(calls[0]?.url).toBe("http://localhost:8080/v1/legacy/speak");
    expect(calls[0]?.init.method).toBe("POST");
    expect(JSON.parse(String(calls[0]?.init.body))).toEqual({ text: "All quiet." });
    expect(new Headers(calls[0]?.init.headers).get("accept")).toBe("audio/wav");
    const none = client(() => json(503, { error: "unavailable", message: "The box has no voice engine set up" }));
    await expect(none.om.legacy.speak("x")).rejects.toMatchObject({ status: 503, code: "unavailable" });
  });
});

describe("moments", () => {
  it("reads the rail, previews a mode and dismisses for the caller only", async () => {
    const rail = { mode: "calm", moments: [], held: 0, more: 0 };
    const { om, calls } = client(() => json(200, rail));
    expect(await om.me.moments.list()).toEqual(rail);
    await om.me.moments.list("focus");
    await om.me.moments.dismiss("mom_0123456789abcdef01234567", "kind");
    await om.me.moments.settings.save({ push_limit: 1, muted: ["photos"] });
    expect(calls.map(({ url, init }) => `${init.method} ${url}`)).toEqual([
      "GET http://localhost:8080/v1/me/moments",
      "GET http://localhost:8080/v1/me/moments?mode=focus",
      "POST http://localhost:8080/v1/me/moments/mom_0123456789abcdef01234567/dismiss",
      "PUT http://localhost:8080/v1/me/moments/settings",
    ]);
    expect(JSON.parse(String(calls[2]?.init.body))).toEqual({ scope: "kind" });
  });
});

describe("fromEnv", () => {
  it("prefers the CLI names, then the agent Secret", () => {
    expect(OneMind.fromEnv({ ONEMIND_GATEWAY_URL: "http://gw:8080", ONEMIND_AGENT_TOKEN: "t" }).baseUrl).toBe("http://gw:8080");
    expect(() => OneMind.fromEnv({})).toThrow();
  });
});

describe("fromEnv with ONEMIND_GATEWAY_CA", () => {
  const impl = (om: OneMind) => (om as unknown as { fetchImpl: unknown }).fetchImpl;
  it("uses the caller's fetch over the CA fetch", () => {
    const f = (async () => new Response("[]")) as typeof fetch;
    expect(impl(OneMind.fromEnv({ ONEMIND_GATEWAY_URL: "https://gw:8443", ONEMIND_GATEWAY_CA: "PEM" }, { fetch: f }))).toBe(f);
  });
  it("installs a CA fetch only when the variable is non-empty", () => {
    const caOn = impl(OneMind.fromEnv({ ONEMIND_GATEWAY_URL: "https://gw:8443", ONEMIND_GATEWAY_CA: "PEM" }));
    const empty = impl(OneMind.fromEnv({ ONEMIND_GATEWAY_URL: "https://gw:8443", ONEMIND_GATEWAY_CA: " " }));
    const unset = impl(OneMind.fromEnv({ ONEMIND_GATEWAY_URL: "https://gw:8443" }));
    expect(caOn).not.toBe(unset);
    expect(caOn).not.toBe(empty);
  });
});

describe("me.home (UMB-P07)", () => {
  const home = { version: 3, layout: "desktop", appearance: { theme: "dark" }, dock: [], grid: { order: [], hidden: [] }, widgets: [], seen: {}, updated_at: null };

  it("reads the document with its ETag and saves with If-Match", async () => {
    const { om, calls } = client((url, init) =>
      init.method === "PUT" ? json(200, { ...home, updated_at: "t" }, { etag: '"b"' }) : json(200, home, { etag: '"a"' }));
    const got = await om.me.home.get();
    expect(got.etag).toBe('"a"');
    const saved = await om.me.home.save(got.home as never, got.etag);
    expect(saved.etag).toBe('"b"');
    const put = calls[1]!;
    expect(put.url).toBe("http://localhost:8080/v1/me/home");
    expect((put.init.headers as Record<string, string>)["If-Match"]).toBe('"a"');
  });

  it("a stale ETag is a typed error, not a retry", async () => {
    const { om, calls } = client(() => json(412, { error: "stale_precondition", message: "Home changed elsewhere", reason: "etag_mismatch" }));
    await expect(om.me.home.save(home as never, '"old"')).rejects.toBeInstanceOf(OneMindError);
    expect(calls).toHaveLength(1);
  });
});

describe("notifications.preferences (#841)", () => {
  const doc = { quiet_hours: null, routes: [], digest: { enabled: false, at: "08:00" } };

  it("reads the document with its ETag and saves with If-Match", async () => {
    const { om, calls } = client((_url, init) => init.method === "PUT" ? json(200, doc, { etag: '"b"' }) : json(200, doc, { etag: '"a"' }));
    const got = await om.notifications.preferences.get();
    expect(got.etag).toBe('"a"');
    const saved = await om.notifications.preferences.save(got.prefs, got.etag);
    expect(saved.etag).toBe('"b"');
    expect(calls[1]!.url).toBe("http://localhost:8080/v1/notifications/preferences");
    expect((calls[1]!.init.headers as Record<string, string>)["If-Match"]).toBe('"a"');
  });

  it("a stale ETag is a typed error and is not retried", async () => {
    const { om, calls } = client(() => json(409, { error: "conflict", message: "preferences changed since you read them (ETag mismatch)" }));
    await expect(om.notifications.preferences.save(doc, '"old"')).rejects.toBeInstanceOf(OneMindError);
    expect(calls).toHaveLength(1);
  });
});

describe("network.view", () => {
  it("reads GET /v1/network", async () => {
    const view = { available: true, interfaces: [], gateways: [], dns: ["192.0.2.53"], ports: [], dropped: 0 };
    const { om, calls } = client(() => json(200, view));
    expect((await om.network.view()).dns).toEqual(["192.0.2.53"]);
    expect(calls[0]!.url).toBe("http://localhost:8080/v1/network");
    expect(calls[0]!.init.method).toBe("GET");
  });
  it("reads GET /v1/network/firewall", async () => {
    const view = { available: true, exposure: "lan_and_mesh_only", open_to_anywhere: [], rules: [], chains: [], sets: [], other_tables: [], editable: false, dropped: 0 };
    const { om, calls } = client(() => json(200, view));
    expect((await om.network.firewall()).exposure).toBe("lan_and_mesh_only");
    expect(calls[0]!.url).toBe("http://localhost:8080/v1/network/firewall");
    expect(calls[0]!.init.method).toBe("GET");
  });
  it("asks to open a port, confirms it and removes it (P-09 part 2)", async () => {
    const { om, calls } = client((_url, init) => json(init.method === "DELETE" ? 200 : 202, { id: "act-1", state: "awaiting_approval", removed: true }));
    expect((await om.network.allow({ proto: "tcp", port: 8123, scope: "lan" })).id).toBe("act-1");
    expect(calls[0]!.url).toBe("http://localhost:8080/v1/network/firewall/allow");
    expect(calls[0]!.init.method).toBe("POST");
    expect(JSON.parse(String(calls[0]!.init.body))).toEqual({ proto: "tcp", port: 8123, scope: "lan" });
    await om.network.confirmAllow("act 1");
    expect(calls[1]!.url).toBe("http://localhost:8080/v1/network/firewall/allow/act%201/confirm");
    expect(calls[1]!.init.method).toBe("POST");
    await om.network.removeAllow("act-1");
    expect(calls[2]!.url).toBe("http://localhost:8080/v1/network/firewall/allow/act-1");
    expect(calls[2]!.init.method).toBe("DELETE");
  });
});

describe("protocol generation (sdk/contracts/protocol-versions.md)", () => {
  it("declares its generation on every request", async () => {
    const { om, calls } = client(() => json(200, { name: "x", version: "0", hub_node_id: null }));
    await om.instance.get();
    expect((calls[0]!.init.headers as Record<string, string>)[PROTOCOL_HEADER]).toBe(String(PROTOCOL_VERSION));
  });

  it("turns upgrade_required into UpgradeRequiredError without retrying", async () => {
    const body = { error: "upgrade_required", reason: "protocol_too_old", message: "Update the app." };
    const { om, calls } = client(() => json(400, body, { [PROTOCOL_MIN_HEADER]: "9", [PROTOCOL_MAX_HEADER]: "9" }));
    const err = await om.instance.get().catch((e: unknown) => e);
    expect(err).toBeInstanceOf(UpgradeRequiredError);
    expect((err as UpgradeRequiredError).reason).toBe("protocol_too_old");
    expect(calls).toHaveLength(1);
  });

  it("reads the hub's range from any answer", () => {
    const h = (min?: string, max?: string) => new Headers({ ...(min ? { [PROTOCOL_MIN_HEADER]: min } : {}), ...(max ? { [PROTOCOL_MAX_HEADER]: max } : {}) });
    expect(protocolRange(h("1", "2"))).toEqual({ min: 1, max: 2 });
    expect(protocolRange(h())).toBeUndefined(); // a hub from before the headers: nothing to say
    expect(protocolRange(h("3", "2"))).toBeUndefined();
    expect(needsUpdate(h(String(PROTOCOL_VERSION + 1), String(PROTOCOL_VERSION + 1)))).toBe(true);
    expect(needsUpdate(h("1", String(PROTOCOL_VERSION)))).toBe(false);
  });

  it("speaks a generation the committed OpenAPI contract serves", async () => {
    // node:fs without Node types (tsconfig "types": []), as gateway-ca.test.ts does.
    const fs: any = await import(/* @vite-ignore */ "node:" + "fs");
    const spec = JSON.parse(fs.readFileSync(new URL("../../openapi/onemind-v1.json", import.meta.url), "utf8"));
    const proto = spec.info["x-onemind-protocol"];
    expect(proto.header).toBe(PROTOCOL_HEADER);
    expect(PROTOCOL_VERSION).toBeLessThanOrEqual(proto.current);
    expect(PROTOCOL_VERSION).toBeGreaterThanOrEqual(proto.current - 1);
  });
});

describe("agentBrowser", () => {
  it("reads sites and sessions, and a site request is a keyed POST that only files an action", async () => {
    const { om, calls } = client((url, init) => {
      if (init.method === "POST") return json(201, action("awaiting_approval"));
      if (url.endsWith("/sites/s%2F1")) return json(200, { removed: true, id: "s/1" });
      return json(200, []);
    });
    expect(await om.agentBrowser.sites()).toEqual([]);
    expect(await om.agentBrowser.sessions()).toEqual([]);
    const a = await om.agentBrowser.requestSite({ entry: "example.org", agent: "hermes" }, "key-1");
    expect(a.state).toBe("awaiting_approval");
    expect(await om.agentBrowser.removeSite("s/1")).toEqual({ removed: true, id: "s/1" });
    const post = calls.find((c) => c.init.method === "POST")!;
    expect(post.url).toBe("http://localhost:8080/v1/agent-browser/sites");
    expect((post.init.headers as Record<string, string>)["Idempotency-Key"]).toBe("key-1");
    expect(JSON.parse(String(post.init.body))).toEqual({ entry: "example.org", agent: "hermes" });
  });

  it("keys a site request even when the caller gives no key", async () => {
    const { om, calls } = client(() => json(201, action("awaiting_approval")));
    await om.agentBrowser.requestSite({ entry: "example.org", agent: "hermes" });
    const key = (calls[0]!.init.headers as Record<string, string>)["Idempotency-Key"];
    expect(key).toMatch(/^[0-9a-f-]{36}$/);
  });
});

describe("maps and subjects", () => {
  it("reads packs, sites and subjects; a pack removal is a keyed action request, never an approval", async () => {
    const { om, calls } = client((url, init) => {
      if (url.endsWith("/v1/instance")) return json(200, { name: "b", version: "0.1.0", hub_node_id: "n" });
      if (init.method === "POST") return json(201, action("awaiting_approval"));
      return json(200, url.includes("/check") ? { ok: true, reason: "r" } : []);
    });
    await om.maps.packs();
    await om.maps.sites();
    await om.subjects.tree();
    expect((await om.subjects.check("om.sensor.x", "app", "a1")).ok).toBe(true);
    const a = await om.maps.requestPackRemoval("eu-west", "key-7");
    expect(a.state).toBe("awaiting_approval");
    const urls = calls.map((c) => c.url.replace("http://localhost:8080", ""));
    expect(urls).toContain("/v1/subjects/check?subject=om.sensor.x&publisher=app&owner_id=a1");
    const post = calls.find((c) => c.init.method === "POST")!;
    expect(JSON.parse(String(post.init.body))).toMatchObject({ type: "map.pack.remove", params: { pack_id: "eu-west" }, idempotency_key: "key-7" });
    expect(urls.some((u) => u.includes("/approve"))).toBe(false);
  });
});

describe("maps data flow", () => {
  it("reads regions and imports, and files add, import and catalogue requests without approving", async () => {
    const { om, calls } = client((url, init) => {
      if (url.endsWith("/v1/instance")) return json(200, { name: "b", version: "0.1.0", hub_node_id: "n" });
      if (init.method === "POST") return json(201, action("awaiting_approval"));
      return json(200, url.endsWith("/v1/map/regions") ? { state: "not_configured", regions: [] } : { folder: ".incoming", files: [] });
    });
    expect((await om.maps.regions()).state).toBe("not_configured");
    expect((await om.maps.imports()).folder).toBe(".incoming");
    await om.maps.requestPackAdd({ id: "us-east", bytes: 9, sha256: "a".repeat(64) }, "k1");
    await om.maps.requestPackImport({ file: "planet.pmtiles", region: "World" }, "k2");
    await om.maps.requestCatalogue({ url: "https://maps.example.test/r.json", publicKey: "PEM" }, "k3");
    await om.maps.requestCatalogue({}, "k4");
    const bodies = calls.filter((c) => c.init.method === "POST").map((c) => JSON.parse(String(c.init.body)));
    expect(bodies.map((b) => b.type)).toEqual(["map.pack.add", "map.pack.import", "map.catalogue.set", "map.catalogue.set"]);
    expect(bodies[0].params).toEqual({ region_id: "us-east", expected_bytes: 9, expected_sha256: "a".repeat(64) });
    expect(bodies[1].params).toEqual({ file: "planet.pmtiles", region: "World" });
    expect(bodies[2].params).toEqual({ url: "https://maps.example.test/r.json", public_key: "PEM" });
    expect(bodies[3].params).toEqual({});
    expect(calls.some((c) => c.url.includes("/approve"))).toBe(false);
  });
});

describe("domains hosts and tips.whatsNew", () => {
  it("sends the typed confirmation, escapes names, and refuses redirects for what's new", async () => {
    const { om, calls } = client((url, init) => {
      if (url.endsWith("/whats-new")) return json(200, { os_version: "0.1.2", entries: [] });
      if (init.method === "DELETE") return new Response(null, { status: 204 });
      return json(200, { hostname: "ntfy.example.org", app_id: "ntfy", state: "approved" });
    });
    await om.domains.requestHost("example.org", "ntfy");
    await om.domains.approveHost("ntfy.example.org", "ntfy.example.org");
    await om.domains.removeHost("ntfy.example.org");
    expect((await om.tips.whatsNew()).os_version).toBe("0.1.2");
    expect(calls.map((c) => `${c.init.method} ${c.url.replace("http://localhost:8080", "")}`)).toEqual([
      "POST /v1/domains/example.org/hosts",
      "POST /v1/domains/hosts/ntfy.example.org/approve",
      "DELETE /v1/domains/hosts/ntfy.example.org",
      "GET /v1/tips/whats-new",
    ]);
    expect(JSON.parse(String(calls[1]!.init.body))).toEqual({ confirm: "ntfy.example.org" });
    expect(calls[3]!.init.redirect).toBe("error");
  });
});

describe("call with DELETE (P-06)", () => {
  it("sends the verb and the token, never retries a DELETE, and returns the filed action", async () => {
    const { om, calls } = client(() => json(202, { id: "a9", type: "ssh.key.remove", state: "awaiting_approval" }));
    const got = await om.call<{ id: string }>({ method: "DELETE", path: "/v1/ssh/keys/abc-_def" });
    expect(got.id).toBe("a9");
    expect(calls[0]!.init.method).toBe("DELETE");
    expect(calls[0]!.url).toBe("http://localhost:8080/v1/ssh/keys/abc-_def");
    const { om: down, calls: n } = client(() => json(503, { error: "unavailable", message: "later" }));
    await expect(down.call({ method: "DELETE", path: "/v1/ssh/keys/x" })).rejects.toBeInstanceOf(OneMindError);
    expect(n).toHaveLength(1);
  });
});

describe("actions.list paging", () => {
  const page = (url: string) => {
    const q = new URL(url).searchParams;
    const cursor = q.get("cursor") ?? "";
    const rows = ({ "": ["a1", "a2"], c1: ["a3", "a4"], c2: ["a5"] } as Record<string, string[]>)[cursor];
    const next = ({ "": "c1", c1: "c2" } as Record<string, string>)[cursor];
    const link: Record<string, string> = next ? { Link: `</v1/actions?limit=2&state=${q.get("state")}&cursor=${next}>; rel="next"` } : {};
    return json(200, (rows ?? []).map((id) => ({ ...action("awaiting_approval"), id })), link);
  };

  it("list is one page, listAll follows the Link cursors, and the state filter is sent", async () => {
    const { om, calls } = client((url) => page(url));
    expect((await om.actions.list({ state: "awaiting_approval" })).map((a) => a.id)).toEqual(["a1", "a2"]);
    expect((await om.actions.listPage({ state: "awaiting_approval", limit: 2 })).next).toBe("c1");
    const all = await om.actions.listAll({ state: "awaiting_approval", limit: 2 });
    expect(all.map((a) => a.id)).toEqual(["a1", "a2", "a3", "a4", "a5"]);
    expect((await om.actions.listAll({ state: "awaiting_approval", limit: 2 }, 3)).map((a) => a.id)).toEqual(["a1", "a2", "a3"]);
    expect(calls.every((c) => c.url.includes("state=awaiting_approval"))).toBe(true);
  });
});

describe("me.appearance (theme from the box)", () => {
  it("reads how the box looks with its ETag", async () => {
    const view = { version: 1, mode: "dark", accent: { id: "teal" }, wallpaper: { id: "om-dusk-01" }, from_person: true };
    const { om, calls } = client(() => json(200, view, { etag: '"x"' }));
    const got = await om.me.appearance.get();
    expect(got.etag).toBe('"x"');
    expect(got.appearance.mode).toBe("dark");
    expect(calls[0]!.url).toBe("http://localhost:8080/v1/appearance");
  });
});
