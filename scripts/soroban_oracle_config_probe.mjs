#!/usr/bin/env node
/**
 * Read-only Soroban oracle configuration probe.
 *
 * Builds unsigned contract-call envelopes and sends them only to the Soroban
 * simulateTransaction RPC method. It never signs, restores, prepares, or sends
 * a transaction. No state-changing RPC method is called.
 */
import fs from "node:fs";
import path from "node:path";
import {
  Contract, Horizon, Networks, TransactionBuilder, BASE_FEE, xdr, scValToNative,
} from "@stellar/stellar-sdk";

const ROOT = process.cwd();
const TARGETS = path.join(ROOT, "data", "stellar_oracle_contracts.csv");
const OUT_DIR = process.env.OUT_DIR || path.join(ROOT, "artifacts", "soroban-oracle-config");
const HORIZON_URL = process.env.STELLAR_HORIZON_URL || "https://horizon.stellar.org";
const DEFAULT_RPCS = [
  "https://soroban-rpc.mainnet.stellar.gateway.fm/",
  "https://rpc.ankr.com/stellar_soroban",
  "https://stellar.api.onfinality.io/public",
  "https://stellar-mainnet-soroban.gateway.tatum.io/",
  "https://rpc.lightsail.network",
];
const RPC_URLS = (process.env.STELLAR_RPC_URLS || DEFAULT_RPCS.join(","))
  .split(",").map(x => x.trim()).filter(Boolean);
const SOURCE_ACCOUNTS = [
  process.env.SIMULATION_SOURCE_ACCOUNT || "",
  "GABFRFPYM2BXM4OM2ZA4YDBWY4CMPVESHQMKXSM47MWWJD4TW2KQDWWN",
  "GCRYUGD5NVARGXT56XEZI5CIFCQETYHAPQQTHO2O3IQZTHDH4LATMYWC",
  "GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN",
].filter(Boolean);
const METHODS_BY_ROLE = {
  reflector_dex_feed: ["assets", "base", "decimals", "resolution", "last_timestamp", "version", "history_retention_period", "cache_size", "expires", "admin", "fee_config"],
  YieldBlox_pool_oracle: ["oracles", "asset_configs", "max_age", "base", "decimals", "assets"],
  Blend_V2_1_Fixed_oracle: ["oracles", "asset_configs", "max_age", "base", "decimals", "assets"],
  Etherfuse_pool_oracle: ["oracles", "asset_configs", "max_age", "base", "decimals", "assets"],
  Orbit_pool_oracle: ["decimals"],
  YieldBlox_new_pool_oracle: ["resolution", "base", "decimals", "assets"],
  ReflectorFusion_oracle: ["oracles", "asset_configs", "max_age", "base", "decimals", "assets"],
};
let requestId = 1;

function parseCsv(text) {
  const [headerLine, ...lines] = text.trim().split(/\r?\n/);
  const headers = headerLine.split(",");
  return lines.filter(Boolean).map(line => {
    const values = line.split(",");
    return Object.fromEntries(headers.map((h, i) => [h, values[i] ?? ""]));
  });
}
function jsonSafe(value) {
  return JSON.stringify(value, (_key, v) => {
    if (typeof v === "bigint") return v.toString();
    if (v instanceof Map) return Object.fromEntries(v);
    if (v instanceof Uint8Array) return Buffer.from(v).toString("hex");
    return v;
  }, 2);
}
function flatten(value) {
  if (value === null || value === undefined) return "";
  return typeof value === "string" ? value : jsonSafe(value);
}
async function rpcCall(url, method, params = {}) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json", "accept": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: requestId++, method, params }),
  });
  const body = await response.json();
  if (!response.ok) throw new Error("HTTP " + response.status + ": " + JSON.stringify(body).slice(0, 1000));
  if (body.error) throw new Error(JSON.stringify(body.error));
  return body.result;
}
async function diagnoseRpc() {
  const results = [];
  for (const url of RPC_URLS) {
    try {
      const latest = await rpcCall(url, "getLatestLedger", {});
      results.push({ url, reachable: true, latest_ledger: latest.sequence, latest_ledger_hash: latest.id });
    } catch (error) {
      results.push({ url, reachable: false, error: String(error) });
    }
  }
  return results;
}
async function loadSimulationAccount() {
  const horizon = new Horizon.Server(HORIZON_URL);
  const errors = [];
  for (const publicKey of SOURCE_ACCOUNTS) {
    try {
      const account = await horizon.loadAccount(publicKey);
      return { account, publicKey, errors };
    } catch (error) {
      errors.push({ publicKey, error: String(error) });
    }
  }
  return { account: null, publicKey: null, errors };
}
function decodeReturnValue(encoded) {
  if (!encoded) return null;
  const value = xdr.ScVal.fromXDR(encoded, "base64");
  return scValToNative(value);
}
async function simulateView(contractId, method, account, reachableUrls) {
  const errors = [];
  if (!account) return { status: "no_simulation_account", errors: [] };
  const transaction = new TransactionBuilder(account, {
    fee: BASE_FEE,
    networkPassphrase: Networks.PUBLIC,
  })
    .addOperation(new Contract(contractId).call(method))
    .setTimeout(30)
    .build();
  const txXdr = transaction.toXDR();

  for (const url of reachableUrls) {
    try {
      const response = await rpcCall(url, "simulateTransaction", { transaction: txXdr });
      if (response.error) throw new Error(String(response.error));
      if (response.restorePreamble) {
        return {
          status: "archived_state_restore_required",
          rpc_url: url,
          restore_preamble: response.restorePreamble,
          errors,
        };
      }
      const result = response.results && response.results[0];
      if (!result || !result.xdr) {
        throw new Error(response.diagnosticEvents?.map(e => e?.event?.body?.value).join("; ") || "simulation returned no retval");
      }
      let decoded;
      try { decoded = decodeReturnValue(result.xdr); }
      catch (error) { decoded = { decode_error: String(error), raw_xdr: result.xdr }; }
      return {
        status: "simulated_without_submission",
        rpc_url: url,
        result: decoded,
        auth_count: Array.isArray(result.auth) ? result.auth.length : null,
        events: response.events || [],
        min_resource_fee: response.minResourceFee || null,
        errors,
      };
    } catch (error) {
      errors.push({ url, error: String(error) });
    }
  }
  return { status: "all_rpc_endpoints_failed", errors };
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const targets = parseCsv(fs.readFileSync(TARGETS, "utf8"));
  const rpcDiagnostics = await diagnoseRpc();
  const source = await loadSimulationAccount();
  const reachableUrls = rpcDiagnostics.filter(x => x.reachable).map(x => x.url);
  const contracts = [];
  const methodRows = [];

  for (const target of targets) {
    const contractId = target.contract_address;
    const contractResult = {
      contract_address: contractId,
      role: target.role,
      associated_pool_or_asset: target.associated_pool_or_asset,
      view_results: {},
    };
    const methods = METHODS_BY_ROLE[target.role] || ["oracles", "asset_configs", "max_age", "base", "decimals", "assets"];
    for (const method of methods) {
      const result = await simulateView(contractId, method, source.account, reachableUrls);
      contractResult.view_results[method] = result;
      methodRows.push({
        contract_address: contractId,
        role: target.role,
        method,
        result: result.status === "simulated_without_submission" ? flatten(result.result) : "",
        status: result.status,
        rpc_url: result.rpc_url || "",
        error: result.errors?.map(e => e.error).join(" | ") || "",
      });
    }
    contracts.push(contractResult);
  }

  const report = {
    generated_at: new Date().toISOString(),
    network: "Stellar Mainnet",
    mode: "unsigned TransactionBuilder + raw simulateTransaction only; no signing, restore, or submission",
    rpc_urls_tried_in_order: RPC_URLS,
    rpc_diagnostics: rpcDiagnostics,
    horizon_source_account: source.publicKey,
    horizon_source_account_errors: source.errors,
    sdk_version: JSON.parse(fs.readFileSync(path.join(ROOT, "node_modules", "@stellar", "stellar-sdk", "package.json"), "utf8")).version,
    contract_count: contracts.length,
    contracts,
  };
  fs.writeFileSync(path.join(OUT_DIR, "soroban_oracle_config.json"), jsonSafe(report) + "\n");
  const columns = ["contract_address", "role", "method", "result", "status", "rpc_url", "error"];
  const quote = value => '"' + String(value ?? "").replaceAll('"', '""') + '"';
  const csv = [columns.join(","), ...methodRows.map(row => columns.map(c => quote(row[c])).join(","))].join("\n");
  fs.writeFileSync(path.join(OUT_DIR, "soroban_oracle_config.csv"), csv + "\n");
  console.log(JSON.stringify({
    generated_at: report.generated_at,
    contracts: contracts.length,
    method_queries: methodRows.length,
    simulated: methodRows.filter(r => r.status === "simulated_without_submission").length,
    archived: methodRows.filter(r => r.status === "archived_state_restore_required").length,
    rpc_endpoints_reachable: rpcDiagnostics.filter(r => r.reachable).length,
    source_account: source.publicKey,
    output_dir: OUT_DIR,
  }, null, 2));
}
main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
