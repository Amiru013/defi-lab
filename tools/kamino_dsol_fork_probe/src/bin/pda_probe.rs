use klend_interface::{pda::ReservePdas, state::{from_account_data, Reserve}, KLEND_PROGRAM_ID};
use solana_client::rpc_client::RpcClient;
use solana_pubkey::Pubkey;
use std::str::FromStr;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = std::env::args().collect();
    if args.len() != 3 {
        return Err("usage: pda_probe <rpc_url> <reserve>".into());
    }
    let rpc = RpcClient::new(args[1].clone());
    let reserve = Pubkey::from_str(&args[2])?;
    let account = rpc.get_account(&reserve)?;
    let state: &Reserve = from_account_data(&account.data)?;
    let derived = ReservePdas::derive(&KLEND_PROGRAM_ID, &reserve);
    println!("{}", serde_json::to_string_pretty(&serde_json::json!({
        "reserve": reserve.to_string(),
        "liquidity_mint": state.liquidity.mint_pubkey.to_string(),
        "liquidity_token_program": state.liquidity.token_program.to_string(),
        "liquidity_supply_vault": state.liquidity.supply_vault.to_string(),
        "collateral_mint": state.collateral.mint_pubkey.to_string(),
        "collateral_supply_vault": state.collateral.supply_vault.to_string(),
        "derived_collateral_mint": derived.collateral_mint.to_string(),
        "derived_collateral_supply_vault": derived.collateral_supply_vault.to_string(),
        "derived_liquidity_supply_vault": derived.liquidity_supply_vault.to_string()
    }))?);
    Ok(())
}
