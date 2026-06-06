# Yoto Card Technical Specification

> Reverse-engineered specification of the Yoto NFC card ecosystem.
> Based on analysis of official cards, player firmware documentation, API research, and community knowledge.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Card Hardware](#2-card-hardware)
3. [Memory Layout](#3-memory-layout)
4. [NDEF Data Format](#4-ndef-data-format)
5. [URL Structure](#5-url-structure)
6. [Server-Side Validation](#6-server-side-validation)
7. [Player Validation](#7-player-validation)
8. [Content Delivery](#8-content-delivery)
9. [Card Cloning & Workarounds](#9-card-cloning--workarounds)
10. [Known Unknowns](#10-known-unknowns)

---

## 1. Executive Summary

Yoto cards are **MIFARE Ultralight** NFC tags (13.56 MHz, ISO/IEC 14443 Type A) that store a single **NDEF URI record**. The URI points to `yoto.io` and contains:
- A **5-character content ID** (card ID)
- A **query parameter signature** (12-char name + 13-char value)

The signature is **validated server-side** by the Yoto share page API. Without a valid signature, the share page refuses to serve card metadata (`isPhysicalCard: false`, `card: null`).

The Yoto Player reads the card, extracts the card ID from the URL, and fetches content through authenticated APIs. The player **does not send query parameters** when requesting playback via MQTT.

Physical cards are **write-locked at the factory** using MIFARE lock bits, preventing casual cloning.

---

## 2. Card Hardware

### Chip Type

Analyzed card: **MIFARE Ultralight family** (7-byte UID variant)

- **ATR:** `3B 8F 80 01 80 4F 0C A0 00 00 03 06 03 00 03 00 00 00 00 68`
- **Historical bytes:** `03 00 03` → MIFARE Ultralight family, type code 0x03
- **Total memory:** 64 bytes (16 pages × 4 bytes)
- **User memory:** 48 bytes (pages 4-15)
- **UID:** 7 bytes (`04:4C:49:BE:A3:00:00`)
- **BCC0:** `0x89` = `0x88 ^ 0x04 ^ 0x4C ^ 0x49` (cascade tag verified)
- **BCC1:** `0x1D` = `0xBE ^ 0xA3 ^ 0x00 ^ 0x00` (verified)

**Note:** The 7-byte UID and correct BCC values suggest this may be an **NTAG213** or early **Ultralight EV1** rather than plain MF0ICU1 (which has 4-byte UID). However, the card does not respond to EV1-specific commands (`GET_VERSION` 0x60, `PWD_AUTH` 0x1B), and the CC (`E1 10 06 00`) indicates only 48 bytes of user memory.

### Reader Compatibility

Tested with: **ACS ACR1252 Dual Reader**

- Connected via PC/SC (`pcscd`)
- Uses `T=1` protocol
- Supports both standard PC/SC APDUs and direct MIFARE transceive commands

### Newer Cards

Community reports indicate newer official cards and MYO cards use **MIFARE Ultralight EV1** (48-byte user memory, AES authentication, counters). The EV1 responds to `GET_VERSION` (0x60) and `READ_SIG` (0x3C) commands. Our analyzed card predates these features or uses a different chip variant.

---

## 3. Memory Layout

### Page Map

| Page | Address | Content | Description |
|------|---------|---------|-------------|
| 0 | 0x00 | `04 4C 49 89` | UID bytes 0-2 + BCC0 |
| 1 | 0x01 | `BE A3 00 00` | UID bytes 3-6 |
| 2 | 0x02 | `1D 48 FF FF` | Lock bytes + OTP |
| 3 | 0x03 | `E1 10 06 00` | Capability Container (CC) |
| 4 | 0x04 | `03 2D D1 01` | NDEF TLV start + Record header |
| 5 | 0x05 | `29 55 04 79` | Payload length + Type 'U' + Prefix |
| 6 | 0x06 | `6F 74 6F 2E` | "oto." |
| 7 | 0x07 | `69 6F 2F 31` | "io/1" |
| 8 | 0x08 | `58 67 6F 7A` | "Xgoz" |
| 9 | 0x09 | `3F 38 34 6A` | "?84j" |
| 10 | 0x0A | `34 43 2D 45` | "4C-E" |
| 11 | 0x0B | `4D 30 30 46` | "M00F" |
| 12 | 0x0C | `4E 3D 63 39` | "N=c9" |
| 13 | 0x0D | `73 36 56 4E` | "s6VN" |
| 14 | 0x0E | `4D 7A 47 7A` | "MzGz" |
| 15 | 0x0F | `4F 71 68 FE` | "Oqh" + Terminator TLV |

### Lock Bytes Analysis

Page 2: `1D 48 FF FF`

- Byte 0 (`0x1D`): BCC1 (XOR of UID bytes 3-6: `BE ^ A3 ^ 00 ^ 00 = 1D`) ✓
- Byte 1 (`0x48`): Internal/card type byte
- Bytes 2-3 (`FF FF`): Lock bytes (all bits set = all pages locked)

**BCC Verification:** The BCC0 (`0x89`) and BCC1 (`0x1D`) values correctly validate the 7-byte UID using ISO 14443-3A cascade tags, confirming this is a genuine NXP card with a 7-byte UID.

**Write Protection:** Write attempts (both PC/SC `UPDATE BINARY` returning `6300` and direct MIFARE `WRITE` 0xA2 returning `9000`) do **not** actually modify data. The lock bytes `FF FF` indicate all user pages are factory-locked. The direct WRITE returning `9000` is a quirk of the ACR1252 reader firmware — the card silently rejects the write.

---

## 4. NDEF Data Format

### Capability Container (Page 3)

`E1 10 06 00`

| Byte | Value | Meaning |
|------|-------|---------|
| 0 | `E1` | NDEF magic number |
| 1 | `10` | Mapping version 1.0 |
| 2 | `06` | Data area size = 6 × 8 = 48 bytes |
| 3 | `00` | Read access=0 (always), Write access=0 (always) |

### NDEF Message Structure

```
03 2D                    -- TLV: NDEF Message, length 45 (0x2D)
D1 01 29 55 04 ...       -- NDEF Record
FE                       -- TLV: Terminator
```

### NDEF Record Breakdown

```
D1       -- Header: MB=1, ME=1, SR=1, TNF=1 (Well Known Type)
01       -- Type Length = 1
29       -- Payload Length = 41
55       -- Type = 'U' (URI Record)
04       -- URI Prefix = 0x04 = "https://"
```

Payload: `79 6F 74 6F 2E 69 6F 2F 31 58 67 6F 7A 3F 38 34 6A 34 43 2D 45 4D 30 30 46 4E 3D 63 39 73 36 56 4E 4D 7A 47 7A 4F 71 68`

Decoded: `yoto.io/1Xgoz?84j4C-EM00FN=c9s6VNMzGzOqh`

Full URI: `https://yoto.io/1Xgoz?84j4C-EM00FN=c9s6VNMzGzOqh`

---

## 5. URL Structure

### Format

```
https://yoto.io/<cardID>?<paramName>=<paramValue>
```

### Components

| Component | Length | Example | Notes |
|-----------|--------|---------|-------|
| cardID | 5 chars | `1Xgoz` | Appears to be Base64url-like alphabet |
| paramName | 12 chars | `84j4C-EM00FN` | Contains a hyphen at position 5 |
| paramValue | 13 chars | `c9s6VNMzGzOqh` | |

### Param Name Decomposition

The param name splits into two parts at the hyphen:
- **Part 1:** `84j4C` (5 chars) — same length as cardID
- **Part 2:** `EM00FN` (6 chars) — base64url-decodes to 4 bytes: `10 CD 34 14`

### Encoding Analysis

Multiple decoding attempts were performed:

| Input | Base64url Decode | Result |
|-------|-----------------|--------|
| `EM00FN` | Yes | `10cd3414` (4 bytes) |
| `84j4CEM00FN` (no hyphen) | Yes | `f388f8084334d053` (8 bytes) |
| `84j4C` | No | Invalid length (5 mod 4 = 1) |
| `c9s6VNMzGzOqh` | No | Invalid length (13 mod 4 = 1) |
| `c9s6VNMzGzOq` (drop last char) | Yes | `73db3a54d3331b33aa` (9 bytes) |

As a continuous base64url integer:
- Full param_name + param_value = `0xf388f8084334d0535cf6ce9534ccc6cceaa1` (144 bits)

No simple mathematical relationship to the cardID (`1Xgoz`), UID, or creation timestamp was identified.

---

## 6. Server-Side Validation

### Share Page API

Endpoint: `https://share.yoto.co/p/<cardID>?<paramName>=<paramValue>`

The server validates the query parameter signature and returns:
- `isPhysicalCard: true` — signature is valid
- `isPhysicalCard: false` — signature is invalid or missing

### Validation Test Results

| Test | CardID | Params | isPhysicalCard | Has Content |
|------|--------|--------|----------------|-------------|
| Correct params | `1Xgoz` | Valid | **true** | **true** |
| Invalid value | `1Xgoz` | Bad value | false | false |
| No params | `1Xgoz` | None | false | false |
| Wrong param name | `1Xgoz` | Wrong name | false | false |
| Wrong cardID + valid sig | `FAKE1` | Valid | **true** | false |

### Critical Discovery: Global Signature

**The same query parameter signature validates for ANY card ID**, including non-existent ones.

This means:
- The signature is **not bound to a specific card ID**
- It may be a global "physical card" token, a batch key, or a time-based signature
- If the signature algorithm were known, it could potentially be used to access any card's metadata

### Content Availability

For non-existent card IDs (e.g., `FAKE1`), `isPhysicalCard` is `true` but `card` is `null` — the signature passes but no content exists.

For real cards without valid params, `isPhysicalCard` is `false` AND `card` is `null` — the signature failure blocks content access entirely.

---

## 7. Player Validation

### Yoto Player Architecture

The Yoto Player is an **ESP32-based** device with:
- **NFC Reader:** CR95HF (Yoto Mini) or similar 13.56 MHz reader
- **Connectivity:** WiFi + MQTT to AWS IoT broker
- **Storage:** 32GB eMMC for offline content caching

### Card Reading Flow

1. Player detects card insertion via NFC polling
2. Reads NDEF URI from the card
3. Extracts **card ID** from the URL path
4. **Query parameters are NOT sent** during playback requests

### MQTT Playback Command

When playing via API/MQTT, the payload is:
```json
{"uri": "https://yoto.io/<card_id>"}
```

**Note:** Query parameters are omitted entirely.

### Validation Mechanisms

Based on community research and testing, the player validates cards through **multiple layers**:

#### Layer 1: UID Validation
The player likely maintains a database or whitelist of **valid Yoto UIDs**. Blank/third-party cards with non-Yoto UIDs are rejected even if they contain a valid URL.

Evidence:
- Cloning an official card URL to a generic blank card fails
- Only "Yoto-compatible" MIFARE Ultralight EV1 cards (with proper UIDs) work with the donor-card workaround
- The `tomisawesome.com` and `yackorder.org` guides explicitly state UID-based rejection

#### Layer 2: Account/Library Validation
For official store cards, the player checks if the card ID is associated with the user's account/purchases.

#### Layer 3: Server-Side Signature Check
When the player fetches card metadata, the server may validate the full URL including query parameters. Invalid signatures result in API errors.

### MYO Cards

Make-Your-Own (MYO) cards use a different validation path:
- Created by users through the Yoto app
- Linked to user-created playlists
- Validation is primarily account/library-based
- Query parameters may be simpler or absent

---

## 8. Content Delivery

### Share Page

The share page (`share.yoto.co/p/<cardID>`) embeds all metadata and audio URLs in a `__NEXT_DATA__` JSON script tag.

### Audio URLs

Audio tracks are served via **CloudFront signed URLs**:
```
https://secure-media.yotoplay.com/yoto/<hash>?Expires=<timestamp>&Key-Pair-Id=<id>&Signature=<sig>#sha256=<content_hash>
```

The `#sha256=` suffix at the end of the URL is a **content integrity hash**.

### API Endpoints

Discovered API structure (from `cdnninja/yoto_api`):

| Endpoint | Auth | Description |
|----------|------|-------------|
| `GET /card/<cardId>` | OAuth Bearer | Card detail (chapters/tracks) |
| `GET /card/family/library` | OAuth Bearer | User's card library |
| `GET /device-v2/devices/mine` | OAuth Bearer | List family devices |
| `GET /device-v2/<id>/config` | OAuth Bearer | Player configuration |
| `GET /device-v2/<id>/status` | OAuth Bearer | Player status |
| `POST /device-v2/<id>/command/status` | OAuth Bearer | Request status push |

Authentication uses **Auth0 device code flow**:
- Auth URL: `https://login.yotoplay.com/oauth/device/code`
- Token URL: `https://login.yotoplay.com/oauth/token`
- Audience: `https://api.yotoplay.com`

### MQTT Broker

- **Broker:** `aqrphjqbp3u2z-ats.iot.eu-west-2.amazonaws.com:443`
- **Transport:** WebSockets over TLS
- **Authorizer:** `PublicJWTAuthorizer`
- **Topics:**
  - `device/<id>/data/events` — Playback events
  - `device/<id>/data/status` — Status telemetry
  - `device/<id>/command/card/start` — Play card
  - `device/<id>/command/card/stop` — Stop
  - `device/<id>/command/card/pause` — Pause
  - `device/<id>/command/card/resume` — Resume

---

## 9. Card Cloning & Workarounds

### Official Cards

Direct cloning of official cards is **not feasible** because:
1. Cards are write-locked at the factory
2. UID cannot be changed on standard MIFARE Ultralight chips
3. The player validates UIDs against a whitelist
4. The query parameter signature algorithm is unknown

### 3rd Party Card Workaround (MYO Content)

The community-verified method for using cheaper blank cards (documented by [AXRS](https://axrs.dev/blog/2025-06-15-custom-yoto-nfc-cards/) and [yackorder.org](https://yackorder.org)):

**Prerequisites:**
- Official Yoto MYO card (donor) — *note: some users report official store cards also work as donors*
- Blank **MIFARE Ultralight EV1 48-byte** card (recipient)
  - *Important: 512-byte NTAG cards do NOT work. The player checks card type/memory size.*
- Yoto app + NXP TagWriter app (or equivalent NFC tool)
- Yoto Player with internet connection

**Steps:**
1. Create a MYO playlist in the Yoto app and link it to the official donor card
2. Place the donor card in the Yoto Player — it will start playing and download content
3. Stop playback and ensure content is fully cached (check in Yoto app)
4. Use NXP TagWriter or `yoto_cloner.py` to copy the donor card's NDEF data to the blank recipient card
5. Insert the recipient card into the player — it will play the cached content
6. Both cards now work interchangeably for that playlist

**Why it works:**
- The player validates the donor card's UID + signature on first insertion
- Content is downloaded and indexed by card ID in local storage
- The cloned card has the same card ID in its NDEF URL, so the player finds the cached content
- Subsequent plays bypass server validation entirely

**Limitations:**
- Only works for MYO playlists, not official store content (unless purchased)
- Each player must cache the content independently
- Streaming content (podcasts, radio) won't work offline
- Cloned cards cannot be rewritten via the Yoto app

---

## 10. Known Unknowns

### Signature Algorithm
The exact algorithm used to generate `paramName` and `paramValue` remains **unidentified**.

What we know:
- It is validated server-side
- It appears to be global (not card-specific)
- It is permanent (does not expire)
- It uses a Base64url-like character set

What we don't know:
- The signing key or secret
- Whether it's a symmetric MAC (HMAC) or asymmetric signature
- Whether it encodes metadata (timestamp, batch ID, serial number)
- How to generate valid signatures for new cards

### Offline Firmware Validation
It is unknown whether the Yoto Player firmware contains:
- An embedded public key for offline signature verification
- A hardcoded UID whitelist
- Any other anti-cloning measures beyond server-side checks

Firmware dumping is possible (documented by yackorder.org) but requires physical hardware disassembly and JTAG/UART access.

### EV1-Specific Features
Newer cards may use MIFARE Ultralight EV1 features:
- AES-128 authentication
- 32-byte originality signature (`READ_SIG` 0x3C)
- Monotonic counters
- Password protection

These features were not present on the analyzed card but may be active on newer generations.

### URL Parameter Binding
Tests showed the signature validates independently of the cardID in the URL path. However, it is unknown whether:
- The player API checks the full URL including query params
- The signature is bound to other card attributes (UID, batch, etc.)
- Multiple valid signatures exist for different card batches

---

## Appendix A: Card Sample Data

**Card analyzed:** Official Yoto card — "The Pigeon Finds a Hot Dog!"

| Attribute | Value |
|-----------|-------|
| UID | `04:4C:49:BE:A3:00:00` |
| ATR | `3B 8F 80 01 80 4F 0C A0 00 00 03 06 03 00 03 00 00 00 00 68` |
| Chip | MIFARE Ultralight (MF0ICU1) |
| URL | `https://yoto.io/1Xgoz?84j4C-EM00FN=c9s6VNMzGzOqh` |
| Card ID | `1Xgoz` |
| Content | "The Pigeon Finds a Hot Dog!" by Mo Willems |
| Category | stories |
| Duration | 541 seconds (9m 1s) |
| Created | 2024-07-18T15:31:00.507Z |
| Updated | 2026-03-04T12:16:08.388Z |
| Lock bits | Page 3 locked, Pages 8-15 locked |
| OTP | All bits programmed (`FF FF`) |
| Writeable | No (factory locked) |

---

## Appendix B: Tools

This repository contains:

- `yoto_dumper.py` — Read and analyze any Yoto NFC card
- `yoto_analyzer.py` — Fetch and validate Yoto share page content
- `yoto_writer.py` — Write Yoto-format NDEF data to blank cards
- `yoto_cloner.py` — Clone a Yoto card byte-for-byte to a blank card
- `yoto_validator.py` — Validate a Yoto URL without NFC hardware
- `yoto_batch_dumper.py` — Interactively dump multiple cards to JSON
- `requirements.txt` — Python dependencies

---

*Last updated: 2026-06-06*
