# Firmware Analysis

> Complete analysis of the Yoto Player firmware dump.
> Source: Adafruit "Hacking Yoto Music Players" guide
> File: `firmware/yoto_mini_v2.bin` (8,388,608 bytes = 8.00 MB) — user-provided firmware dump, not included in this repository

## Table of Contents

1. [Firmware Source & Acquisition](#1-firmware-source--acquisition)
2. [File Structure](#2-file-structure)
3. [ESP32 Flash Layout](#3-esp32-flash-layout)
4. [String Analysis](#4-string-analysis)
5. [NFC Subsystem](#5-nfc-subsystem)
6. [API Endpoints](#6-api-endpoints)
7. [Card Validation Flow](#7-card-validation-flow)
8. [Cryptographic Components](#8-cryptographic-components)
9. [Content Delivery](#9-content-delivery)
10. [Key Findings](#10-key-findings)

---

## 1. Firmware Source & Acquisition

| Property | Value |
|----------|-------|
| **Source** | Adafruit Learning Guide: "Hacking Yoto Music Players" |
| **URL** | `https://cdn-learn.adafruit.com/assets/assets/000/142/212/original/yoto_mini_v2.bin` |
| **File Size** | 8,388,608 bytes (8.00 MB) |
| **Format** | Raw ESP32 flash dump |
| **Device** | Yoto Mini v2 |
| **Chip** | ESP32 (Xtensa LX6 dual-core) |

The firmware was dumped using the Adafruit guide methodology, which involves connecting to the ESP32's UART and using `esptool.py` to read the flash.

---

## 2. File Structure

### Raw Dump Characteristics

- **First byte:** `0xFF` — This is normal for ESP32 flash dumps. The first 4KB (0x0000-0x0FFF) is typically unused or contains the bootloader secondary stage.
- **Magic numbers:** ESP32 image headers (`0xE9`) found at:
  - `0x001000` — Bootloader (segments=4, entry=0x400805d8)
  - `0x040000` — Main application OTA_0 (segments=7, entry=0x400813a8)

### ESP32 Flash Layout

| Offset | Size | Content |
|--------|------|---------|
| `0x000000` | 4 KB | Bootloader (secondary stage) |
| `0x001000` | 28 KB | Bootloader primary |
| `0x008000` | 4 KB | Partition table |
| `0x009000` | ~220 KB | NVS (Non-Volatile Storage) |
| `0x040000` | ~3.5 MB | Application OTA_0 |
| `0x3F0000` | ~128 KB | Factory data / config |
| `0x3F8000` | ~32 KB | PHY init data |

---

## 3. ESP32 Flash Layout

### Image Headers Found

```
Offset 0x001000: segments=4, mode=2, entry=0x400805d8
Offset 0x040000: segments=7, mode=2, entry=0x400813a8
```

- **Mode 2** = `DIO` (Dual I/O) flash mode
- **Entry points** in `0x4008xxxx` range = IRAM (internal RAM) region

### esptool Compatibility

Direct `esptool.py image_info` fails with:
```
esptool.py error: Invalid magic number: 0xff
```

This is expected — `esptool` expects an ESP32 image file, but this is a raw flash dump. The bootloader image starts at offset `0x1000`, not at the beginning of the file.

---

## 4. String Analysis

### Interesting Strings Found

#### Yoto Domains

| String | Count | Locations | Context |
|--------|-------|-----------|---------|
| `yoto.io` | 4 | `0x04e0c3`, `0x050089`, `0x05657a` | Firmware URLs, filesystem paths |
| `yotoplay.com` | 14 | Multiple | API endpoints, CDN references |
| `card-content.yotoplay.com` | 1 | `0x04d718` | Content download base URL |
| `api.yotoplay.com` | 10 | Multiple | API base URL |
| `sync.api.yotoplay.com` | 2 | `0x05541c`, `0x055c5d` | Sync service |

#### NFC-Related Strings

| String | Location | Context |
|--------|----------|---------|
| `"Initialising CR95HF NFC chip..."` | `0x042182` | NFC chip initialization log |
| `"NFC test: failed to sto"` | `0x04f20f` | NFC test failure |
| `"Problem reading NDEF record - TNF:0x%02X, TLEN:0x%02X TYPE:0x%02X ID:0x%02X"` | `0x05f423` | NDEF parsing error |
| `"NFCERRFACTORY"` | `0x00c708` | Factory error code |
| `"CR95HF NFC chip"` | `0x04217b` | Chip identification |

**Key finding:** The Yoto Mini v2 uses a **CR95HF** NFC controller chip, not the more common PN532 or RC522. The CR95HF is a 13.56 MHz multi-protocol contactless transceiver from STMicroelectronics.

#### Card-Related Strings

| String | Location | Context |
|--------|----------|---------|
| `cardId` | `0x04c2c7` | JSON schema field name |
| `cardEnd` | `0x04c2c7` | JSON schema |
| `chapterEnd` | `0x04c2c7` | JSON schema |
| `chapterKey` | `0x04c2c7` | JSON schema |
| `trackKey` | `0x04c2c7` | JSON schema |
| `yoto:#pub/` | `0x04c2c7` | URI scheme |
| `nfc_get_card_id` | `0x06006e` | Function name |
| `_nfc_url` | `0x04dd49` | Variable name |
| `card_not_recognised` | `0x042948` | Error string |
| `error_playing_card` | `0x042943` | Error string |

#### "Signature" Strings (IMPORTANT CLARIFICATION)

| String | Location | Actual Meaning |
|--------|----------|----------------|
| `"invalid signature"` | `0x05e053` | **PNG image parsing** — not card signature |
| `"invalid signature OR failed to read"` | `0x07dbb9` | **GIF image parsing** — not card signature |
| `"Found the requested signature for a file"` | `0x05c23c` | **PNG/GIF image signature** — not card signature |

**Critical finding:** The "signature" strings in the firmware are for **image file format validation** (PNG chunks, GIF headers), NOT for NFC card signature validation. The card signature validation happens entirely server-side.

---

## 5. NFC Subsystem

### NFC Chip: CR95HF

The firmware explicitly references the **STMicroelectronics CR95HF**:

```
"I (%lu) %s: Initialising CR95HF NFC chip..."
```

### CR95HF Specifications

| Property | Value |
|----------|-------|
| **Manufacturer** | STMicroelectronics |
| **Frequency** | 13.56 MHz |
| **Protocols** | ISO/IEC 14443 Type A/B, ISO/IEC 18092 (NFCIP-1), MIFARE |
| **Interface** | SPI or UART |
| **Features** | RF transceiver, digital protocol handling, 28-byte FIFO |

### NFC Initialization Flow (Inferred)

```c
// Pseudocode based on firmware strings
void init_nfc() {
    ESP_LOGI(TAG, "Initialising CR95HF NFC chip...");
    // Configure SPI/UART interface
    // Send CR95HF initialization sequence
    // Set protocol to ISO/IEC 14443 Type A
    // Enable RF field
    // Start polling loop for card detection
}
```

### Card Detection

The firmware contains strings suggesting:
- Continuous NFC polling for card presence
- NDEF record reading from detected tags
- URL extraction from NDEF URI records

---

## 6. API Endpoints

### Hardcoded API Endpoints in Firmware

| Endpoint | Method | Description |
|----------|--------|-------------|
| `https://card-content.yotoplay.com/yoto/` | GET | Content download base |
| `https://api.yotoplay.com/device-v2/recondition` | POST | Player reconditioning |
| `https://api.yotoplay.com/data/log/play` | POST | Playback telemetry |
| `https://api.yotoplay.com/device-v2/version` | GET | Firmware version check |
| `https://api.yotoplay.com/device-v2/provision` | POST | Device provisioning |
| `https://api.yotoplay.com/device-v2/status` | GET | Device status |
| `https://api.yotoplay.com/device-v2/provision/verify` | GET | Provision verification |
| `https://api.yotoplay.com/device-v2/popCode` | POST | Pairing code registration |
| `https://sync.api.yotoplay.com/next?accel=true` | GET | Content sync |
| `https://api.yotoplay.com/card/%s/media/%s?accel=true&nossl=true` | GET | **Media download** |
| `https://sync.api.yotoplay.com/recache/` | GET | Content recache |
| `https://api.yotoplay.com/device-v2/config?shortcuts=true` | GET | Device config |
| `https://api.yotoplay.com/card/%s/linkUrl?uid=%02X...&originalUrl=%s` | GET | **Card link resolution** |

### The Critical Endpoint: `/card/{cardId}/linkUrl`

```
https://api.yotoplay.com/card/%s/linkUrl?uid=%02X%02X%02X%02X%02X%02X%02X&originalUrl=%s
```

**Parameters:**
- `%s` (first) — Card ID extracted from NFC URL path
- `%02X...` (7 bytes) — Device UID (7-byte hex string)
- `%s` (second) — The complete original URL from the NFC tag (including query params)

**This proves the player sends the FULL URL including query parameters to the server.**

### Content Download Endpoint

```
https://api.yotoplay.com/card/%s/media/%s?accel=true&nossl=true
```

- First `%s` = Card ID
- Second `%s` = Media/track ID
- `accel=true` — Use CDN acceleration
- `nossl=true` — Allow non-SSL (likely for performance)

---

## 7. Card Validation Flow

### Inferred Player Flow

Based on firmware strings and API endpoints:

```
1. NFC polling detects card insertion
   ↓
2. Read NDEF URI record from card
   ↓
3. Extract cardId from URL path
   ↓
4. Extract full originalUrl (with query params)
   ↓
5. Call GET /card/{cardId}/linkUrl?uid={device_uid}&originalUrl={full_url}
   ↓
6. Server validates signature
   ↓
7. Server returns content metadata + download URLs
   ↓
8. Player downloads content to local cache
   ↓
9. Playback begins from cache
```

### No Local Signature Validation

**The firmware contains NO evidence of local signature validation:**
- No HMAC/SHA256 verification functions for card signatures
- No public key for signature verification
- No hardcoded card ID whitelist
- The `"invalid signature"` strings are for image parsing only

All signature validation is delegated to the server via the `linkUrl` endpoint.

### Offline Playback

Once content is cached, the player can play offline:
- Content is indexed by card ID in local storage
- The card ID in the NFC URL is the cache key
- No server validation needed for cached content

---

## 8. Cryptographic Components

### mbedtls Integration

The firmware uses **mbedtls** (ARM's SSL/TLS library) for:

| Function | Evidence |
|----------|----------|
| SHA-256 | `"Failed at mbedtls_sha256_ret with error code"` |
| AES | `"Failed to allocate encrypt/decrypt buf len"` |
| TLS | AWS IoT MQTT over TLS |
| RSA | Certificate handling |

### AWS IoT Integration

| Component | Evidence |
|-----------|----------|
| **Broker** | `aqrphjqbp3u2z-ats.iot.eu-west-2.amazonaws.com` |
| **Transport** | WebSockets over TLS (port 443) |
| **Certificate** | `"-----BEGIN RSA PRIVATE KEY-----"` found in firmware |
| **Authorizer** | `PublicJWTAuthorizer` |

### Certificates Found

The firmware contains embedded AWS certificates and private keys at offset `0x00b054`:
```
AWS_PRIVATE_KEY
-----BEGIN RSA PRIVATE KEY-----
MIIEowIBAAKCAQEAvldPs1...
-----END RSA PRIVATE KEY-----
```

**This is the device's AWS IoT client certificate for MQTT authentication.**

### SHA256 Content Validation

```
"W (%lu) %s: SHA256 incorrect %s vs %s"
```

This string appears in the context of file download validation. The firmware compares SHA256 hashes of downloaded content against expected values.

---

## 9. Content Delivery

### Audio Content URLs

From firmware strings and the `toto-backup` project:

```
https://yoto-card-api-prod-media.s3.eu-west-2.amazonaws.com/yoto/<hash>
    ?X-Amz-Algorithm=AWS4-HMAC-SHA256
    &X-Amz-Credential=<credential>
    &X-Amz-Date=<date>
    &X-Amz-Expires=604800
    &X-Amz-Security-Token=<token>
    &X-Amz-Signature=<sig>
    &X-Amz-SignedHeaders=host
    #sha256=<content_hash>
```

- **Base URL:** S3 presigned URL (7-day expiry)
- **Region:** `eu-west-2` (London)
- **Bucket:** `yoto-card-api-prod-media`
- **Integrity:** `#sha256=` suffix for content verification

### Cover Art

```
https://card-content.yotoplay.com/yoto/pub/<hash>
```

Cover art is served from a separate CDN endpoint.

### Content Caching

The firmware contains strings for:
- `"/system/temp_media_url"` — Temporary media URL storage
- `"/system/temp_resolve"` — Temporary resolve cache
- SD card validation: `"SD validated: %llu free of %llu MB"`

---

## 10. Key Findings

### Server-Side Signature Validation

| Claim | Evidence | Verdict |
|-------|----------|---------|
| Player validates signatures locally | No signature verification code found | **FALSE** |
| Player sends query params to server | `linkUrl?originalUrl=%s` endpoint | **TRUE** |
| Signature is per-card | Cross-combination API tests | **TRUE** |
| Signature is global | Early incorrect hypothesis | **FALSE** |

### NFC Hardware

| Finding | Detail |
|---------|--------|
| **Chip** | STMicroelectronics CR95HF |
| **Protocol** | ISO/IEC 14443 Type A |
| **Tag type** | MIFARE Ultralight / NTAG213 equivalent |
| **Memory** | 48 bytes user data |

### No Hardcoded Card Data

| Search Term | Result |
|-------------|--------|
| Card ID `ABCD1` | Not found |
| Card ID `EFGH2` | Not found |
| Card ID `IJKL3` | Not found |
| Card ID `MNOP4` | Not found |
| Signature values | Not found |
| URL patterns | Only API endpoints, no card URLs |

**Conclusion:** No card-specific data is hardcoded in the firmware. All card validation is dynamic and server-side.

### Firmware Does NOT Block Cloning

The firmware itself does not implement anti-cloning measures like UID whitelisting. Any anti-cloning would be:
1. Server-side (via signature validation)
2. Account-based (purchased content checks)

Once content is cached locally, the player uses the card ID as a cache key — a cloned card with the same card ID and valid signature will work for cached content.

---

*Last updated: 2026-06-06*
