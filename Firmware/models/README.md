# Model Packages

The active custom-PCB firmware uses the DeepFIR R2 gain/phase controller from [`models/deepfir/`](deepfir/). Generated model data and immutable metadata live here; executable streaming, DSP, and TensorFlow Lite Micro (TFLM) integration live in [`services/deepfir/`](../services/deepfir/). The model is integrated into the continuous 16 kHz audio path, and `integration_manifest.json` records `deployment_approved=false`.

Build scripts and CMake presets select `models/deepfir/` with Ethos-U55, TFLM, CMSIS-DSP/Helium MVE, D-cache, SRAM model placement, and TLV320DAC3100/I2S1 output enabled. Ordinary Release builds run continuously with diagnostic UART gated off.

A model package must provide:

- [`integration_manifest.json`](deepfir/integration_manifest.json) with immutable artifact identity and validation status.
- [`m55m1_model_package.cmake`](deepfir/m55m1_model_package.cmake) defining the package sources, include paths, and compile definitions (checked at configure time by [`cmake/model_package.cmake`](../cmake/model_package.cmake)).

## Integrity & Further Reading

- All files inside `deepfir/` are checksum-verified by `tests/test_r2_integration.py` against `deepfir/integration_manifest.json` and must remain unmodified unless updating via the verified import workflow (`tools/import_deepfir_r2.py`).
- Normative DSP & ABI specification: [`deepfir/DSP_CONTRACT.md`](deepfir/DSP_CONTRACT.md)
- Firmware architecture contract: [`docs/architecture_contract.md`](../docs/architecture_contract.md)
- DeepFIR inference & DSP module reference: [`docs/modules/deepfir.md`](../docs/modules/deepfir.md)
- Model packaging, CMake & host tools reference: [`docs/modules/models_and_tools.md`](../docs/modules/models_and_tools.md)
