import fs from 'node:fs/promises';
import { TronNode, TronProvider } from '@tvmjs/client';
import { TronWeb } from 'tronweb';

const fixture = JSON.parse(await fs.readFile('fork-state.json', 'utf8'));
const BACKEND = fixture.backend_base58;
const POSTER = fixture.poster_base58;
const ASSET = fixture.asset_base58;

function strip0x(value) {
  return String(value ?? '').replace(/^0x/i, '').toLowerCase();
}
function word(value) {
  return BigInt(value).toString(16).padStart(64, '0');
}
function addressWord(base58) {
  let hex = TronWeb.address.toHex(base58).replace(/^0x/i, '').toLowerCase();
  if (hex.startsWith('41')) hex = hex.slice(2);
  if (hex.length !== 40) throw new Error('Bad TRON address encoding: ' + base58 + ' => ' + hex);
  return hex.padStart(64, '0');
}
function encodeDynamicArrays(addresses, values) {
  const first = word(addresses.length) + addresses.map(addressWord).join('');
  const second = word(values.length) + values.map(word).join('');
  const offset1 = 64;
  const offset2 = 64 + first.length / 2;
  return word(offset1) + word(offset2) + first + second;
}
function decodeWords(result, count) {
  const raw = strip0x(result);
  if (raw.length < count * 64) throw new Error('Short ABI return data: ' + raw);
  return Array.from({ length: count }, (_, i) => BigInt('0x' + raw.slice(i * 64, (i + 1) * 64)));
}
function storageWord(value) {
  return '0x' + BigInt(value).toString(16).padStart(64, '0');
}
function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function setupLocal() {
  const node = await TronNode.create();
  const provider = new TronProvider(node);
  await node.tre.blockTime(0);
  const accountSet = await node.admin.accounts();
  const localOwner = TronWeb.address.fromPrivateKey(accountSet.privateKeys[0]);
  await node.tre.setAccountBalance(POSTER, '1000000000000');
  await node.tre.unlockedAccounts([localOwner, POSTER]);

  const abi = fixture.abi_entries;
  const constructorParameter = [
    addressWord(POSTER),
    word(0), word(0), word(0), word(0),
  ].join('');
  const built = await provider.request({
    method: 'wallet/deploycontract',
    params: {
      owner_address: localOwner,
      bytecode: strip0x(fixture.creation_bytecode),
      parameter: constructorParameter,
      abi,
      name: 'PriceOracle',
      call_value: 0,
      consume_user_resource_percent: 100,
      origin_energy_limit: 1000000000,
      fee_limit: 1000000000,
      visible: true,
    },
  });
  const localAddress = built.contract_address;
  assert(typeof localAddress === 'string' && localAddress.length > 0, 'deploy builder returned no contract address');
  const deployed = await provider.request({
    method: 'wallet/broadcasttransaction',
    params: built,
  });
  assert(deployed.result === true, 'local TVM deployment failed: ' + JSON.stringify(deployed));

  const info = await provider.request({
    method: 'wallet/getcontractinfo',
    params: { value: localAddress, visible: true },
  });
  const localRuntime = strip0x(info.runtimecode);
  const liveRuntime = strip0x(fixture.runtime_code);
  const runtimeMatch = localRuntime === liveRuntime;
  if (!runtimeMatch) {
    throw new Error(
      'TVMJS deployed runtime does not match TRON mainnet runtime: local=' +
      localRuntime.length / 2 + ' bytes, mainnet=' + liveRuntime.length / 2 + ' bytes',
    );
  }

  const roots = {
    paused: 0, readers: 1, assetPrices: 2, anchorAdmin: 3,
    pendingAnchorAdmin: 4, poster: 5, maxSwing: 6, anchors: 7, pendingAnchors: 8,
  };
  for (const [name, slot] of Object.entries(roots)) {
    let value = BigInt(fixture.base_storage[name]);
    if (name === 'anchors') value = 0n;
    await node.tre.setAccountStorageAt(localAddress, storageWord(slot), storageWord(value));
  }

  const slots = fixture.storage_slots;
  await node.tre.setAccountStorageAt(localAddress, storageWord(slots.reader), storageWord(fixture.reader));
  await node.tre.setAccountStorageAt(localAddress, storageWord(slots.asset_price), storageWord(fixture.asset_price));
  // Preserve the live anchor price and place its period immediately before the local test period.
  await node.tre.setAccountStorageAt(localAddress, storageWord(slots.anchor), storageWord(1));
  await node.tre.setAccountStorageAt(localAddress, storageWord(BigInt(slots.anchor) + 1n), storageWord(fixture.anchor_price));
  await node.tre.setAccountStorageAt(localAddress, storageWord(slots.pending_anchor), storageWord(fixture.pending_anchor));
  // Local period 2 mirrors a mainnet transition from an existing anchor in period 1.
  for (let i = 0; i < 6; i++) await node.tre.mine(100);

  return { node, provider, localAddress, runtimeMatch };
}

async function readPrice(provider, localAddress) {
  const result = await provider.request({
    method: 'wallet/triggerconstantcontract',
    params: {
      owner_address: POSTER,
      contract_address: localAddress,
      function_selector: 'assetPrices(address)',
      parameter: addressWord(ASSET),
      visible: true,
    },
  });
  assert(Array.isArray(result.constant_result) && result.constant_result.length > 0,
    'assetPrices constant call failed: ' + JSON.stringify(result));
  return decodeWords(result.constant_result[0], 1)[0];
}
async function readAnchor(provider, localAddress) {
  const result = await provider.request({
    method: 'wallet/triggerconstantcontract',
    params: {
      owner_address: POSTER,
      contract_address: localAddress,
      function_selector: 'anchors(address)',
      parameter: addressWord(ASSET),
      visible: true,
    },
  });
  assert(Array.isArray(result.constant_result) && result.constant_result.length > 0,
    'anchors constant call failed: ' + JSON.stringify(result));
  return decodeWords(result.constant_result[0], 2);
}
async function sendPrices(provider, localAddress, addresses, prices) {
  const built = await provider.request({
    method: 'wallet/triggersmartcontract',
    params: {
      owner_address: POSTER,
      contract_address: localAddress,
      function_selector: 'setPrices(address[],uint256[])',
      parameter: encodeDynamicArrays(addresses, prices),
      fee_limit: 1000000000,
      visible: true,
    },
  });
  assert(built.transaction, 'triggerSmartContract did not build transaction: ' + JSON.stringify(built));
  const result = await provider.request({
    method: 'wallet/broadcasttransaction',
    params: built.transaction,
  });
  assert(result.result === true, 'local TVM transaction rejected: ' + JSON.stringify(result));
  await provider.node.tre.mine(1);
  return result.txid;
}
function nextMax(value, swing) {
  return value + ((value * swing + 5n * 10n ** 17n) / 10n ** 18n);
}

const summary = {
  engine: '@tvmjs/client + TVMJS',
  live_backend: fixture.backend_base58,
  live_asset: ASSET,
  live_block: fixture.block_number,
  live_anchor_price: String(fixture.anchor_price),
  live_asset_price: String(fixture.asset_price),
  live_runtime_bytes: fixture.runtime_bytes,
  runtime_sha256: fixture.runtime_sha256,
  scenarios: [],
};

{
  const { node, provider, localAddress, runtimeMatch } = await setupLocal();
  const swing = BigInt(fixture.base_storage.maxSwing);
  const first = nextMax(BigInt(fixture.anchor_price), swing);
  const second = nextMax(first, swing);
  const before = await readPrice(provider, localAddress);
  assert(before === BigInt(fixture.asset_price), 'local state seed price mismatch');
  const txid = await sendPrices(provider, localAddress, [ASSET, ASSET], [first, second]);
  const finalPrice = await readPrice(provider, localAddress);
  const [period, anchor] = await readAnchor(provider, localAddress);
  assert(finalPrice === second, 'duplicate batch did not produce second 10% step');
  assert(anchor === first, 'anchor did not remain at first update');
  assert(period === 2n, 'anchor period should advance to local period 2');
  summary.scenarios.push({
    name: 'duplicate_asset_two_steps',
    result: 'PASS',
    runtime_bytecode_match: runtimeMatch,
    txid,
    initial_price: String(before),
    first_price: String(first),
    second_price: String(second),
    final_price: String(finalPrice),
    final_anchor_period: String(period),
    final_anchor_price: String(anchor),
  });
}

{
  const { node, provider, localAddress, runtimeMatch } = await setupLocal();
  const swing = BigInt(fixture.base_storage.maxSwing);
  const first = nextMax(BigInt(fixture.anchor_price), swing);
  const second = nextMax(first, swing);
  const txid = await sendPrices(provider, localAddress, [ASSET], [second]);
  const finalPrice = await readPrice(provider, localAddress);
  const [period, anchor] = await readAnchor(provider, localAddress);
  const txInfo = await provider.request({
    method: 'wallet/gettransactioninfobyid',
    params: { value: txid, visible: true },
  });
  const txReceipt = await provider.request({
    method: 'wallet/gettransactionreceiptbyid',
    params: { value: txid, visible: true },
  });
  assert(finalPrice === first,
    'single 21% move was not capped: '+JSON.stringify({
      requested:String(second),expected:String(first),actual:String(finalPrice),
      anchor:String(anchor),period:String(period),txInfo,txReceipt
    }, (_, value) => typeof value === 'bigint' ? value.toString() : value));
  assert(anchor === first, 'single update anchor mismatch');
  summary.scenarios.push({
    name: 'single_21_percent_request_capped',
    result: 'PASS',
    runtime_bytecode_match: runtimeMatch,
    txid,
    requested_price: String(second),
    final_price: String(finalPrice),
    final_anchor_period: String(period),
    final_anchor_price: String(anchor),
  });
}

await fs.writeFile('tvmjs-fork-summary.json', JSON.stringify(summary, null, 2));
console.log(JSON.stringify(summary, null, 2));
