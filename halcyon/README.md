# Halcyon MCP Playground

This repository contains the first implementation steps of the Halcyon hybrid deployment
architecture. The goal is to enable a single, always-on Halcyon Core Service that can
attach to per-project adapter packs without duplicating the entire platform into every
repository.

## Components

- **Halcyon Core Service (`halcyon_core/`)**  
  Hosts the daemon responsible for orchestrating agents, enforcing policies,
  maintaining the unified resource graph, and serving PM console requests.

- **Halcyon Adapter Pack (`halcyon_adapter/`)**  
  Lightweight per-repo bridge that exposes filesystem and runtime operations to the
  core service.

- **Adapter Actions (`halcyon_adapter/actions/`)**  
  Modular verb handlers (TODO inject, test, harden, document) invoked by the adapter to execute intents within the FDMC lifecycle.

- **CLI (`halcyon_cli.py`)**  
  Entry point for starting the core service, attaching repositories, and inspecting
  status.

- **Documentation (`docs/`)**  
  Living design documents including the adapter contract and deployment spec.

## Status

- Adapter specification drafted (`docs/halcyon_adapter_spec.md`).
- Core service listening skeleton and adapter handshake messaging in progress.
- FDMC+ directory, rules, telemetry, and coverage gate established.

## Roadmap

1. Implement core service CLI commands (`halcyon up`, `halcyon status`, etc.).
2. Build adapter bridge stub and per-project manifest handling.
3. Flesh out task dispatching, policy enforcement, and telemetry pipelines.

## Quickstart

### New in v0.2.0: Versioned Upgrade System 🆕

Halcyon is now a **versioned, upgradeable platform**! No more vendored code.

```bash
# Install Halcyon (one-time setup)
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# Initialize or migrate your project
halcyon migrate      # Creates halcyon.lock
halcyon doctor       # Validates installation

# Check for updates (auto-checks when you run commands)
halcyon versions --check

# Upgrade to latest version
halcyon upgrade
```

Example phase chain override (`docs/examples/halcyon_config_phases.yaml`):

```yaml
phases:
  TODO_INJECT:
    - APPLY_PATCH
    - RUN_TESTS
    - DOCUMENT_RUN
  APPLY_PATCH:
    - RUN_TESTS
    - DOCUMENT_RUN
  RUN_TESTS:
    - DOCUMENT_RUN
```

See the [Upgrade Guide](docs/UPGRADE_GUIDE.md) for complete documentation.

### Core Service Operations

```bash
# Terminal 1: start the core service
halcyon up

# Terminal 2 (inside project root): launch adapter bridge
python .halcyon/adapter.py

# Dispatch a task directly to the attached project
halcyon dispatch halcyon-playground TODO_INJECT --param todo="document quickstart" --param file=README.md

# Dispatch using structured intent (JSON string or path)
halcyon dispatch halcyon-playground --intent '{"verb":"analyze","target":{"type":"repo"}}'

# Inspect recent FDMC execution runs
halcyon execution history --limit 3

# Watch execution events in real-time (Ctrl+C to stop)
halcyon execution watch --follow
```

### Tool Management

```bash
# Install tool capsules from registry
halcyon tools install anno
halcyon tools upgrade anno
halcyon tools list

# Activate and health check
halcyon tools activate anno
halcyon tools health anno
```

### Other Commands

```bash
# Inspect capsule metadata
halcyon capsules list halcyon-playground

# Review telemetry
halcyon telemetry summary --project-id halcyon-playground
halcyon telemetry dashboard --tui

# Enforce coverage threshold
halcyon coverage check

# Sync TODOs from sprint cards
halcyon todos sync
```

### Important Files

- **`halcyon.lock`** - Tracks installed versions (commit this!)
- **`.halcyon_config.yaml`** - Project-specific settings
- `phases` block inside `.halcyon_config.yaml` lets you define custom follow-up commands (e.g., TODO_INJECT → RUN_TESTS → DOCUMENT_RUN)
- **`HALCYON_LAUNCHPAD_CHEAT_SHEET.md`** - Quick reference guide
- **`logs/fdmc_runs.jsonl`** - Execution loop history capturing Develop→Test→Harden→Document phases

## FDMC+ Compliance

- Standard directories present (`core/`, `agents/`, `infra/`, `shared/`, `data/`, `rules/`, `docs/`).
- Rules enforced via `rules/halcyon_rules.json` and structured system log at `system_log.md`.
- Automated tests executed with `.venv/bin/python -m pytest` covering adapter injection safety and telemetry storage.
- Telemetry dashboards available via `halcyon telemetry summary`, `halcyon telemetry dashboard`, and `halcyon telemetry tasks`.
- Coverage gate enforced with `halcyon coverage check`; pass `--todo-id <id>` to target items explicitly, otherwise descriptions containing "coverage" auto-harden (results recorded in `system_log.md`).
- Sprint TODOs synchronized with `halcyon todos sync`, ensuring lifecycle traceability.
- Demo telemetry seeding via `halcyon demo seed-telemetry` supports multiple projects/commands for PM walk-throughs.
# halcyon
# halcyon
