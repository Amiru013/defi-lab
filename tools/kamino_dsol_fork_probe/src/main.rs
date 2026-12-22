use klend_interface::{
    helpers::{liquidate::liquidate, ObligationInfo, ReserveInfo},
    KLEND_PROGRAM_ID,
};
use solana_client::rpc_client::RpcClient;
use solana_pubkey::Pubkey;
use solana_commitment_config::CommitmentConfig;
use solana_sdk::{
    
    signer::{keypair::Keypair, Signer},
    transaction::Transaction,
};
use std::{env, fs, str::FromStr, thread, time::{Duration, Instant}};

const MARKET: &str = "7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF";
const DSOL_RESERVE: &str = "StGKGcLQoTsWzQ1tFY2bWqrdiuBhqdFE4niiAutQxQB";
const SOL_RESERVE: &str = "d4A2prbA2whesmvHaL88BH6Ewn5N4bTSU2Ze8P6Bc4Q";

fn sf(data: &[u8], offset: usize) -> f64 {
    let raw = u128::from_le_bytes(data[offset..offset + 16].try_into().unwrap());
    raw as f64 / (2_f64.powi(60))
}
fn health(data: &[u8]) -> serde_json::Value {
    let debt = sf(data, 2208);
    let unhealthy = sf(data, 2256);
    serde_json::json!({
        "debt_value_sf": debt,
        "unhealthy_borrow_value_sf": unhealthy,
        "health_factor_cached": if debt > 0.0 { Some(unhealthy / debt) } else { None },
        "last_update_slot": u64::from_le_bytes(data[16..24].try_into().unwrap()),
        "last_update_stale": data[24],
        "price_status": data[25],
        "elevation_group": data[2285],
        "has_debt": data[2287] != 0
    })
}
fn hex(data: &[u8]) -> String { data.iter().map(|b| format!("{b:02x}")).collect() }

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = env::args().skip(1);
    let rpc_url = args.next().unwrap_or_else(|| "http://127.0.0.1:8899".to_string());
    let obligation = Pubkey::from_str(&args.next().ok_or("missing obligation pubkey")?)?;
    let out_path = args.next().unwrap_or_else(|| "artifacts/kamino-dsol-refresh-probe.json".to_string());
    let payer_path = args.next().ok_or("missing local payer keypair path")?;

    let dsol = Pubkey::from_str(DSOL_RESERVE)?;
    let sol = Pubkey::from_str(SOL_RESERVE)?;
    let market = Pubkey::from_str(MARKET)?;
    let rpc = RpcClient::new_with_commitment(rpc_url.clone(), CommitmentConfig::processed());

    let obligation_account = rpc.get_account(&obligation)?;
    if obligation_account.owner != KLEND_PROGRAM_ID {
        return Err(format!("obligation owner mismatch: {}", obligation_account.owner).into());
    }
    let before = health(&obligation_account.data);
    let obligation_info = ObligationInfo::from_account_data(obligation, &obligation_account.data)?;
    if !obligation_info.deposit_reserves.contains(&dsol) || !obligation_info.borrow_reserves.contains(&sol) {
        return Err("selected obligation does not contain dSOL collateral and SOL debt".into());
    }

    let mut reserve_infos = Vec::new();
    for address in obligation_info.deposit_reserves.iter().chain(obligation_info.borrow_reserves.iter()) {
        if reserve_infos.iter().any(|r: &ReserveInfo| r.address == *address) { continue; }
        let account = rpc.get_account(address)?;
        if account.owner != KLEND_PROGRAM_ID {
            return Err(format!("reserve owner mismatch for {address}: {}", account.owner).into());
        }
        reserve_infos.push(ReserveInfo::from_account_data(*address, &account.data)?);
    }
    let repay_reserve = reserve_infos.iter().find(|r| r.address == sol).ok_or("SOL repay reserve missing")?;
    let withdraw_reserve = reserve_infos.iter().find(|r| r.address == dsol).ok_or("dSOL withdraw reserve missing")?;

    // Build the canonical liquidation workflow. Its prefix contains the exact reserve
    // refreshes and refresh_obligation instruction; the final liquidation instruction
    // is deliberately not executed in this probe.
    let mut instructions = liquidate(
        Keypair::new().pubkey(),
        repay_reserve,
        withdraw_reserve,
        &obligation_info,
        &reserve_infos,
        Pubkey::new_unique(),
        Pubkey::new_unique(),
        Pubkey::new_unique(),
        1_000_000_000,
        0,
        0,
        None,
        None,
    );
    if instructions.len() < 2 {
        return Err(format!("liquidation builder returned only {} instruction(s)", instructions.len()).into());
    }
    let liquidation_ix = instructions.pop().unwrap();
    let refresh_count = instructions.len();
    if refresh_count == 0 { return Err("builder returned no refresh instructions".into()); }

    let payer_bytes: Vec<u8> = serde_json::from_slice(&fs::read(&payer_path)?)?;
    if payer_bytes.len() != 64 { return Err(format!("expected 64-byte Solana keypair, got {}", payer_bytes.len()).into()); }
    let payer_seed: [u8; 32] = payer_bytes[..32].try_into()?;
    let payer = Keypair::new_from_array(payer_seed);
    let expected_pubkey = Pubkey::new_from_array(payer_bytes[32..64].try_into()?);
    if payer.pubkey() != expected_pubkey {
        return Err("local payer keypair public key does not match preloaded account".into());
    }
    let payer_balance = rpc.get_balance(&payer.pubkey())?;
    if payer_balance < 5_000_000_000 {
        return Err(format!("preloaded local payer balance too low: {payer_balance}").into());
    }
    let blockhash = rpc.get_latest_blockhash()?;
    let tx = Transaction::new_signed_with_payer(&instructions, Some(&payer.pubkey()), &[&payer], blockhash);
    let refresh_sig = rpc.send_transaction(&tx)?;
    let status_deadline = Instant::now() + Duration::from_secs(45);
    let mut refresh_status = None;
    while Instant::now() < status_deadline {
        let statuses = rpc.get_signature_statuses(&[refresh_sig])?;
        if let Some(Some(status)) = statuses.value.first() {
            if let Some(err) = &status.err {
                return Err(format!("local refresh transaction failed: {err:?}; signature={refresh_sig}").into());
            }
            refresh_status = Some(format!("{:?}", status.confirmation_status));
            break;
        }
        thread::sleep(Duration::from_millis(250));
    }
    if refresh_status.is_none() {
        return Err(format!("local refresh transaction status timeout; signature={refresh_sig}").into());
    }

    let refreshed = rpc.get_account(&obligation)?;
    let after = health(&refreshed.data);
    let current_slot = rpc.get_slot()?;
    let after_slot = after["last_update_slot"].as_u64().unwrap_or(0);
    let output = serde_json::json!({
        "status": "success",
        "rpc": rpc_url,
        "market": market.to_string(),
        "obligation": obligation.to_string(),
        "dsol_reserve": dsol.to_string(),
        "sol_reserve": sol.to_string(),
        "deposit_reserves": obligation_info.deposit_reserves.iter().map(|p| p.to_string()).collect::<Vec<_>>(),
        "borrow_reserves": obligation_info.borrow_reserves.iter().map(|p| p.to_string()).collect::<Vec<_>>(),
        "refresh_instruction_count": refresh_count,
        "local_payer_balance_lamports": payer_balance,
        "local_payer_pubkey": payer.pubkey().to_string(),
        "refresh_transaction_signature_local_only": refresh_sig.to_string(),
        "refresh_transaction_confirmation_status": refresh_status,
        "slot_after_refresh": current_slot,
        "obligation_after_refresh_slot_age": current_slot.saturating_sub(after_slot),
        "before_refresh": before,
        "after_refresh": after,
        "liquidation_instruction_built": true,
        "liquidation_instruction": {
            "program_id": liquidation_ix.program_id.to_string(),
            "account_count": liquidation_ix.accounts.len(),
            "data_hex": hex(&liquidation_ix.data)
        },
        "liquidation_instruction_executed": false,
        "mainnet_transaction_submitted": false,
        "methodology": "Executed only the canonical refresh_reserve and refresh_obligation prefix on the isolated local fork. Built, but did not execute, the liquidation instruction. No Mainnet transaction was sent."
    });
    let path = std::path::Path::new(&out_path);
    if let Some(parent) = path.parent() { fs::create_dir_all(parent)?; }
    fs::write(path, serde_json::to_vec_pretty(&output)?)?;
    println!("{}", serde_json::to_string_pretty(&output)?);
    Ok(())
}
