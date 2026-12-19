# CappedOracleFeed source provenance

- Repository: https://github.com/soterlabs/capped-oracle-feed
- Pinned commit: `84ea89464c2ca35dd8b52a6c913734f881a6a720`
- Deployed wrapper: `0x533244d8b685a9ca031f06130b38d718c489e4c6`
- Source feed: Chainlink USDT/USD `0x3E7d1eAB13ad0104d2750B8863b489D65364e32D`
- Immutable cap: `100000000` (8-decimal $1.00)
- Deployed runtime code hash reported by Soter Labs: `0xe50e638f7072ed6cc7ccd5684ebe3a70c1871fde40914565e6d377a97e25bf12`
- Deployed build used solc 0.8.34; the standalone repository's pinned toolchain used solc 0.8.28, so recompiling with the standalone toolchain does not reproduce the deployed hash.
- The wrapper intentionally implements only `decimals()` and `latestRoundData()`; it omits `description()`, `version()`, and `getRoundData()`. Its source and cap are immutable, with no admin or upgrade path.
- The wrapper passes round metadata through and clamps only `answer`. It performs no staleness or validity checks; the ChainSecurity audit explicitly assigns those checks to the consumer.
- Audit: https://reports.chainsecurity.com/Sky/ChainSecurity_Sky_CappedOracleFeed_Audit.pdf
- Audit scope commit: `7a07072f00a5712ca33dc4fad269c816ed752aae`, compiler 0.8.28; 0 critical/high/medium/low findings reported.
