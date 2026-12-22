use klend_interface::{helpers::{ObligationInfo, ReserveInfo}, pda::ReservePdas, KLEND_PROGRAM_ID};
use solana_client::rpc_client::RpcClient;
use solana_commitment_config::CommitmentConfig;
use solana_pubkey::Pubkey;
use std::{env, fs, str::FromStr};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 5 {
        return Err("usage: inventory <rpc> <obligation> <dsol_reserve> <out.json>".into());
    }
    let rpc = RpcClient::new_with_commitment(args[1].clone(), CommitmentConfig::confirmed());
    let obligation = Pubkey::from_str(&args[2])?;
    let dsol_reserve = Pubkey::from_str(&args[3])?;
    let obligation_account = rpc.get_account(&obligation)?;
    if obligation_account.owner != KLEND_PROGRAM_ID {
        return Err(format!("obligation owner mismatch: {}", obligation_account.owner).into());
    }
    let obligation_info = ObligationInfo::from_account_data(obligation, &obligation_account.data)?;
    if !obligation_info.deposit_reserves.contains(&dsol_reserve) {
        return Err("target obligation does not deposit the dSOL reserve".into());
    }
    let reserve_account = rpc.get_account(&dsol_reserve)?;
    if reserve_account.owner != KLEND_PROGRAM_ID {
        return Err(format!("dSOL reserve owner mismatch: {}", reserve_account.owner).into());
    }
    let reserve = ReserveInfo::from_account_data(dsol_reserve, &reserve_account.data)?;
    let pdas = ReservePdas::derive(&KLEND_PROGRAM_ID, &dsol_reserve);
    let mut dsol_amount = 0u64;
    for i in 0..8 {
        let off = 96 + i * 136;
        if obligation_account.data[off..off+32] == dsol_reserve.to_bytes() {
            dsol_amount = u64::from_le_bytes(obligation_account.data[off+32..off+40].try_into()?);
            break;
        }
    }
    let owner = Pubkey::new_from_array(obligation_account.data[64..96].try_into()?);
    let result = serde_json::json!({
        "obligation": obligation.to_string(),
        "obligation_owner": owner.to_string(),
        "dsol_reserve": dsol_reserve.to_string(),
        "dsol_deposit_amount_raw": dsol_amount,
        "dsol_deposit_amount_tokens_9_decimals": dsol_amount as f64 / 1e9,
        "lending_market": reserve.lending_market.to_string(),
        "liquidity_mint": reserve.liquidity_mint.to_string(),
        "liquidity_token_program": reserve.liquidity_token_program.to_string(),
        "liquidity_supply_vault": pdas.liquidity_supply_vault.to_string(),
        "fee_vault": pdas.fee_vault.to_string(),
        "collateral_mint": pdas.collateral_mint.to_string(),
        "collateral_supply_vault": pdas.collateral_supply_vault.to_string(),
        "klend_program": KLEND_PROGRAM_ID.to_string()
    });
    fs::write(&args[4], serde_json::to_vec_pretty(&result)?)?;
    println!("{}", serde_json::to_string_pretty(&result)?);
    Ok(())
}
