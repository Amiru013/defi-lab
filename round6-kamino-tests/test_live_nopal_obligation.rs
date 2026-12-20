use std::{env, fs, str::FromStr};

use klend_interface::{
    helpers::{refresh_obligation, ObligationInfo, ReserveInfo},
    state::{from_account_data, Obligation},
    KLEND_PROGRAM_ID,
};
use litesvm::LiteSVM;
use serde_json::Value;
use solana_sdk::{
    account::Account,
    clock::Clock,
    signature::{Keypair, Signer},
    transaction::Transaction,
};
use solana_sdk::pubkey::Pubkey;

fn decode_hex(s: &str) -> Vec<u8> {
    assert_eq!(s.len() % 2, 0, "odd fixture hex length");
    (0..s.len())
        .step_by(2)
        .map(|i| u8::from_str_radix(&s[i..i + 2], 16).unwrap())
        .collect()
}

#[test]
fn test_live_nopal_obligation_refresh_on_litesvm() {
    let fixture_path = env::var("KAMINO_FIXTURE").expect("KAMINO_FIXTURE must point to exported fixture");
    let fixture: Value = serde_json::from_slice(&fs::read(fixture_path).unwrap()).unwrap();
    assert_eq!(fixture["schema"], "round6-kamino-litesvm-obligation-fixture-v1");
    assert_eq!(fixture["klend_program"], KLEND_PROGRAM_ID.to_string());

    let program_path = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../target/deploy/kamino_lending.so");
    let program_bytes = fs::read(&program_path)
        .unwrap_or_else(|e| panic!("cannot read {}: {e}", program_path.display()));

    let mut svm = LiteSVM::new()
        .with_transaction_history(0)
        .with_lamports(100_000_000_000);
    svm.add_program(KLEND_PROGRAM_ID, &program_bytes).unwrap();

    let accounts = fixture["accounts"].as_array().unwrap();
    let mut keys = Vec::new();
    for row in accounts {
        let address = Pubkey::from_str(row["pubkey"].as_str().unwrap()).unwrap();
        let owner = Pubkey::from_str(row["owner"].as_str().unwrap()).unwrap();
        let account = Account {
            lamports: row["lamports"].as_u64().unwrap(),
            data: decode_hex(row["data_hex"].as_str().unwrap()),
            owner,
            executable: row["executable"].as_bool().unwrap(),
            rent_epoch: row["rent_epoch"].as_u64().unwrap(),
        };
        svm.set_account(address, account).unwrap();
        keys.push(address);
    }

    let slot = fixture["account_batch_slot"].as_u64().unwrap();
    let unix_timestamp = fixture["block_time"].as_i64().unwrap_or(0);
    let mut clock: Clock = svm.get_sysvar();
    clock.slot = slot;
    clock.unix_timestamp = unix_timestamp;
    svm.set_sysvar(&clock);

    let market = Pubkey::from_str(fixture["market"].as_str().unwrap()).unwrap();
    let selected = &fixture["obligations"]["selected"];
    let obligation = Pubkey::from_str(selected["obligation"].as_str().unwrap()).unwrap();
    let obligation_account = svm.get_account(&obligation).expect("obligation fixture missing");
    let before = from_account_data::<Obligation>(&obligation_account.data).unwrap();
    let before_debt = before.borrow_factor_adjusted_debt_value();
    let before_unhealthy = before.unhealthy_borrow_value();
    let before_slot = before.last_update.slot;
    let before_stale = before.last_update.stale;

    let obligation_info = ObligationInfo::from_account_data(obligation, &obligation_account.data).unwrap();
    let nopal_reserve = Pubkey::from_str("nusghtnbEsKDW9xKfj2sUwHRrkkot9k8khtsVncQHsH").unwrap();
    assert!(obligation_info.deposit_reserves.contains(&nopal_reserve),
        "selected live obligation must actually use NOPAL as collateral");
    let mut reserve_infos = Vec::new();
    for reserve in obligation_info.deposit_reserves.iter().chain(obligation_info.borrow_reserves.iter()) {
        if reserve_infos.iter().any(|r: &ReserveInfo| r.address == *reserve) {
            continue;
        }
        let account = svm.get_account(reserve).unwrap_or_else(|| panic!("missing reserve fixture {reserve}"));
        reserve_infos.push(ReserveInfo::from_account_data(*reserve, &account.data).unwrap());
    }

    let ix = refresh_obligation(&market, &obligation_info, &reserve_infos);
    let payer = Keypair::new();
    svm.airdrop(&payer.pubkey(), 10_000_000_000).unwrap();
    let tx = Transaction::new_signed_with_payer(
        &[ix],
        Some(&payer.pubkey()),
        &[&payer],
        svm.latest_blockhash(),
    );
    let meta = svm.send_transaction(tx).expect("live obligation refresh failed on LiteSVM");
    println!("refresh_logs={:?}", meta.logs);

    let refreshed_account = svm.get_account(&obligation).expect("refreshed obligation missing");
    let after = from_account_data::<Obligation>(&refreshed_account.data).unwrap();
    let after_debt = after.borrow_factor_adjusted_debt_value();
    let after_unhealthy = after.unhealthy_borrow_value();
    let after_hf = if after_debt == 0 { None } else { Some(after_unhealthy as f64 / after_debt as f64) };

    println!("fixture_slot={} selected_obligation={}", slot, obligation);
    println!("before: last_update_slot={} stale={} debt_sf={} unhealthy_sf={} liquidatable={}",
        before_slot, before_stale, before_debt, before_unhealthy, before.is_liquidatable());
    println!("after: last_update_slot={} stale={} debt_sf={} unhealthy_sf={} hf={:?} liquidatable={}",
        after.last_update.slot, after.last_update.stale, after_debt, after_unhealthy, after_hf, after.is_liquidatable());

    assert_eq!(after.last_update.stale, 0, "refresh should clear the obligation stale flag");
    assert_eq!(after.last_update.slot, slot, "refreshed obligation should use the local fixture slot");
}
