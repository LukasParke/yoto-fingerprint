# Yoto Player OTA Firmware Modification Guide

> **Scope**: Complete technical reference for understanding the Yoto Player's native over-the-air (OTA) update system, creating modified firmware images, and deploying them via hijacked OTA channels.  
> **Audience**: Researchers with ESP32 experience, hardware hackers, and advanced users.  
> **Warning**: Modifying firmware may void warranty, brick devices, or violate terms of service. Proceed at your own risk.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Part I: Native OTA Architecture](#part-i-native-ota-architecture)
   - 2.1 [ESP-IDF Dual-Bank Foundation](#21-esp-idf-dual-bank-foundation)
   - 2.2 [Flash Partition Layout](#22-flash-partition-layout)
   - 2.3 [OTA Task & Gate System](#23-ota-task--gate-system)
   - 2.4 [Version Check Flow](#24-version-check-flow)
   - 2.5 [Trigger Conditions](#25-trigger-conditions)
   - 2.6 [Blocking Conditions](#26-blocking-conditions)
   - 2.7 [Download & Validation](#27-download--validation)
   - 2.8 [Boot & Rollback](#28-boot--rollback)
3. [Part II: Creating Modified Firmware](#part-ii-creating-modified-firmware)
   - 3.1 [Prerequisites](#31-prerequisites)
   - 3.2 [Extracting Current Firmware](#32-extracting-current-firmware)
   - 3.3 [Analyzing the Binary](#33-analyzing-the-binary)
   - 3.4 [Making Patches](#34-making-patches)
   - 3.5 [Building a Valid ESP32 App Image](#35-building-a-valid-esp32-app-image)
   - 3.6 [Testing the Image Locally](#36-testing-the-image-locally)
4. [Part III: Deploying via OTA](#part-iii-deploying-via-ota)
   - 4.1 [DNS Hijack Strategies](#41-dns-hijack-strategies)
   - 4.2 [Emulating the Version API](#42-emulating-the-version-api)
   - 4.3 [Hosting the Firmware Binary](#43-hosting-the-firmware-binary)
   - 4.4 [Triggering the Update](#44-triggering-the-update)
   - 4.5 [Monitoring the Update](#45-monitoring-the-update)
5. [Part IV: Safety & Recovery](#part-iv-safety--recovery)
   - 5.1 [Rollback Mechanisms](#51-rollback-mechanisms)
   - 5.2 [Factory Reset](#52-factory-reset)
   - 5.3 [UART Recovery](#53-uart-recovery)
6. [Complete Walkthrough Example](#6-complete-walkthrough-example)
7. [Troubleshooting](#7-troubleshooting)

---

## 1. Executive Summary

The Yoto Player runs on an ESP32 and uses Espressif's standard **dual-bank OTA subsystem** (part of ESP-IDF). This means:

- **Two firmware slots** exist in flash: `ota_0` and `ota_1`
- One slot is **active** (currently running), the other is **inactive** (receives updates)
- The player downloads a new firmware binary over HTTPS, writes it to the inactive slot, verifies it, switches the boot flag, and reboots
- If the new firmware fails to boot, the **bootloader automatically rolls back** to the previous working slot

**Key findings from firmware string analysis:**

| Finding | Implication |
|---------|-------------|
| No certificate pinning | Any valid HTTPS cert from a trusted CA works |
| Hostname verification enabled | You must spoof the DNS *and* present a cert for `api.yotoplay.com` |
| `api.yotoplay.com/device-v2/version` | The version check endpoint |
| `firmwareDownloadUrl` in JSON response | Player downloads from this URL |
| `OTA is running in silent mode` | Updates can happen without UI notice |
| Card presence blocks OTA | Inserting a card prevents updates (safety feature) |
| Power check blocks OTA | Low battery prevents updates |

**High-level attack flow:**

```
┌─────────────┐     ┌─────────────────┐     ┌──────────────────┐
│ Yoto Player │────▶│ Your DNS server │────▶│ Your HTTPS API   │
│ (checks for │     │ (spoofs         │     │ (returns custom  │
│  updates)   │     │  api.yotoplay)  │     │  firmware URL)   │
└─────────────┘     └─────────────────┘     └──────────────────┘
                                                     │
                                                     ▼
                                             ┌───────────────┐
                                             │ Your CDN/host │
                                             │ (serves .bin) │
                                             └───────────────┘
```

---

## Part I: Native OTA Architecture

### 2.1 ESP-IDF Dual-Bank Foundation

The Yota firmware is built on ESP-IDF's **application-level OTA** API. The core functions found in the binary are:

```
esp_ota_begin          — Start writing to inactive OTA partition
esp_ota_write          — Write chunks of firmware data
esp_ota_end            — Finish writing, validate image
esp_ota_set_boot_partition — Mark new partition as boot target
esp_ota_get_boot_partition — Read which partition will boot next
esp_ota_erase_last_boot_app_partition — Erase previous firmware
```

The OTA data partition (`otadata`) stores a small structure that tells the bootloader which app partition to boot. It contains:

- `ota_seq` — sequence number (higher = newer)
- `ota_state` — state flags:
  - `ESP_OTA_IMG_VALID` (0x01) — image is good
  - `ESP_OTA_IMG_INVALID` (0x02) — image is bad
  - `ESP_OTA_IMG_ABORTED` (0x03) — update was aborted
  - `ESP_OTA_IMG_NEW` (0x00) — image not yet validated

When the player boots a new image for the first time, the firmware must call `esp_ota_mark_app_valid_cancel_rollback()`. If it doesn't (e.g., because it crashes), the bootloader sees the image as unvalidated and rolls back to the previous partition on next boot.

### 2.2 Flash Partition Layout

Based on ESP-IDF conventions and firmware strings, the 8MB flash is organized as:

```
Offset      Size        Name        Type        Description
─────────────────────────────────────────────────────────────
0x0000      0x1000      boot        bootloader  ESP32 bootloader
0x1000      0x1000      partition   partition   Partition table
0x2000      0x1E000     nvs         data        Non-volatile storage (WiFi creds, config)
0x20000     0x1000      otadata     data        OTA selection data
0x21000     0x1000      (reserved)  —           —
0x22000     0x3D0000    ota_0       app         Primary firmware (~3.9 MB)
0x3F2000    0x3D0000    ota_1       app         Secondary firmware (~3.9 MB)
0x7C2000    0x3E000     (spare)     —           Available for other use
```

Both `ota_0` and `ota_1` are the same size. When an OTA update occurs, the player writes to whichever partition is **not** currently running.

### 2.3 OTA Task & Gate System

The firmware contains a dedicated **OTA gate task**:

```
String: "ota_gate"
String: "ota_gate_task"
String: "Starting OTA gate"
```

This is a FreeRTOS task that runs independently of the main application. It operates like a state machine:

```
┌─────────────┐
│   IDLE      │◄─────────────────────────────┐
└──────┬──────┘                              │
       │ (timer or event triggers check)      │
       ▼                                      │
┌─────────────┐     ┌─────────────┐          │
│   CHECK     │────▶│   QUERY     │          │
│  VERSION    │     │   SERVER    │          │
└─────────────┘     └──────┬──────┘          │
                           │                  │
              ┌────────────┴────────────┐     │
              ▼                         ▼     │
        ┌─────────┐               ┌─────────┐ │
        │ Update  │               │ No      │ │
        │ Available│              │ Update  │─┘
        └────┬────┘               └─────────┘
             │
             ▼
        ┌─────────┐
        │  CHECK  │
        │ BLOCKERS│
        └────┬────┘
             │
    ┌────────┴────────┐
    ▼                 ▼
┌─────────┐     ┌─────────┐
│ Blocked │     │ Proceed │
│ (retry) │     │         │
└─────────┘     └────┬────┘
                     ▼
                ┌─────────┐
                │ DOWNLOAD│
                │  IMAGE  │
                └────┬────┘
                     ▼
                ┌─────────┐
                │ VALIDATE│
                │  IMAGE  │
                └────┬────┘
                     ▼
                ┌─────────┐
                │  SET    │
                │ BOOT    │
                │ PARTITION│
                └────┬────┘
                     ▼
                ┌─────────┐
                │ REBOOT  │
                └─────────┘
```

The task uses a **gate pattern** — it won't proceed past certain checkpoints unless conditions are met.

### 2.4 Version Check Flow

The version check is an HTTPS GET request:

```
GET https://api.yotoplay.com/device-v2/version
```

The firmware includes retry logic:

```
String: "Checking for OTA update: retry 1"
String: "Checking for OTA update: retry 2"
String: "Checking for OTA update: retry 3"
String: "Checking for OTA update: retry 4"
String: "Checking for OTA update: retry 5"
String: "OTA Query Failure. Status Code: %d"
```

The player likely sends headers or query parameters identifying itself:
- `fwVersion` or `firmwareVersion` — current running version
- `uid` or `deviceId` — unique device identifier
- Possibly `hardwareVersion` or `productCode`

The server responds with JSON. The firmware looks for:

```
String: "firmwareVersion"
String: "firmwareDownloadUrl"
```

A typical response structure (inferred):

```json
{
  "firmwareVersion": "4.2.1",
  "firmwareDownloadUrl": "https://cdn.yotoplay.com/firmware/4.2.1/yoto_mini.bin",
  "releaseNotes": "...",
  "mandatory": false,
  "size": 3987456,
  "checksum": "sha256:abc123..."
}
```

The firmware compares `firmwareVersion` against its current version. If the server version is newer (or different — exact comparison logic unknown), it proceeds to download.

### 2.5 Trigger Conditions

OTA can be triggered in multiple ways:

| Trigger | Evidence | Likely Behavior |
|---------|----------|-----------------|
| **Periodic timer** | `OTA timer triggered` | Checks every N hours (probably 24h) |
| **External event** | `External event triggered an OTA` | App-initiated via MQTT or API command |
| **Silent mode** | `OTA is running in silent mode (no UI)` | Download/install without user notification |
| **Startup check** | (implied by gate task) | May check shortly after boot |

The player likely checks:
1. On boot (after WiFi connects)
2. Periodically while idle (every 4-24 hours)
3. When receiving a specific MQTT message from Yoto's cloud

### 2.6 Blocking Conditions

Before downloading, the OTA gate checks several safety conditions:

```
String: "Cannot OTA because card is present"
String: "Yoto Player skipped OTA because a card is playing"
String: "Not enough power to OTA"
```

| Blocker | How to Trigger | How to Bypass |
|---------|---------------|---------------|
| Card present | Insert any card | Remove card |
| Card playing | Press play on inserted card | Stop playback or remove card |
| Low power | Battery < threshold | Connect USB power |

**Important**: These are *firmware-side* checks. If you patch the firmware to remove them, the player might OTA while playing audio, which could corrupt the SPIFFS filesystem or cause audio glitches. However, for testing, you can simply ensure the player is idle and unplugged from USB (if you want to block OTA) or remove the card (if you want to allow OTA).

### 2.7 Download & Validation

The download uses standard ESP-IDF HTTP client over TLS:

```
String: "https_ota"
String: "OTA: failed to create HTTP client"
```

**Download process:**

1. **HTTP client init** — Creates `esp_http_client` with the URL from `firmwareDownloadUrl`
2. **TLS handshake** — Validates server certificate against built-in CA store (no pinning)
3. **Streaming download** — Reads response in chunks (typically 4KB-16KB)
4. **Write to flash** — Each chunk is written to the inactive OTA partition via `esp_ota_write()`
5. **Progress tracking** — May report progress to UI or logs

**Validation after download:**

```
String: "OTA image has invalid magic byte"
String: "Security version mismatch"
```

The ESP32 app image format starts with a magic byte:
- `0xE9` — standard ESP32 image
- `0xEA` — ESP32-C3 image (if applicable)

The firmware checks this first byte. If it's wrong, the update aborts.

**Security version check** is an ESP-IDF anti-rollback feature. Each firmware image has a security version number in its header. The device has an eFuse field storing the minimum allowed security version. If the new image's security version is *lower* than the eFuse value, the update is rejected. This prevents downgrading to older, potentially vulnerable firmware.

**eFuse note**: On most ESP32 devices, the security version eFuse is write-only and can only be incremented. If Yoto has set this to a non-zero value, you cannot downgrade below that version. However, if you have a brand-new device or they haven't used this feature, the eFuse is at 0 and any version is accepted.

### 2.8 Boot & Rollback

After successful validation:

1. `esp_ota_set_boot_partition()` updates `otadata` to point to the new partition
2. `esp_restart()` reboots the device
3. Bootloader reads `otadata` and boots the new partition
4. New firmware boots with state `ESP_OTA_IMG_NEW`
5. Firmware must call `esp_ota_mark_app_valid_cancel_rollback()` within a timeout period (usually during normal operation)
6. If the firmware crashes before marking valid, or if it calls `esp_ota_mark_app_invalid_rollback_and_reboot()`, the bootloader reverts to the old partition on next boot

Strings found:

```
String: "DONE_BOOT_OTA"
String: "Configured OTA boot partition at offset"
String: "ESP_ERR_OTA_ROLLBACK_FAILED"
String: "ESP_ERR_OTA_ROLLBACK_INVALID_STATE"
```

This dual-bank rollback system is **your safety net**. Even if you flash completely corrupted firmware, the device will try it once, fail, and boot the old firmware on next power cycle.

---

## Part II: Creating Modified Firmware

### 3.1 Prerequisites

**Hardware:**
- Yoto Player (Mini or original)
- USB-UART adapter (3.3V logic levels)
- Dupont wires or pogo pins
- Optional: SOP8 clip for direct flash reading

**Software:**
- Python 3.8+
- `esptool.py` (`pip install esptool`)
- `xtensa-esp32-elf-objdump` (from ESP-IDF toolchain)
- Hex editor (ImHex, 010 Editor, or `xxd` + `dd`)
- ESP-IDF (for building replacement images, optional but recommended)
- `openssl` (for cert generation)

**Knowledge:**
- ESP32 boot process and image format
- Basic reverse engineering (finding strings, cross-referencing)
- TLS/HTTPS fundamentals
- DNS configuration

### 3.2 Extracting Current Firmware

You need a baseline firmware image to modify. Two methods:

#### Method A: UART Download (Software-Only)

Connect to the ESP32's UART0 (TX/RX/GND) and enter download mode:

```bash
# Connect GPIO0 to GND, then power on or reset
# This puts ESP32 in bootloader download mode

# Read flash contents (8MB = 0x800000 bytes)
esptool.py --port /dev/ttyUSB0 --baud 921600 read_flash 0x0 0x800000 yoto_backup.bin

# Verify
esptool.py --port /dev/ttyUSB0 verify_flash yoto_backup.bin
```

**Pros**: Non-destructive, no soldering  
**Cons**: Requires physical access, may need to open case

#### Method B: Direct Flash Reading (Hardware)

If the ESP32 has an external SPI flash chip (common on ESP32-WROVER modules with 8MB PSRAM), you can clip onto it directly:

```bash
# Using a flash programmer like CH341A or FT2232H
# Connect to SPI pins: CS, CLK, DI, DO, WP, HOLD, VCC, GND
flashrom -p ch341a_spi -r yoto_backup.bin
```

**Pros**: Works even if bootloader is locked  
**Cons**: Requires opening device, risk of damage

#### Verify Your Dump

```bash
# Check ESP32 image header
xxd -l 32 yoto_backup.bin

# Expected output (first byte should be 0xE9):
# 00000000: e9 07 02 20 ...
# Byte 0: Magic (0xE9)
# Byte 1: Segment count
# Byte 2: SPI mode
# Byte 3: SPI speed/size

# Check partition table
python3 -c "
import sys
data = open('yoto_backup.bin', 'rb').read()
# Partition table is typically at 0x1000 or 0x8000
# Look for magic bytes 0x50 0x41 0x52 0x54 ('PART')
for offset in [0x1000, 0x8000]:
    if data[offset:offset+4] == b'PART':
        print(f'Partition table at 0x{offset:x}')
"
```

### 3.3 Analyzing the Binary

You need to find the specific bytes to patch. The firmware contains:

**A. URL strings to redirect**

```bash
# Find all URLs
strings -n 20 yoto_backup.bin | grep -E '^https?://'

# Key targets:
# https://api.yotoplay.com/device-v2/version
# https://api.yotoplay.com/card/.../linkUrl
# https://api.yotoplay.com/...
# mqtts://data.iot.eu-west-2.amazonaws.com:443
```

**B. Function entry points**

```bash
# Disassemble to find function boundaries
xtensa-esp32-elf-objdump -d -b binary -m xtensa yoto_backup.bin > yoto_backup.asm

# Or use a tool that understands ESP32 image format
python3 -c "
import esptool
image = esptool.loader.ELFFirmwareImage('yoto_backup.bin')
for seg in image.segments:
    print(f'Segment: addr=0x{seg.addr:08x}, len={len(seg.data)}')
"
```

**C. Specific patch targets**

Common modifications:

| Target | Purpose | How to Find |
|--------|---------|-------------|
| `api.yotoplay.com` | Redirect API calls | Search for ASCII string |
| `data.iot.eu-west-2.amazonaws.com` | Redirect MQTT | Search for ASCII string |
| `Checking for OTA update` | Disable OTA checks | Search for string, find referencing function |
| `Cannot OTA because card is present` | Remove OTA blocker | Search for string, find check logic |
| Security version field | Bypass anti-rollback | Parse image header |
| `ota_0` / `ota_1` partition offsets | Adjust if resizing | Parse partition table |

**Example: Finding the version check URL**

```bash
# Find offset of URL string
python3 << 'EOF'
data = open('yoto_backup.bin', 'rb').read()
url = b'https://api.yotoplay.com/device-v2/version'
offset = data.find(url)
print(f"URL found at offset: 0x{offset:x}")

# Find cross-references (naive approach)
# Look for pointer values near the string
import struct
addr = 0x3F400000 + offset  # Approximate DROM address
for i in range(max(0, offset-0x1000), offset):
    val = struct.unpack('<I', data[i:i+4])[0]
    if val == addr or val == addr + 0x3F000000:
        print(f"Possible reference at offset 0x{i:x}: 0x{val:08x}")
EOF
```

### 3.4 Making Patches

There are three levels of patching, from simplest to most complex:

#### Level 1: String Replacement (Easiest)

Replace hardcoded URLs with your own. The constraints:

- **New string must be same length or shorter** (to avoid shifting other data)
- **Must null-terminate** if C string
- **Must be within same memory section** (DROM for read-only strings)

```python
#!/usr/bin/env python3
"""Patch Yoto firmware strings."""

import sys
import shutil

def patch_string(data, old, new):
    """Replace old string with new, padding with nulls."""
    if len(new) > len(old):
        raise ValueError(f"New string too long: {len(new)} > {len(old)}")
    
    offset = data.find(old.encode())
    if offset == -1:
        raise ValueError(f"String not found: {old}")
    
    # Pad new string with nulls to match old length
    padded = new.encode() + b'\x00' * (len(old) - len(new))
    
    data = bytearray(data)
    data[offset:offset+len(old)] = padded
    
    print(f"Patched 0x{offset:x}: {old!r} -> {new!r}")
    return bytes(data)

# Example usage
shutil.copy('yoto_backup.bin', 'yoto_patched.bin')
data = open('yoto_patched.bin', 'rb').read()

# Replace API endpoint (must be same or shorter!)
# Original: https://api.yotoplay.com/device-v2/version (42 chars)
# New:      https://yoto.local/device-v2/version    (38 chars)
data = patch_string(data,
    'https://api.yotoplay.com/device-v2/version',
    'https://yoto.local/device-v2/version')

# Replace MQTT broker (if same length allows)
# Original: mqtts://data.iot.eu-west-2.amazonaws.com:443 (44 chars)
# New:      mqtts://yoto-mqtt.local:443               (29 chars) - fits
data = patch_string(data,
    'mqtts://data.iot.eu-west-2.amazonaws.com:443',
    'mqtts://yoto-mqtt.local:443')

open('yoto_patched.bin', 'wb').write(data)
print("Patching complete.")
```

**Important**: If your replacement URL is shorter, pad with null bytes (`\x00`). C string functions stop at the first null, so trailing padding is ignored.

#### Level 2: Instruction Patching (Intermediate)

Modify code logic by patching Xtensa instructions. Common targets:

**A. Skip OTA blocker checks**

Find the string `Cannot OTA because card is present`, trace back to find the conditional branch, and patch it to always jump or never jump.

```bash
# Find string offset
strings -t x yoto_backup.bin | grep "Cannot OTA"
# Let's say it's at 0x3F42A800

# Disassemble around references
cat yoto_backup.asm | grep -A5 -B5 "3f42a800"
# Or use a proper RE tool like Ghidra/IDA
```

In Xtensa assembly, conditional branches look like:
```asm
beqz    a2, label      # Branch if equal zero
bnez    a2, label      # Branch if not equal zero
bgez    a2, label      # Branch if greater/equal zero
```

To force a branch to always be taken, you can patch `beqz` to `j` (unconditional jump) or replace the comparison with `movi a2, 0` before the branch.

**Example**: Replace a conditional branch with NOPs:
```python
# Xtensa NOP is 0x002D0F (3 bytes)
# Find the branch instruction bytes and replace with NOPs
# This requires knowing the exact encoding
```

**B. Disable signature validation**

If you want the player to accept any card URL without server validation, find where it checks `isPhysicalCard` or where it calls the signature verification function, and patch to always return success.

#### Level 3: Full Rebuild (Advanced)

If you need major changes (adding features, changing partition layout), rebuild from source:

1. **Set up ESP-IDF v4.x or v5.x** (match Yoto's version — check strings for `ESP-IDF` version)
2. **Create a new project** with the same partition table
3. **Port or replace Yoto's application code** (or write minimal replacement)
4. **Build and flash**

This is essentially creating a custom firmware. The OTA system will still work if you use ESP-IDF's `app_update` component.

### 3.5 Building a Valid ESP32 App Image

If you're patching an existing image (not rebuilding from source), you don't need to rebuild — just ensure the patched image remains valid.

**ESP32 app image structure:**

```
Offset  Size  Description
─────────────────────────
0x00    1     Magic byte (0xE9)
0x01    1     Segment count
0x02    1     SPI mode (0x00=QIO, 0x01=QOUT, 0x02=DIO, 0x03=DOUT)
0x03    1     SPI speed + flash size
0x04    4     Entry point address
0x08    4     WP pin state
0x0C    4     Total segments
0x10    4     Flash chip driver
0x14    4     Padding
0x18    32    SHA-256 hash (optional, if header byte indicates)
0x38    ...   Segments follow...
```

**Critical rule**: If you only patch data sections (strings, constants), the code segments are unchanged and the image remains valid. If you patch code, you may need to:

1. Recalculate any checksums
2. Ensure branch targets are still valid
3. Update the SHA-256 hash if present

**Validation script:**

```python
#!/usr/bin/env python3
"""Validate patched ESP32 firmware image."""

import struct
import hashlib

def validate_esp32_image(path):
    with open(path, 'rb') as f:
        data = f.read()
    
    # Check magic
    if data[0] != 0xE9:
        print(f"ERROR: Invalid magic byte: 0x{data[0]:02x} (expected 0xE9)")
        return False
    
    seg_count = data[1]
    print(f"Segments: {seg_count}")
    
    spi_mode = data[2]
    spi_speed_size = data[3]
    print(f"SPI mode: 0x{spi_mode:02x}")
    print(f"SPI speed/size: 0x{spi_speed_size:02x}")
    
    entry_point = struct.unpack('<I', data[4:8])[0]
    print(f"Entry point: 0x{entry_point:08x}")
    
    # Check SHA-256 presence (bit 4 of byte 1 in some versions, or check hash)
    # ESP-IDF images may have SHA-256 at offset 0x18
    sha_offset = 0x18
    embedded_hash = data[sha_offset:sha_offset+32]
    
    # Calculate hash of image (excluding hash field)
    hash_data = data[:sha_offset] + b'\x00' * 32 + data[sha_offset+32:]
    calculated_hash = hashlib.sha256(hash_data).digest()
    
    if embedded_hash == b'\x00' * 32:
        print("No embedded SHA-256 hash")
    elif embedded_hash == calculated_hash:
        print("SHA-256 hash: VALID")
    else:
        print("SHA-256 hash: MISMATCH (may still boot if not enforced)")
    
    # Parse segments
    offset = 0x18 + 32  # After header and hash
    for i in range(seg_count):
        if offset + 8 > len(data):
            print(f"ERROR: Truncated segment {i}")
            return False
        
        seg_addr = struct.unpack('<I', data[offset:offset+4])[0]
        seg_size = struct.unpack('<I', data[offset+4:offset+8])[0]
        print(f"  Segment {i}: addr=0x{seg_addr:08x}, size={seg_size}")
        
        offset += 8 + seg_size
        # Align to 4 bytes
        offset = (offset + 3) & ~3
    
    print(f"Total image size: {len(data)} bytes")
    print("Validation complete.")
    return True

validate_esp32_image('yoto_patched.bin')
```

### 3.6 Testing the Image Locally

Before deploying via OTA, test the patched firmware via UART:

```bash
# Flash to OTA partition (choose the INACTIVE one)
# First, check which partition is currently active
esptool.py --port /dev/ttyUSB0 read_flash 0x20000 0x100 ota_check.bin
python3 -c "
import struct
data = open('ota_check.bin', 'rb').read()
# Check if this looks like valid firmware
print('First bytes:', ' '.join(f'{b:02x}' for b in data[:16]))
"

# If ota_0 is active, flash to ota_1 (0x3F2000)
# If ota_1 is active, flash to ota_0 (0x22000)

# Flash patched firmware to inactive partition
esptool.py --port /dev/ttyUSB0 --baud 921600 write_flash 0x3F2000 yoto_patched.bin

# Set boot partition to ota_1
# (This requires a small tool or manual otadata manipulation)
# Alternatively, use ESP-IDF's ota_tool or write a Python script:

python3 << 'EOF'
import struct

# OTA data format:
# Offset 0x00: seq (uint32) - sequence number
# Offset 0x04: crc (uint32) - CRC32 of seq
# Offset 0x08: state (uint32) - OTA image state
# Offset 0x0C: reserved

# To boot ota_1, set seq for ota_1 higher than ota_0
# ota_0 typically has seq=1, ota_1 has seq=0 (inactive)

# Read current otadata
with open('yoto_backup.bin', 'rb') as f:
    data = bytearray(f.read())

otadata_offset = 0x20000  # Adjust based on your partition table

# Current values
seq0 = struct.unpack('<I', data[otadata_offset:otadata_offset+4])[0]
seq1 = struct.unpack('<I', data[otadata_offset+0x1000:otadata_offset+0x1004])[0]
print(f"Current: ota_0 seq={seq0}, ota_1 seq={seq1}")

# Set ota_1 to have higher seq
new_seq1 = seq0 + 1
data[otadata_offset+0x1000:otadata_offset+0x1004] = struct.pack('<I', new_seq1)

# Calculate CRC32 (simplified - ESP-IDF uses a specific polynomial)
import binascii
crc = binascii.crc32(struct.pack('<I', new_seq1)) & 0xFFFFFFFF
data[otadata_offset+0x1004:otadata_offset+0x1008] = struct.pack('<I', crc)

# Set state to NEW (0x00)
data[otadata_offset+0x1008:otadata_offset+0x100C] = struct.pack('<I', 0)

# Write back
with open('yoto_patched_full.bin', 'wb') as f:
    f.write(data)

print(f"Set ota_1 seq={new_seq1}, crc=0x{crc:08x}")
print("Write yoto_patched_full.bin to flash at offset 0x0")
EOF

# Flash the full image with modified otadata
esptool.py --port /dev/ttyUSB0 --baud 921600 write_flash 0x0 yoto_patched_full.bin
```

**After flashing**, reset the device. It should boot the patched firmware. If it crashes within ~30 seconds, the bootloader will roll back to the original firmware on next boot.

---

## Part III: Deploying via OTA

### 4.1 DNS Hijack Strategies

The player resolves `api.yotoplay.com` via the DNS server it received from DHCP (your router). To hijack:

#### Strategy A: Router-Level DNS (Easiest)

If you control the router:

1. Add a static DNS entry: `api.yotoplay.com` → your server's IP
2. All devices on the network will resolve to your server
3. The Yoto player will connect to your server instead of Yoto's

**Example (OpenWRT):**
```bash
uci add_list dhcp.@dnsmasq[0].address='/api.yotoplay.com/192.168.1.100'
uci commit dhcp
/etc/init.d/dnsmasq restart
```

#### Strategy B: Local DNS Server (Flexible)

Run a local DNS resolver that selectively spoofs:

```python
#!/usr/bin/env python3
"""Minimal DNS server that spoofs api.yotoplay.com."""

from dnslib import DNSRecord, DNSHeader, RR, A
from socketserver import UDPServer, BaseRequestHandler

SPOOFED = {
    b'api.yotoplay.com.': '192.168.1.100',
    b'data.iot.eu-west-2.amazonaws.com.': '192.168.1.100',
}

class DNSHandler(BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        request = DNSRecord.parse(data)
        reply = DNSRecord(DNSHeader(id=request.header.id, qr=1, aa=1, ra=1))
        
        qname = request.q.qname
        qtype = request.q.qtype
        
        if qname in SPOOFED and qtype == 1:  # A record
            ip = SPOOFED[qname]
            reply.add_answer(RR(qname, qtype, rdata=A(ip)))
            print(f"SPOOF: {qname} -> {ip}")
        else:
            # Forward to upstream
            import socket
            upstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            upstream.sendto(data, ('8.8.8.8', 53))
            upstream.settimeout(5)
            reply_data, _ = upstream.recvfrom(512)
            upstream.close()
            sock.sendto(reply_data, self.client_address)
            return
        
        sock.sendto(reply.pack(), self.client_address)

server = UDPServer(('0.0.0.0', 53), DNSHandler)
print("DNS server on port 53")
server.serve_forever()
```

**Requirements**: Run as root (port 53), or use `authbind`/`setcap`.

#### Strategy C: Hosts File (If You Control DHCP)

Some routers let you push custom DNS servers via DHCP. Set the player's DNS to your spoofing server.

### 4.2 Emulating the Version API

Your server needs to handle:

```
GET https://api.yotoplay.com/device-v2/version
```

And return a JSON response with a `firmwareDownloadUrl` pointing to your `.bin`.

**Minimal Flask example:**

```python
#!/usr/bin/env python3
"""Fake Yoto API server for OTA hijacking."""

from flask import Flask, jsonify, request
import os

app = Flask(__name__)

FIRMWARE_VERSION = "99.99.99"  # Must be "newer" than current
FIRMWARE_FILE = "yoto_patched.bin"
FIRMWARE_SIZE = os.path.getsize(FIRMWARE_FILE)

@app.route('/device-v2/version', methods=['GET'])
def version_check():
    # The player may send query params or headers
    print(f"Version check from: {request.headers.get('User-Agent', 'unknown')}")
    print(f"Query params: {request.args}")
    
    return jsonify({
        "firmwareVersion": FIRMWARE_VERSION,
        "firmwareDownloadUrl": "https://api.yotoplay.com/firmware/custom.bin",
        "releaseNotes": "Custom firmware update",
        "mandatory": True,
        "size": FIRMWARE_SIZE,
        "checksum": None  # Or compute SHA-256
    })

@app.route('/firmware/custom.bin', methods=['GET'])
def download_firmware():
    return send_file(FIRMWARE_FILE, mimetype='application/octet-stream')

# Also handle card API if you want to proxy/modify that
@app.route('/card/<card_id>/linkUrl', methods=['GET'])
def card_link(card_id):
    uid = request.args.get('uid', '')
    original_url = request.args.get('originalUrl', '')
    
    print(f"Card link request: {card_id}, uid={uid}, url={original_url}")
    
    # Return your own signed URL, or proxy to real API
    return jsonify({
        "url": f"https://yoto.cards/{card_id}",
        "signature": "custom_sig",
        "isPhysicalCard": True
    })

if __name__ == '__main__':
    # Run with TLS (required for HTTPS)
    # Generate self-signed cert for api.yotoplay.com:
    # openssl req -x509 -newkey rsa:2048 -keyout key.pem -out cert.pem -days 365 \
    #   -subj "/CN=api.yotoplay.com" -nodes
    app.run(host='0.0.0.0', port=443, ssl_context=('cert.pem', 'key.pem'))
```

**Critical**: The certificate must be valid for `api.yotoplay.com`. Since the firmware does standard CA validation, you need the player to trust your cert. Options:

1. **Use a real cert** from Let's Encrypt for a domain you control, then DNS-spoof to point `api.yotoplay.com` to your server. This won't work because the cert won't match the domain.

2. **Add your CA to the player's trust store** — impossible without already having modified firmware.

3. **Bypass TLS entirely** — patch the firmware to use `http://` instead of `https://` (simple string replacement if you have UART access first).

4. **Use a compromised CA** — not practical.

**Most practical path**: First UART flash a minimally patched firmware that changes `https://` to `http://` (or adds your CA cert). Then all subsequent updates can use the OTA flow without TLS issues.

### 4.3 Hosting the Firmware Binary

Any HTTPS server works. Requirements:

- Supports range requests (for resume) — optional but nice
- Correct `Content-Length` header
- Stable connection (the ESP32 HTTP client may not handle chunked encoding well)

**Nginx example:**

```nginx
server {
    listen 443 ssl;
    server_name api.yotoplay.com;
    
    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;
    
    location /firmware/ {
        alias /var/www/firmware/;
        add_header Content-Type application/octet-stream;
    }
    
    location /device-v2/version {
        add_header Content-Type application/json;
        return 200 '{"firmwareVersion":"99.99.99","firmwareDownloadUrl":"https://api.yotoplay.com/firmware/custom.bin"}';
    }
}
```

### 4.4 Triggering the Update

Once DNS is spoofed and your server is running:

1. **Ensure player is idle** — no card inserted, not playing
2. **Wait for periodic check** — the player checks every few hours  
   OR force a check by power-cycling the player (it may check on boot)
3. **Monitor your server logs** — you should see:
   - `GET /device-v2/version`
   - `GET /firmware/custom.bin`
4. **Player downloads the firmware** — this may take 1-5 minutes over WiFi
5. **Player reboots automatically** — after download and validation
6. **New firmware boots** — if valid, it runs; if not, it rolls back

**Accelerating the check**: If you can send MQTT messages to the player (via the real or fake broker), there may be a command to force an immediate OTA check. Look for topics like:
- `devices/{deviceId}/commands`
- `yoto/{deviceId}/ota`

### 4.5 Monitoring the Update

The player may log OTA progress to UART. Connect your USB-UART adapter and watch:

```bash
picocom -b 115200 /dev/ttyUSB0
```

Expected log output during OTA:

```
Checking for OTA update: retry 1
OTA query response: 200
Firmware version 99.99.99 available
Downloading from https://api.yotoplay.com/firmware/custom.bin
OTA: writing to partition ota_1
OTA: 10% complete
OTA: 20% complete
...
OTA: 100% complete
OTA: image validated
Setting boot partition to ota_1
Restarting in 3 seconds...
```

If something goes wrong:
```
OTA Query Failure. Status Code: 404
OTA: failed to create HTTP client
OTA image has invalid magic byte
Not enough power to OTA
```

---

## Part IV: Safety & Recovery

### 5.1 Rollback Mechanisms

The ESP32 bootloader has **automatic rollback**:

1. After OTA, the new partition is marked `ESP_OTA_IMG_NEW`
2. The firmware must call `esp_ota_mark_app_valid_cancel_rollback()` during normal operation
3. If the firmware crashes or reboots before this call, the bootloader marks it `ESP_OTA_IMG_INVALID`
4. On next boot, the bootloader skips invalid partitions and boots the previous one

**You can force rollback** by:
- Power-cycling the device within 30 seconds of boot (before validation)
- Using `esptool.py` to directly modify `otadata`

**Manual rollback via UART:**

```bash
# Read otadata
esptool.py --port /dev/ttyUSB0 read_flash 0x20000 0x2000 otadata_backup.bin

# Parse and swap (Python script)
python3 << 'EOF'
import struct

data = bytearray(open('otadata_backup.bin', 'rb').read())

# OTA data has two copies (A and B) for redundancy
# Each is 0x1000 bytes
# Within each, the first 28 bytes are the OTA select structure

for slot in [0, 1]:
    offset = slot * 0x1000
    seq = struct.unpack('<I', data[offset:offset+4])[0]
    crc = struct.unpack('<I', data[offset+4:offset+8])[0]
    state = struct.unpack('<I', data[offset+8:offset+12])[0]
    print(f"Slot {slot}: seq={seq}, crc=0x{crc:08x}, state={state}")

# To force boot from ota_0, set its seq higher than ota_1
# Or set ota_1 state to INVALID (0x02)
# data[0x1008:0x100C] = struct.pack('<I', 0x02)

open('otadata_fixed.bin', 'wb').write(data)
EOF

# Write back
esptool.py --port /dev/ttyUSB0 write_flash 0x20000 otadata_fixed.bin
```

### 5.2 Factory Reset

The player likely has a factory reset mechanism:

- **Button combination**: Hold power + both buttons for 10 seconds (common pattern)
- **NVS erase**: Clears WiFi credentials and device pairing
- **Full flash erase**: Complete wipe (requires UART)

```bash
# Erase NVS partition (keeps firmware, resets config)
esptool.py --port /dev/ttyUSB0 erase_region 0x2000 0x1E000

# Full erase (requires reflash of everything)
esptool.py --port /dev/ttyUSB0 erase_flash
```

### 5.3 UART Recovery

If OTA bricks the device and rollback fails:

1. **Open the case** — Yoto Mini has screws under rubber feet
2. **Locate test points** — Look for TX, RX, GND, EN, GPIO0 pads
3. **Connect UART adapter** — TX→RX, RX→TX, GND→GND
4. **Enter download mode** — Hold GPIO0 low, toggle EN (or power on)
5. **Reflash original firmware**:
   ```bash
   esptool.py --port /dev/ttyUSB0 write_flash 0x0 yoto_backup.bin
   ```

**Preventing bricks:**
- Always keep a full backup before modifying
- Test patched firmware via UART before deploying via OTA
- Ensure your patched image boots and validates successfully
- Never flash to both OTA partitions simultaneously

---

## 6. Complete Walkthrough Example

Here's a complete example of modifying the firmware to change the API endpoint and deploying via OTA:

### Step 1: Backup Original Firmware

```bash
# Connect UART, enter download mode
esptool.py --port /dev/ttyUSB0 read_flash 0x0 0x800000 yoto_original.bin
```

### Step 2: Find and Patch Strings

```python
#!/usr/bin/env python3
import shutil

def patch(data, old, new):
    offset = data.find(old.encode())
    if offset == -1:
        raise ValueError(f"Not found: {old}")
    padded = new.encode() + b'\x00' * (len(old) - len(new))
    data = bytearray(data)
    data[offset:offset+len(old)] = padded
    return bytes(data)

shutil.copy('yoto_original.bin', 'yoto_custom.bin')
data = open('yoto_custom.bin', 'rb').read()

# Change API endpoint to our local server
# Must be same length or shorter!
data = patch(data,
    'https://api.yotoplay.com/device-v2/version',
    'http://192.168.1.100:8080/version      ')  # Pad to same length

# Change card link endpoint
data = patch(data,
    'https://api.yotoplay.com/card/',
    'http://192.168.1.100:8080/card/')  # Same length: 32 chars

open('yoto_custom.bin', 'wb').write(data)
print("Patched successfully")
```

### Step 3: Test via UART

```bash
# Determine active partition (assume ota_0 is active)
# Flash to ota_1 (0x3F2000)
esptool.py --port /dev/ttyUSB0 write_flash 0x3F2000 yoto_custom.bin

# Set ota_1 as boot target (modify otadata)
python3 << 'EOF'
import struct

# Read otadata from original backup
data = bytearray(open('yoto_original.bin', 'rb').read()[0x20000:0x22000])

# Set ota_1 seq = 2 (higher than ota_0's 1)
data[0x1000:0x1004] = struct.pack('<I', 2)

# Simple CRC32
import binascii
crc = binascii.crc32(struct.pack('<I', 2)) & 0xFFFFFFFF
data[0x1004:0x1008] = struct.pack('<I', crc)

open('otadata_new.bin', 'wb').write(data)
EOF

esptool.py --port /dev/ttyUSB0 write_flash 0x20000 otadata_new.bin

# Reset and watch UART output
# If it boots and works for 30+ seconds, the patch is good
```

### Step 4: Prepare OTA Server

```python
#!/usr/bin/env python3
from flask import Flask, send_file, jsonify

app = Flask(__name__)

@app.route('/version')
def version():
    return jsonify({
        "firmwareVersion": "99.99.99",
        "firmwareDownloadUrl": "http://192.168.1.100:8080/firmware.bin"
    })

@app.route('/firmware.bin')
def firmware():
    return send_file('yoto_custom.bin')

@app.route('/card/<id>/linkUrl')
def card(id):
    return jsonify({
        "url": f"http://192.168.1.100:8080/content/{id}",
        "signature": "custom",
        "isPhysicalCard": True
    })

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)
```

### Step 5: Deploy via DNS Hijack

```bash
# On your router or local DNS server:
# api.yotoplay.com -> 192.168.1.100
# (Since we changed to HTTP, no TLS cert needed!)

# Or use iptables to redirect at network level:
sudo iptables -t nat -A PREROUTING -p tcp --dport 80 -d api.yotoplay.com -j DNAT --to-destination 192.168.1.100:8080
```

### Step 6: Trigger Update

1. Power-cycle the Yoto player
2. It connects to WiFi, checks for updates
3. DNS resolves `api.yotoplay.com` to your server
4. Your server returns version `99.99.99`
5. Player downloads `yoto_custom.bin` from your URL
6. Player flashes to inactive partition, reboots
7. New firmware boots, calls your HTTP endpoints

### Step 7: Verify

```bash
# Watch server logs — should see requests
# Check player functionality — cards, playback, etc.
# If broken, power-cycle twice quickly to trigger rollback
```

---

## 7. Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `OTA Query Failure. Status Code: 4xx/5xx` | API response malformed | Check JSON structure matches expected format |
| `OTA: failed to create HTTP client` | TLS cert invalid | Use HTTP instead of HTTPS, or fix cert |
| `OTA image has invalid magic byte` | Wrong file flashed | Ensure you're flashing an ESP32 app image, not full flash dump |
| `Security version mismatch` | Anti-rollback eFuse | Increment security version in image header, or bypass check |
| `Cannot OTA because card is present` | Safety blocker | Remove card from player |
| `Not enough power to OTA` | Battery low | Connect USB power |
| Player loops rebooting | Corrupted firmware | Rollback: power-cycle 3 times quickly, or reflash via UART |
| Player won't boot at all | Both partitions corrupt | Reflash full backup via UART |
| DNS not spoofing | Caching | Clear DNS cache, use different DNS server, or use iptables REDIRECT |
| Download stalls | Slow/unstable WiFi | Move player closer to router, use smaller firmware image |
| `ESP_ERR_OTA_ROLLBACK_FAILED` | Rollback state corrupt | Reflash otadata partition via UART |

---

## Appendices

### A. ESP32 OTA Image Header Format

```c
typedef struct {
    uint8_t  magic;           // 0xE9
    uint8_t  segment_count;   // Number of segments
    uint8_t  spi_mode;        // 0=QIO, 1=QOUT, 2=DIO, 3=DOUT
    uint8_t  spi_speed_size;  // Upper nibble=speed, lower=size
    uint32_t entry_addr;      // CPU entry point
    uint8_t  wp_pin;          // Write protect pin
    uint8_t  spi_pin_drv;     // SPI pin drive settings
    uint8_t  reserved[4];     // Reserved
    uint8_t  hash_appended;   // 1 if SHA-256 follows
} esp_image_header_t;
```

### B. ESP-IDF OTA Select Structure

```c
typedef struct {
    uint32_t ota_seq;         // Sequence number (higher = newer)
    uint32_t crc;             // CRC32 of ota_seq
    uint8_t  ota_state;       // Image state
    uint8_t  reserved[3];     // Padding
} esp_ota_select_entry_t;
```

### C. Useful Tools

| Tool | Purpose |
|------|---------|
| `esptool.py` | Flash read/write/erase |
| `xtensa-esp32-elf-objdump` | Disassembly |
| `xtensa-esp32-elf-readelf` | ELF analysis |
| `ImHex` | Visual hex editor with patterns |
| `Ghidra` | Full reverse engineering |
| `ida-pro` | Professional RE (paid) |
| `binwalk` | Firmware extraction |
| `flashrom` | Direct SPI flash reading |

### D. Reference Documents

- [Espressif OTA API Guide](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/system/ota.html)
- [ESP32 Bootloader](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/startup.html)
- [ESP32 Image Format](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/system/app_image_format.html)
- [FIRMWARE_MODIFICATION_GUIDE.md](FIRMWARE_MODIFICATION_GUIDE.md) — UART-based modification guide
- [SELF_HOSTED_YOTO_CLOUD.md](SELF_HOSTED_YOTO_CLOUD.md) — Full cloud emulation design

---

*Document version: 1.0*  
*Based on firmware analysis of Yoto Mini v2 firmware dump (8MB)*  
*OTA strings and behavior inferred from static analysis — dynamic testing may reveal additional details*
