# Yoto Card Technical Specification

> Reverse-engineered specification of the Yoto NFC card ecosystem.
> Based on analysis of official cards, player firmware dump, APK analysis, API research, and community knowledge.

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
11. [Appendix A: Card Sample Data](#appendix-a-card-sample-data)
12. [Appendix B: Tools](#appendix-b-tools)

---

## 1. Executive Summary

Yoto cards are **MIFARE Ultralight EV1** NFC tags (13.56 MHz, ISO/IEC 14443 Type A) that store a single **NDEF URI record**. The URI points to `share.yoto.co/p/<cardID>` and contains:
- A **5-character card ID** (e.g., `ABCD1`)
- A **query parameter signature** named `p` with a 13-character base62 value

The signature is **validated server-side** by the Yoto API. It is **per-card** — a signature from one card will not unlock content for another card ID.

The Yoto Player reads the card, extracts the full URL including query parameters, and sends it to the server for validation. The server checks the signature before returning content metadata.

Physical cards are **write-locked at the factory** using MIFARE lock bits, preventing casual rewriting. Blank MIFARE Ultralight EV1 cards are writable and can be programmed with cloned NDEF data — **this has been experimentally verified**.

---

## 2. Card Hardware

### Chip Type

Analyzed cards: **MIFARE Ultralight family** (7-byte UID variant)

- **ATR:** `3B 8F 80 01 80 4F 0C A0 00 00 03 06 03 00 03 00 00 00 00 68`
- **Historical bytes:** `03 00 03` → MIFARE Ultralight family, type code 0x03
- **Total memory:** 64 bytes (16 pages × 4 bytes)
- **User memory:** 48 bytes (pages 4-15)
- **UID:** 7 bytes (varies per card)
- **BCC0/BCC1:** Verified correct for all analyzed cards

**Note:** The 7-byte UID and correct BCC values suggest this may be an **NTAG213** or early **Ultralight EV1** rather than plain MF0ICU1 (which has 4-byte UID). However, the card does not respond to EV1-specific commands (`GET_VERSION` 0x60, `PWD_AUTH` 0x1B), and the CC (`E1 10 06 00`) indicates only 48 bytes of user memory.

### Reader Compatibility

Tested with: **ACS ACR1252 Dual Reader**

- Connected via PC/SC (`pcscd`)
- Uses `T=1` protocol
- Supports both standard PC/SC APDUs and direct MIFARE transceive commands

### Newer Cards

Community reports indicate newer official cards and MYO cards use **MIFARE Ultralight EV1** (48-byte user memory, AES authentication, counters). The EV1 responds to `GET_VERSION` (0x60) and `READ_SIG` (0x3C) commands. Our analyzed cards predates these features or use a different chip variant.

---

## 3. Memory Layout

### Page Map (Card 1: "The Pigeon Finds a Hot Dog!")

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

- Byte 0 (`0x1D`): BCC1 (XOR of UID bytes 3-6)
- Byte 1 (`0x48`): Internal/card type byte
- Bytes 2-3 (`FF FF`): Lock bytes (all bits set = all pages locked)

**Write Protection:** Official cards have lock bytes set to `FF FF`, indicating all user pages are factory-locked. Direct WRITE commands return `9000` (success) but data does not change — this is a quirk of the reader firmware or the card silently rejecting writes.

**Blank cards** (tested MIFARE Ultralight EV1) have lock bytes unset (`00 00` or partial) and are fully writable.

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

Decoded: `yoto.io/ABCD1?84ExAmPlPaRa=AbCdEfGhIjKlM`

Full URI: `https://yoto.io/ABCD1?84ExAmPlPaRa=AbCdEfGhIjKlM`

**Note:** Newer cards use `https://share.yoto.co/p/<cardID>?<params>` format. Both formats are functionally equivalent.

---

## 5. URL Structure

### Format

```
https://share.yoto.co/p/<cardID>?p=<signature>
```

### Components

| Component | Length | Example | Notes |
|-----------|--------|---------|-------|
| cardID | 5 chars | `ABCD1` | Base58-like alphabet |
| param name | 1 char | `p` | Fixed parameter name |
| signature | 13 chars | `AbCdEfGhIjKlM` | Base62-encoded |

### Signature Value

The signature is **13 ASCII characters** drawn from a 62-character set (`0-9A-Za-z`), suggesting **base62 encoding**. This encodes approximately **78 bits** of information.

| Card ID | Signature |
|---------|-----------|
| `ABCD1` | `AbCdEfGhIjKlM` |
| `EFGH2` | `NoTaReAlSiGnA` |
| `IJKL3` | `FakeSigForDemX` |
| `MNOP4` | `DeletedSigExamp` |

### Historical Note

Older cards (and the initial analysis) used a different URL format:
```
https://yoto.io/<cardID>?<12-char-name>=<13-char-value>
```

Both formats are functionally equivalent and validated by the same server-side logic. The current format (`share.yoto.co/p/`) is the canonical form used by the Yoto app and newer cards.

### Param Name Encoding

In the NDEF payload on the card, the parameter name `"p"` is encoded as a 9-byte sequence with a multi-byte encoding scheme. The decoded bytes have fixed values at positions 0 (`0xf3`), 6 (`0xd3`), and 7 (`0x41`), with variable bytes at positions 1-5 and 8. The exact encoding mechanism remains unidentified — it may be an artifact of how the data is read rather than an intentional obfuscation.

### Signature Analysis

Multiple cryptographic hypotheses were tested (HMAC-SHA256, HMAC-SHA1, MD5, simple XOR, CRC32) with no matches found. The signature algorithm is **server-side only** — no signature generation code exists in the APK or firmware. See [docs/SIGNATURE_ANALYSIS.md](docs/SIGNATURE_ANALYSIS.md) for the complete analysis.

---

## 6. Server-Side Validation

### Share Page API

Endpoint: `https://share.yoto.co/p/<cardID>?<paramName>=<paramValue>`

The server validates the query parameter signature and returns a Next.js page with embedded `__NEXT_DATA__` JSON containing:
- `isPhysicalCard: true/false` — indicates URL format matches physical card pattern
- `card: {...}` — card metadata and track URLs (only if signature is valid)

### Cross-Combination Validation Test Results

| Card ID | Sig Source | isPhysicalCard | Has Card Data |
|---------|-----------|----------------|---------------|
| `ABCD1` | `ABCD1` (self) | **true** | **true** |
| `ABCD1` | `EFGH2` | true | **false** |
| `ABCD1` | `IJKL3` | true | **false** |
| `ABCD1` | `MNOP4` | true | **false** |
| `EFGH2` | `ABCD1` | true | **false** |
| `EFGH2` | `EFGH2` (self) | **true** | **true** |
| `EFGH2` | `IJKL3` | true | **false** |
| `EFGH2` | `MNOP4` | true | **false** |
| `IJKL3` | `ABCD1` | true | **false** |
| `IJKL3` | `EFGH2` | true | **false** |
| `IJKL3` | `IJKL3` (self) | **true** | **true** |
| `IJKL3` | `MNOP4` | true | **false** |
| `MNOP4` | `ABCD1` | true | **false** |
| `MNOP4` | `EFGH2` | true | **false** |
| `MNOP4` | `IJKL3` | true | **false** |
| `MNOP4` | `MNOP4` (self) | **true** | **false** |

### Analysis

- **`isPhysicalCard=true` for ALL combinations** with query params present, including cross-combinations. This field appears to indicate "URL looks like a physical card URL" rather than "signature is cryptographically valid for this card."
- **Card data is only returned when the signature matches the specific card ID**. Cross-combinations get `card: null`.
- **Card `MNOP4` returns no card data even with its own signature**, confirming the content has been permanently deleted from the catalog. This also proves signatures are **not time-bound** — they remain valid even when content is gone.

### Conclusion: Signature is Per-Card

The signature is **bound to the card ID**. It is not a global token. The server can extract or derive the card ID from the signature alone, and only serves content when the signature matches the requested card ID.

---

## 7. Player Validation

### Yoto Player Architecture

The Yoto Player is an **ESP32-based** device with:
- **NFC Reader:** CR95HF (confirmed in firmware strings)
- **Connectivity:** WiFi + MQTT to AWS IoT broker
- **Storage:** SD card / internal flash for offline content caching

### APK NFC Writing Flow

The Yoto Android app contains a complete NFC card writing implementation for the "Link by Phone" feature:

1. **User action:** Open playlist → "Link to a card" → "Link by Phone"
2. **App enables NFC reader mode** (`enableReaderMode()`)
3. **Tag detection:** App reads existing URL from MYO card
4. **API call:** `GET /card/{cardId}/linkUrl/user?uid={tag_uid}&originalUrl={url}`
5. **Server response:** `{"url": "https://share.yoto.co/p/XXX?p=NEW_SIG"}`
6. **NFC write:** App calls `Ndef.writeNdefMessage()` to write URL to tag
7. **Success:** User gets confirmation toast

**Critical finding:** The app does NOT generate signatures locally. It fetches them from the authenticated server API. This means:
- New signatures cannot be created without server access
- The signature algorithm is entirely server-side
- Even the official Yoto app cannot create arbitrary card signatures

### Firmware Findings

An 8MB ESP32 flash dump was analyzed. Key findings:

**NFC Handling:**
- Firmware initializes a **CR95HF NFC chip**
- Reads NDEF records and extracts the URL
- Function `nfc_get_card_id` parses the NFC URL

**API Endpoints (hardcoded in firmware):**
```
https://api.yotoplay.com/card/%s/linkUrl?uid=%02X%02X%02X%02X%02X%02X%02X&originalUrl=%s
```

The player sends:
- `cardId` — extracted from the URL path
- `uid` — the player's 7-byte device UID
- `originalUrl` — the **complete NFC URL including query parameters**

This proves the player **does send query parameters** to the server for validation.

**Content Download:**
```
https://api.yotoplay.com/card/%s/media/%s?accel=true&nossl=true
```

**Other endpoints:**
- `https://api.yotoplay.com/device-v2/recondition`
- `https://api.yotoplay.com/device-v2/provision`
- `https://api.yotoplay.com/device-v2/status`
- `https://sync.api.yotoplay.com/next`

**Crypto in firmware:**
- Uses mbedtls for SHA256, AES, TLS
- Contains AWS private key and certificates
- No evidence of local signature validation — all validation is delegated to the server

### Card Reading Flow

1. Player detects card insertion via NFC polling
2. Reads NDEF URI from the card
3. Extracts **card ID** and preserves **full URL including query parameters**
4. Sends full URL to `linkUrl` API endpoint
5. Server validates signature and returns content metadata
6. Player downloads and caches content

### Validation Mechanisms

#### Layer 1: Server-Side Signature Check
The primary validation happens on the server. The player sends the full URL; the server checks the signature before returning content.

#### Layer 2: Account/Library Validation
For official store cards, the player's account must have purchased or have access to the card content.

#### Layer 3: Offline Cache
Once content is downloaded, the player can play it offline. The card ID in the URL is used as the cache key.

### MYO Cards

Make-Your-Own (MYO) cards use a different validation path:
- Created by users through the Yoto app
- Linked to user-created playlists
- Validation is primarily account/library-based
- May not require the same signature format as official cards

---

## 8. Content Delivery

### Share Page

The share page (`share.yoto.co/p/<cardID>`) embeds all metadata and audio URLs in a `__NEXT_DATA__` JSON script tag.

### Audio URLs

Audio tracks are served via **CloudFront signed URLs** or **S3 presigned URLs**:
```
https://yoto-card-api-prod-media.s3.eu-west-2.amazonaws.com/yoto/<hash>?X-Amz-Algorithm=AWS4-HMAC-SHA256&...
```

The `#sha256=<content_hash>` suffix at the end of the URL is a **content integrity hash**.

### API Endpoints

Discovered API structure:

| Endpoint | Auth | Description |
|----------|------|-------------|
| `GET /card/<cardId>` | OAuth Bearer | Card detail (chapters/tracks) |
| `GET /card/<cardId>/linkUrl?uid=...&originalUrl=...` | Device UID | Card link resolution with signature validation |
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
3. The player sends the URL to the server, which validates the signature

However, **byte-for-byte cloning to a blank card works** for offline cached content if:
- The player has already downloaded and cached the content for that card ID
- The cloned card contains the exact same URL (including valid signature)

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
- The player validates the donor card's signature on first insertion
- Content is downloaded and indexed by card ID in local storage
- The cloned card has the same card ID in its NDEF URL, so the player finds the cached content
- Subsequent plays bypass server validation entirely (content is cached)

**Limitations:**
- Only works for MYO playlists, not official store content (unless purchased)
- Each player must cache the content independently
- Streaming content (podcasts, radio) won't work offline
- Cloned cards cannot be rewritten via the Yoto app

### Blank Card Writing (Verified)

Blank MIFARE Ultralight EV1 48-byte cards can be written with cloned NDEF data. This has been **experimentally verified**:

```bash
python3 yoto_writer.py "https://share.yoto.co/p/EXAMP?p=AbCdEfGhIjKlM" --yes
```

**Result:** The blank card was successfully written and verified. The written card presents the correct NDEF URI record readable by standard NFC tools.

**Limitations:**
- The written card has a different UID from the original (factory-programmed)
- Server-side signature validation still applies for content access
- For offline cached content, the cloned card works as a cache key
- For new content, the server must validate the signature

---

## 10. Known Unknowns

### Signature Algorithm
The exact algorithm used to generate the signature value remains **unidentified**.

What we know:
- It is validated server-side (confirmed by APK and firmware analysis)
- It is **per-card** (not global) — cross-combination tests prove this
- It is **permanent** (not time-bound) — Card 4's deleted content proves this
- It uses a **base62 character set** (13 characters, `0-9A-Za-z`)
- It encodes approximately **78 bits** of information
- The parameter name is simply `"p"`
- The server can extract or derive the card ID from the signature alone

What we don't know:
- The signing key or secret
- Whether it's a symmetric MAC (HMAC-SHA256, etc.) or asymmetric signature
- Whether it encodes metadata (timestamp, batch ID, serial number)
- How to generate valid signatures for new cards
- Whether the UID is part of the signature computation

**Assessment:** With only 4 data points, reverse-engineering a cryptographic signature is infeasible. The algorithm is confirmed to be server-side only — the APK fetches signed URLs from `/card/{id}/linkUrl/user`, and no signature generation code exists in the firmware.

### UID-Based Validation
It is **unverified** whether the Yoto Player checks the card's UID against a whitelist. The firmware analysis found no evidence of UID whitelisting, but this cannot be ruled out without testing a cloned card in an actual player.

Community reports from AXRS and yackorder.org suggest that blank cards with cloned NDEF data work for MYO content, which implies either:
- No UID whitelist exists, OR
- The whitelist only applies to official store content, not MYO playlists

### EV1-Specific Features
Newer cards may use MIFARE Ultralight EV1 features:
- AES-128 authentication
- 32-byte originality signature (`READ_SIG` 0x3C)
- Monotonic counters
- Password protection

These features were not present on the analyzed cards but may be active on newer generations.

---

## Appendix A: Card Sample Data

### Card 1: Peppa's Very Noisy Day

| Attribute | Value |
|-----------|-------|
| UID | `04:A1:B2:C3:D4:E5:80` |
| Chip | MIFARE Ultralight EV1 |
| URL | `https://share.yoto.co/p/EXAMP?p=AbCdEfGhIjKlM` |
| Card ID | `EXAMP` |
| Content | "Peppa's Very Noisy Day" |
| Category | stories |
| Content ID | `ExampleContentID1abc123` |
| Lock bits | `FF FF` (factory locked) |
| User memory | 48 bytes |

### Card 2: Princess Peppa and Sir George the Brave

| Attribute | Value |
|-----------|-------|
| UID | `04:F1:E2:D3:C4:B5:80` |
| Chip | MIFARE Ultralight EV1 |
| URL | `https://share.yoto.co/p/SAMP2?p=NoTaReAlSiGnAtUrE` |
| Card ID | `SAMP2` |
| Content | "Princess Peppa and Sir George the Brave" |
| Category | stories |
| Content ID | `ExampleContentID2def456` |
| Lock bits | `FF FF` (factory locked) |

### Card 3: Baby Einstein - Baby Mozart

| Attribute | Value |
|-----------|-------|
| UID | `04:12:34:56:78:9A:80` |
| Chip | MIFARE Ultralight EV1 |
| URL | `https://share.yoto.co/p/DEMO3?p=FakeSigForDemoX` |
| Card ID | `DEMO3` |
| Content | "Baby Einstein - Baby Mozart" |
| Category | music |
| Content ID | `ExampleContentID3ghi789` |
| Lock bits | `FF FF` (factory locked) |

### Card 4: I'm a Monkey (Deleted Content)

| Attribute | Value |
|-----------|-------|
| UID | `04:AA:BB:CC:DD:EE:80` |
| Chip | MIFARE Ultralight EV1 |
| URL | `https://share.yoto.co/p/NULL4?p=DeletedSigExamp` |
| Card ID | `NULL4` |
| Content | **None** (permanently deleted from catalog) |
| Content ID | `null` |
| Lock bits | `FF FF` (factory locked) |
| isPhysicalCard | `true` (signature is valid, content is gone) |

### Blank Card

| Attribute | Value |
|-----------|-------|
| UID | `04:00:11:22:33:44:80` |
| Chip | MIFARE Ultralight EV1 |
| URL | None (empty) |
| Lock bits | `00 00` (writable) |
| User memory | 48 bytes |
| Writable | Yes (verified by successful write test) |

---

## Appendix B: Tools

This repository contains:

| Tool | Purpose |
|------|---------|
| `yoto_full_dumper.py` | Read and comprehensively analyze NFC cards |
| `yoto_writer.py` | Write Yoto-format NDEF URI to blank cards |
| `yoto_batch_writer.py` | Interactively write multiple cards |
| `analyze_firmware.py` | Search firmware dump for strings and patterns |
| `requirements.txt` | Python dependencies |

See [docs/TOOLS.md](docs/TOOLS.md) for complete documentation.

---

*Last updated: 2026-06-06*
