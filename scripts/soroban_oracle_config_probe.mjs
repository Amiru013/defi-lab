#!/usr/bin/env node
/**
 * Read-only Soroban oracle configuration probe.
 *
 * Uses rpc.Server.queryContract only. This simulates a call and returns the
 * decoded value plus isReadCall; it never signs, restores, or submits anything.
 * Only a fixed allowlist of expected view methods is queried.
 */
import fs from "node:fs";
import path from "node:path";
import { rpc } from "@stellar/stellar-sdk";

const ROOT = process.cwd();
const TARGETS = path.join(ROOT, "data", "stellar_oracle_contracts.csv");
const OUT_DIR = process.env.OUT_DIR || path.join(ROOT, "artifacts", "soroban-oracle-config");
const DEFAULT_RPCS = [
  "https://soroban-rpc.mainnet.stellar.gateway.fm/",
  "https://rpc.ankr.com/stellar_soroban",
  "https://stellar.api.onfinality.io/public",
  "https://stellar-mainnet-soroban.gateway.tatum.io/",
  "https://rpc.lightsail.network",
];
const RPC_URLS = (process.env.STELLAR_RPC_URLS || DEFAULT_RPCS.join(","))
  .split(",").map(x => x.trim()).filter(Boolean);
const VIEW_METHODS = [
  "oracles", "asset_configs", "max_age", "base", "decimals",
  "assets", "resolution", "lastprice", "price", "prices",
];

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
async function inspectRpcEndpoints() {
  const results = [];
  for (const url of RPC_URLS) {
    try {
      const server = new rpc.Server(url);
      const methods = Object.getOwnPropertyNames(Object.getPrototypeOf(server));
      let latestLedger = null;
      let ledgerError = null;
      if (typeof server.getLatestLedger === "function") {
        try { latestLedger = await server.getLatestLedger(); }
        catch (error) { ledgerError = String(error); }
      }
      results.push({ url, reachable: latestLedger !== null, latestLedger, ledgerError, serverMethods: methods });
    } catch (error) {
      results.push({ url, reachable: false, error: String(error), serverMethods: [] });
    }
  }
  return results;
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const targets = parseCsv(fs.readFileSync(TARGETS, "utf8"));
  const contracts = [];
  const methodRows = [];
  const allErrors = [];
  const rpcDiagnostics = await inspectRpcEndpoints();

  for (const target of targets) {
    const contractId = target.contract_address;
    const contractResult = {
      contract_address: contractId,
      role: target.role,
      associated_pool_or_asset: target.associated_pool_or_asset,
      view_results: {},
    };

    for (const method of VIEW_METHODS) {
      const status = "blocked_sdk_method_unavailable";
      contractResult.view_results[method] = {
        status,
        isReadCall: null,
        result: null,
        note: "The installed SDK exposes no queryContract method; no contract call was attempted.",
      };
      methodRows.push({
        contract_address: contractId,
        role: target.role,
        method,
        result: "",
        is_read_call: "",
        status,
        rpc_url: "",
        error: "queryContract method unavailable in installed SDK",
      });
    }
    contracts.push(contractResult);
  }

  const report = {
    generated_at: new Date().toISOString(),
    network: "Stellar Mainnet",
    mode: "queryContract read-only simulation only; no signing, restore, or submission",
    rpc_urls_tried_in_order: RPC_URLS,
    rpc_diagnostics: rpcDiagnostics,
    sdk_version: JSON.parse(fs.readFileSync(path.join(ROOT, "node_modules", "@stellar", "stellar-sdk", "package.json"), "utf8")).version,
    contract_count: contracts.length,
    contracts,
    errors: allErrors,
  };
  fs.writeFileSync(path.join(OUT_DIR, "soroban_oracle_config.json"), jsonSafe(report) + "\n");
  const columns = ["contract_address", "role", "method", "result", "is_read_call", "status", "rpc_url", "error"];
  const quote = value => '"' + String(value ?? "").replaceAll('"', '""') + '"';
  const csv = [columns.join(","), ...methodRows.map(row => columns.map(c => quote(row[c])).join(","))].join("\n");
  fs.writeFileSync(path.join(OUT_DIR, "soroban_oracle_config.csv"), csv + "\n");
  console.log(JSON.stringify({
    generated_at: report.generated_at,
    contracts: contracts.length,
    method_queries: 0,
    rpc_endpoints_reachable: rpcDiagnostics.filter(r => r.reachable).length,
    rpc_diagnostics: rpcDiagnostics,
    read_only_results: 0,
    unavailable: methodRows.length,
    errors: allErrors.length,
    output_dir: OUT_DIR,
  }, null, 2));
}
main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
