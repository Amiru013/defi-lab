# PT-USDat holder reconstruction: execution status

**Date:** 2026-12-21  
**Token:** `0xa08a69ab9dd3b04d0992bc7afb2c0b907bbdc147`  
**Chain:** Monad mainnet, chain ID 143

## What was implemented

- Added `scripts/reconstruct_pt_usdat_holders.py`.
- Added an independent GitHub Actions workflow: `.github/workflows/pt-usdat-holder-scan.yml`.
- The script obtains the PT deployment block from the deployment transaction receipt, queries the indexed token-holder list, and independently verifies each listed balance with `eth_call balanceOf` at a pinned latest block.
- The output is designed to include the top 100 balances, supply reconciliation, known-contract classification, and a JSON/Markdown artifact.
- It performs read-only queries only; no transaction is sent.

## Execution evidence and blocker

The first historical Transfer-log scan failed because the public Monad RPC returned `block range too large` even after reducing the range to 250 blocks.

A second run probed five public endpoints. The best accepted range was 500 blocks on `https://rpc2.monad.xyz`; the scan then received HTTP 429 rate limiting after a small number of chunks. This is not a completed holder enumeration and no top-holder distribution should be inferred from it.

Runs:
- [Initial scan attempt](https://github.com/Amiru013/defi-lab/actions/runs/50763681732)
- [RPC range-probe and scan attempt](https://github.com/Amiru013/defi-lab/actions/runs/50763801411)

## Required dependency

MonadScan documents that its token-holder list is available through the Etherscan V2 API, and the `tokenholderlist` endpoint is marked PRO / Standard plan and above. The endpoint requires an API key.

To finish without an impractical multi-hour public-RPC log crawl, add an Etherscan Standard-plan API key to the repository as an Actions secret named:

`ETHERSCAN_API_KEY`

Do not paste the key into chat or commit it to the repository. After the secret is added, run the **PT-USDat holder reconstruction** workflow from GitHub Actions. The workflow already passes the secret to the script and uploads the result as an artifact.

References:
- MonadScan API overview: https://monadscan.com/api
- Etherscan tokenholderlist endpoint and requirements: https://docs.etherscan.io/api-reference/endpoint/tokenholderlist

## Current conclusion

The top-holder reconstruction is **blocked on indexed API credentials**, not on the token contract. Current verified balances for Morpho and Pendle contracts remain valid from the earlier direct fork snapshot, but the remaining approximately 10.76m PT has not yet been exhaustively attributed to holders.
