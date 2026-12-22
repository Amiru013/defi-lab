use klend_interface::{pda::ReservePdas, state::{from_account_data, Reserve}, FARMS_PROGRAM_ID, KLEND_PROGRAM_ID};

fn obligation_farm_user_state(farm_state: &Pubkey, obligation: &Pubkey) -> Pubkey {
    Pubkey::find_program_address(
        &[b"user", farm_state.as_ref(), obligation.as_ref()],
        &FARMS_PROGRAM_ID,
    ).0
}
use solana_client::rpc_client::RpcClient;
use solana_pubkey::Pubkey;
use std::str::FromStr;

fn account_summary(rpc: &RpcClient, key: Pubkey) -> serde_json::Value {
    match rpc.get_account(&key) {
        Ok(account) => {
            let data = &account.data;
            let token_summary = if data.len() >= 165 {
                serde_json::json!({
                    "mint": Pubkey::new_from_array(data[0..32].try_into().unwrap()).to_string(),
                    "authority": Pubkey::new_from_array(data[32..64].try_into().unwrap()).to_string(),
                    "amount_raw": u64::from_le_bytes(data[64..72].try_into().unwrap()),
                    "state_byte": data[108]
                })
            } else {
                serde_json::Value::Null
            };
            serde_json::json!({
                "address": key.to_string(),
                "owner": account.owner.to_string(),
                "data_len": data.len(),
                "lamports": account.lamports,
                "token_account": token_summary
            })
        }
        Err(error) => serde_json::json!({"address":key.to_string(),"error":error.to_string()}),
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = std::env::args().collect();
    if args.len() != 4 {
        return Err("usage: pda_probe <rpc_url> <reserve> <obligation>".into());
    }
    let rpc = RpcClient::new(args[1].clone());
    let reserve = Pubkey::from_str(&args[2])?;
    let obligation = Pubkey::from_str(&args[3])?;
    let account = rpc.get_account(&reserve)?;
    let state: &Reserve = from_account_data(&account.data)?;
    let derived = ReservePdas::derive(&KLEND_PROGRAM_ID, &reserve);
    let farm_collateral = state.farm_collateral;
    let farm_debt = state.farm_debt;
    let collateral_user_state = if farm_collateral == Pubkey::default() { None } else {
        Some(obligation_farm_user_state(&farm_collateral, &obligation))
    };
    let debt_user_state = if farm_debt == Pubkey::default() { None } else {
        Some(obligation_farm_user_state(&farm_debt, &obligation))
    };
    println!("{}", serde_json::to_string_pretty(&serde_json::json!({
        "reserve": reserve.to_string(),
        "liquidity_mint": state.liquidity.mint_pubkey.to_string(),
        "liquidity_token_program": state.liquidity.token_program.to_string(),
        "liquidity_supply_vault": state.liquidity.supply_vault.to_string(),
        "collateral_mint": state.collateral.mint_pubkey.to_string(),
        "collateral_supply_vault": state.collateral.supply_vault.to_string(),
        "collateral_supply_vault_info": account_summary(&rpc,state.collateral.supply_vault),
        "collateral_mint_info": account_summary(&rpc,state.collateral.mint_pubkey),
        "liquidity_supply_vault_info": account_summary(&rpc,state.liquidity.supply_vault),
        "derived_collateral_mint": derived.collateral_mint.to_string(),
        "derived_collateral_supply_vault": derived.collateral_supply_vault.to_string(),
        "derived_liquidity_supply_vault": derived.liquidity_supply_vault.to_string(),
        "derived_collateral_supply_vault_info": account_summary(&rpc,derived.collateral_supply_vault),
        "farm_collateral": farm_collateral.to_string(),
        "farm_debt": farm_debt.to_string(),
        "collateral_obligation_farm_user_state": collateral_user_state.map(|x| x.to_string()),
        "debt_obligation_farm_user_state": debt_user_state.map(|x| x.to_string()),
        "collateral_obligation_farm_user_state_info": collateral_user_state.map(|x| account_summary(&rpc,x)),
        "debt_obligation_farm_user_state_info": debt_user_state.map(|x| account_summary(&rpc,x))
    }))?);
    Ok(())
}
