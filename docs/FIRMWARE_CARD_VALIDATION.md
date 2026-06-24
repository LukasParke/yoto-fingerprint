# Firmware Card Validation Logic

> Complete analysis of how the Yoto Player firmware decides whether to play a card or not.
> Based on string analysis of a user-provided ESP32 flash dump (e.g., `firmware/yoto_mini_v2.bin`), not included in this repository.

## Table of Contents

1. [Overview](#1-overview)
2. [NFC Detection & URL Reading](#2-nfc-detection--url-reading)
3. [Local URL Validation](#3-local-url-validation)
4. [Card Type Classification](#4-card-type-classification)
5. [Server Validation via `linkUrl`](#5-server-validation-via-linkurl)
6. [Card JSON Loading](#6-card-json-loading)
7. [Content Cache Check](#7-content-cache-check)
8. [Playback Decision Tree](#8-playback-decision-tree)
9. [Anti-Cloning Measures](#9-anti-cloning-measures)
10. [Key Findings](#10-key-findings)

---

## 1. Overview

The Yoto Player firmware contains a **"walkman" module** (`components/yoto_app/walkman.c`) that orchestrates all card playback. The decision to play a card follows a multi-layer validation chain:

```
NFC Tag Detected
    ↓
Read NDEF URL
    ↓
Local URL Validation (is it a Yoto URL?)
    ↓
Card Type Classification (physical / digital / command / etc.)
    ↓
Server API Call (linkUrl) — validates signature
    ↓
Card JSON Download/Load (metadata)
    ↓
Content Cache Check (is audio already on SD?)
    ↓
PLAY or FAIL
```

**Critical finding:** Unlike the APK, the firmware **does perform local URL validation** before contacting the server. However, signature validation is still delegated to the server.

---

## 2. NFC Detection & URL Reading

### NFC Hardware

The firmware uses the **STMicroelectronics CR95HF** NFC controller:

```
"I (%lu) %s: Initialising CR95HF NFC chip..."
"nfc_hal_gate"
"nfc_poll_task"
"nfc_hal_read_card()"
"nfc_hal_read_carduid()"
```

### Card Detection Flow

```c
// Pseudocode inferred from firmware strings
void nfc_poll_task() {
    while (1) {
        if (cr95hf_drv_card_present()) {
            // Read UID
            char uid[16];
            nfc_hal_read_carduid(uid);
            
            // Read NDEF message
            char url[256];
            if (nfc_hal_read_card(url, sizeof(url)) == OK) {
                // Parse URL from NDEF record
                if (strlen(url) > 0) {
                    ESP_LOGI("NFC", "Read NFC UID=%s, URL=%s", uid, url);
                }
            }
        }
    }
}
```

### URL Change Detection

The firmware polls the NFC reader at 4Hz and detects when a card is swapped:

```
"E (%lu) %s: NFC read value changed! UID=%s, URL=%s"
"E (%lu) %s: Reading NFC %d times (@4Hz) & flagging any discrepancies"
"E (%lu) %s: NFC read test complete. %d uid/url change(s), %d url error(s)"
```

---

## 3. Local URL Validation

### Step 1: Empty URL Check

If the NDEF read returns an empty or invalid URL:

```
"W (%lu) %s: %s: _nfc_url is empty (or invalid) string, so ignoring"
```

The player **silently ignores** cards with empty/invalid URLs. No error is shown to the user.

### Step 2: URL Format Validation

The firmware validates that the URL is a valid Yoto URL:

```
"E (%lu) %s: Read invalid URL from card: %s"
"E (%lu) %s: NFC attempt %d - UID=%s, INVALID URL=%s"
"E (%lu) %s: Error parse url %s"
"W (%lu) %s: %s: http_parser_parse_url failed with errno = %d"
```

**Expected URL formats:**
- `https://yoto.io/<cardID>` (legacy)
- `https://share.yoto.co/p/<cardID>?p=<signature>` (current)

The firmware contains the string `"https://yoto.io/%s"` suggesting it constructs or validates against this pattern.

### Step 3: Card ID Extraction

```
"nfc_get_card_id"
```

The firmware extracts the `cardId` from the URL path for use as:
- Cache lookup key
- API request parameter
- Display metadata lookup

---

## 4. Card Type Classification

After reading the URL, the firmware classifies the card into one of six types:

| Card Type | Enum | Description |
|-----------|------|-------------|
| `eCT_NONE` | 0 | No card / empty |
| `eCT_PHYSICAL` | 1 | Physical NFC card (official or MYO) |
| `eCT_DIGITAL` | 2 | Digital card (app-initiated, no NFC) |
| `eCT_COMMAND` | 3 | Command card (system commands) |
| `eCT_ALARM` | 4 | Alarm card (timer/wake-up) |
| `eCT_RHB_PRESS` | 5 | Right-hand button press |

```
"I (%lu) %s: %s : inserted card type=eCT_NONE"
"I (%lu) %s: %s : inserted card type=eCT_PHYSICAL"
"I (%lu) %s: %s : inserted card type=eCT_DIGITAL"
"I (%lu) %s: %s : inserted card type=eCT_COMMAND"
"I (%lu) %s: %s : inserted card type=eCT_ALARM"
"I (%lu) %s: %s : inserted card type=eCT_RHB_PRESS"
"W (%lu) %s: %s: unknown CARD_TYPE 0x%x"
```

### Physical Cards

Physical cards (`eCT_PHYSICAL`) are the standard NFC cards users insert. These go through the full validation chain including server API calls.

### Command Cards

Command cards (`eCT_COMMAND`) trigger system actions rather than audio playback. They may not require server validation.

---

## 5. Server Validation via `linkUrl`

### API Endpoint

For physical cards, the firmware calls:

```
https://api.yotoplay.com/card/%s/linkUrl?uid=%02X%02X%02X%02X%02X%02X%02X&originalUrl=%s
```

**Parameters:**
- `%s` (first) — Card ID extracted from URL
- `%02X...` (7 bytes) — Device UID (player's unique identifier)
- `%s` (second) — **Full original URL from NFC tag including query params**

### Server Response Handling

| Response | Firmware Action |
|----------|-----------------|
| **Success (200)** | Receives card metadata + content download URLs |
| **Not Found (404)** | `"Card not recognised: %s"` — playback blocked |
| **Unauthorized (401)** | Authentication failure |
| **Server Error (500)** | Retry or fail |
| **No WiFi** | Falls back to cache (see below) |

### Key Observation

```
"D (%lu) %s: Card not recognised: %s"
"E (%lu) %s: Card not recognised: %s"
```

**The firmware distinguishes between "invalid URL" (local check) and "Card not recognised" (server response).** A card with a well-formed Yoto URL can still be rejected by the server if the signature is invalid or the card ID doesn't exist.

---

## 6. Card JSON Loading

### What is `card_json`?

After server validation, the player downloads or loads a `card_json` file containing:
- Card title, author, cover art URLs
- Chapter and track listings
- Content integrity hashes

```
"application/vnd.yoto.card.raw+json"
"CARD_JSON"
```

### Loading Paths

The firmware checks multiple locations for `card_json`:

1. **SD card cache:**
   ```
   "D (%lu) %s: card json found in SD for %s"
   "E (%lu) %s: card json not found in SD for %s and won't download it"
   ```

2. **VFS (Virtual File System):**
   ```
   "D (%lu) %s: card json will be downloaded to VFS to %s"
   ```

3. **Download from server:**
   ```
   "D (%lu) %s: card json will be downloaded to SD to %s"
   "I (%lu) %s: Downloading card file to SD %s/%s to %s"
   ```

### JSON Validation

```
"E (%lu) %s: Failed to parse card JSON"
"E (%lu) %s: Invalid card JSON: %s"
"E (%lu) %s: json card error: %s"
"E (%lu) %s: %s() Card json is not parsed"
"E (%lu) %s: %s: card not initialised, json parse error for file: %s"
```

If `card_json` parsing fails, the card is rejected.

---

## 7. Content Cache Check

### Local Content Storage

Audio files are stored on the SD card at:
```
/sdcard/<cardID>/          — per-card content directory
/sdcard/<cardID>/tracks/   — audio track files
/sdcard/<cardID>/cover/    — cover art
```

### Cache Hit vs Miss

```
"I (%lu) %s: Media %s is found in %s"      — Cache HIT
"I (%lu) %s: Media %s not found, downloading"  — Cache MISS
```

### Offline Playback

If content is cached, the player can play **without internet**:

```
"I (%lu) %s: No system time set yet and wifi is not connected but preloaded content exist"
```

If content is NOT cached and there's no WiFi:

```
"E (%lu) %s: No system time set yet and wifi is not connected and no preloaded content exist"
```

### Content Integrity

```
"W (%lu) %s: SHA256 incorrect %s vs %s"
"E (%lu) %s: Checksum failed. Calculated 0x%x read 0x%x"
"E (%lu) %s: Content read from file is not the content that was written to it!"
```

Downloaded content is validated against SHA256 hashes. Corrupted content is re-downloaded.

---

## 8. Playback Decision Tree

### Complete Flow

```
Card Inserted
    ↓
NFC Read: UID + URL
    ↓
[URL empty/invalid?]
    YES → Silently ignore ("_nfc_url is empty...")
    NO  → Continue
    ↓
[Parse URL?]
    FAIL → Log "Read invalid URL from card" → STOP
    OK   → Extract cardId
    ↓
Classify card type → eCT_PHYSICAL
    ↓
[WiFi connected?]
    YES → Call GET /card/{id}/linkUrl?uid={uid}&originalUrl={url}
          ├─ 200 OK → Load card_json → Check cache → PLAY
          ├─ 404    → "Card not recognised" → STOP
          └─ Error  → Retry or STOP
    NO  → [Content cached?]
          YES → Load cached card_json → PLAY (offline)
          NO  → "no preloaded content exist" → STOP
    ↓
[_wm_load_card]
    ↓
[_wm_play]
    ↓
Audio playback begins
```

### Walkman Module Functions

| Function | Purpose |
|----------|---------|
| `_wm_insert_card_blocking` | Handle card insertion event |
| `_wm_set_inserted_card_type` | Set card type enum |
| `_wm_load_card` | Load card metadata and content |
| `_wm_play` | Start audio playback |
| `_wm_select` | Select specific chapter/track |
| `_wm_activate` | Activate walkman module |
| `_wm_destroy_current` | Stop current playback |

---

## 9. Anti-Cloning Measures

### What the Firmware DOES Check

| Check | Location | Result if Failed |
|-------|----------|------------------|
| URL format | Local | Silently ignored |
| URL parsability | Local | "Read invalid URL from card" |
| Card JSON validity | Local | "Invalid card JSON" |
| Content SHA256 | Local | Re-download or fail |
| Server signature | `linkUrl` API | "Card not recognised" |
| Content integrity | Local | "SHA256 incorrect" |

### What the Firmware Does NOT Check

| Check | Evidence |
|-------|----------|
| **UID whitelist** | No whitelist strings found |
| **Local signature verification** | No HMAC/crypto verification for card signatures |
| **Card type lock** | No evidence of factory-only card types |
| **Write protection check** | No check for locked vs unlocked tags |

### The `SOFT_TRAP` Mechanism

```
"W (%lu) %s: SOFT_TRAP card (custom content item) flagged by HAL: ejecting it now"
```

This is **not** an anti-cloning measure. It appears to be a safeguard for **custom button (CB) content items** that are flagged as problematic by the Hardware Abstraction Layer (HAL). It ejects cards with corrupted or invalid custom content configurations, not cloned cards.

### Cloning Implications

Based on the firmware analysis:

1. **A cloned card with a valid Yoto URL and signature** will pass all local checks
2. The server `linkUrl` endpoint is the gatekeeper — it validates the signature
3. **If content is already cached**, the player can play offline without server contact
4. **For new content**, the server must validate the signature before returning download URLs
5. The firmware does NOT check UID against any whitelist

---

## 10. Key Findings

### Server-Side Signature Validation Confirmed

The firmware explicitly sends the **full original URL including query parameters** to the server:

```
https://api.yotoplay.com/card/%s/linkUrl?uid=%02X...&originalUrl=%s
```

This proves the signature is validated **server-side only**. The firmware itself cannot validate signatures.

### Local URL Validation Exists

Unlike the APK (which has no client-side URL validation in the write flow), the **firmware DOES validate URLs locally** before contacting the server:
- Empty URLs are silently ignored
- Unparseable URLs log "Read invalid URL from card"
- Only URLs containing `yoto.io` or similar patterns proceed

### No UID Whitelist

There is **no evidence** of UID-based whitelisting or blacklisting in the firmware. The UID is sent to the server but no local validation occurs.

### Offline Playback is Cache-Based

Once content is downloaded, the player uses the **card ID as a cache key**. It does not re-validate signatures for cached content. This means:
- A cloned card with a valid signature works for cached content
- A cloned card with an invalid signature fails for new content (server rejects)

### Card State Persistence

The firmware saves card state to disk:

```
"D (%lu) %s: Saving card state: %s/%s/%s/%u/%u/%u/%ld/%u/%ld"
"_wmh_card_state_save_file"
```

This includes playback position, chapter/track, and other metadata.

---

## Relevant Firmware Strings Summary

### NFC Reading
```
"Read NFC UID=%s, URL=%s"
"New card UID=%s, URL=%s"
"NFC read value changed! UID=%s, URL=%s"
"_nfc_url is empty (or invalid) string, so ignoring"
```

### URL Validation
```
"Read invalid URL from card: %s"
"NFC attempt %d - UID=%s, INVALID URL=%s"
"Error parse url %s"
"http_parser_parse_url failed with errno = %d"
```

### Server API
```
"https://api.yotoplay.com/card/%s/linkUrl?uid=%02X...&originalUrl=%s"
"Card not recognised: %s"
"request url %s"
"Failed to get media download url"
```

### Card JSON
```
"card json found in SD for %s"
"card json will be downloaded to SD to %s"
"Failed to parse card JSON"
"Invalid card JSON: %s"
"Valid card status is loaded"
```

### Content Cache
```
"Media %s is found in %s"
"Media %s not found, downloading"
"SHA256 incorrect %s vs %s"
"Content is not valid"
```

### Walkman Module
```
"_wm_insert_card_blocking"
"_wm_set_inserted_card_type"
"_wm_load_card"
"_wm_play"
"Card %s loaded from %s"
"Card is in preview mode"
```

---

*Last updated: 2026-06-06*
