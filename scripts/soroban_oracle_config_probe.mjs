#!/usr/bin/env node
/**
 * Read-only Soroban contract configuration probe.
 *
 * Uses getContractMethods + queryContract only. It never signs or submits a
 * transaction. queryContract simulates the requested call and reports whether
 * the call is read-only. Only a fixed allowlist of expected view methods is
 * queried; mutating methods are never invoked.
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
const ALLOWED_VIEW_METHODS = new Set([
  "oracles", "asset_configs", "max_age", "base", "decimals",
  "assets", "resolution", "lastprice", "price", "prices",
]);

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
async function discoverMethods(contractId) {
  const errors = [];
  for (const url of RPC_URLS) {
    try {
      const server = new rpc.Server(url);
      const response = await server.getContractMethods(contractId);
      const methods = Array.isArray(response) ? response : (response.methods || []);
      return { methods, url, errors };
    } catch (error) {
      errors.push({ url, error: String(error) });
    }
  }
  return { methods: [], url: null, errors };
}
async function queryView(contractId, method) {
  const errors = [];
  for (const url of RPC_URLS) {
    try {
      const server = new rpc.Server(url);
      const response = await server.queryContract(contractId, method.name);
      return {
        url,
        result: response.result,
        isReadCall: response.isReadCall,
        error: null,
        errors,
      };
    } catch (error) {
      errors.push({ url, error: String(error) });
    }
  }
  return { url: null, result: null, isReadCall: null, error: "all_rpc_endpoints_failed", errors };
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const targets = parseCsv(fs.readFileSync(TARGETS, "utf8"));
  const contracts = [];
  const methodRows = [];
  const allErrors = [];

  for (const target of targets) {
    const contractId = target.contract_address;
    const discovered = await discoverMethods(contractId);
    allErrors.push(...discovered.errors.map(e => ({ contractId, ...e })));
    const methodNames = discovered.methods.map(m => m.name);
    const contractResult = {
      contract_address: contractId,
      role: target.role,
      associated_pool_or_asset: target.associated_pool_or_asset,
      discovery_rpc: discovered.url,
      discovered_methods: discovered.methods,
      view_results: {},
      errors: discovered.errors,
    };

    for (const method of discovered.methods) {
      if (!ALLOWED_VIEW_METHODS.has(method.name)) continue;
      const inputs = method.inputs || [];
      if (inputs.length !== 0) {
        methodRows.push({
          contract_address: contractId,
          role: target.role,
          method: method.name,
          inputs: flatten(inputs),
          outputs: flatten(method.outputs || []),
          result: "",
          is_read_call: "",
          status: "skipped_requires_arguments",
          rpc_url: discovered.url || "",
        });
        continue;
      }
      const result = await queryView(contractId, method);
      allErrors.push(...result.errors.map(e => ({ contractId, method: method.name, ...e })));
      const status = result.error
        ? "unavailable"
        : (result.isReadCall === true ? "read_only_success" : "not_confirmed_read_only");
      contractResult.view_results[method.name] = {
        status,
        isReadCall: result.isReadCall,
        result: result.isReadCall === true ? result.result : null,
        rpc_url: result.url,
        error: result.error,
        fallback_errors: result.errors,
      };
      methodRows.push({
        contract_address: contractId,
        role: target.role,
        method: method.name,
        inputs: flatten(inputs),
        outputs: flatten(method.outputs || []),
        result: result.isReadCall === true ? flatten(result.result) : "",
        is_read_call: result.isReadCall,
        status,
        rpc_url: result.url || "",
      });
    }
    contractResult.method_names = methodNames;
    contracts.push(contractResult);
  }

  const report = {
    generated_at: new Date().toISOString(),
    network: "Stellar Mainnet",
    mode: "read-only RPC queryContract simulation; no signing or submission",
    rpc_urls_tried_in_order: RPC_URLS,
    contract_count: contracts.length,
    contracts,
    errors: allErrors,
  };
  fs.writeFileSync(path.join(OUT_DIR, "soroban_oracle_config.json"), jsonSafe(report) + "\n");
  const columns = ["contract_address", "role", "method", "inputs", "outputs", "result", "is_read_call", "status", "rpc_url"];
  const quote = value => '"' + String(value ?? "").replaceAll('"', '""') + '"';
  const csv = [columns.join(","), ...methodRows.map(row => columns.map(c => quote(row[c])).join(","))].join("\n");
  fs.writeFileSync(path.join(OUT_DIR, "soroban_oracle_config.csv"), csv + "\n");
  console.log(JSON.stringify({
    generated_at: report.generated_at,
    contracts: contracts.length,
    methods_discovered: contracts.reduce((n, c) => n + c.discovered_methods.length, 0),
    read_only_results: methodRows.filter(r => r.status === "read_only_success").length,
    unavailable: methodRows.filter(r => r.status === "unavailable").length,
    errors: allErrors.length,
    output_dir: OUT_DIR,
  }, null, 2));
}
main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
