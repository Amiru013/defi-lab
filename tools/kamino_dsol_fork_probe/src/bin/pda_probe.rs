use klend_interface::{pda::ReservePdas, KLEND_PROGRAM_ID};
use solana_pubkey::Pubkey;
use std::str::FromStr;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = std::env::args().collect();
    if args.len() != 2 {
        return Err("usage: pda_probe <reserve>".into());
    }
    let reserve = Pubkey::from_str(&args[1])?;
    let pdas = ReservePdas::derive(&KLEND_PROGRAM_ID, &reserve);
    println!("{}", serde_json::to_string_pretty(&serde_json::json!({
        "reserve": reserve.to_string(),
        "liquidity_supply_vault": pdas.liquidity_supply_vault.to_string(),
        "collateral_mint": pdas.collateral_mint.to_string(),
        "collateral_supply_vault": pdas.collateral_supply_vault.to_string()
    }))?);
    Ok(())
}
