# AGENTS.md — zephyr-bk7258-port

## What this repo is

**Documentation + tools only.** No Zephyr source code lives here. The actual port code resides in `/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/` and must be contributed upstream to `soc/beken/bk7258/` and `boards/beken/`.

Sister repos in the workspace:
- `TuyaOpen/` — parent Tuya AI+IoT framework (T5AI platform reference)
- `bk_idk/` — Beken ARMINO vendor SDK (read-only hardware reference: memory maps, IRQ numbers, register definitions)

*Do not modify files in `bk_idk/` or `zephyr-bk7258-port/` — both are independently managed.*

## Key facts that differ from defaults

| Assumption | Reality |
|-----------|---------|
| CPU | ARM China STAR-MC1 r1p0 (CPUID `0x631F1320`), **NOT** Cortex-M33 |
| CPU freq | 480 MHz, not 120 MHz |
| Flash base | `0x02000000`, not `0x0` |
| SRAM base | `0x28000000`, not `0x20000000` |
| DTCM base | `0x20000000` |
| Boot ROM | Checks for magic `"BK7236\0"` at file offset `0x100` before jumping to app |
| SWD lock | Software register (`DEBUG_CONFIG0/1 @ 0x440100E0/E4`), **not** EFUSE. Write `0xFFFFFFFF` to unlock. |
| LCS | DM (Development Mode), not production locked |

## Critical Kconfig pitfalls

1. **Missing `soc/beken/Kconfig`** → `CONFIG_NUM_IRQS` blank → `math cannot parse "4 * (16 + )"` error
2. **Missing type declaration** on Kconfig options → `defined without a type` error
3. **Line-end comments in defconfig** → conf parser error (comments must be on their own line)
4. **`zephyr_include_directories`** (not `zephyr_library_include_directories`) for `soc.h` global visibility
5. **DTS files at board root**, not in `dts/` subdirectory
6. **No custom `irq.c`** — Zephyr's ARM arch already provides NVIC; custom `irq.c` conflicts
7. **No custom linker script** — use Zephyr's generic Cortex-M linker (`arch/arm/cortex_m/scripts/linker.ld`) with DTS-derived regions

## Memory map

| Region | Address | Size |
|--------|---------|------|
| ITCM | `0x00000000` | 64 KB |
| Flash (XIP) | `0x02000000` | 4 MB |
| BootROM | `0x06000000` | — |
| DTCM | `0x20000000` | ~16 KB |
| SRAM0 | `0x28000000` | 64 KB |
| SRAM1-5 | `0x28010000` | 576 KB |
| PSRAM | `0x60000000` | Optional |
| Peripherals | `0x40000000` | — |

## Development workflow

```bash
# Start env
docker-compose up -d
docker-compose exec zephyr-dev bash

# Verify
echo $ZEPHYR_BASE   # /workspace/zephyr-workspace/zephyr
west --version

# Build (once port is in-tree)
west build -b bk7258_evb zephyr/samples/hello_world
west build -p always -b bk7258_evb samples/basic/blinky   # clean build

# Package for BK7258 boot ROM
python3 tools/bk_image_patch.py zephyr_app.bin zephyr_patched.bin
```

## Image tooling

`tools/bk_image_patch.py` injects magic `"BK7236\0"` at offset `0x100` — required because the BK7236 boot ROM validates a header signature. Without this, the chip won't jump to the app.

## BootROM header (cTrL manifest)

Discovered at file offset `0xD838` in `bootrom.bin` (base addr `0x28000000`):

| Offset | Field |
|--------|-------|
| +0x00 | magic `"cTrL"` (`0x4C725463`) |
| +0x04 | boot_cfg ptr → `0x280191C4` (flash) |
| +0x08 | version `0x02003000` |
| +0x0C | fmt string ptr → `"bc=%x bf=%d pma=%x rma=%x"` |

See `docs/11-bootrom-analysis.md` for full details.

## Documentation index (read in order)

| # | File | When to read |
|---|------|-------------|
| 1 | `01-overview.md` | First — project scope |
| 2 | `02-environment.md` | Before doing anything |
| 3 | `03-sdk-analysis.md` | Before writing port code |
| 4 | `04-soc-port.md` | **★ Primary how-to guide (1778 lines)** |
| 5 | `05-board-port.md` | When adding board |
| 6 | `06-peripheral-drivers.md` | When writing drivers |
| 7 | `07-testing.md` | Before testing |
| 8 | `08-upstreaming.md` | Before upstream PR |
| 9 | `10-t5ai-secure-debug-log.md` | If debugging boot/SWD issues (1348 lines) |
| 10 | `11-bootrom-analysis.md` | If analyzing boot ROM format |

## CMSIS bridge

`soc.h` must include `<cmsis_core_m_defaults.h>` (not a direct CMSIS header), because Beken does not provide Zephyr-ready HAL headers. This header auto-maps Kconfig settings to CMSIS macros.

## CI / lint / test

**None in this repo.** Formatting, compliance checks, and testing use Zephyr's own tools (`scripts/format-code.sh`, `scripts/check-compliance.py`, `west twister`).
