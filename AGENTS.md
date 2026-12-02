---
version: "2026-12-02.1"
---

# AGENTS.md

Keep this file a short context router. Put product truth in `BUSINESS.md` and
focused `business/*` modules instead of expanding this file.

## Local rules

- Preserve durable user explanations and corrections in the appropriate local
  source of truth during the same task.
- Add project-specific routing here only when it prevents repeated mistakes or
  unnecessary context loading.

## Project routing

- Read `BUSINESS.md` for product behavior and the relevant project documentation for details.
- Work personally by default; use subagents only with the user's explicit permission.
- Read `docs/contracts/adapter.md` for workflow integration.
- For demo/scenario authoring, read `docs/scenarios.md` and the generated local
  `AGENTS.md`; its source is `templates/demo/AGENTS.md`.
- Read `README.md` and the Makefile for supported commands and delivery.
- This product belongs under `personal/projects/dev-tools/demio`. `demio-cli/` owns the
  Rust terminal component (command `demio`); `demio-overlay/` owns the Swift
  native window. Build and release both from the product root.
- Keep public examples independent of customer data, paths, and credentials.
