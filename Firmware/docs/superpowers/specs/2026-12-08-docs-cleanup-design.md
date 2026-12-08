# Documentation Cleanup, Datasheet Organization, Module Reference, and README Refresh Design

Date: 2026-12-08
Scope: `README.md`, `Hardware/README.md`, `Firmware/README.md`, `Firmware/AGENTS.md`, `Firmware/models/README.md`, `Firmware/tools/openocd/README.md`, and `Firmware/docs/`
Language: English (100% across all newly authored and updated documentation)

## 1. Intent

Clean up repository documentation prior to project submission so reviewers and future contributors have:
1. A clean `Firmware/docs/` root containing only the normative **Architecture Contract** (`architecture_contract.md`) and **C/C++ Coding Style Guide** (`c_style_guide.md`).
2. Dedicated datasheet organization (`Firmware/docs/datasheets/` alongside self-contained `Hardware/datasheets/`), removing duplicate reference files.
3. Detailed, code-grounded English documentation for every firmware module under `Firmware/docs/modules/`.
4. Up-to-date, accurate `README.md` entry points with zero broken relative links.

## 2. Constraints & Invariants

- **Language:** All new and updated documentation is written in English.
- **Preserved Directories:**
  - `Firmware/docs/superpowers/` and `Firmware/docs/verification/` are retained as historical planning and verification records.
  - `Firmware/docs/driver/` (`mp34dt05_dmic.md`, `tlv320dac3100.md`) is retained unmodified because `Firmware/tests/test_tlv320dac3100_driver.py` asserts specific filenames and content there.
  - `Firmware/models/deepfir/**` (including `models/deepfir/README.md` and `models/deepfir/DSP_CONTRACT.md`) is immutable because `Firmware/tests/test_r2_integration.py` verifies exact SHA-256 digests against `models/deepfir/integration_manifest.json`.
  - `Hardware/datasheets/` is preserved inside `Hardware/` (which carries its own nested `.git` repository).
- **Guidance Test Compatibility:** `Firmware/AGENTS.md` preserves every assertion tested by `Firmware/tests/test_codex_agent_guidance.py`, updating only the OpenOCD documentation link target.
- **Code Ground Truth:** All module docs, architecture claims, pinouts, clocks, DMA channels, gain settings, and DMIC HPF state (`DMIC_Open()` enables hardware HPF by BSP default) must match actual source files rather than stale historical notes.

## 3. Target Documentation Layout (Approach 1)

```text
TinyML-Hearing-Aids/
├── README.md                              # Project overview, architecture summary, and doc map
├── Hardware/
│   ├── README.md                          # Updated hardware overview & valid Firmware cross-links
│   └── datasheets/                        # Unchanged PCB component references
└── Firmware/
    ├── README.md                          # Runtime config, gain setup, build/test, full doc index
    ├── AGENTS.md                          # Updated OpenOCD link, test assertions preserved
    ├── models/README.md                   # Updated links to architecture_contract.md & modules/
    ├── tools/openocd/README.md            # Self-contained OpenOCD install, VS Code & recovery guide
    └── docs/
        ├── architecture_contract.md       # NEW: normative system, RTOS-free, DSP, NPU & hardware contract
        ├── c_style_guide.md               # KEPT: updated link to architecture_contract.md
        ├── datasheets/                    # NEW: 6 moved component/board reference PDFs
        ├── modules/                       # NEW: 10 per-module English technical docs
        │   ├── app.md
        │   ├── audio_pipeline.md
        │   ├── deepfir.md
        │   ├── audio_transport.md
        │   ├── tlv320dac3100.md
        │   ├── ethosu_runtime.md
        │   ├── debug_uart_tx.md
        │   ├── board.md
        │   ├── common.md
        │   └── models_and_tools.md
        ├── driver/                        # KEPT: tested by test_tlv320dac3100_driver.py
        ├── superpowers/                   # KEPT: historical specs and plans
        └── verification/                  # KEPT: historical test and build logs
```

## 4. Operational Knowledge Preservation

Before deleting the 24 historical root `.md` files in `Firmware/docs/` (all except `c_style_guide.md`), durable knowledge is consolidated into permanent locations:
- Build-time DMIC/DAC gain configuration -> `Firmware/README.md` & `Firmware/docs/architecture_contract.md`.
- Nuvoton OpenOCD installation, VS Code profiles, SWD J4 pinout, CH549 reset limits & recovery -> `Firmware/tools/openocd/README.md`.
- Ethos-U55 runtime, SRAM/D-cache boundaries, shallow WFI low-power policy, DeepFIR R2 DSP/ABI contract, I2C recovery & SWD clipping counters -> `Firmware/docs/architecture_contract.md` and the corresponding `Firmware/docs/modules/*.md` docs.
- Duplicate `Firmware/docs/NuGestureAI.pdf` (exact match to `Hardware/NuGestureAI.pdf`) is removed.

## 5. Acceptance Criteria

1. `Firmware/docs/` root contains only `architecture_contract.md` and `c_style_guide.md`.
2. `Firmware/docs/datasheets/` holds the 6 moved PDFs; zero PDFs remain at `Firmware/docs/` root.
3. `Firmware/docs/modules/` holds all 10 module reference documents written in English and verified against current source code.
4. Zero broken relative Markdown links across all updated/new Markdown files.
5. `Firmware/tests/` regression suite (in particular `test_tlv320dac3100_driver.py`, `test_r2_integration.py`, `test_repository_hygiene.py`, `test_codex_agent_guidance.py`, `test_cmake_model_package_policy.py`, `test_project_style.py`, `test_m55m1_openocd_support.py`) and `git diff --check` pass.
