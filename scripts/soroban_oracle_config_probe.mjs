#!/usr/bin/env node
/**
 * Read-only Soroban oracle configuration probe (SDK 16.4.1 / Protocol 30 compatible).
 *
 * Builds unsigned contract-call envelopes and sends them only to the Soroban
 * simulateTransaction RPC method. It never signs, restores, prepares, or sends
 * a transaction. No state-changing RPC method is called.
 */
import fs from "node:fs";
import path from "node:path";
import {
  Address, Contract, Horizon, Networks, TransactionBuilder, BASE_FEE, xdr, scValToNative,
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
  "GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN",
  "GCRYUGD5NVARGXT56XEZI5CIFCQETYHAPQQTHO2O3IQZTHDH4LATMYWC",
  "GABFRFPYM2BXM4OM2ZA4YDBWY4CMPVESHQMKXSM47MWWJD4TW2KQDWWN",
].filter(Boolean);
const USTRY = { kind: "Stellar", value: "CBLV4ATSIWU67CFSQU2NVRKINQIKUZ2ODSZBUJTJ43VJVRSBTZYOPNUR" };
const XLM = { kind: "Other", value: "XLM" };
const XLM_SAC = { kind: "Stellar", value: "CAS3J7GYLGXMF6TDJBBYYSE3HQ6BBSMLNUQ34T6TZMYMW2EVH34XOWMA" };
const USDC = { kind: "Other", value: "USDC" };
const USDC_SAC = { kind: "Stellar", value: "CCW67TSZV3SSS2HXMBQ5JFGCKJNXKZM7UQUWUZPUTHXSTZLEO7SJMI75" };
const EURC = { kind: "Other", value: "EURC" };
const EURC_SAC = { kind: "Stellar", value: "CDTKPWPLOURQA2SGTKTUQOWRCBZEORB4BWBOMJ3D3ZTQQSGE5F6JBQLV" };
const AQUA = { kind: "Other", value: "AQUA" };
const AQUA_SAC = { kind: "Stellar", value: "CAUIKL3IYGMERDRUN6YSCLWVAKIFG5Q4YJHUKM4S4NJZQIA3BAS6OJPK" };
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
function assetScVal(asset) {
  const payload = asset.kind === "Stellar"
    ? new Address(asset.value).toScVal()
    : xdr.ScVal.scvSymbol(asset.value);
  return xdr.ScVal.scvVec([
    xdr.ScVal.scvSymbol(asset.kind),
    payload,
  ]);
}
const u32 = value => xdr.ScVal.scvU32(value);
const call = (label, method, args = []) => ({ label, method, args });

const YIELDBLOX_POSITION_ACCOUNTS = ["GBOHF4G4MTU4IWXQA5LFSBSLJE43R2NS3M2XAQZS3UWQHXDXGWW72RUB","GCWS6PIAKLKCCERUOGIJZVS7BOXD5JTI43CZ5VUL3OIQB5KSP3B6VAS7","GA3JEXQRDEXQE62U76PD27A7FKY5QZ7AGRLIKDUL3DLJB7HCFH2XJ6RT","GBYOFRZWGADMDF35TFNCAHXVRXZXHVXYKUSQZK36FZWC3G6HC73TOS2N","GBPUFOPDVPGM56MIO4KYSNV2N4XLYBZAXL6QMD75JWG7GC5L6ANFSYBL","GAPNT32774YFGFMSKQG3XYO5GSPEG33TSRQUNR42QQ52R2MEWSBZJK5S","GBPPNPFEGTNSH5NYM74XNHLIRSGS5KQCTXQGINBDFEOACDEHKQP2HPI4","GD33DPBRNLESN4DQCDDTFSMW6IUUSL5SO3PIV7NUDWBH43TWTCR7WABD","GDK3KAT7DMEYGZV7NHMKWUIFFV5LMPEMTIHBEBFRJUFCXFE5VT2H274G"];
const CALLS_BY_ROLE = {
  YieldBlox_incident_pool: [
    call("get_positions[USTRY_borrower]", "get_positions", [new Address("GCA34HBKNLWN3AOXWBRW5Y3HSGHCWF3UDBRJ5YHGU6HWGJZEPO2NSXI3").toScVal()]),
  ],
  Etherfuse_USTRY_pool: [
    call("get_positions[USTRY_borrower]", "get_positions", [new Address("GBTCIFMWQ63FIYT7D6Z7FT77IFWEPOXNHCIWLQIZI2K5O4NKCLMY6XH7").toScVal()]),
    call("get_positions[USTRY_supplier_1]", "get_positions", [new Address("GAFE6HR3CH7ZVBHMC4CZJCBSGM4B24SBS32GYSYEL7SVNF3WFEJGT3MB").toScVal()]),
    call("get_positions[USTRY_supplier_2]", "get_positions", [new Address("CA3SO5RRKOONAPWVR5XY6CMOYZGN4M4QKVIGX5DFRIIJUJW2SFSELBXL").toScVal()]),
    call("get_positions[USTRY_supplier_3]", "get_positions", [new Address("GC2YM7ZWTKJ7STL272N2VESSRCEANUERDNTYNWDPMQHGTZLY2MC2UIXE").toScVal()]),
  ],
  Orbit_other_source: [
    call("lastprice[USD]", "lastprice", [assetScVal({ kind: "Other", value: "USD" })]),
    call("lastprice[MXN]", "lastprice", [assetScVal({ kind: "Other", value: "MXN" })]),
    call("lastprice[BRL]", "lastprice", [assetScVal({ kind: "Other", value: "BRL" })]),
  ],
  Orbit_USTRY_pool: [
    call("get_positions[USTRY_supplier_1]", "get_positions", [new Address("GCTDHRMLMYROIUJKVXZ2VOV6OC37UX6LUPX44CIBQQ2HX3FPHNL3SEK2").toScVal()]),
    call("get_positions[USTRY_supplier_2]", "get_positions", [new Address("GAETN3MSNJDPK62CJ6JVOUNOD63RJN3HWHVLZLJMQXN7RJEMZPJ3SZ6X").toScVal()]),
    call("get_positions[USTRY_supplier_3]", "get_positions", [new Address("CB5FP32DQKDA7Z7SJ7DGP2FRJRQLPXBSRMSK2KNLGC3V4SXWIIWLJWKM").toScVal()]),
  ],
  YieldBlox_new_pool: [
    ...YIELDBLOX_POSITION_ACCOUNTS.map((address, index) =>
      call("get_positions[" + index + "]", "get_positions", [new Address(address).toScVal()])
    ),
  ],
  reflector_dex_feed: [
    call("base", "base"), call("decimals", "decimals"), call("assets", "assets"),
    call("resolution", "resolution"), call("last_timestamp", "last_timestamp"),
    call("version", "version"), call("history_retention_period", "history_retention_period"),
    call("cache_size", "cache_size"),
    call("lastprice[USTRY]", "lastprice", [assetScVal(USTRY)]),
    call("lastprice[XLM_SAC]", "lastprice", [assetScVal(XLM_SAC)]),
    call("lastprice[EURC_SAC]", "lastprice", [assetScVal(EURC_SAC)]),
    call("lastprice[USDC_SAC]", "lastprice", [assetScVal(USDC_SAC)]),
    call("lastprice[AQUA_SAC]", "lastprice", [assetScVal(AQUA_SAC)]),
  ],
  YieldBlox_pool_oracle: [
    call("oracles", "oracles"), call("asset_configs", "asset_configs"),
    call("max_age", "max_age"), call("base", "base"), call("decimals", "decimals"),
    call("assets", "assets"), call("lastprice[USTRY]", "lastprice", [assetScVal(USTRY)]),
  ],
  Blend_V2_1_Pool_Factory: [
    call("is_pool[Fixed_v2_1]", "is_pool", [new Address("CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO").toScVal()]),
  ],
  Blend_V2_1_Backstop: [
    call("pool_data[Fixed_v2_1]", "pool_data", [new Address("CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO").toScVal()]),
    call("backstop_token", "backstop_token"),
    call("reward_zone", "reward_zone"),
  ],
  Blend_V2_1_Fixed_pool: [
    call("get_config", "get_config"), call("get_reserve_list", "get_reserve_list"),
    ...[
      "GB5F2BYPFRSCMQPPR226EDCMZDVAVYNN5JIEDLPIN2AV3QMYKUFNXHNB",
      "GAA7NXZLFOJJJ5QEDXBUF3AUZV2P3IM345DP72YNSL6H4V4IQDZ3AQCY",
      "GBXXWUPM76JEEIPTJU4DRD4HYCHXR3Q6V5EDLFN46FH6G355GHMTQVIX",
      "CCCUDVUXYBBY4EST4NXFWFQWNTZZCK5XSUVEJJDHZJMWEIGCQ6ELLYUQ",
      "CB2GDECXYRZGSMTVUEKDLWMP2PTPJK6HCM6EDR5Y5TNMD37KJQBE4ZG5",
      "GCTSFIICPYZW2R6HWA25IWDHQYSFBJJUAXVYHGUQ7K64G54ZQ6OOJUF6",
      "GA2T6Z2YBWFQZLNSZI6XDWXSZZUXEJ2ZPQNZMYHNFIXSVAEI3AEMKPWN",
      "GD3ZOZM4ZXSK6DQICFSWHGFRHGXQBKKV5WE45OGVFML5MAMOWIOZR2VI",
      "GAUB4G3TD36RMKRREGKMROCW3TO5T5XD5VIBU4DEA7CXFCMXZBYV4U4O",
      "GDFCGCHYU7IQ626SUSQBFV3NSIKQMFLQUFXYYBTXTF65PCLB27X4RABH",
      "GCWVWZFZH3ARDO3QHMIESHXWZQZVI3GZXY4L2WT3GE6J3XXIQW2SQJGQ",
      "GCW34A26ATNJQOT5MTDBWAT65XL3SA73ROM4IVNZ4NIGPSAGH5NATUZU",
      "GAL7FE6AZLUOK76B2ZDXHB2QCKG7EJQ4YWZ7QEOURD6PCUTRNGQUSUAI",
      "GAO4DB4KGLQFTN6BY34IEJ4BQG2R2ZEIG3G5K4OFH4BML65CDC77M7FL",
      "GBLNIY73NYDZF3ANWJ3UTASYNGXEMSKR2SWUG2ALKFYGTOU5KBCAG3XY",
      "GB6Y24VSBEQUSOLJ6RAM4PCH2GXLM7MGZWUNNLC7ILRLYKQK3BPJTUTI",
      "GDSOBMG4XI74JD4BO2KXLLGWH4UEOSP3NFTJ4T26RATJG5PAUV2VUKJK",
      "GAM42UHNE3UBNTKU5VTRO6FTE6H5FWCCPFE3I4KQENXJSMUGOALZDT5V",
      "GDERHUGBQRXIIFAJYFU4RRVQXNDPYPP4J3UL4AXYRFPIFVKHMPW3EKNQ",
      "GBSK5T7O2F47Y7ZWHDYUVSVBD7KQH5JKWI5SHK2CXUBWNCOIT2MHYZGG",
      "GARTBJJCXFJ4Y5ZLXV5FFVACX3ZJIFSCUGO5WT2KTEBMBGTU2DUBMNYD",
      "GB3KYXUMT5DGLWK2MWF32JZ5HTL4JXF3M7NLWTWFILNMW6O5BZWZRT4N",
      "GCOKEXIOLBMB4WA5ZNURCOJ4FCZH34TMFCX6TEAMSFGZXWDXGP7ZJMEF",
      "CDTM2XCD7RBRK2Y27MWTGPYQH6TT4ROV5O6BQG3KI2FMWJ25GOVAOJ5U",
      "CAMOG4JU5ELNMXT2VHDAYL3OU5NGO3K6NHERITYGLY2WYN5KGMWLHX6A",
      "CCFGKDNJECCZ2HHTCJXEQWRWZQEIKEIQF7JFU3KUZCI3IE4K5NVEVM3K",
      "GAPNT32774YFGFMSKQG3XYO5GSPEG33TSRQUNR42QQ52R2MEWSBZJK5S",
    ].map((account, index) => call(`get_positions[borrower_${index + 1}]`, "get_positions", [new Address(account).toScVal()])),
    call("get_reserve[XLM]", "get_reserve", [new Address("CAS3J7GYLGXMF6TDJBBYYSE3HQ6BBSMLNUQ34T6TZMYMW2EVH34XOWMA").toScVal()]),
    call("get_reserve[USDC]", "get_reserve", [new Address("CCW67TSZV3SSS2HXMBQ5JFGCKJNXKZM7UQUWUZPUTHXSTZLEO7SJMI75").toScVal()]),
    call("get_reserve[EURC]", "get_reserve", [new Address("CDTKPWPLOURQA2SGTKTUQOWRCBZEORB4BWBOMJ3D3ZTQQSGE5F6JBQLV").toScVal()]),
  ],
  Blend_V2_1_Fixed_oracle: [
    call("oracles", "oracles"), call("asset_configs", "asset_configs"),
    call("max_age", "max_age"), call("base", "base"), call("decimals", "decimals"),
    call("assets", "assets"),
    call("lastprice[XLM_SAC]", "lastprice", [assetScVal(XLM_SAC)]),
    call("lastprice[USDC_SAC]", "lastprice", [assetScVal(USDC_SAC)]),
    call("lastprice[EURC_SAC]", "lastprice", [assetScVal(EURC_SAC)]),
  ],
  Etherfuse_pool_oracle: [
    call("oracles", "oracles"), call("asset_configs", "asset_configs"),
    call("max_age", "max_age"), call("base", "base"), call("decimals", "decimals"),
    call("assets", "assets"),
    call("lastprice[USTRY]", "lastprice", [assetScVal(USTRY)]),
    call("lastprice[XLM_SAC]", "lastprice", [assetScVal(XLM_SAC)]),
    call("lastprice[USDC_SAC]", "lastprice", [assetScVal(USDC_SAC)]),
  ],
  Orbit_pool_oracle: [
    call("decimals", "decimals"),
    call("lastprice[USTRY]", "lastprice", [assetScVal(USTRY)]),
  ],
  YieldBlox_new_pool_oracle: [
    call("base", "base"), call("decimals", "decimals"), call("assets", "assets"),
    call("lastprice[USTRY]", "lastprice", [assetScVal(USTRY)]),
    call("lastprice[USDC]", "lastprice", [assetScVal(USDC)]),
    call("lastprice[EURC]", "lastprice", [assetScVal(EURC)]),
    call("lastprice[XLM]", "lastprice", [assetScVal(XLM)]),
    call("lastprice[AQUA]", "lastprice", [assetScVal(AQUA)]),
    call("lastprice[AQUA_SAC]", "lastprice", [assetScVal(AQUA_SAC)]),
    call("prices[USTRY,4]", "prices", [assetScVal(USTRY), u32(4)]),
  ],
  ReflectorFusion_oracle: [
    call("oracles", "oracles"), call("asset_configs", "asset_configs"),
    call("max_age", "max_age"), call("base", "base"), call("decimals", "decimals"),
    call("assets", "assets"), call("lastprice[USTRY]", "lastprice", [assetScVal(USTRY)]),
  ],
  reflector_cex_feed: [
    call("base", "base"), call("decimals", "decimals"), call("assets", "assets"),
    call("resolution", "resolution"), call("last_timestamp", "last_timestamp"),
    call("version", "version"), call("history_retention_period", "history_retention_period"),
    call("cache_size", "cache_size"),
    call("lastprice[Other:XLM]", "lastprice", [assetScVal(XLM)]),
    call("lastprice[Other:USDC]", "lastprice", [assetScVal(USDC)]),
    call("lastprice[Other:EURC]", "lastprice", [assetScVal(EURC)]),
    // Read recent Pulse rounds so Blend's temporal max_dev check can be
    // independently evaluated against the underlying feed history.
    call("prices[Other:XLM,20]", "prices", [assetScVal(XLM), u32(20)]),
    call("prices[Other:USDC,20]", "prices", [assetScVal(USDC), u32(20)]),
    call("prices[Other:EURC,20]", "prices", [assetScVal(EURC), u32(20)]),
  ],
  etherfuse_ustry_source: [
    call("base", "base"), call("decimals", "decimals"), call("assets", "assets"),
    call("resolution", "resolution"), call("last_timestamp", "last_timestamp"),
    call("version", "version"), call("history_retention_period", "history_retention_period"),
    call("cache_size", "cache_size"),
    call("lastprice[USTRY]", "lastprice", [assetScVal(USTRY)]),
    call("prices[USTRY,4]", "prices", [assetScVal(USTRY), u32(4)]),
  ],
};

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
function contractDataLedgerKey(contractId, key, durability = "persistent") {
  const data = new xdr.LedgerKeyContractData({
    contract: new Address(contractId).toScAddress(),
    key,
    durability: durability === "temporary"
      ? xdr.ContractDataDurability.temporary()
      : xdr.ContractDataDurability.persistent(),
  });
  return xdr.LedgerKey.contractData(data);
}
function aggregatorDataKey(variant, asset) {
  return xdr.ScVal.scvVec([
    xdr.ScVal.scvSymbol(variant),
    assetScVal(asset),
  ]);
}
async function readContractInstance(contractId, reachableUrls, includeReserveList = false) {
  const ledgerKey = contractDataLedgerKey(contractId, xdr.ScVal.scvLedgerKeyContractInstance());
  const encoded = ledgerKey.toXDR("base64");
  const errors = [];
  for (const url of reachableUrls) {
    try {
      const response = await rpcCall(url, "getLedgerEntries", { keys: [encoded] });
      const entry = response.entries?.[0];
      if (!entry) return { status: "not_found", rpc_url: url, latest_ledger: response.latestLedger || null, errors };
      const ledgerEntry = xdr.LedgerEntryData.fromXDR(entry.xdr, "base64");
      const val = ledgerEntry.contractData().val();
      const instance = val.instance();
      const executable = instance.executable();
      const storage = instance.storage();
      const storageItems = Array.isArray(storage) ? storage : [];
      let reserveList = null;
      let reserveListMeta = null;
      if (includeReserveList) {
        try {
          const resListKey = contractDataLedgerKey(contractId, xdr.ScVal.scvSymbol("ResList")).toXDR("base64");
          const resListResponse = await rpcCall(url, "getLedgerEntries", { keys: [resListKey] });
          const resListEntry = resListResponse.entries?.[0];
          if (resListEntry) {
            const resListData = xdr.LedgerEntryData.fromXDR(resListEntry.xdr, "base64");
            reserveList = scValToNative(resListData.contractData().val());
            reserveListMeta = {
              last_modified_ledger: resListEntry.lastModifiedLedgerSeq || null,
              live_until_ledger: resListEntry.liveUntilLedgerSeq || null,
            };
          }
        } catch (error) {
          errors.push({ url, key: "ResList", error: String(error) });
        }
      }
      return {
        status: "read",
        rpc_url: url,
        latest_ledger: response.latestLedger || null,
        wasm_hash: Buffer.from(executable.wasmHash()).toString("hex"),
        last_modified_ledger: entry.lastModifiedLedgerSeq || null,
        live_until_ledger: entry.liveUntilLedgerSeq || null,
        reserve_list: reserveList,
        reserve_list_meta: reserveListMeta,
        instance_storage: storageItems.map(item => ({
          key: scValToNative(item.key()),
          value: scValToNative(item.val()),
        })),
        errors,
      };
    } catch (error) {
      errors.push({ url, error: String(error) });
    }
  }
  return { status: "all_rpc_endpoints_failed", errors };
}

async function readCustomOracleStorage(contractId, reachableUrls) {
  const assets = [
    ["USTRY_SAC", USTRY], ["XLM_SAC", XLM_SAC], ["USDC_SAC", USDC_SAC],
    ["EURC_SAC", EURC_SAC], ["AQUA_SAC", AQUA_SAC],
    ["XLM_OTHER", XLM], ["USDC_OTHER", USDC], ["EURC_OTHER", EURC], ["AQUA_OTHER", AQUA],
  ];
  const specs = [{ label: "contract_instance", key: xdr.ScVal.scvLedgerKeyContractInstance() }];
  for (const [assetLabel, asset] of assets) {
    for (const variant of ["AssetConfig", "CircuitBreakerStatus", "CircuitBreakerTimeout", "Blocked"]) {
      for (const durability of ["persistent", "temporary"]) {
        specs.push({ label: variant + ":" + assetLabel + ":" + durability, key: aggregatorDataKey(variant, asset), durability });
      }
    }
  }
  const encoded = specs.map(s => contractDataLedgerKey(contractId, s.key, s.durability || "persistent").toXDR("base64"));
  const errors = [];
  for (const url of reachableUrls) {
    try {
      const response = await rpcCall(url, "getLedgerEntries", { keys: encoded });
      const entries = [];
      for (let i = 0; i < (response.entries || []).length; i++) {
        const entry = response.entries[i];
        let decoded = null;
        try {
          const ledgerEntry = xdr.LedgerEntryData.fromXDR(entry.xdr, "base64");
          const contractData = ledgerEntry.contractData();
          const val = contractData.val();
          if (val.switch() === xdr.ScValType.scvContractInstance()) {
            const storage = val.instance().storage();
            const storageDebug = storage ? {
              is_array: Array.isArray(storage),
              constructor: storage.constructor?.name || null,
              own_keys: Object.keys(storage),
              own_properties: Object.getOwnPropertyNames(storage),
              prototype_properties: Object.getOwnPropertyNames(Object.getPrototypeOf(storage)),
            } : null;
            let storageItems = [];
            if (Array.isArray(storage)) storageItems = storage;
            else if (storage && typeof storage.toArray === "function") storageItems = storage.toArray();
            else if (storage && typeof storage.value === "function") storageItems = storage.value();
            else if (storage && Array.isArray(storage.value)) storageItems = storage.value;
            else if (storage && Array.isArray(storage._value)) storageItems = storage._value;
            else if (storage && Number.isInteger(storage.length)) storageItems = Array.from({ length: storage.length }, (_, index) => storage[index]);
            decoded = {
              storage_debug: storageDebug,
              storage: storageItems.map(item => ({
                key: scValToNative(item.key()),
                value: scValToNative(item.val()),
              })),
            };
          } else {
            decoded = scValToNative(val);
          }
        } catch (error) {
          decoded = { decode_error: String(error), raw_xdr: entry.xdr };
        }
        const requestedKey = entry.key || "";
        const specIndex = requestedKey ? encoded.indexOf(requestedKey) : i;
        entries.push({
          label: specs[specIndex]?.label || "unmatched_entry_" + i,
          key_xdr: requestedKey,
          last_modified_ledger: entry.lastModifiedLedgerSeq || null,
          live_until_ledger: entry.liveUntilLedgerSeq || null,
          value: decoded,
        });
      }
      return {
        status: "read",
        rpc_url: url,
        latest_ledger: response.latestLedger || null,
        requested_key_count: specs.length,
        found_entry_count: entries.length,
        entries,
        errors,
      };
    } catch (error) {
      errors.push({ url, error: String(error) });
    }
  }
  return { status: "all_rpc_endpoints_failed", requested_key_count: specs.length, errors };
}

async function simulateView(contractId, callSpec, account, reachableUrls) {
  const errors = [];
  if (!account) return { status: "no_simulation_account", errors: [] };
  const transaction = new TransactionBuilder(account, {
    fee: BASE_FEE,
    networkPassphrase: Networks.PUBLIC,
  })
    .addOperation(new Contract(contractId).call(callSpec.method, ...callSpec.args))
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
  return { status: reachableUrls.length ? "all_rpc_endpoints_failed" : "no_reachable_rpc", errors };
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const targets = parseCsv(fs.readFileSync(TARGETS, "utf8"));
  const rpcDiagnostics = await diagnoseRpc();
  const reachableUrls = rpcDiagnostics.filter(x => x.reachable).map(x => x.url);
  const source = await loadSimulationAccount();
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
    const calls = CALLS_BY_ROLE[target.role] || [
      call("oracles", "oracles"), call("asset_configs", "asset_configs"),
      call("max_age", "max_age"), call("base", "base"), call("decimals", "decimals"),
      call("assets", "assets"),
    ];
    for (const callSpec of calls) {
      const result = await simulateView(contractId, callSpec, source.account, reachableUrls);
      contractResult.view_results[callSpec.label] = result;
      methodRows.push({
        contract_address: contractId,
        role: target.role,
        method: callSpec.label,
        result: result.status === "simulated_without_submission" ? flatten(result.result) : "",
        status: result.status,
        rpc_url: result.rpc_url || "",
        error: result.errors?.map(e => e.error).join(" | ") || "",
      });
    }
    if (target.role === "YieldBlox_new_pool_oracle") {
      contractResult.storage_reads = await readCustomOracleStorage(contractId, reachableUrls);
    }
    if (target.role.endsWith("_pool")) {
      contractResult.contract_instance = await readContractInstance(contractId, reachableUrls, true);
    }
    if (
      target.role !== "YieldBlox_new_pool" &&
      target.role !== "YieldBlox_new_pool_oracle" &&
      (target.role.includes("adapter") || target.role.includes("feed") || target.role.includes("oracle") || target.role.includes("source") || target.role.toLowerCase().includes("backstop") || target.role.toLowerCase().includes("factory"))
    ) {
      contractResult.contract_instance = await readContractInstance(contractId, reachableUrls, false);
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
