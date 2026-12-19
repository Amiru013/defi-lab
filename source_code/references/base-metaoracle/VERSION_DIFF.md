# MetaOracle source-version comparison

Repository: https://github.com/Steakhouse-Financial/steakhouse-oracles

## Pinned revisions
- Pre-audit candidate: `b14f2c689ecb4497271c9b1d87112997feb609b5`
- Post-audit-feedback candidate: `36385342274f71999b66c79c4475234a39ba9a01`

## Material source change
The pre-audit revision computes deviation as:

`abs(primaryPrice - backupPrice) * 1e18 / backupPrice`

The later revision computes deviation using the average of primary and backup prices as the denominator. The later commit message identifies the change as audit feedback.

The Base clone `0xf4b17c79492d68775e22e8dd0a2bb22854a39a47` targets implementation `0x846e726a1bf5fd5cbe08c179ee491b085b1cac3e`. A historical on-chain read in the 18 September 2026 Shaduf report found `getDeviation()` matching the backup-denominator result, not the average-denominator candidate. The current workflow independently re-reads `getDeviation()` and both formulas at a pinned block.

**Important:** a behavioral match at one state is not a full runtime-bytecode/source equivalence proof. The two source snapshots are retained as competing version references until bytecode metadata or a complete build match is independently verified.
