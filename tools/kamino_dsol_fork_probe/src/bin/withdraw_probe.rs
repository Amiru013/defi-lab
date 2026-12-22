use klend_interface::{
    helpers::{withdraw::withdraw, ObligationInfo, ReserveInfo},
    pda::ReservePdas,
    KLEND_PROGRAM_ID,
};
use solana_client::rpc_client::RpcClient;
use solana_commitment_config::CommitmentConfig;
use solana_pubkey::Pubkey;
use solana_sdk::{
    instruction::{AccountMeta, Instruction},
    signature::Signature,
    signer::{keypair::Keypair, Signer},
    transaction::Transaction,
};
use std::{env, fs, str::FromStr, thread::sleep, time::Duration};

const DSOL_RESERVE: &str = "StGKGcLQoTsWzQ1tFY2bWqrdiuBhqdFE4niiAutQxQB";
const SOL_RESERVE: &str = "d4A2prbA2whesmvHaL88BH6Ewn5N4bTSU2Ze8P6Bc4Q";

fn keypair_from_file(path: &str) -> Result<Keypair, Box<dyn std::error::Error>> {
    let bytes: Vec<u8> = serde_json::from_slice(&fs::read(path)?)?;
    if bytes.len() != 64 { return Err(format!("expected 64-byte keypair, got {}", bytes.len()).into()); }
    let seed: [u8; 32] = bytes[..32].try_into()?;
    let payer = Keypair::new_from_array(seed);
    let expected = Pubkey::new_from_array(bytes[32..64].try_into()?);
    if payer.pubkey() != expected { return Err("payer keypair public key mismatch".into()); }
    Ok(payer)
}

fn send_confirm(rpc: &RpcClient, payer: &Keypair, instructions: &[Instruction]) -> Result<String, Box<dyn std::error::Error>> {
    let blockhash = rpc.get_latest_blockhash()?;
    let tx = Transaction::new_signed_with_payer(instructions, Some(&payer.pubkey()), &[payer], blockhash);
    let sig: Signature = rpc.send_transaction(&tx)?;
    for _ in 0..90 {
        let response = rpc.get_signature_statuses(&[sig])?;
        if let Some(Some(status)) = response.value.first() {
            if let Some(err) = &status.err { return Err(format!("transaction {sig} failed: {err:?}").into()); }
            return Ok(sig.to_string());
        }
        sleep(Duration::from_secs(1));
    }
    Err(format!("transaction {sig} status timeout").into())
}

fn health(data: &[u8]) -> serde_json::Value {
    let debt = u128::from_le_bytes(data[2208..2224].try_into().unwrap()) as f64 / 2f64.powi(60);
    let unhealthy = u128::from_le_bytes(data[2256..2272].try_into().unwrap()) as f64 / 2f64.powi(60);
    serde_json::json!({
        "debt_value_usd": debt,
        "unhealthy_borrow_value_usd": unhealthy,
        "health_factor": if debt > 0.0 { Some(unhealthy/debt) } else { None },
        "last_update_stale": data[24],
        "price_status": data[25],
        "elevation_group": data[2285]
    })
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 6 {
        return Err("usage: withdraw_probe <rpc> <payer.json> <obligation> <withdraw_bps> <out.json>".into());
    }
    let rpc = RpcClient::new_with_commitment(args[1].clone(), CommitmentConfig::processed());
    let payer = keypair_from_file(&args[2])?;
    let obligation = Pubkey::from_str(&args[3])?;
    let requested_bps: u64 = args[4].parse()?;
    let out_path = &args[5];
    let dsol_reserve = Pubkey::from_str(DSOL_RESERVE)?;
    let sol_reserve = Pubkey::from_str(SOL_RESERVE)?;

    let obligation_account = rpc.get_account(&obligation)?;
    if obligation_account.owner != KLEND_PROGRAM_ID {
        return Err(format!("obligation owner mismatch: {}", obligation_account.owner).into());
    }
    let before = health(&obligation_account.data);
    let obligation_owner = Pubkey::new_from_array(obligation_account.data[64..96].try_into()?);
    let payer_is_obligation_owner = payer.pubkey() == obligation_owner;
    let obligation_info = ObligationInfo::from_account_data(obligation, &obligation_account.data)?;
    if !obligation_info.deposit_reserves.contains(&dsol_reserve) || !obligation_info.borrow_reserves.contains(&sol_reserve) {
        return Err("synthetic obligation is not dSOL-collateral/SOL-debt".into());
    }

    let mut reserve_infos = Vec::new();
    for address in obligation_info.deposit_reserves.iter().chain(obligation_info.borrow_reserves.iter()) {
        if reserve_infos.iter().any(|r: &ReserveInfo| r.address == *address) { continue; }
        let account = rpc.get_account(address)?;
        if account.owner != KLEND_PROGRAM_ID { return Err(format!("reserve owner mismatch for {address}").into()); }
        reserve_infos.push(ReserveInfo::from_account_data(*address, &account.data)?);
    }
    let withdraw_reserve = reserve_infos.iter().find(|r| r.address == dsol_reserve).ok_or("dSOL reserve info missing")?;
    let dsol_mint = withdraw_reserve.liquidity_mint;
    let token_program = withdraw_reserve.liquidity_token_program;
    // Use the reserve's own liquidity vault as a valid token-account placeholder.
    // The test only simulates the final withdraw instruction; it never submits a
    // withdrawal, so no user ATA creation or token movement is needed.
    let reserve_pdas = ReservePdas::derive(&KLEND_PROGRAM_ID, &dsol_reserve);
    let destination_token_account = reserve_pdas.liquidity_supply_vault;

    let mut dsol_deposit_amount = 0u64;
    for i in 0..8 {
        let off = 96 + i * 136;
        if obligation_account.data[off..off+32] == dsol_reserve.to_bytes() {
            dsol_deposit_amount = u64::from_le_bytes(obligation_account.data[off+32..off+40].try_into()?);
            break;
        }
    }
    if dsol_deposit_amount == 0 { return Err("dSOL deposit amount not found".into()); }

    let mut attempts = Vec::new();
    let mut selected: Option<(u64, Vec<Instruction>)> = None;
    let mut bps_list = vec![requested_bps];
    for bps in [900u64,800,700,600,500,400,300,200,100,50,25,10] {
        if bps < requested_bps && !bps_list.contains(&bps) { bps_list.push(bps); }
    }
    bps_list.sort_unstable_by(|a,b| b.cmp(a));
    for bps in bps_list {
        let collateral_amount = dsol_deposit_amount.saturating_mul(bps)/10000;
        if collateral_amount == 0 { continue; }
        let built_instructions = withdraw(
            payer.pubkey(), withdraw_reserve, &obligation_info, &reserve_infos,
            destination_token_account, collateral_amount, None,
        );
        // The helper prepends reserve/obligation refresh instructions. For this isolated
        // authorization test, cached price metadata is normalized by the fork bootstrap;
        // simulate only the final withdraw instruction so the test reaches the owner check
        // without relying on the separate refresh builder path.
        let withdraw_ix = built_instructions.into_iter().last()
            .ok_or("withdraw helper returned no instruction")?;
        let instructions = vec![withdraw_ix];
        let blockhash = rpc.get_latest_blockhash()?;
        let tx = Transaction::new_signed_with_payer(&instructions, Some(&payer.pubkey()), &[&payer], blockhash);
        let sim = rpc.simulate_transaction(&tx)?;
        let error = sim.value.err.map(|e| format!("{e:?}"));
        let logs = sim.value.logs.unwrap_or_default();
        attempts.push(serde_json::json!({
            "withdraw_bps":bps,
            "collateral_amount_raw":collateral_amount,
            "simulation_succeeded":error.is_none(),
            "error":error,
            "logs":logs
        }));
        if attempts.last().unwrap()["simulation_succeeded"] == true {
            selected = Some((collateral_amount, instructions));
            break;
        }
    }

    let accepted = attempts.iter().any(|x| x["simulation_succeeded"] == true);
    let output = serde_json::json!({
        "status": if accepted { "withdraw_instruction_accepted_in_simulation" } else { "no_withdraw_amount_accepted" },
        "payer":payer.pubkey().to_string(),
        "obligation_owner":obligation_owner.to_string(),
        "payer_is_obligation_owner":payer_is_obligation_owner,
        "obligation":obligation.to_string(),
        "dsol_mint":dsol_mint.to_string(),
        "destination_token_account":destination_token_account.to_string(),
        "destination_is_reserve_liquidity_vault":true,
        "dsol_deposit_amount_raw":dsol_deposit_amount,
        "before_withdraw":before,
        "attempts":attempts,
        "withdraw_instruction_submitted":false,
        "mainnet_transaction_submitted":false,
        "methodology":"Simulated only the final withdraw instruction with an unrelated local signer and a valid reserve token-account placeholder. No withdrawal instruction was submitted, even if simulation accepted it."
    });
    fs::write(out_path,serde_json::to_vec_pretty(&output)?)?;
    println!("{}",serde_json::to_string_pretty(&output)?);
    Ok(())
}
