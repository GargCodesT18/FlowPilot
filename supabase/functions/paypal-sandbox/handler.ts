export type Receipt = {
  eventId: string;
  kind: string;
  operation: string;
  invoiceId: string;
};
type Config = { client: string; secret: string; webhook: string };
const sandbox = "https://api-m.sandbox.paypal.com";
const limit = 131072;
const reply = (status: number) =>
  new Response(null, { status, headers: { "Cache-Control": "no-store" } });

// Never forward provider text, stack traces, connection strings or request data.
export function failureKind(error: unknown): string {
  const code = (error as { code?: unknown } | null)?.code;
  const message = error instanceof Error ? error.message : "";
  if (
    /certificate|tls handshake|unknownissuer|invalid peer|self.signed/i.test(
      message,
    ) ||
    [
      "CERT_HAS_EXPIRED",
      "UNABLE_TO_VERIFY_LEAF_SIGNATURE",
      "ERR_TLS_CERT_ALTNAME_INVALID",
      "SELF_SIGNED_CERT_IN_CHAIN",
    ].includes(String(code))
  ) return "tls";
  if (code === "28P01" || code === "28000") return "authentication";
  if (code === "42501") return "privilege";
  if (code === "23514") return "constraint";
  if (code === "57014" || /timeout|timed out/i.test(message)) return "timeout";
  if (
    [
      "ENOTFOUND",
      "EAI_AGAIN",
      "ECONNREFUSED",
      "ECONNRESET",
      "CONNECTION_CLOSED",
    ].includes(String(code))
  ) return "connection";
  return "other";
}

async function body(req: Request): Promise<string> {
  if (!req.body || Number(req.headers.get("content-length")) > limit) {
    throw Error();
  }
  const reader = req.body.getReader();
  const bytes = new Uint8Array(limit);
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (size + value.length > limit) throw Error();
      bytes.set(value, size);
      size += value.length;
    }
  } finally {
    reader.releaseLock();
  }
  return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(
    bytes.subarray(0, size),
  );
}

// JSON.parse validates syntax but silently keeps the last duplicate member.
// Scan the validated tokens too, comparing decoded names within each object.
function checkMembers(raw: string) {
  const stack: Set<string>[] = [];
  for (let i = 0; i < raw.length; i++) {
    if (raw[i] === "{") stack.push(new Set());
    if (raw[i] === "}") stack.pop();
    if (raw[i] !== '"') continue;
    const start = i;
    for (i++; i < raw.length && raw[i] !== '"'; i++) if (raw[i] === "\\") i++;
    let next = i + 1;
    while (next < raw.length && /\s/.test(raw[next])) next++;
    if (raw[next] !== ":") continue;
    const set = stack.at(-1)!;
    const key = JSON.parse(raw.slice(start, i + 1));
    if (set.has(key)) throw Error();
    set.add(key);
  }
}

function proofFor(headers: Headers) {
  const get = (name: string) => headers.get("paypal-" + name) ?? "";
  const proof = {
    transmission_id: get("transmission-id"),
    transmission_sig: get("transmission-sig"),
    transmission_time: get("transmission-time"),
    auth_algo: get("auth-algo"),
    cert_url: get("cert-url"),
  };
  const at = Date.parse(proof.transmission_time);
  if (
    !Number.isFinite(at) ||
    !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z$/.test(
      proof.transmission_time,
    )
  ) return "proof_time";
  if (Math.abs(Date.now() - at) > 300000) return "proof_freshness";
  if (
    !/^[\w-]{1,128}$/.test(proof.transmission_id) ||
    !/^[A-Za-z0-9+/=]{1,2048}$/.test(proof.transmission_sig) ||
    proof.auth_algo !== "SHA256withRSA" ||
    !/^https:\/\/api(?:-m)?\.sandbox\.paypal\.com\/v1\/notifications\/certs\/[A-Za-z0-9-]+$/
      .test(proof.cert_url)
  ) return "proof_format";
  return proof;
}

// Verification is synchronous. Reconciliation runs only in the trusted Python worker.
export function receiver(
  config: Config,
  save: (receipt: Receipt) => Promise<void>,
  send: typeof fetch = fetch,
  diagnostic: (marker: string) => void = () => {},
) {
  return async (req: Request): Promise<Response> => {
    if (req.method !== "POST") return reply(405);
    if (
      req.headers.get("content-type")?.split(";")[0] !== "application/json" ||
      req.headers.has("content-encoding")
    ) return reply(415);
    const proof = proofFor(req.headers);
    if (typeof proof === "string") {
      diagnostic(proof);
      return reply(400);
    }
    if (!config.client || !config.secret) {
      diagnostic("config_credentials");
      return reply(503);
    }
    if (!/^[A-Z0-9-]{1,100}$/.test(config.webhook)) {
      diagnostic("config_webhook");
      return reply(503);
    }
    let raw: string, event;
    try {
      raw = await body(req);
      event = JSON.parse(raw);
      checkMembers(raw);
      if (
        typeof event?.id !== "string" ||
        !/^[A-Za-z0-9-]{1,100}$/.test(event.id) ||
        typeof event.event_type !== "string"
      ) {
        diagnostic("event_fields");
        return reply(400);
      }
    } catch {
      diagnostic("event_body");
      return reply(400);
    }
    let stage = "oauth";
    try {
      const signal = AbortSignal.timeout(7000);
      const oauth = await send(sandbox + "/v1/oauth2/token", {
        method: "POST",
        redirect: "error",
        signal,
        headers: {
          Authorization: "Basic " + btoa(config.client + ":" + config.secret),
          "Content-Type": "application/x-www-form-urlencoded",
        },
        body: "grant_type=client_credentials",
      });
      if (!oauth.ok) {
        diagnostic(oauth.status === 401 ? "oauth_denied" : "oauth_http");
        return reply(503);
      }
      const token = (await oauth.json()).access_token;
      if (typeof token !== "string" || !/^[\w.~+/=-]{1,4096}$/.test(token)) {
        diagnostic("oauth_token");
        return reply(503);
      }
      stage = "signature";
      // Preserve original JSON for PayPal's CRC check. Never fetch event-supplied URLs.
      const prefix = JSON.stringify({ ...proof, webhook_id: config.webhook })
        .slice(0, -1);
      const check = await send(
        sandbox + "/v1/notifications/verify-webhook-signature",
        {
          method: "POST",
          redirect: "error",
          signal,
          headers: {
            Authorization: "Bearer " + token,
            "Content-Type": "application/json",
          },
          body: prefix + ',"webhook_event":' + raw + "}",
        },
      );
      if (!check.ok) {
        diagnostic(
          check.status === 400
            ? "signature_request"
            : check.status === 401
            ? "signature_denied"
            : "signature_http",
        );
        return reply(503);
      }
      if ((await check.json()).verification_status !== "SUCCESS") {
        diagnostic("signature_invalid");
        return reply(403);
      }
      if (
        !["INVOICING.INVOICE.CREATED", "INVOICING.INVOICE.UPDATED"].includes(
          event.event_type,
        )
      ) return reply(204);
      const invoice = event.resource?.invoice ?? event.resource;
      const operation = invoice?.detail?.reference;
      const invoiceId = invoice?.id;
      if (
        typeof operation !== "string" || !/^[a-f0-9]{32}$/.test(operation) ||
        typeof invoiceId !== "string" || !/^INV2-[A-Z0-9-]{19}$/.test(invoiceId)
      ) {
        diagnostic("invoice_reference");
        return reply(400);
      }
      stage = "storage";
      await save({
        eventId: event.id,
        kind: event.event_type,
        operation,
        invoiceId,
      });
      return reply(204);
    } catch (error) {
      if (stage !== "storage") diagnostic(stage + "_" + failureKind(error));
      return reply(503);
    }
  };
}
