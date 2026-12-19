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
async function queryWithFallback(contractId, method) {
  const errors = [];
  for (const url of RPC_URLS) {
    try {
      const server = new rpc.Server(url);
      const response = await server.queryContract(contractId, method, {});
      return {
        rpc_url: url,
        result: response.result,
        isReadCall: response.isReadCall,
        error: null,
        errors,
      };
    } catch (error) {
      errors.push({ url, error: String(error) });
    }
  }
  return {
    rpc_url: null,
    result: null,
    isReadCall: null,
    error: "all_rpc_endpoints_failed",
    errors,
  };
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const targets = parseCsv(fs.readFileSync(TARGETS, "utf8"));
  const contracts = [];
  const methodRows = [];
  const allErrors = [];

  for (const target of targets) {
    const contractId = target.contract_address;
    const contractResult = {
      contract_address: contractId,
      role: target.role,
      associated_pool_or_asset: target.associated_pool_or_asset,
      view_results: {},
    };

    for (const method of VIEW_METHODS) {
      const response = await queryWithFallback(contractId, method);
      allErrors.push(...response.errors.map(e => ({ contractId, method, ...e })));
      const status = response.error
        ? "unavailable"
        : (response.isReadCall === true ? "read_only_success" : "not_confirmed_read_only");
      contractResult.view_results[method] = {
        status,
        isReadCall: response.isReadCall,
        result: response.isReadCall === true ? response.result : null,
        rpc_url: response.rpc_url,
        error: response.error,
        fallback_errors: response.errors,
      };
      methodRows.push({
        contract_address: contractId,
        role: target.role,
        method,
        result: response.isReadCall === true ? flatten(response.result) : "",
        is_read_call: response.isReadCall,
        status,
        rpc_url: response.rpc_url || "",
        error: response.error || "",
      });
    }
    contracts.push(contractResult);
  }

  const report = {
    generated_at: new Date().toISOString(),
    network: "Stellar Mainnet",
    mode: "queryContract read-only simulation only; no signing, restore, or submission",
    rpc_urls_tried_in_order: RPC_URLS,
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
    method_queries: methodRows.length,
    read_only_results: methodRows.filter(r => r.status === "read_only_success").length,
    unavailable: methodRows.filter(r => r.status === "unavailable").length,
    not_confirmed_read_only: methodRows.filter(r => r.status === "not_confirmed_read_only").length,
    errors: allErrors.length,
    output_dir: OUT_DIR,
  }, null, 2));
}
main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
