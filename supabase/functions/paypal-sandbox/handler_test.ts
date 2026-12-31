import { failureKind, type Receipt, receiver } from "./handler.ts";
const config = { client: "fixture", secret: "fixture", webhook: "TEST" };
const fixture = {
  id: "TEST-1",
  event_type: "INVOICING.INVOICE.CREATED",
  resource: {
    invoice: {
      id: "INV2-TEST-TEST-TEST-TEST",
      detail: { reference: "a".repeat(32) },
      internal: "omit",
    },
  },
};
const raw = JSON.stringify(fixture, null, 2);
function request(body = raw, headers: Record<string, string> = {}) {
  return new Request("https://example.test/", {
    method: "POST",
    body,
    headers: {
      "content-type": "application/json",
      "paypal-auth-algo": "SHA256withRSA",
      "paypal-transmission-sig": "AAAA",
      "paypal-cert-url":
        "https://api.sandbox.paypal.com/v1/notifications/certs/Test",
      "paypal-transmission-id": "test",
      "paypal-transmission-time": new Date().toISOString(),
      ...headers,
    },
  });
}
function assert(ok: boolean) {
  if (!ok) throw Error("assertion failed");
}
function harness(mode = "valid") {
  const markers: string[] = [];
  const saved: Receipt[] = [];
  const calls: string[] = [];
  const send: typeof fetch = (url, init) => {
    calls.push(String(url));
    if (init?.redirect !== "error" || !init.signal) throw Error();
    if (mode === "timeout") throw Error();
    if (url === "https://api-m.sandbox.paypal.com/v1/oauth2/token") {
      return Promise.resolve(Response.json({ access_token: "fixture" }, {
        status: mode === "oauth" ? 401 : 200,
      }));
    }
    if (
      url !==
        "https://api-m.sandbox.paypal.com/v1/notifications/verify-webhook-signature"
    ) throw Error();
    if (mode === "valid" && !String(init.body).includes(raw)) throw Error();
    return Promise.resolve(Response.json({
      verification_status: mode === "bad" ? "FAILURE" : "SUCCESS",
    }, { status: mode === "verify" ? 503 : 200 }));
  };
  const run = receiver(
    mode === "disabled" ? { ...config, secret: "" } : config,
    (r) => {
      if (mode === "storage") throw Error();
      saved.push(r);
      return Promise.resolve();
    },
    send,
    (marker) => markers.push(marker),
  );
  return { run, saved, calls, markers };
}
Deno.test("failure categories never echo arbitrary messages or error codes", () => {
  for (
    const [code, expected] of Object.entries({
      ENOTFOUND: "connection",
      "42501": "privilege",
      "28P01": "authentication",
      "23514": "constraint",
      "57014": "timeout",
      "private": "other",
    })
  ) {
    assert(failureKind(Object.assign(Error("private"), { code })) === expected);
  }
  assert(failureKind(Error("invalid peer certificate private")) === "tls");
});
Deno.test("diagnostics identify the failed boundary only", async () => {
  for (
    const [mode, expected] of Object.entries({
      disabled: "config_credentials",
      oauth: "oauth_denied",
      bad: "signature_invalid",
      verify: "signature_http",
      timeout: "oauth_other",
    })
  ) {
    const { run, markers, saved } = harness(mode);
    await run(request());
    assert(
      markers.length === 1 && markers[0] === expected && saved.length === 0,
    );
  }
});
Deno.test("verify original bytes and persist only the four fields", async () => {
  const { run, calls, saved } = harness();
  assert((await run(request())).status === 204);
  assert(
    calls.length === 2 && saved.length === 1 &&
      Object.keys(saved[0]).length === 4 &&
      saved[0].operation === "a".repeat(32),
  );
});
for (
  const [mode, status] of Object.entries({
    disabled: 503,
    bad: 403,
    oauth: 503,
    verify: 503,
    timeout: 503,
    storage: 503,
  })
) {
  Deno.test(mode + " fails closed", async () => {
    const { run, saved } = harness(mode);
    assert((await run(request())).status === status && saved.length === 0);
  });
}
const invalid: Record<string, Request> = {
  stale: request(raw, {
    "paypal-transmission-time": new Date(0).toISOString(),
  }),
  unsigned: request(raw, { "paypal-transmission-sig": "" }),
  certificate: request(raw, { "paypal-cert-url": "https://example.test/cert" }),
  oversized: request("a".repeat(131073)),
  malformed: request("{"),
  duplicate: request('{"id":"test","\\u0069d":"other","event_type":"x"}'),
};
for (const [key, req] of Object.entries(invalid)) {
  Deno.test(key + " refused before OAuth", async () => {
    const { run, calls, saved } = harness();
    assert(
      (await run(req)).status === 400 && calls.length === 0 &&
        saved.length === 0,
    );
  });
}
Deno.test("paid events cannot change state", async () => {
  const { run, saved } = harness("paid");
  assert(
    (await run(request(raw.replace(".CREATED", ".PAID")))).status === 204 &&
      saved.length === 0,
  );
});
Deno.test("invalid references cannot target workflows", async () => {
  const { run, saved, markers } = harness("invalid");
  assert(
    (await run(request(raw.replace("a".repeat(32), "other")))).status === 400 &&
      saved.length === 0,
  );
  assert(markers.join() === "invoice_reference");
});
Deno.test("400 markers distinguish stale proof from malformed event without data", async () => {
  for (
    const [req, expected] of [
      [invalid.stale, "proof_freshness"],
      [invalid.unsigned, "proof_format"],
      [request(raw, { "paypal-transmission-time": "invalid" }), "proof_time"],
      [request("{"), "event_body"],
      [request("{}"), "event_fields"],
    ] as const
  ) {
    const { run, calls, markers } = harness();
    assert(
      (await run(req)).status === 400 && calls.length === 0 &&
        markers.join() === expected,
    );
  }
});
