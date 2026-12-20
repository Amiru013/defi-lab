use std::{env, fs, str::FromStr};

use klend_interface::{
    helpers::{refresh_obligation, refresh_reserve, ObligationInfo, ReserveInfo},
    state::{from_account_data, Obligation, Reserve},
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

fn normalized_reserve_info(address: Pubkey, data: &[u8]) -> ReserveInfo {
    let mut info = ReserveInfo::from_account_data(address, data).unwrap();
    // Kamino uses the non-zero "nu11..." sentinel for disabled oracle accounts.
    // The interface helper currently filters only Pubkey::default(), so normalize
    // this sentinel to None before building Anchor optional-account metas.
    let null_oracle = Pubkey::from_str("nu11111111111111111111111111111111111111111").unwrap();
    for oracle in [
        &mut info.pyth_oracle,
        &mut info.switchboard_price_oracle,
        &mut info.switchboard_twap_oracle,
        &mut info.scope_prices,
    ] {
        if *oracle == Some(null_oracle) {
            *oracle = None;
        }
    }
    info
}

#[test]
fn test_live_nopal_obligation_refresh_on_litesvm() {
    let fixture_path = env::var("KAMINO_FIXTURE").expect("KAMINO_FIXTURE must point to exported fixture");
    let fixture: Value = serde_json::from_slice(&fs::read(fixture_path).unwrap()).unwrap();
    assert_eq!(fixture["schema"], "round6-kamino-litesvm-obligation-fixture-v1");
    assert_eq!(fixture["klend_program"].as_str().unwrap(), KLEND_PROGRAM_ID.to_string());

    let program_path = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../target/deploy/kamino_lending.so");
    let program_bytes = fs::read(&program_path)
        .unwrap_or_else(|e| panic!("cannot read {}: {e}", program_path.display()));

    let mut svm = LiteSVM::new()
        .with_transaction_history(0)
        .with_lamports(100_000_000_000);
    svm.add_program(KLEND_PROGRAM_ID, &program_bytes).unwrap();

    let accounts = fixture["accounts"].as_array().unwrap();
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
    }

    let slot = fixture["account_batch_slot"].as_u64().unwrap();
    let unix_timestamp = fixture["block_time"].as_i64().unwrap_or(0);
    let mut clock: Clock = svm.get_sysvar();
    clock.slot = slot;
    clock.epoch = fixture["epoch"].as_u64().unwrap();
    clock.leader_schedule_epoch = clock.epoch;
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
        reserve_infos.push(normalized_reserve_info(*reserve, &account.data));
    }

    // Kamino requires every deposit and borrow reserve to be refreshed in the
    // current slot before refresh_obligation. Refresh all unique reserves first.
    let mut refresh_ixs: Vec<_> = reserve_infos.iter().map(refresh_reserve).collect();
    refresh_ixs.push(refresh_obligation(&market, &obligation_info, &reserve_infos));
    let payer = Keypair::new();
    svm.airdrop(&payer.pubkey(), 10_000_000_000).unwrap();
    let tx = Transaction::new_signed_with_payer(
        &refresh_ixs,
        Some(&payer.pubkey()),
        &[&payer],
        svm.latest_blockhash(),
    );
    svm.send_transaction(tx).expect("live reserve + obligation refresh failed on LiteSVM");
    println!("live obligation refresh transaction succeeded");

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


#[test]
fn test_nopal_refresh_ignores_configured_twap_when_divergence_limit_is_zero() {
    let fixture_path = env::var("KAMINO_FIXTURE").expect("KAMINO_FIXTURE must point to exported fixture");
    let fixture: Value = serde_json::from_slice(&fs::read(fixture_path).unwrap()).unwrap();
    let program_path = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../target/deploy/kamino_lending.so");
    let program_bytes = fs::read(&program_path).unwrap();

    let mut svm = LiteSVM::new()
        .with_transaction_history(0)
        .with_lamports(100_000_000_000);
    svm.add_program(KLEND_PROGRAM_ID, &program_bytes).unwrap();

    for row in fixture["accounts"].as_array().unwrap() {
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
    }

    let slot = fixture["account_batch_slot"].as_u64().unwrap();
    let unix_timestamp = fixture["block_time"].as_i64().unwrap_or(0);
    let mut clock: Clock = svm.get_sysvar();
    clock.slot = slot;
    clock.epoch = fixture["epoch"].as_u64().unwrap();
    clock.leader_schedule_epoch = clock.epoch;
    clock.unix_timestamp = unix_timestamp;
    svm.set_sysvar(&clock);

    let nopal_reserve = Pubkey::from_str(fixture["nopal_reserve"].as_str().unwrap()).unwrap();
    let nopal_reserve_account = svm.get_account(&nopal_reserve).expect("NOPAL reserve missing");
    let nopal_reserve_state = from_account_data::<Reserve>(&nopal_reserve_account.data).unwrap();
    println!("NOPAL_RESERVE_CONFIG ltv_pct={} liquidation_threshold_pct={} min_liquidation_bonus_bps={} max_liquidation_bonus_bps={} mint_decimals={} borrow_factor_pct={}",
        nopal_reserve_state.config.loan_to_value_pct,
        nopal_reserve_state.config.liquidation_threshold_pct,
        nopal_reserve_state.config.min_liquidation_bonus_bps,
        nopal_reserve_state.config.max_liquidation_bonus_bps,
        nopal_reserve_state.liquidity.mint_decimals,
        nopal_reserve_state.config.borrow_factor_pct);
    let scope_prices = Pubkey::from_str(fixture["oracle_config"]["scope_prices"].as_str().unwrap()).unwrap();
    let reserve_account = svm.get_account(&nopal_reserve).expect("NOPAL reserve missing");
    let reserve_before = from_account_data::<Reserve>(&reserve_account.data).unwrap();
    let token_info = reserve_before.config.token_info;

    assert_eq!(token_info.max_twap_divergence_bps, 0, "live NOPAL reserve must have zero TWAP divergence threshold");
    assert_eq!(token_info.max_age_price_seconds, 180);
    assert_eq!(token_info.max_age_twap_seconds, 180);
    assert_eq!(token_info.scope_configuration.price_chain[0], 505);
    assert_eq!(token_info.scope_configuration.twap_chain[0], 506);
    assert_ne!(token_info.scope_configuration.twap_chain, [u16::MAX; 4],
        "TWAP chain is configured even though validation threshold is zero");

    // Synthetic local-only manipulation: keep the spot entry fresh, but make the configured
    // TWAP entry 0.70 and 1 second old. No Mainnet account is changed.
    let mut scope_account = svm.get_account(&scope_prices).expect("Scope OraclePrices account missing");
    let twap_offset = 40 + 506 * 56;
    scope_account.data[twap_offset..twap_offset + 8].copy_from_slice(&70_000_000u64.to_le_bytes());
    scope_account.data[twap_offset + 8..twap_offset + 16].copy_from_slice(&8u64.to_le_bytes());
    scope_account.data[twap_offset + 16..twap_offset + 24].copy_from_slice(&1u64.to_le_bytes());
    scope_account.data[twap_offset + 24..twap_offset + 32].copy_from_slice(&1u64.to_le_bytes());
    svm.set_account(scope_prices, scope_account).unwrap();

    let reserve_info = normalized_reserve_info(nopal_reserve, &reserve_account.data);
    let ix = refresh_reserve(&reserve_info);
    let payer = Keypair::new();
    svm.airdrop(&payer.pubkey(), 10_000_000_000).unwrap();
    let tx = Transaction::new_signed_with_payer(
        &[ix],
        Some(&payer.pubkey()),
        &[&payer],
        svm.latest_blockhash(),
    );
    svm.send_transaction(tx)
        .expect("refresh_reserve should pass because zero max_twap_divergence_bps disables TWAP validation");
    println!("NOPAL refresh_reserve transaction succeeded with synthetic divergent/stale TWAP");

    let refreshed = svm.get_account(&nopal_reserve).unwrap();
    let reserve_after = from_account_data::<Reserve>(&refreshed.data).unwrap();
    println!("NOPAL max_twap_divergence_bps={} price_chain={:?} twap_chain={:?} price_status={} price_sf={}",
        reserve_after.config.token_info.max_twap_divergence_bps,
        reserve_after.config.token_info.scope_configuration.price_chain,
        reserve_after.config.token_info.scope_configuration.twap_chain,
        reserve_after.last_update.price_status,
        reserve_after.market_price());

    assert_eq!(reserve_after.last_update.price_status & 0b0000_1100, 0b0000_1100,
        "program marks TWAP_CHECKED and TWAP_AGE_CHECKED even though local TWAP is divergent and stale");
    assert_eq!(reserve_after.last_update.price_status & 0b0000_0011, 0b0000_0011,
        "spot price must load and pass the spot-age check");
    assert_eq!(reserve_after.config.token_info.max_twap_divergence_bps, 0);

    // Boundary-check the independent 180-second Spot freshness gate:
    // 179 seconds remains valid, while 181 seconds must fail the age bit.
    let mut fresh_scope = svm.get_account(&scope_prices).expect("Scope account missing for fresh-Spot boundary test");
    let fresh_timestamp = unix_timestamp.saturating_sub(179) as u64;
    fresh_scope.data[twap_offset - 56 + 24..twap_offset - 56 + 32]
        .copy_from_slice(&fresh_timestamp.to_le_bytes());
    svm.set_account(scope_prices, fresh_scope).unwrap();
    let fresh_ix = refresh_reserve(&normalized_reserve_info(nopal_reserve, &reserve_account.data));
    let fresh_tx = Transaction::new_signed_with_payer(
        &[fresh_ix],
        Some(&payer.pubkey()),
        &[&payer],
        svm.latest_blockhash(),
    );
    svm.send_transaction(fresh_tx).expect("179-second-old Spot refresh should pass");
    let fresh_reserve_account = svm.get_account(&nopal_reserve).unwrap();
    let fresh_reserve = from_account_data::<Reserve>(&fresh_reserve_account.data).unwrap();
    assert_ne!(fresh_reserve.last_update.price_status & 0b0000_0010, 0,
        "179-second-old Spot must pass the independent age check");

    // Counter-check: disabling TWAP validation must not disable the independent
    // 180-second Spot freshness gate. Make only the local Spot timestamp stale.
    let mut stale_scope = svm.get_account(&scope_prices).expect("Scope account missing for stale-Spot counter-test");
    let stale_timestamp = unix_timestamp.saturating_sub(181) as u64;
    // DatedPrice layout: value(0), exp(8), last_updated_slot(16), unix_timestamp(24).
    // Change the timestamp, not last_updated_slot.
    stale_scope.data[twap_offset - 56 + 24..twap_offset - 56 + 32]
        .copy_from_slice(&stale_timestamp.to_le_bytes());
    svm.set_account(scope_prices, stale_scope).unwrap();
    let stale_ix = refresh_reserve(&normalized_reserve_info(nopal_reserve, &reserve_account.data));
    let stale_tx = Transaction::new_signed_with_payer(
        &[stale_ix],
        Some(&payer.pubkey()),
        &[&payer],
        svm.latest_blockhash(),
    );
    svm.send_transaction(stale_tx).expect("refresh should record invalid Spot status rather than panic");
    let stale_reserve_account = svm.get_account(&nopal_reserve).unwrap();
    let stale_reserve = from_account_data::<Reserve>(&stale_reserve_account.data).unwrap();
    assert_eq!(stale_reserve.last_update.price_status & 0b0000_0010, 0,
        "stale Spot must not receive PRICE_AGE_CHECKED even when TWAP checks are disabled");
    println!("stale Spot counter-test: price_status={} (Spot age flag correctly absent)",
        stale_reserve.last_update.price_status);
}


#[test]
fn test_synthetic_fresh_spot_move_changes_live_nopal_obligation_health() {
    let fixture_path = env::var("KAMINO_FIXTURE").expect("KAMINO_FIXTURE must point to exported fixture");
    let fixture: Value = serde_json::from_slice(&fs::read(fixture_path).unwrap()).unwrap();
    let program_path = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../target/deploy/kamino_lending.so");
    let program_bytes = fs::read(&program_path).unwrap();

    let mut svm = LiteSVM::new()
        .with_transaction_history(0)
        .with_lamports(100_000_000_000);
    svm.add_program(KLEND_PROGRAM_ID, &program_bytes).unwrap();

    for row in fixture["accounts"].as_array().unwrap() {
        let address = Pubkey::from_str(row["pubkey"].as_str().unwrap()).unwrap();
        let owner = Pubkey::from_str(row["owner"].as_str().unwrap()).unwrap();
        svm.set_account(address, Account {
            lamports: row["lamports"].as_u64().unwrap(),
            data: decode_hex(row["data_hex"].as_str().unwrap()),
            owner,
            executable: row["executable"].as_bool().unwrap(),
            rent_epoch: row["rent_epoch"].as_u64().unwrap(),
        }).unwrap();
    }

    let slot = fixture["account_batch_slot"].as_u64().unwrap();
    let unix_timestamp = fixture["block_time"].as_i64().unwrap_or(0);
    let mut clock: Clock = svm.get_sysvar();
    clock.slot = slot;
    clock.epoch = fixture["epoch"].as_u64().unwrap();
    clock.leader_schedule_epoch = clock.epoch;
    clock.unix_timestamp = unix_timestamp;
    svm.set_sysvar(&clock);

    let market = Pubkey::from_str(fixture["market"].as_str().unwrap()).unwrap();
    let obligation = Pubkey::from_str(fixture["obligations"]["selected"]["obligation"].as_str().unwrap()).unwrap();
    let nopal_reserve = Pubkey::from_str(fixture["nopal_reserve"].as_str().unwrap()).unwrap();
    let scope_prices = Pubkey::from_str(fixture["oracle_config"]["scope_prices"].as_str().unwrap()).unwrap();

    let obligation_account = svm.get_account(&obligation).expect("selected obligation missing");
    let obligation_before = from_account_data::<Obligation>(&obligation_account.data).unwrap();
    let obligation_info = ObligationInfo::from_account_data(obligation, &obligation_account.data).unwrap();
    assert!(obligation_info.deposit_reserves.contains(&nopal_reserve),
        "selected obligation must use NOPAL as collateral");
    let before_unhealthy = obligation_before.unhealthy_borrow_value();
    let before_debt = obligation_before.borrow_factor_adjusted_debt_value();
    assert!(before_debt > 0, "selected obligation must have active debt");

    let reserve_account = svm.get_account(&nopal_reserve).expect("NOPAL reserve missing");
    let reserve_before = from_account_data::<Reserve>(&reserve_account.data).unwrap();
    assert_eq!(reserve_before.config.token_info.max_twap_divergence_bps, 0,
        "test is scoped to the live zero-threshold NOPAL configuration");
    let price_before = reserve_before.market_price();

    // Local-only scenario: lower the fresh spot feed to 70% while leaving the TWAP
    // entry untouched. With a zero threshold, the configured TWAP is not a guard.
    let mut scope_account = svm.get_account(&scope_prices).expect("Scope OraclePrices missing");
    let spot_offset = 40 + 505 * 56;
    let spot_value = u64::from_le_bytes(scope_account.data[spot_offset..spot_offset + 8].try_into().unwrap());
    assert!(spot_value > 0, "spot feed must contain a non-zero value");
    let moved_spot = spot_value.saturating_mul(70) / 100;
    scope_account.data[spot_offset..spot_offset + 8].copy_from_slice(&moved_spot.to_le_bytes());
    // DatedPrice.unix_timestamp is at byte offset 24 (offset 16 is last_updated_slot).
    scope_account.data[spot_offset + 24..spot_offset + 32]
        .copy_from_slice(&(unix_timestamp as u64).to_le_bytes());
    svm.set_account(scope_prices, scope_account).unwrap();

    let reserve_info = normalized_reserve_info(nopal_reserve, &reserve_account.data);
    let refresh_ix = refresh_reserve(&reserve_info);
    let payer = Keypair::new();
    svm.airdrop(&payer.pubkey(), 10_000_000_000).unwrap();
    let tx = Transaction::new_signed_with_payer(
        &[refresh_ix],
        Some(&payer.pubkey()),
        &[&payer],
        svm.latest_blockhash(),
    );
    svm.send_transaction(tx).expect("fresh synthetic spot price should pass refresh_reserve");

    let refreshed_reserve_account = svm.get_account(&nopal_reserve).unwrap();
    let reserve_after = from_account_data::<Reserve>(&refreshed_reserve_account.data).unwrap();
    let price_after = reserve_after.market_price();
    assert!(price_after < price_before,
        "effective reserve market price must follow the changed spot feed");
    assert_eq!(reserve_after.last_update.price_status & 0b0000_0011, 0b0000_0011,
        "spot load and spot freshness checks must pass");
    assert_eq!(reserve_after.last_update.price_status & 0b0000_1100, 0b0000_1100,
        "TWAP flags are marked passed because the configured divergence threshold is zero");

    // Revalue the same live obligation against the locally refreshed NOPAL reserve.
    let mut reserve_infos = Vec::new();
    for reserve in obligation_info.deposit_reserves.iter().chain(obligation_info.borrow_reserves.iter()) {
        if reserve_infos.iter().any(|r: &ReserveInfo| r.address == *reserve) {
            continue;
        }
        let account = svm.get_account(reserve).unwrap_or_else(|| panic!("missing reserve {reserve}"));
        reserve_infos.push(normalized_reserve_info(*reserve, &account.data));
    }
    // Refresh all collateral and debt reserves in this same local slot before
    // refreshing the obligation. This mirrors Kamino's required instruction order.
    let mut health_refresh_ixs: Vec<_> = reserve_infos.iter().map(refresh_reserve).collect();
    health_refresh_ixs.push(refresh_obligation(&market, &obligation_info, &reserve_infos));
    let tx = Transaction::new_signed_with_payer(
        &health_refresh_ixs,
        Some(&payer.pubkey()),
        &[&payer],
        svm.latest_blockhash(),
    );
    svm.send_transaction(tx).expect("obligation refresh after local spot move failed");

    let obligation_after_account = svm.get_account(&obligation).unwrap();
    let obligation_after = from_account_data::<Obligation>(&obligation_after_account.data).unwrap();
    let after_unhealthy = obligation_after.unhealthy_borrow_value();
    let after_debt = obligation_after.borrow_factor_adjusted_debt_value();
    let before_hf = before_unhealthy as f64 / before_debt as f64;
    let after_hf = after_unhealthy as f64 / after_debt as f64;
    let price_change_pct = (price_after as f64 / price_before as f64 - 1.0) * 100.0;
    let health_change_pct = (after_hf / before_hf - 1.0) * 100.0;

    println!("local synthetic spot move: original_spot_raw={} moved_spot_raw={}", spot_value, moved_spot);
    println!("reserve market price before={} after={} change_pct={:.4}", price_before, price_after, price_change_pct);
    println!("obligation before: unhealthy_value_sf={} debt_sf={} hf={:.8} liquidatable={}",
        before_unhealthy, before_debt, before_hf, obligation_before.is_liquidatable());
    println!("obligation after: unhealthy_value_sf={} debt_sf={} hf={:.8} liquidatable={}",
        after_unhealthy, after_debt, after_hf, obligation_after.is_liquidatable());
    println!("obligation_health_change_pct={:.4}", health_change_pct);

    assert!(after_unhealthy < before_unhealthy,
        "a lower accepted NOPAL spot price should reduce collateral health value");
    assert!(after_hf < before_hf,
        "a lower accepted NOPAL spot price should reduce the obligation health factor");
}


#[test]
fn test_synthetic_spot_at_reference_guard_floor_changes_live_nopal_health() {
    let fixture_path = env::var("KAMINO_FIXTURE").expect("KAMINO_FIXTURE must point to exported fixture");
    let fixture: Value = serde_json::from_slice(&fs::read(fixture_path).unwrap()).unwrap();
    let program_path = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../target/deploy/kamino_lending.so");
    let program_bytes = fs::read(&program_path).unwrap();
    let mut svm = LiteSVM::new().with_transaction_history(0).with_lamports(100_000_000_000);
    svm.add_program(KLEND_PROGRAM_ID, &program_bytes).unwrap();

    for row in fixture["accounts"].as_array().unwrap() {
        let address = Pubkey::from_str(row["pubkey"].as_str().unwrap()).unwrap();
        let owner = Pubkey::from_str(row["owner"].as_str().unwrap()).unwrap();
        svm.set_account(address, Account {
            lamports: row["lamports"].as_u64().unwrap(),
            data: decode_hex(row["data_hex"].as_str().unwrap()),
            owner,
            executable: row["executable"].as_bool().unwrap(),
            rent_epoch: row["rent_epoch"].as_u64().unwrap(),
        }).unwrap();
    }

    let slot = fixture["account_batch_slot"].as_u64().unwrap();
    let unix_timestamp = fixture["block_time"].as_i64().unwrap();
    let mut clock: Clock = svm.get_sysvar();
    clock.slot = slot;
    clock.epoch = fixture["epoch"].as_u64().unwrap();
    clock.leader_schedule_epoch = clock.epoch;
    clock.unix_timestamp = unix_timestamp;
    svm.set_sysvar(&clock);

    let market = Pubkey::from_str(fixture["market"].as_str().unwrap()).unwrap();
    let obligation = Pubkey::from_str(fixture["obligations"]["selected"]["obligation"].as_str().unwrap()).unwrap();
    let nopal_reserve = Pubkey::from_str(fixture["nopal_reserve"].as_str().unwrap()).unwrap();
    let scope_prices = Pubkey::from_str(fixture["oracle_config"]["scope_prices"].as_str().unwrap()).unwrap();
    let ref_price = &fixture["oracle_config"]["pyth_lazer"]["ref_price"];
    assert_eq!(ref_price["ref_tolerance_bps"].as_u64().unwrap(), 500);
    assert_eq!(ref_price["fixed_price_value"].as_u64().unwrap(), ref_price["price_value"].as_u64().unwrap());

    let obligation_account = svm.get_account(&obligation).expect("selected obligation missing");
    let obligation_before = from_account_data::<Obligation>(&obligation_account.data).unwrap();
    let obligation_info = ObligationInfo::from_account_data(obligation, &obligation_account.data).unwrap();
    assert!(obligation_info.deposit_reserves.contains(&nopal_reserve));
    let before_hf = obligation_before.unhealthy_borrow_value() as f64
        / obligation_before.borrow_factor_adjusted_debt_value() as f64;

    let reserve_account = svm.get_account(&nopal_reserve).expect("NOPAL reserve missing");
    let reserve_before = from_account_data::<Reserve>(&reserve_account.data).unwrap();
    let price_before = reserve_before.market_price();

    // Hypothetical boundary case only: set Scope's local Spot entry to exactly
    // 95% of the fixed $1.10 reference. This tests KLend economic sensitivity
    // at the configured reference-band floor, not the Pyth publisher's ability
    // or permission to produce such a signed update.
    let ref_value = ref_price["fixed_price_value"].as_u64().unwrap();
    let ref_exp = ref_price["fixed_price_exp"].as_u64().unwrap();
    let spot_exp = ref_price["current_spot_exp"].as_u64().unwrap();
    assert!(ref_exp >= spot_exp);
    let ref_at_spot_scale = ref_value / 10u64.pow((ref_exp - spot_exp) as u32);
    let floor_spot = ref_at_spot_scale * 9_500 / 10_000;
    let mut scope_account = svm.get_account(&scope_prices).expect("Scope OraclePrices missing");
    let spot_offset = 40 + 505 * 56;
    scope_account.data[spot_offset..spot_offset + 8].copy_from_slice(&floor_spot.to_le_bytes());
    scope_account.data[spot_offset + 24..spot_offset + 32]
        .copy_from_slice(&(unix_timestamp as u64).to_le_bytes());
    svm.set_account(scope_prices, scope_account).unwrap();

    let payer = Keypair::new();
    svm.airdrop(&payer.pubkey(), 10_000_000_000).unwrap();
    let reserve_info = normalized_reserve_info(nopal_reserve, &reserve_account.data);
    let tx = Transaction::new_signed_with_payer(
        &[refresh_reserve(&reserve_info)],
        Some(&payer.pubkey()), &[&payer], svm.latest_blockhash(),
    );
    svm.send_transaction(tx).expect("KLend reserve refresh at synthetic reference-band floor failed");
    let refreshed_reserve_account = svm.get_account(&nopal_reserve).unwrap();
    let refreshed_reserve = from_account_data::<Reserve>(&refreshed_reserve_account.data).unwrap();
    assert_eq!(refreshed_reserve.last_update.price_status & 0b0000_0011, 0b0000_0011);
    let price_after = refreshed_reserve.market_price();

    let mut reserve_infos = Vec::new();
    for reserve in obligation_info.deposit_reserves.iter().chain(obligation_info.borrow_reserves.iter()) {
        if reserve_infos.iter().any(|r: &ReserveInfo| r.address == *reserve) { continue; }
        let account = svm.get_account(reserve).unwrap_or_else(|| panic!("missing reserve {reserve}"));
        reserve_infos.push(normalized_reserve_info(*reserve, &account.data));
    }
    let mut ixs: Vec<_> = reserve_infos.iter().map(refresh_reserve).collect();
    ixs.push(refresh_obligation(&market, &obligation_info, &reserve_infos));
    let tx = Transaction::new_signed_with_payer(&ixs, Some(&payer.pubkey()), &[&payer], svm.latest_blockhash());
    svm.send_transaction(tx).expect("obligation refresh at synthetic reference-band floor failed");

    let after_account = svm.get_account(&obligation).unwrap();
    let after = from_account_data::<Obligation>(&after_account.data).unwrap();
    let after_hf = after.unhealthy_borrow_value() as f64 / after.borrow_factor_adjusted_debt_value() as f64;
    println!("reference_floor_spot_raw={} reference_price=1.10 tolerance_bps=500", floor_spot);
    println!("reserve_market_price_before={} after={} change_pct={:.4}",
        price_before, price_after, (price_after as f64 / price_before as f64 - 1.0) * 100.0);
    println!("obligation_hf_before={:.8} after={:.8} liquidatable={}", before_hf, after_hf, after.is_liquidatable());
    assert!(price_after < price_before, "lower-bound Spot must reduce NOPAL reserve price");
    assert!(after_hf < before_hf, "lower-bound Spot must reduce obligation health");
}


#[test]
// Five independently initialized LiteSVM worlds isolate each point in the accepted reference band.
fn test_nopal_reference_band_economic_sensitivity_matrix() {
    let fixture_path = env::var("KAMINO_FIXTURE").expect("KAMINO_FIXTURE must point to exported fixture");
    let fixture: Value = serde_json::from_slice(&fs::read(fixture_path).unwrap()).unwrap();
    let program_path = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../target/deploy/kamino_lending.so");
    let program_bytes = fs::read(&program_path).unwrap();

    let ref_price = &fixture["oracle_config"]["pyth_lazer"]["ref_price"];
    let ref_value = ref_price["fixed_price_value"].as_u64().unwrap();
    let ref_exp = ref_price["fixed_price_exp"].as_u64().unwrap();
    let spot_exp = ref_price["current_spot_exp"].as_u64().unwrap();
    assert!(ref_exp >= spot_exp);
    let ref_at_spot_scale = ref_value / 10u64.pow((ref_exp - spot_exp) as u32);
    let market = Pubkey::from_str(fixture["market"].as_str().unwrap()).unwrap();
    let obligation = Pubkey::from_str(fixture["obligations"]["selected"]["obligation"].as_str().unwrap()).unwrap();
    let nopal_reserve = Pubkey::from_str(fixture["nopal_reserve"].as_str().unwrap()).unwrap();
    let scope_prices = Pubkey::from_str(fixture["oracle_config"]["scope_prices"].as_str().unwrap()).unwrap();
    let slot = fixture["account_batch_slot"].as_u64().unwrap();
    let unix_timestamp = fixture["block_time"].as_i64().unwrap();

    let mut results: Vec<(u64, f64, f64)> = Vec::new();
    for bps in [9_500u64, 9_750, 10_000, 10_250, 10_500] {
        let mut svm = LiteSVM::new().with_transaction_history(0).with_lamports(100_000_000_000);
        svm.add_program(KLEND_PROGRAM_ID, &program_bytes).unwrap();
        for row in fixture["accounts"].as_array().unwrap() {
            let address = Pubkey::from_str(row["pubkey"].as_str().unwrap()).unwrap();
            let owner = Pubkey::from_str(row["owner"].as_str().unwrap()).unwrap();
            svm.set_account(address, Account {
                lamports: row["lamports"].as_u64().unwrap(),
                data: decode_hex(row["data_hex"].as_str().unwrap()),
                owner,
                executable: row["executable"].as_bool().unwrap(),
                rent_epoch: row["rent_epoch"].as_u64().unwrap(),
            }).unwrap();
        }
        let mut clock: Clock = svm.get_sysvar();
        clock.slot = slot;
        clock.epoch = fixture["epoch"].as_u64().unwrap();
        clock.leader_schedule_epoch = clock.epoch;
        clock.unix_timestamp = unix_timestamp;
        svm.set_sysvar(&clock);

        let obligation_account = svm.get_account(&obligation).expect("selected obligation missing");
        let before = from_account_data::<Obligation>(&obligation_account.data).unwrap();
        let obligation_info = ObligationInfo::from_account_data(obligation, &obligation_account.data).unwrap();
        assert!(obligation_info.deposit_reserves.contains(&nopal_reserve));
        let before_debt = before.borrow_factor_adjusted_debt_value();
        assert!(before_debt > 0);
        let before_hf = before.unhealthy_borrow_value() as f64 / before_debt as f64;

        let reserve_account = svm.get_account(&nopal_reserve).expect("NOPAL reserve missing");
        let reserve_before = from_account_data::<Reserve>(&reserve_account.data).unwrap();
        let scope_account = svm.get_account(&scope_prices).expect("Scope OraclePrices missing");
        let spot_offset = 40 + 505 * 56;
        let synthetic_spot = ref_at_spot_scale.saturating_mul(bps) / 10_000;
        let mut changed_scope = scope_account;
        changed_scope.data[spot_offset..spot_offset + 8].copy_from_slice(&synthetic_spot.to_le_bytes());
        changed_scope.data[spot_offset + 24..spot_offset + 32]
            .copy_from_slice(&(unix_timestamp as u64).to_le_bytes());
        svm.set_account(scope_prices, changed_scope).unwrap();

        let payer = Keypair::new();
        svm.airdrop(&payer.pubkey(), 10_000_000_000).unwrap();
        let reserve_info = normalized_reserve_info(nopal_reserve, &reserve_account.data);
        let tx = Transaction::new_signed_with_payer(
            &[refresh_reserve(&reserve_info)], Some(&payer.pubkey()), &[&payer], svm.latest_blockhash(),
        );
        svm.send_transaction(tx).expect("local synthetic reference-band reserve refresh failed");
        let refreshed_reserve_account = svm.get_account(&nopal_reserve).unwrap();
        let refreshed_reserve = from_account_data::<Reserve>(&refreshed_reserve_account.data).unwrap();
        assert_eq!(refreshed_reserve.last_update.price_status & 0b11, 0b11);

        let mut reserve_infos = Vec::new();
        for reserve in obligation_info.deposit_reserves.iter().chain(obligation_info.borrow_reserves.iter()) {
            if reserve_infos.iter().any(|r: &ReserveInfo| r.address == *reserve) { continue; }
            let account = svm.get_account(reserve).unwrap_or_else(|| panic!("missing reserve {reserve}"));
            reserve_infos.push(normalized_reserve_info(*reserve, &account.data));
        }
        let mut ixs: Vec<_> = reserve_infos.iter().map(refresh_reserve).collect();
        ixs.push(refresh_obligation(&market, &obligation_info, &reserve_infos));
        let tx = Transaction::new_signed_with_payer(&ixs, Some(&payer.pubkey()), &[&payer], svm.latest_blockhash());
        svm.send_transaction(tx).expect("local obligation refresh failed for reference-band matrix point");
        let after_account = svm.get_account(&obligation).unwrap();
        let after = from_account_data::<Obligation>(&after_account.data).unwrap();
        let after_hf = after.unhealthy_borrow_value() as f64
            / after.borrow_factor_adjusted_debt_value() as f64;
        let price = refreshed_reserve.market_price();
        println!("REFERENCE_MATRIX bps={} spot_raw={} reserve_price={} hf_before={:.10} hf_after={:.10} liquidatable={}",
            bps, synthetic_spot, price, before_hf, after_hf, after.is_liquidatable());
        results.push((bps, price as f64, after_hf));
    }

    assert!(results[0].1 < results[1].1 && results[1].1 < results[2].1
        && results[2].1 < results[3].1 && results[3].1 < results[4].1,
        "reserve price should be monotonic across the local reference-band grid");
    assert!(results[0].2 < results[1].2 && results[1].2 < results[2].2
        && results[2].2 < results[3].2 && results[3].2 < results[4].2,
        "obligation health factor should be monotonic across the local reference-band grid");
}


#[test]
// Revalues all active NOPAL-backed borrowers using fresh local reserve state in an isolated campaign.
fn test_all_live_nopal_obligations_reference_floor_sensitivity() {
    let fixture_path = env::var("KAMINO_FIXTURE").expect("KAMINO_FIXTURE must point to exported fixture");
    let fixture: Value = serde_json::from_slice(&fs::read(fixture_path).unwrap()).unwrap();
    let program_path = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../target/deploy/kamino_lending.so");
    let program_bytes = fs::read(&program_path).unwrap();
    let mut svm = LiteSVM::new().with_transaction_history(0).with_lamports(100_000_000_000);
    svm.add_program(KLEND_PROGRAM_ID, &program_bytes).unwrap();

    for row in fixture["accounts"].as_array().unwrap() {
        let address = Pubkey::from_str(row["pubkey"].as_str().unwrap()).unwrap();
        let owner = Pubkey::from_str(row["owner"].as_str().unwrap()).unwrap();
        svm.set_account(address, Account {
            lamports: row["lamports"].as_u64().unwrap(),
            data: decode_hex(row["data_hex"].as_str().unwrap()),
            owner,
            executable: row["executable"].as_bool().unwrap(),
            rent_epoch: row["rent_epoch"].as_u64().unwrap(),
        }).unwrap();
    }
    let slot = fixture["account_batch_slot"].as_u64().unwrap();
    let unix_timestamp = fixture["block_time"].as_i64().unwrap();
    let mut clock: Clock = svm.get_sysvar();
    clock.slot = slot;
    clock.epoch = fixture["epoch"].as_u64().unwrap();
    clock.leader_schedule_epoch = clock.epoch;
    clock.unix_timestamp = unix_timestamp;
    svm.set_sysvar(&clock);

    let market = Pubkey::from_str(fixture["market"].as_str().unwrap()).unwrap();
    let nopal_reserve = Pubkey::from_str(fixture["nopal_reserve"].as_str().unwrap()).unwrap();
    let scope_prices = Pubkey::from_str(fixture["oracle_config"]["scope_prices"].as_str().unwrap()).unwrap();
    let rows = fixture["obligations"]["all"].as_array()
        .expect("fixture must export the full active NOPAL obligation set");
    assert!(!rows.is_empty(), "at least one active NOPAL obligation must be exported");

    let mut all_reserve_addresses: Vec<Pubkey> = Vec::new();
    let mut obligations: Vec<(Pubkey, ObligationInfo, Vec<Pubkey>)> = Vec::new();
    for row in rows {
        let obligation = Pubkey::from_str(row["obligation"].as_str().unwrap()).unwrap();
        let account = svm.get_account(&obligation).expect("live obligation account missing");
        let info = ObligationInfo::from_account_data(obligation, &account.data).unwrap();
        assert!(info.deposit_reserves.contains(&nopal_reserve),
            "every exported obligation must use NOPAL as collateral");
        let reserve_keys: Vec<Pubkey> = info.deposit_reserves.iter()
            .chain(info.borrow_reserves.iter()).copied().collect();
        for reserve in &reserve_keys {
            if !all_reserve_addresses.contains(reserve) { all_reserve_addresses.push(*reserve); }
        }
        obligations.push((obligation, info, reserve_keys));
    }
    assert!(obligations.len() >= 2,
        "multi-position test requires at least two active NOPAL obligations");
    println!("multi-position campaign: obligations={} unique_reserves={}",
        obligations.len(), all_reserve_addresses.len());
    for reserve in &all_reserve_addresses {
        let account = svm.get_account(reserve).expect("market reserve account missing");
        let state = from_account_data::<Reserve>(&account.data).unwrap();
        println!("MARKET_RESERVE address={} mint={} decimals={} total_available_amount={} borrowed_amount_sf={:?} borrow_limit={} deposit_limit={} ltv_pct={} liquidation_threshold_pct={}",
            reserve, state.liquidity.mint_pubkey, state.liquidity.mint_decimals,
            state.liquidity.total_available_amount, state.liquidity.borrowed_amount_sf,
            state.config.borrow_limit, state.config.deposit_limit,
            state.config.loan_to_value_pct, state.config.liquidation_threshold_pct);
    }

    let payer = Keypair::new();
    svm.airdrop(&payer.pubkey(), 100_000_000_000).unwrap();
    // Refresh all unique collateral/debt reserves at the pinned live account slot.
    for reserve in &all_reserve_addresses {
        let account = svm.get_account(reserve).expect("reserve account missing");
        let ix = refresh_reserve(&normalized_reserve_info(*reserve, &account.data));
        let tx = Transaction::new_signed_with_payer(&[ix], Some(&payer.pubkey()), &[&payer], svm.latest_blockhash());
        svm.send_transaction(tx).expect("baseline reserve refresh failed");
    }

    let mut baseline_health: Vec<(Pubkey, f64)> = Vec::new();
    for (obligation, info, reserve_keys) in &obligations {
        let mut reserve_infos = Vec::new();
        for reserve in reserve_keys {
            let account = svm.get_account(reserve).expect("obligation reserve missing");
            reserve_infos.push(normalized_reserve_info(*reserve, &account.data));
        }
        let ix = refresh_obligation(&market, info, &reserve_infos);
        let tx = Transaction::new_signed_with_payer(&[ix], Some(&payer.pubkey()), &[&payer], svm.latest_blockhash());
        svm.send_transaction(tx).expect("baseline obligation refresh failed");
        let account = svm.get_account(obligation).unwrap();
        let current = from_account_data::<Obligation>(&account.data).unwrap();
        let debt = current.borrow_factor_adjusted_debt_value();
        if debt == 0 {
            println!("POSITION_SKIPPED obligation={} reason=zero_debt_after_refresh", obligation);
            continue;
        }
        let hf = current.unhealthy_borrow_value() as f64 / debt as f64;
        baseline_health.push((*obligation, hf));
    }

    // Hypothetical maximum adverse price still inside Scope's fixed-reference band.
    let ref_price = &fixture["oracle_config"]["pyth_lazer"]["ref_price"];
    assert_eq!(ref_price["ref_tolerance_bps"].as_u64().unwrap(), 500);
    let ref_value = ref_price["fixed_price_value"].as_u64().unwrap();
    let ref_exp = ref_price["fixed_price_exp"].as_u64().unwrap();
    let spot_exp = ref_price["current_spot_exp"].as_u64().unwrap();
    let ref_at_spot_scale = ref_value / 10u64.pow((ref_exp - spot_exp) as u32);
    let floor_spot = ref_at_spot_scale.saturating_mul(9_500) / 10_000;
    let mut scope = svm.get_account(&scope_prices).expect("Scope OraclePrices missing");
    let spot_offset = 40 + 505 * 56;
    scope.data[spot_offset..spot_offset + 8].copy_from_slice(&floor_spot.to_le_bytes());
    scope.data[spot_offset + 24..spot_offset + 32]
        .copy_from_slice(&(unix_timestamp as u64).to_le_bytes());
    svm.set_account(scope_prices, scope).unwrap();

    for reserve in &all_reserve_addresses {
        let account = svm.get_account(reserve).expect("reserve account missing for floor refresh");
        let ix = refresh_reserve(&normalized_reserve_info(*reserve, &account.data));
        let tx = Transaction::new_signed_with_payer(&[ix], Some(&payer.pubkey()), &[&payer], svm.latest_blockhash());
        svm.send_transaction(tx).expect("reference-floor reserve refresh failed");
    }

    let mut worsened = 0usize;
    let mut crossed_liquidation = 0usize;
    for (obligation, before_hf) in &baseline_health {
        let (_, info, reserve_keys) = obligations.iter()
            .find(|row| row.0 == *obligation).expect("baseline obligation missing from fixture set");
        let mut reserve_infos = Vec::new();
        for reserve in reserve_keys {
            let account = svm.get_account(reserve).expect("obligation reserve missing after floor refresh");
            reserve_infos.push(normalized_reserve_info(*reserve, &account.data));
        }
        let ix = refresh_obligation(&market, info, &reserve_infos);
        let tx = Transaction::new_signed_with_payer(&[ix], Some(&payer.pubkey()), &[&payer], svm.latest_blockhash());
        svm.send_transaction(tx).expect("reference-floor obligation refresh failed");
        let account = svm.get_account(obligation).unwrap();
        let after = from_account_data::<Obligation>(&account.data).unwrap();
        let debt = after.borrow_factor_adjusted_debt_value();
        assert!(debt > 0, "debt-bearing obligation lost debt after floor refresh");
        let hf = after.unhealthy_borrow_value() as f64 / debt as f64;
        if hf < *before_hf { worsened += 1; }
        if *before_hf >= 1.0 && hf < 1.0 { crossed_liquidation += 1; }
        println!("POSITION_SENSITIVITY obligation={} hf_before={:.10} hf_at_ref_floor={:.10} liquidatable={}",
            obligation, before_hf, hf, after.is_liquidatable());
    }
    println!("SUMMARY obligations_with_debt={} health_factor_worsened={} crossed_hf_1={}",
        baseline_health.len(), worsened, crossed_liquidation);
    assert!(worsened > 0,
        "a lower accepted NOPAL collateral price should worsen at least one debt-bearing NOPAL-backed position");
}
