# Firmware Modification Guide

> Practical guide to reading, modifying, and reflashing the Yoto Player firmware.
> Based on the Adafruit Hacking Yoto Music Players guide and firmware string analysis.

## Table of Contents

1. [What You Can Modify](#1-what-you-can-modify)
2. [Required Tools](#2-required-tools)
3. [Opening the Player](#3-opening-the-player)
4. [Connecting UART](#4-connecting-uart)
5. [Reading the Firmware](#5-reading-the-firmware)
6. [Locating Strings to Patch](#6-locating-strings-to-patch)
7. [Specific Patches](#7-specific-patches)
8. [Reflashing Modified Firmware](#8-reflashing-modified-firmware)
9. [Recovery (If Bricked)](#9-recovery-if-bricked)
10. [Alternative: Full Custom Firmware](#10-alternative-full-custom-firmware)

---

## 1. What You Can Modify

### Confirmed Modifiable Elements

| Element | Location | Difficulty |
|---------|----------|------------|
| **Hardcoded API URLs** | Plain strings in flash | Easy |
| **Root CA certificates** | PEM blocks in flash | Medium |
| **Hostname verification flag** | Code in OTA_0 partition | Medium |
| **MQTT broker URI** | Plain string in flash | Easy |
| **Client certificate** | PEM block in flash | Medium |
| **Private key** | PEM block in flash | Medium |
| **NVS defaults** | Config partition | Medium |
| **Command URI handlers** | Code in OTA_0 partition | Hard |

### What You CANNOT Modify Without Source Code

- Signature verification algorithm (server-side)
- Audio codec implementations (closed source)
- AWS IoT authentication logic
- Card JSON parsing structure

---

## 2. Required Tools

### Hardware

| Tool | Purpose | Cost |
|------|---------|------|
| **USB-to-Serial adapter** | UART communication with ESP32 | $3-15 |
| **Jumper wires (female-to-female)** | Connect adapter to board | $2-5 |
| **Prying tool / spudger** | Open player case without damage | $5-10 |
| **Multimeter (optional)** | Verify 3.3V and continuity | $10-30 |

### USB-to-Serial Adapter Options

| Chip | 3.3V Logic | Notes |
|------|-----------|-------|
| **CP2102** | Yes | Reliable, common |
| **FT232RL** | Yes | Fast, stable |
| **CH340G** | Yes | Cheapest, works fine |

**WARNING:** The ESP32 uses **3.3V logic**. Do NOT use a 5V-only adapter.

### Software

```bash
# Install esptool (Python)
pip install esptool

# Install binwalk (optional, for analysis)
pip install binwalk

# Install xxd/hexdump (usually built-in)
# Install dd (built-in on Linux/macOS)
```

---

## 3. Opening the Player

### Yoto Mini v2

1. **Power off** the device completely
2. **Remove the silicone sleeve** (if present)
3. **Locate the seam** — the case is snap-fit plastic
4. **Insert spudger** at the seam near the USB port
5. **Gently pry** around the perimeter, working slowly
6. **Disconnect the battery** first thing after opening (safety)

### UART Pad Locations

Based on the Adafruit guide and ESP32 reference designs:

| Pad | Label | Connect To |
|-----|-------|------------|
| **TX** | GPIO1 / TXD0 | USB adapter **RX** |
| **RX** | GPIO3 / RXD0 | USB adapter **TX** |
| **GND** | GND | USB adapter **GND** |
| **EN** | CHIP_EN | Optional: for reset control |
| **GPIO0** | BOOT | Optional: for bootloader mode |

**Note:** Pad labels vary by board revision. Use a multimeter to verify:
- TX should have ~3.3V when idle
- GND should have 0V
- RX should have high impedance

### Wiring Diagram

```
Yoto Player          USB-to-Serial Adapter
┌─────────┐          ┌─────────────┐
│  TX     │─────────▶│  RX         │
│  RX     │◀─────────│  TX         │
│  GND    │──────────│  GND        │
│  3.3V   │──(DO NOT CONNECT)      │
└─────────┘          └─────────────┘
```

**DO NOT connect 3.3V from the adapter to the player** — the player is powered by its own battery/USB. Connecting two power sources can damage the board.

---

## 4. Connecting UART

### Step 1: Enter Bootloader Mode

To read/write flash, the ESP32 must be in **bootloader mode**:

1. **Hold GPIO0 LOW** (connect to GND)
2. **Press RESET** (or power cycle)
3. **Release GPIO0** after ~1 second
4. The ESP32 is now in download mode

### Step 2: Verify Connection

```bash
# Detect the chip
esptool.py --port /dev/ttyUSB0 chip_id
```

Expected output:
```
Connecting....
Detecting chip type... ESP32
Chip is ESP32-D0WD (revision 1)
Features: WiFi, BT, Dual Core, 240MHz, VRef calibration in efuse
Crystal is 40MHz
MAC: xx:xx:xx:xx:xx:xx
Uploading stub...
Running stub...
Stub running...
Warning: ESP32 has no Chip ID. Reading MAC instead.
MAC: xx:xx:xx:xx:xx:xx
Hard resetting via RTS pin...
```

**Troubleshooting:**
- `"Failed to connect"` → Check TX/RX are not swapped
- `"Wrong boot mode"` → GPIO0 is not held low during reset
- `"Permission denied"` → Add user to `dialout` group: `sudo usermod -a -G dialout $USER`

---

## 5. Reading the Firmware

### Full Flash Dump (8MB)

```bash
# Read entire flash to file
esptool.py --port /dev/ttyUSB0 read_flash 0x000000 0x800000 yoto_backup_$(date +%Y%m%d).bin
```

**Time:** ~5-10 minutes at 921600 baud

### Reading Specific Partitions

```bash
# Read bootloader
esptool.py --port /dev/ttyUSB0 read_flash 0x000000 0x010000 bootloader.bin

# Read partition table
esptool.py --port /dev/ttyUSB0 read_flash 0x008000 0x001000 partition_table.bin

# Read NVS
esptool.py --port /dev/ttyUSB0 read_flash 0x009000 0x004000 nvs.bin

# Read application (OTA_0)
esptool.py --port /dev/ttyUSB0 read_flash 0x040000 0x3B0000 app.bin
```

### Analyzing the Dump

```bash
# View strings
strings yoto_backup.bin | less

# Search for specific URLs
strings yoto_backup.bin | grep "api.yotoplay.com"

# Find certificate offsets
python3 -c "
with open('yoto_backup.bin', 'rb') as f:
    data = f.read()
    offset = data.find(b'-----BEGIN CERTIFICATE-----')
    print(f'First cert at offset: 0x{offset:06x}')
"

# Extract specific region
python3 -c "
with open('yoto_backup.bin', 'rb') as f:
    data = f.read()
    # Extract app partition (0x040000 - 0x3F0000)
    with open('app_extracted.bin', 'wb') as out:
        out.write(data[0x040000:0x3F0000])
"
```

---

## 6. Locating Strings to Patch

### Finding URL Strings

```bash
# Find offset of a specific URL
python3 -c "
with open('yoto_backup.bin', 'rb') as f:
    data = f.read()
    target = b'https://api.yotoplay.com/card/%s/linkUrl'
    offset = data.find(target)
    print(f'Found at offset: 0x{offset:06x}')
    print(f'Context: {data[offset-20:offset+80]}')
"
```

### Finding Certificate Offsets

```bash
# We already know the certificate offsets from previous analysis
# But you can find them dynamically:
python3 << 'PYEOF'
import re
with open('yoto_backup.bin', 'rb') as f:
    data = f.read()

certs = []
start = 0
while True:
    idx = data.find(b'-----BEGIN CERTIFICATE-----', start)
    if idx == -1:
        break
    end = data.find(b'-----END CERTIFICATE-----', idx)
    if end == -1:
        break
    end += len(b'-----END CERTIFICATE-----')
    certs.append((idx, end - idx))
    start = end

for i, (offset, size) in enumerate(certs):
    print(f"Cert {i}: offset=0x{offset:06x}, size={size} bytes")
PYEOF
```

### Finding Hostname Verification Code

This is harder because it's code, not a string. Look for:

```bash
# Search for the hostname string first
strings -t x yoto_backup.bin | grep "api.yotoplay.com"

# Then search for references to that offset in the binary
# (This requires disassembly with radare2 or objdump)
```

---

## 7. Specific Patches

### Patch A: Redirect API Endpoint (Easiest)

**Goal:** Change `api.yotoplay.com` to your server IP.

```python
#!/usr/bin/env python3
"""Patch Yoto firmware to redirect API calls."""

import sys

OLD_URL = b"https://api.yotoplay.com"
NEW_URL = b"https://192.168.1.100 \x00"  # Pad with nulls to same length

# Ensure same length
assert len(OLD_URL) == len(NEW_URL.strip()), \
    f"Length mismatch: {len(OLD_URL)} vs {len(NEW_URL.strip())}"

with open(sys.argv[1], 'rb') as f:
    data = bytearray(f.read())

# Find all occurrences
count = 0
offset = 0
while True:
    idx = data.find(OLD_URL, offset)
    if idx == -1:
        break
    data[idx:idx+len(OLD_URL)] = NEW_URL.strip()
    print(f"Patched at offset 0x{idx:06x}")
    count += 1
    offset = idx + 1

print(f"Total patches: {count}")

with open(sys.argv[2], 'wb') as f:
    f.write(data)
```

**Usage:**
```bash
python3 patch_api_url.py yoto_backup.bin yoto_patched.bin
```

### Patch B: Add Custom CA Certificate

**Goal:** Replace one of the embedded root CAs with your own.

```python
#!/usr/bin/env python3
"""Replace a root CA certificate in Yoto firmware."""

import sys

# Your CA certificate (must be same size or smaller)
with open('my-ca.crt', 'rb') as f:
    NEW_CERT = f.read()

with open(sys.argv[1], 'rb') as f:
    data = bytearray(f.read())

# Find DigiCert Global Root CA (we know offset from analysis)
# Or search for it:
OLD_CERT_START = b'-----BEGIN CERTIFICATE-----'
OLD_CERT_END = b'-----END CERTIFICATE-----'

# Find the 4th certificate (DigiCert Global Root CA)
start = 0
found = 0
for i in range(6):
    idx = data.find(OLD_CERT_START, start)
    if idx == -1:
        break
    end = data.find(OLD_CERT_END, idx) + len(OLD_CERT_END)
    found += 1
    if found == 4:  # Target the 4th cert
        cert_size = end - idx
        if len(NEW_CERT) > cert_size:
            print(f"ERROR: New cert ({len(NEW_CERT)} bytes) > old cert ({cert_size} bytes)")
            sys.exit(1)
        
        # Replace with new cert, pad remainder with nulls
        data[idx:idx+cert_size] = NEW_CERT + b'\x00' * (cert_size - len(NEW_CERT))
        print(f"Replaced cert at 0x{idx:06x} ({cert_size} bytes)")
        break
    start = end

with open(sys.argv[2], 'wb') as f:
    f.write(data)
```

### Patch C: Disable Hostname Verification (Advanced)

This requires disassembly to find the `mbedtls_ssl_set_hostname` call and NOP it out.

```bash
# Install xtensa-esp32-elf toolchain
# https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/tools/idf-tools.html

# Disassemble the app partition
xtensa-esp32-elf-objdump -d app_extracted.bin > app.asm

# Search for mbedtls_ssl_set_hostname references
grep -n "mbedtls_ssl_set_hostname" app.asm

# Find the call instruction and replace with NOPs
# (This is architecture-specific and requires careful analysis)
```

**Alternative:** Use radare2 for interactive patching:

```bash
# Install radare2
# https://rada.re/n/radare2.html

r2 -w yoto_backup.bin
[0x00000000]> /az mbedtls_ssl_set_hostname
[0x00000000]> s hit0_0
[0x00401234]> pd 10
[0x00401234]> wx 000000  # NOP out instructions (example)
[0x00401234]> q
```

### Patch D: Change MQTT Broker URI

```python
#!/usr/bin/env python3
OLD_MQTT = b"mqtts://data.iot.eu-west-2.amazonaws.com"
NEW_MQTT = b"mqtts://192.168.1.100\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"

assert len(OLD_MQTT) == len(NEW_MQTT.strip())

with open('yoto_backup.bin', 'rb') as f:
    data = bytearray(f.read())

idx = data.find(OLD_MQTT)
if idx != -1:
    data[idx:idx+len(OLD_MQTT)] = NEW_MQTT.strip()
    print(f"Patched MQTT broker at 0x{idx:06x}")

with open('yoto_patched.bin', 'wb') as f:
    f.write(data)
```

---

## 8. Reflashing Modified Firmware

### Erase and Write

```bash
# 1. Enter bootloader mode (hold GPIO0 low, reset)

# 2. Erase entire flash
esptool.py --port /dev/ttyUSB0 erase_flash

# 3. Write modified firmware
esptool.py --port /dev/ttyUSB0 --baud 921600 write_flash 0x000000 yoto_patched.bin

# 4. Verify
esptool.py --port /dev/ttyUSB0 verify_flash 0x000000 yoto_patched.bin
```

### Partial Flash (Faster)

If you only modified the app partition:

```bash
# Write only the modified app partition
esptool.py --port /dev/ttyUSB0 --baud 921600 write_flash 0x040000 app_patched.bin
```

### Writing Individual Partitions

```bash
# If you have the full backup, write each partition:
esptool.py --port /dev/ttyUSB0 write_flash \
    0x000000 bootloader.bin \
    0x008000 partition_table.bin \
    0x009000 nvs.bin \
    0x040000 app_patched.bin \
    0x3F0000 factory_data.bin \
    0x3F8000 phy_init.bin
```

---

## 9. Recovery (If Bricked)

### Symptoms of a Bad Flash

- Player doesn't power on
- Player stuck in boot loop
- No LED activity
- Serial shows `rst:0x10 (RTCWDT_RTC_RESET)` repeatedly

### Recovery Procedure

1. **Re-enter bootloader mode** — GPIO0 to GND, power cycle
2. **Flash original backup**:
   ```bash
   esptool.py --port /dev/ttyUSB0 erase_flash
   esptool.py --port /dev/ttyUSB0 write_flash 0x000000 yoto_backup_original.bin
   ```
3. **If you don't have a backup**, you'll need:
   - Another Yoto Player to dump
   - Or factory firmware from Yoto (if they provide OTA binaries)

### Factory Firmware Extraction via OTA

You can capture the OTA download URL by:
1. DNS hijacking `api.yotoplay.com` in your network
2. Intercepting the `GET /device-v2/version` request
3. The response contains the OTA firmware download URL
4. Download the OTA binary directly

---

## 10. Alternative: Full Custom Firmware

Instead of patching the existing firmware, you can build a complete replacement using ESP-IDF.

### Architecture

```
┌─────────────────────────────────────┐
│          Custom Yoto Firmware       │
├─────────────────────────────────────┤
│  NFC Reader (CR95HF driver)         │
│  Card Parser (NDEF + URL extract)   │
│  HTTP Client (your API)             │
│  Audio Pipeline (ADF)               │
│  Display Driver (GC9306)            │
│  SD Card (FATFS)                    │
│  Power Management (CW2215B)         │
│  WiFi / MQTT (optional)             │
└─────────────────────────────────────┘
```

### ESP-IDF Components Needed

| Component | ESP-IDF Module | Status |
|-----------|---------------|--------|
| NFC CR95HF | Custom SPI driver | Needs writing |
| Audio pipeline | `esp-adf` | Available |
| Display GC9306 | Custom SPI driver | Needs writing |
| SD Card | `sdmmc` + `fatfs` | Available |
| WiFi | `esp_wifi` | Available |
| HTTP client | `esp_http_client` | Available |
| MQTT | `esp_mqtt` | Available |

### CR95HF SPI Protocol

The CR95HF uses SPI with these key commands:

```c
#define CR95HF_CMD_SEND_RECV  0x04
#define CR95HF_CMD_IDLE       0x07
#define CR95HF_CMD_RD_REG     0x08
#define CR95HF_CMD_WR_REG     0x09
#define CR95HF_CMD_PROTOCOL   0x02

// Initialize for ISO/IEC 14443 Type A
uint8_t init_cmd[] = {0x02, 0x02, 0x00, 0x00}; // Protocol select
```

The Adafruit guide and ST CR95HF datasheet provide the full SPI protocol.

### Reference Projects

| Project | Description |
|---------|-------------|
| `esp-adf` | Espressif Audio Development Framework |
| `esp32-ndef` | NDEF library for ESP32 |
| `MFRC522` | Reference NFC SPI driver (different chip, similar pattern) |

---

## Quick Reference: esptool Commands

```bash
# Detect chip
esptool.py --port /dev/ttyUSB0 chip_id

# Read flash
esptool.py --port /dev/ttyUSB0 read_flash 0x000000 0x800000 backup.bin

# Erase flash
esptool.py --port /dev/ttyUSB0 erase_flash

# Write flash
esptool.py --port /dev/ttyUSB0 write_flash 0x000000 firmware.bin

# Write with higher speed
esptool.py --port /dev/ttyUSB0 --baud 921600 write_flash 0x000000 firmware.bin

# Verify flash
esptool.py --port /dev/ttyUSB0 verify_flash 0x000000 firmware.bin

# Read chip info
esptool.py --port /dev/ttyUSB0 flash_id

# Read MAC address
esptool.py --port /dev/ttyUSB0 read_mac
```

---

## Safety Warnings

### ⚠️ Battery Disconnection

**Always disconnect the battery before connecting UART.** The battery can deliver enough current to damage your USB adapter or computer if there's a short.

### ⚠️ 3.3V Only

The ESP32 operates at 3.3V. Using 5V logic levels will damage the chip. Ensure your USB adapter has a 3.3V mode.

### ⚠️ Backup First

**Always make a full flash backup before modifying.** If you brick the device, the backup is your only recovery path.

### ⚠️ Warranty Void

Opening the player and modifying firmware will void your warranty.

---

*Last updated: 2026-06-06*
