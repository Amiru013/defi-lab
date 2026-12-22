use solana_client::rpc_client::RpcClient;
use solana_sdk::{
    commitment_config::CommitmentConfig,
    compute_budget::ComputeBudgetInstruction,
    hash::hash,
    instruction::{AccountMeta, Instruction},
    pubkey::Pubkey,
    signature::Signature,
    signer::{keypair::Keypair, Signer},
    system_instruction,
    sysvar,
    transaction::Transaction,
};
use std::{env, fs, str::FromStr, thread::sleep, time::Duration};

fn read_u64(data: &[u8], offset: usize) -> u64 {
    u64::from_le_bytes(data[offset..offset + 8].try_into().unwrap())
}

fn keypair_from_file(path: &str) -> Result<Keypair, Box<dyn std::error::Error>> {
    let bytes: Vec<u8> = serde_json::from_slice(&fs::read(path)?)?;
    if bytes.len() != 64 { return Err(format!("expected 64-byte keypair, got {}", bytes.len()).into()); }
    let seed: [u8; 32] = bytes[..32].try_into()?;
    let payer = Keypair::new_from_array(seed);
    let expected = Pubkey::new_from_array(bytes[32..64].try_into()?);
    if payer.pubkey() != expected { return Err("payer keypair public key mismatch".into()); }
    Ok(payer)
}

fn simulate(rpc: &RpcClient, payer: &Keypair, instructions: &[Instruction]) -> Result<(bool, String, Vec<String>), Box<dyn std::error::Error>> {
    let blockhash = rpc.get_latest_blockhash()?;
    let tx = Transaction::new_signed_with_payer(instructions, Some(&payer.pubkey()), &[payer], blockhash);
    let result = rpc.simulate_transaction(&tx)?;
    let err = result.value.err.map(|e| format!("{e:?}")).unwrap_or_default();
    let logs = result.value.logs.unwrap_or_default();
    Ok((err.is_empty(), err, logs))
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

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    if args.len() != 15 {
        return Err("usage: donation_probe <rpc> <payer.json> <donation_lamports> <stake_pool> <stake_pool_program> <validator_list> <reserve_stake> <pool_mint> <manager_fee_account> <token_program> <scope_prices> <scope_mappings> <scope_twaps> <scope_program> <out.json>".into());
    }
    let rpc = RpcClient::new_with_commitment(args[1].clone(), CommitmentConfig::processed());
    let payer = keypair_from_file(&args[2])?;
    let donation_lamports: u64 = args[3].parse()?;
    let stake_pool = Pubkey::from_str(&args[4])?;
    let stake_pool_program = Pubkey::from_str(&args[5])?;
    let validator_list = Pubkey::from_str(&args[6])?;
    let reserve_stake = Pubkey::from_str(&args[7])?;
    let pool_mint = Pubkey::from_str(&args[8])?;
    let manager_fee_account = Pubkey::from_str(&args[9])?;
    let token_program = Pubkey::from_str(&args[10])?;
    let scope_prices = Pubkey::from_str(&args[11])?;
    let scope_mappings = Pubkey::from_str(&args[12])?;
    let scope_twaps = Pubkey::from_str(&args[13])?;
    let scope_program = Pubkey::from_str(&args[14])?;
    let out_path = args.get(15).cloned().unwrap_or_else(|| "artifacts/donation_probe.json".to_string());

    let stake_before = rpc.get_account(&stake_pool)?;
    let total_before = read_u64(&stake_before.data, 258);
    let supply_before = read_u64(&stake_before.data, 266);
    let rate_before = total_before as f64 / supply_before as f64;
    let prices_before = rpc.get_account(&scope_prices)?;
    let price_off = 40 + 56 * 213;
    let oracle_price_before = read_u64(&prices_before.data, price_off) as f64
        / 10f64.powi(read_u64(&prices_before.data, price_off + 8) as i32);
    let payer_balance_before = rpc.get_balance(&payer.pubkey())?;

    let (withdraw_authority, _) = Pubkey::find_program_address(
        &[stake_pool.as_ref(), b"withdraw"], &stake_pool_program);

    // SPL Stake Pool UpdateStakePoolBalance is enum variant 7. It is permissionless.
    let update_balance = Instruction {
        program_id: stake_pool_program,
        accounts: vec![
            AccountMeta::new(stake_pool, false),
            AccountMeta::new_readonly(withdraw_authority, false),
            AccountMeta::new(validator_list, false),
            AccountMeta::new_readonly(reserve_stake, false),
            AccountMeta::new(manager_fee_account, false),
            AccountMeta::new(pool_mint, false),
            AccountMeta::new_readonly(token_program, false),
        ],
        data: vec![7],
    };
    let transfer = system_instruction::transfer(&payer.pubkey(), &reserve_stake, donation_lamports);

    // Scope Anchor instruction: refresh_price_list(Vec<u16>{213}).
    let discriminator = hash(b"global:refresh_price_list").to_bytes();
    let mut scope_data = discriminator[..8].to_vec();
    scope_data.extend_from_slice(&1u32.to_le_bytes());
    scope_data.extend_from_slice(&213u16.to_le_bytes());
    let scope_refresh = Instruction {
        program_id: scope_program,
        accounts: vec![
            AccountMeta::new(scope_prices, false),
            AccountMeta::new_readonly(scope_mappings, false),
            AccountMeta::new(scope_twaps, false),
            AccountMeta::new_readonly(sysvar::instructions::id(), false),
            AccountMeta::new_readonly(stake_pool, false),
        ],
        data: scope_data,
    };
    let compute = ComputeBudgetInstruction::set_compute_unit_limit(1_000_000);

    // Probe atomic donation + update + Scope refresh. Scope's execution-context
    // guard should reject refresh_price_list after non-compute instructions.
    let atomic = vec![compute.clone(), transfer.clone(), update_balance.clone(), scope_refresh.clone()];
    let (atomic_ok, atomic_error, atomic_logs) = simulate(&rpc, &payer, &atomic)?;

    // Real local-fork donation and pool accounting update are separate from Scope refresh.
    let donation_ixs = vec![compute.clone(), transfer, update_balance];
    let (donation_sim_ok, donation_sim_error, donation_sim_logs) = simulate(&rpc, &payer, &donation_ixs)?;
    if !donation_sim_ok {
        return Err(format!("donation/update simulation failed: {donation_sim_error}; logs={donation_sim_logs:?}").into());
    }
    let donation_signature = send_confirm(&rpc, &payer, &donation_ixs)?;

    let stake_after = rpc.get_account(&stake_pool)?;
    let total_after = read_u64(&stake_after.data, 258);
    let supply_after = read_u64(&stake_after.data, 266);
    let rate_after = total_after as f64 / supply_after as f64;

    // Scope price refresh must be a separate top-level transaction.
    let scope_ixs = vec![compute, scope_refresh];
    let (scope_sim_ok, scope_sim_error, scope_sim_logs) = simulate(&rpc, &payer, &scope_ixs)?;
    if !scope_sim_ok {
        return Err(format!("Scope refresh simulation failed: {scope_sim_error}; logs={scope_sim_logs:?}").into());
    }
    let scope_signature = send_confirm(&rpc, &payer, &scope_ixs)?;
    let prices_after = rpc.get_account(&scope_prices)?;
    let oracle_price_after = read_u64(&prices_after.data, price_off) as f64
        / 10f64.powi(read_u64(&prices_after.data, price_off + 8) as i32);
    let oracle_timestamp_after = read_u64(&prices_after.data, price_off + 24);
    let payer_balance_after = rpc.get_balance(&payer.pubkey())?;

    let result = serde_json::json!({
        "status": "success",
        "payer": payer.pubkey().to_string(),
        "donation_lamports": donation_lamports,
        "donation_sol": donation_lamports as f64 / 1e9,
        "payer_balance_before_lamports": payer_balance_before,
        "payer_balance_after_lamports": payer_balance_after,
        "stake_pool_total_lamports_before": total_before,
        "stake_pool_total_lamports_after": total_after,
        "stake_pool_token_supply_before": supply_before,
        "stake_pool_token_supply_after": supply_after,
        "stake_pool_exchange_rate_before": rate_before,
        "stake_pool_exchange_rate_after": rate_after,
        "stake_pool_exchange_rate_delta_pct": (rate_after / rate_before - 1.0) * 100.0,
        "scope_splstake_price_before": oracle_price_before,
        "scope_splstake_price_after": oracle_price_after,
        "scope_splstake_price_delta_pct": (oracle_price_after / oracle_price_before - 1.0) * 100.0,
        "scope_splstake_timestamp_after": oracle_timestamp_after,
        "atomic_donation_update_scope_refresh_simulation": {
            "succeeded": atomic_ok,
            "error": atomic_error,
            "logs": atomic_logs
        },
        "donation_update_simulation": {
            "succeeded": donation_sim_ok,
            "error": donation_sim_error,
            "logs": donation_sim_logs
        },
        "donation_update_signature_local_only": donation_signature,
        "scope_refresh_simulation": {
            "succeeded": scope_sim_ok,
            "error": scope_sim_error,
            "logs": scope_sim_logs
        },
        "scope_refresh_signature_local_only": scope_signature,
        "mainnet_transaction_submitted": false
    });
    fs::write(out_path, serde_json::to_vec_pretty(&result)?)?;
    println!("{}", serde_json::to_string_pretty(&result)?);
    Ok(())
}
