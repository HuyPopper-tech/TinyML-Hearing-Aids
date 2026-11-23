# LCSC small-quantity sourcing review

Snapshot date: 2026-07-28. LCSC stock and pricing are volatile; refresh them immediately before checkout.

## Result

- All 36 sourceable active BOM lines now have an MPN, manufacturer, and LCSC code. The remaining active references are intentionally unsourced: generic LED D1, four copper test points, and MCU U3 (no LCSC listing found).
- R9 is explicitly marked DNP because its schematic value is `NC`; it is no longer a purchase requirement.
- Small-quantity choices consolidate passives where the schematic permits it, retaining the specified case size and electrical value. This reduces distinct reels and assembly line items.
- `bom/bom.csv` was open/locked during export, so the current deliverable is `bom/bom_lcsc_sourced_20260728.csv`. It includes a manual U5 row because `bom_manager.py` omits the duplicate SY8089AAAC symbol while grouping.
- The 24 MHz crystal was corrected from an 8 pF-load part to TOGNJING `XTM32024000JT00351001` / `C37635376`: 24 MHz, 12 pF load, 30 ohm ESR, SMD3225-4P. This matches the M55M1 12.5 pF example when C18/C19 are 20 pF.

## Newly closed lines

| References | Selected LCSC code | Why it fits |
|---|---:|---|
| J1 | C41370734 | Megastar `ZX-PZ1.27-1-2PZZ`, 1x02, 1.27 mm, straight THT header. |
| J2 | C165948 | Exact HRO `TYPE-C-31-M-12`, 16-contact right-angle SMD USB-C receptacle, 5 A. |
| J4 | C492404 | XFCN `PZ254V-11-05P`, 1x05, 2.54 mm, straight THT header. |
| L1, L5 | C5176503 | Exact `NR3015-4R7M`: 4.7 uH, 3x3 mm, 125 mOhm, Isat 1.1 A. |
| L2, L3, L4 | C85812 | Murata `BLM15AG121SN1D`, 0402, 120 Ohm at 100 MHz, 550 mA; shares the established FB1-FB3 part. |
| R5 | C2933102 | FOJAN `FRC0402F4991TS`, 4.99 kOhm, 1%, 0402—only 0.2% from the drawn 5 kOhm. |
| U3 | — | Exact Nuvoton `M55M1R2LJAE` MPN recorded; source externally/consign because it is not listed at LCSC. |

## Availability and critical checks

| References | LCSC part | Latest checked stock | Decision |
|---|---:|---:|---|
| U1, U5 | C78988 | 80,982 | SY8089AAAC buck regulator. |
| U2 | C5381776 | 44,691 | TP4054 Li-ion charger; R5 sets approximately 200 mA. |
| U4 | C2688664 | 1,298 | Exact MP34DT05TR-A HCLGA-4LD microphone. |
| U6 | C179677 | 2 | Blocked: TI RHB package is 5 x 5 mm, but custom footprint name says 3.45 x 3.45 mm. Do not place/order until verified. |
| U7 | C518910 | 100 | Exact E104-BT5010A Bluetooth module. |
| U8 | C7519 | 53,546 | Exact USBLC6-2SC6, SOT-23-6. |
| Y1 | C37635376 | 34,480 | Correct 24 MHz / 12 pF crystal. |
| J2 | C165948 | 336,394 | Exact schematic connector; MOQ 5. |
| J3 | C4991872 | 43 | Exact CUI SJ-3523-SMT-TR audio jack; buy promptly or select a verified alternate. |

## Items that still require a design decision

| References | Needed decision |
|---|---|
| D1 | Specify colour, luminous intensity, forward voltage/current, then select a 0402 LED. |
| TP1-TP4 | They are PCB test pads rather than purchased components. Keep excluded from purchasing unless external probe hardware is desired. |
| U3 | Obtain availability/lead time from Nuvoton or an authorized distributor; then decide consigned vs. turnkey assembly. |
| U6 | Verify/custom-correct the land pattern against TI's 5 x 5 mm RHB VQFN drawing before PCBA. |
| L1, L5 | The exact named 1.1 A inductor is selected, but confirm each buck rail's worst-case peak inductor current remains below 1.1 A. |
