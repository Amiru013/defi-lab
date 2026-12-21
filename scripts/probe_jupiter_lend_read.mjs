import fs from "node:fs/promises";
import { Client } from "@jup-ag/lend-read";
import { Connection, PublicKey } from "@solana/web3.js";
import { createHash } from "node:crypto";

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
  const keys = [...new Set(vaults.flatMap(v => [v.configs?.oracle, v.constantViews?.liquidity]).filter(Boolean))];
  const connection = new Connection(rpc, "confirmed");
  const infos = await connection.getMultipleAccountsInfo(keys.map(k => new PublicKey(k)));
  const dependencyMap = new Map();
  results.vault_dependencies = keys.map((address, i) => {
    const info = infos[i];
    const row = { address, exists: !!info, owner: info?.owner?.toBase58() ?? null,
      executable: info?.executable ?? null, lamports: info?.lamports ?? null,
      data_length: info?.data?.length ?? null,
      data_sha256: info?.data ? createHash("sha256").update(info.data).digest("hex") : null };
    if (info) dependencyMap.set(address, info);
    return row;
  });
  const oracleProgram = "jupnw4B6Eqs7ft6rxpzYLJZYSnrpRgPcr589n5Kv4oc";
  const sourceNames = ["Pyth","StakePool","MsolPool","Redstone","Chainlink","SinglePool","JupLend","ChainlinkDataStreams","PstPool","DexSmartColPegOracle","DexSmartDebtPegOracle","InfPool"];
  const oracleConfigs = [];
  const sourceKeys = new Set();
  for (const dep of results.vault_dependencies.filter(x => x.owner === oracleProgram)) {
    const info = dependencyMap.get(dep.address);
    const data = info.data;
    const discriminator = [139,194,131,179,140,179,229,244];
    const validDisc = discriminator.every((b,i) => data[i] === b);
    if (!validDisc || data.length < 15) {
      oracleConfigs.push({ address: dep.address, decode_error: "Oracle discriminator or minimum length mismatch" });
      continue;
    }
    const nonce = data.readUInt16LE(8);
    const count = data.readUInt32LE(10);
    if (14 + count * 66 + 1 !== data.length) {
      oracleConfigs.push({ address: dep.address, nonce, source_count: count, decode_error: "Unexpected Oracle account vector length" });
      continue;
    }
    const sources = [];
    for (let i=0;i<count;i++) {
      const o=14+i*66;
      const source=new PublicKey(data.subarray(o,o+32)).toBase58();
      const multiplier=data.readBigUInt64LE(o+33)+(data.readBigUInt64LE(o+41)<<64n);
      const divisor=data.readBigUInt64LE(o+49)+(data.readBigUInt64LE(o+57)<<64n);
      const sourceType=data[o+65];
      sourceKeys.add(source);
      sources.push({ source, invert:data[o+32]===1, multiplier:multiplier.toString(),
        divisor:divisor.toString(), source_type:sourceType, source_type_name:sourceNames[sourceType] ?? "Unknown" });
    }
    oracleConfigs.push({ address:dep.address, nonce, source_count:count, bump:data[data.length-1], sources });
  }
  results.oracle_configs = oracleConfigs;
  const sourceList=[...sourceKeys];
  const sourceInfos=sourceList.length ? await connection.getMultipleAccountsInfo(sourceList.map(k=>new PublicKey(k))) : [];
  results.oracle_source_accounts=sourceList.map((address,i)=>({address,exists:!!sourceInfos[i],
    owner:sourceInfos[i]?.owner?.toBase58() ?? null, executable:sourceInfos[i]?.executable ?? null,
    data_length:sourceInfos[i]?.data?.length ?? null,
    data_sha256:sourceInfos[i]?.data ? createHash("sha256").update(sourceInfos[i].data).digest("hex") : null}));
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
