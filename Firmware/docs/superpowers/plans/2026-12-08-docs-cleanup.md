# Documentation Cleanup & Module Reference Implementation Plan

**Spec:** [2026-12-08-docs-cleanup-design.md](../specs/2026-12-08-docs-cleanup-design.md)
**Goal:** Reorganize repository documentation in English for submission (clean `Firmware/docs/` root to Architecture Contract + Coding Convention, move datasheets to `Firmware/docs/datasheets/`, author 10 module reference docs under `Firmware/docs/modules/`, and refresh all `README.md` files).

## Tasks

- [x] **Step 1:** Archive approved design specification and implementation plan under `Firmware/docs/superpowers/`.
- [x] **Step 2:** Consolidate the 6 component/board PDFs into `Firmware/docs/datasheets/` and remove the duplicate `Firmware/docs/NuGestureAI.pdf`.
- [x] **Step 3:** Author `Firmware/docs/architecture_contract.md`, update `Firmware/docs/c_style_guide.md`, and expand `Firmware/tools/openocd/README.md` before deleting root notes.
- [x] **Step 4:** Remove the 24 obsolete root `.md` files in `Firmware/docs/` (leaving only `architecture_contract.md` and `c_style_guide.md`).
- [x] **Step 5:** Inspect all source modules and author 10 English module docs in `Firmware/docs/modules/` (`app.md`, `audio_pipeline.md`, `deepfir.md`, `audio_transport.md`, `tlv320dac3100.md`, `ethosu_runtime.md`, `debug_uart_tx.md`, `board.md`, `common.md`, `models_and_tools.md`).
- [x] **Step 6:** Update `README.md`, `Firmware/README.md`, `Hardware/README.md`, `Firmware/models/README.md`, and the OpenOCD link in `Firmware/AGENTS.md`.
- [x] **Step 7:** Verify directory layout, zero broken relative links, English-only compliance, `Firmware/tests/` unit tests, and `git diff --check`.
