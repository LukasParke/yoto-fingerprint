# Player Architecture

> Analysis of Yoto Player hardware and software architecture based on firmware dump, teardown guides, and community research.

## Table of Contents

1. [Hardware Overview](#1-hardware-overview)
2. [Main Processor](#2-main-processor)
3. [NFC Subsystem](#3-nfc-subsystem)
4. [Audio Subsystem](#4-audio-subsystem)
5. [Connectivity](#5-connectivity)
6. [Firmware Architecture](#6-firmware-architecture)
7. [Boot Process](#7-boot-process)
8. [Content Management](#8-content-management)
9. [MQTT Command System](#9-mqtt-command-system)
10. [Key Findings](#10-key-findings)

---

## 1. Hardware Overview

The Yoto Player (and Yoto Mini) is an ESP32-based smart audio player with NFC card detection.

### Known Variants

| Variant | Processor | NFC Chip | Form Factor |
|---------|-----------|----------|-------------|
| Yoto Player (v1) | ESP32-WROVER | PN532 | Large speaker |
| Yoto Mini (v2) | ESP32 | CR95HF | Small portable |
| Yoto Player (v3) | Unknown | Unknown | Current model |

### Teardown Sources

- Adafruit Learning Guide: "Hacking Yoto Music Players"
- Community teardowns on Reddit/r/yoto and GitHub

---

## 2. Main Processor

### ESP32 Specifications

| Property | Value |
|----------|-------|
| **Chip** | ESP32 (Xtensa LX6 dual-core) |
| **Flash** | 8 MB (QSPI) |
| **RAM** | 520 KB SRAM + external PSRAM |
| **CPU** | 2× Xtensa LX6 @ 160/240 MHz |
| **WiFi** | 802.11 b/g/n |
| **Bluetooth** | BLE 4.2 + Classic |

### Flash Layout

```
0x000000 - 0x000FFF: Bootloader secondary stage
0x001000 - 0x007FFF: Bootloader primary
0x008000 - 0x008FFF: Partition table
0x009000 - 0x03FFFF: NVS (Non-Volatile Storage)
0x040000 - 0x3EFFFF: Application OTA_0 (~3.5 MB)
0x3F0000 - 0x3F7FFF: Factory data / config
0x3F8000 - 0x3FFFFF: PHY init data
```

---

## 3. NFC Subsystem

### NFC Controller: CR95HF

| Property | Value |
|----------|-------|
| **Manufacturer** | STMicroelectronics |
| **Model** | CR95HF-VMD5T |
| **Frequency** | 13.56 MHz |
| **Protocols** | ISO/IEC 14443 Type A/B, ISO/IEC 18092 (NFCIP-1), MIFARE |
| **Interface** | SPI or UART (likely SPI on ESP32) |
| **FIFO** | 28 bytes |

### Initialization Sequence

```c
// Pseudocode from firmware strings
void nfc_init() {
    ESP_LOGI("NFC", "Initialising CR95HF NFC chip...");
    
    // 1. Configure SPI interface (SCK, MISO, MOSI, CS)
    // 2. Send CR95HF power-on sequence
    // 3. Send Protocol Select command (0x02)
    // 4. Configure for ISO/IEC 14443 Type A
    // 5. Enable RF field
    // 6. Start polling loop
}
```

### Card Detection Loop

```c
void nfc_poll() {
    while (1) {
        // Send CR95HF "SendRecv" command
        // Check for card presence
        if (card_detected()) {
            // Read UID (7 bytes for MIFARE Ultralight)
            // Read NDEF message
            // Extract URI record
            // Process card
        }
        vTaskDelay(poll_interval);
    }
}
```

### Supported Tag Types

| Tag Type | Support | Evidence |
|----------|---------|----------|
| MIFARE Ultralight | **Yes** | Card dumps match Ultralight EV1 |
| MIFARE Ultralight EV1 | **Yes** | 7-byte UID, 48-byte user memory |
| NTAG213/215/216 | Likely | Same protocol family |
| MIFARE Classic | Unknown | Not tested |
| MIFARE DESFire | Unknown | Not tested |

---

## 4. Audio Subsystem

### DAC/Amplifier

The Yoto Player uses an I2S DAC connected to the ESP32 for audio output.

### Supported Formats

Based on firmware strings:
- MP3
- AAC
- WAV
- FLAC (possible)

### Content Integrity

```
"W (%lu) %s: SHA256 incorrect %s vs %s"
```

Downloaded content is validated against SHA256 hashes embedded in the `#sha256=` suffix of download URLs.

---

## 5. Connectivity

### WiFi

- 802.11 b/g/n
- WPA2-PSK authentication
- Connected to home network for internet access

### MQTT (Primary Control Channel)

| Property | Value |
|----------|-------|
| **Broker** | `aqrphjqbp3u2z-ats.iot.eu-west-2.amazonaws.com` |
| **Port** | 443 (WebSocket over TLS) |
| **Protocol** | MQTT over WebSocket |
| **TLS** | Yes (mbedtls) |
| **Auth** | X.509 client certificate |

### AWS IoT Integration

- Device certificates embedded in firmware
- Certificate stored at offset `0x00b054` in flash dump
- Private key format: `"-----BEGIN RSA PRIVATE KEY-----"`
- Device authorizer: `PublicJWTAuthorizer`

---

## 6. Firmware Architecture

### Build System

The firmware is built using ESP-IDF (Espressif IoT Development Framework):
- FreeRTOS operating system
- mbedtls for TLS/SSL
- ESP-IDF components for WiFi, flash, GPIO

### Key Components

| Component | Evidence | Purpose |
|-----------|----------|---------|
| NFC driver | `"CR95HF"`, `"nfc_get_card_id"` | Card detection and reading |
| Audio decoder | `"decoder"`, `"codec"` references | Audio playback |
| HTTP client | `"http"`, `"api.yotoplay.com"` | API communication |
| MQTT client | `"mqtt"`, AWS IoT broker | Real-time commands |
| Content cache | `"temp_media_url"`, `"SD validated"` | Local content storage |
| JSON parser | `"cardId"`, `"chapterKey"` | API response parsing |
| Image decoder | `"invalid signature"` (PNG/GIF) | Cover art display |

### Memory Map

```
IRAM (Instruction RAM): 0x4008_0000 - 0x400A_0000
    - Interrupt handlers
    - Time-critical code
    - Bootloader entry: 0x4008_05d8, 0x4008_13a8

DRAM (Data RAM): 0x3FFB_0000 - 0x3FFF_0000
    - Stack, heap
    - Global variables
    - FreeRTOS tasks

External Flash: 0x3F40_0000 (mapped)
    - Application code
    - Read-only data
    - String literals
```

---

## 7. Boot Process

### ESP32 Boot Sequence

```
1. ROM bootloader (mask ROM, unchangeable)
   ↓
2. Checks GPIO0 state for download mode
   ↓
3. Loads secondary bootloader from offset 0x1000
   ↓
4. Secondary bootloader reads partition table
   ↓
5. Loads application from OTA_0 partition (0x40000)
   ↓
6. Application starts at entry point 0x400813a8
   ↓
7. FreeRTOS scheduler starts
   ↓
8. Tasks initialized:
      - WiFi connection task
      - MQTT client task
      - NFC polling task
      - Audio playback task
      - Content sync task
```

### Firmware Update (OTA)

The ESP32 supports Over-The-Air (OTA) updates:
- Two application partitions: OTA_0 and OTA_1
- Download new firmware via HTTPS
- Verify signature (ESP32 secure boot)
- Swap active partition on reboot

---

## 8. Content Management

### Content Lifecycle

```
1. User inserts card
   ↓
2. Player reads card ID from NFC
   ↓
3. Player checks local cache for card ID
   ↓
4a. If cached: Start playback from local storage
   ↓
4b. If not cached:
      - Call GET /card/{cardId}/linkUrl?uid={uid}&originalUrl={url}
      - Server validates signature
      - Server returns content metadata
      - Player downloads tracks via presigned S3 URLs
      - Content validated with SHA256
      - Content cached to SD card/internal flash
      - Playback begins
```

### Storage Hierarchy

| Storage | Size | Use |
|---------|------|-----|
| Internal flash | 8 MB | Firmware, config, small files |
| SD card | Up to 32 GB | Content cache, audio files |
| NVS | ~220 KB | WiFi credentials, device ID, settings |

### Content Cache Format

Based on firmware strings:
```
/system/temp_media_url     — Temporary media URL storage
/system/temp_resolve       — Temporary resolve cache
/content/{cardId}/         — Per-card content directory
/content/{cardId}/tracks/  — Audio track files
/content/{cardId}/cover/   — Cover art
```

---

## 9. MQTT Command System

### MQTT Topic Structure

```
device-v2/{deviceId}/command/{command}
```

### Known Commands

| Command | Topic | Description |
|---------|-------|-------------|
| `card-play` | `device-v2/{id}/command/card-play` | Start playback |
| `card-link` | `device-v2/{id}/command/card-link` | Link card to account |
| `card-pause` | `device-v2/{id}/command/card-pause` | Pause playback |
| `card-stop` | `device-v2/{id}/command/card-stop` | Stop playback |
| `volume` | `device-v2/{id}/command/volume` | Set volume |
| `activity-start` | `device/{id}/command/activity-start` | Legacy v1 command |

### Command Payload Format

```json
{
  "cardId": "abc123",
  "deviceId": "device-uuid",
  "chapterKey": "chapter-uuid",
  "trackKey": "track-uuid",
  "volume": 50
}
```

### Device-to-Cloud Topics

```
device-v2/{deviceId}/status       — Device status updates
device-v2/{deviceId}/telemetry    — Playback telemetry
device-v2/{deviceId}/log          — Device logs
```

---

## 10. Key Findings

### Security Model

| Layer | Mechanism | Location |
|-------|-----------|----------|
| NFC card | Signature validation | Server-side only |
| Content download | Presigned S3 URLs | Server-generated |
| Device auth | X.509 certificates | Firmware-embedded |
| User auth | OAuth2 / Auth0 | Cloud service |
| MQTT | TLS + client certs | AWS IoT |

### No Local Anti-Cloning

The player firmware contains no anti-cloning measures:
- No UID whitelist
- No local signature validation
- No hardware security module (HSM)
- Card validation is entirely server-side

### Offline Capability

Once content is cached, the player works offline:
- Card ID is the cache key
- No server validation needed for cached content
- New content requires internet connection

### Firmware Dump Integrity

The 8MB firmware dump is a complete flash image:
- Contains bootloader, application, and data
- Contains AWS IoT certificates and private keys
- Contains no card-specific data (IDs, signatures)
- Can be analyzed with `xtensa-esp32-elf-objdump` or `radare2`

---

*Last updated: 2026-06-06*
