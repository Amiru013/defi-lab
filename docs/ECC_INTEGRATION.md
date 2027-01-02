# ECC integration

This repository uses selected practices from [affaan-m/ECC](https://github.com/affaan-m/ECC): test-first changes, a separate verification pass, evidence-based security research, and AgentShield checks for agent/automation configuration.

## What is configured in this repository

- `.github/workflows/agentshield.yml` runs the official AgentShield GitHub Action on relevant pushes and pull requests, plus manual dispatch.
- The Action is pinned to commit `b0891303bdcd6037376a94263d45cfd2ff3dfb98`, rather than a moving tag.
- The initial scan is non-blocking (`fail-on-findings: false`) and reports high-severity findings for review. Do not turn on blocking mode until the first report has been triaged.
- `AGENTS.md` defines repository-specific TDD, verification, safety, and evidence requirements.

AgentShield audits agent configuration and automation surfaces. It is not a smart-contract auditor, Solana validator, oracle simulator, or exploit-testing engine.

## Install the native ECC plugin in Codex

The GitHub repository cannot install software into a user's local Codex home. When Codex CLI is available on the workstation, use the official native plugin flow (Codex 0.146.0 or newer):

```bash
codex --version
codex plugin marketplace add affaan-m/ECC
codex plugin add ecc@ecc
codex plugin list --json
```

Restart Codex after installation. Review the ECC hook definitions in Codex's `/hooks` interface before trusting/enabling them. Plugin installation and hook trust are separate actions.

Do not combine the native Codex plugin with a second manual/sync installation of the same ECC assets. The native plugin includes ECC's skills and MCP configuration; it does not automatically install every optional MCP server or authenticate external providers.

Official install instructions: [ECC Codex plugin README](https://github.com/affaan-m/ECC/blob/main/.codex-plugin/README.md).

## Local prerequisites

- Git
- Node.js 18+ for ECC's universal package tooling
- Codex CLI 0.146.0+ for the native plugin path
- Python and the chain-specific SDKs used by the relevant research scripts
- Foundry/Anvil only for EVM fork tests; Solana local-validator tooling is separate

The repository's GitHub Actions runners install their own CI dependencies. This does not install software on a connected phone or workstation.

## Deferred integrations

- Firecrawl and Exa MCP servers are optional deep-research integrations. Their credentials and provider configuration are not required for the current GitHub Actions scan.
- Browser/Chrome DevTools MCP is optional and is not required for offline or RPC-backed protocol tests.
- No auto-fix or Opus/API-backed AgentShield mode is enabled by default.
- No production-network transaction or signing capability is added.
