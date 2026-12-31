import postgres from "npm:postgres@4.4.0";
import { failureKind, type Receipt, receiver } from "./handler.ts";

const env = (name: string) => Deno.env.get(name) ?? "";
const host = env("FLOWPILOT_DB_HOST");
const project = env("FLOWPILOT_PROJECT");
const ca = env("FLOWPILOT_DB_CA_PEM");
const password = env("FLOWPILOT_INGRESS_PASSWORD");

const diagnostic = (marker: string) =>
  console.warn("sandbox_failure_" + marker);
const disabled = !/^[a-z0-9-]+\.pooler\.supabase\.com$/.test(host)
  ? "config_host"
  : !/^[a-z0-9]{20}$/.test(project)
  ? "config_project"
  : !ca.startsWith("-----BEGIN CERTIFICATE-----")
  ? "config_ca"
  : !password
  ? "config_password"
  : "";
if (disabled) diagnostic(disabled);

const sql = disabled ? null : postgres({
  host,
  port: 6543,
  database: "postgres",
  user: "flowpilot_ingress." + project,
  password,
  ssl: { ca, rejectUnauthorized: true, servername: host },
  max: 1,
  prepare: false,
  connect_timeout: 4,
  query_timeout: 5,
  queue_timeout: 2,
  idle_timeout: 10,
});
async function persist(r: Receipt) {
  if (!sql) throw Error("Disabled");
  let stage = "connect";
  try {
    const result = await sql.begin(async (tx) => {
      stage = "transaction";
      await tx.unsafe("SET LOCAL statement_timeout = '3s'");
      stage = "route";
      const route = await tx`SELECT tenant,actor FROM flowpilot_hooks.route`;
      if (route.length !== 1) {
        stage = "binding";
        throw Error("Missing binding");
      }
      stage = "insert";
      const inserted = await tx`INSERT INTO flowpilot_hooks.receipts
      (tenant,actor,event_id,kind,operation,invoice_id)
      SELECT tenant,actor,${r.eventId},${r.kind},${r.operation},${r.invoiceId}
      FROM flowpilot_hooks.route ON CONFLICT DO NOTHING`;
      stage = "commit";
      return inserted;
    });
    console.info(
      result.count === 1
        ? "sandbox_receipt_saved"
        : "sandbox_receipt_duplicate",
    );
  } catch (error) {
    diagnostic(stage + "_" + failureKind(error));
    throw Error("Storage unavailable");
  }
}
Deno.serve(
  receiver(
    {
      client: disabled ? "" : env("PAYPAL_CLIENT_ID"),
      secret: env("PAYPAL_CLIENT_SECRET"),
      webhook: env("PAYPAL_WEBHOOK_ID"),
    },
    persist,
    fetch,
    diagnostic,
  ),
);
