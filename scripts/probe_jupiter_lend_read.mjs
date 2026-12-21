import fs from "node:fs/promises";
import { Client } from "@jup-ag/lend-read";

const rpc = process.env.SOLANA_RPC_URL || "https://api.mainnet-beta.solana.com";
const client = new Client(rpc);

function normalize(value, seen = new WeakSet()) {
  if (typeof value === "bigint") return value.toString();
  if (value === null || value === undefined || typeof value !== "object") return value;
  if (typeof value.toBase58 === "function") return value.toBase58();
  if (typeof value.toString === "function" && value.constructor?.name === "BN") return value.toString();
  if (seen.has(value)) return "[Circular]";
  seen.add(value);
  if (Array.isArray(value)) return value.map((v) => normalize(v, seen));
  const out = {};
  for (const [k, v] of Object.entries(value)) {
    if (typeof v !== "function") out[k] = normalize(v, seen);
  }
  return out;
}

const startedAt = new Date().toISOString();
const results = { started_at: startedAt, rpc, scope: "read-only SDK queries; no transactions submitted" };
const errors = [];
try {
  const vaults = await client.vault.getAllVaults();
  results.vault_count = vaults.length;
  results.vaults = normalize(vaults);
} catch (e) {
  errors.push({ stage: "vault.getAllVaults", error: String(e?.stack || e) });
}
try {
  const tokens = await client.liquidity.listedTokens();
  results.listed_token_count = tokens.length;
  results.listed_tokens = normalize(tokens);
} catch (e) {
  errors.push({ stage: "liquidity.listedTokens", error: String(e?.stack || e) });
}
results.errors = errors;
results.completed_at = new Date().toISOString();
await fs.mkdir("artifacts/round8/jupiter", { recursive: true });
await fs.writeFile("artifacts/round8/jupiter/jupiter_lend_read.json", JSON.stringify(results, null, 2));
console.log(JSON.stringify({
  vault_count: results.vault_count ?? null,
  listed_token_count: results.listed_token_count ?? null,
  errors: errors.map(x => ({ stage: x.stage, error: x.error.slice(0, 1000) })),
  completed_at: results.completed_at
}, null, 2));
if (errors.length || !Number.isInteger(results.vault_count) || !Number.isInteger(results.listed_token_count)) process.exitCode = 1;
