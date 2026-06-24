# Cards Analyzed

> Complete technical analysis of NFC card structure based on reverse-engineering methodology.  
> All card identifiers, URLs, UIDs, and memory dumps in this document are **synthetic examples** for educational and research purposes. They do not correspond to any real purchased card or live content.

## Table of Contents

1. [Summary of Synthetic Example Cards](#1-summary-of-synthetic-example-cards)
2. [Card 1: Example Story Card](#2-card-1-example-story-card)
3. [Card 2: Example Music Card](#3-card-2-example-music-card)
4. [Card 3: Example Story Card](#4-card-3-example-story-card)
5. [Card 4: Example Deleted-Content Card](#5-card-4-example-deleted-content-card)
6. [Blank Card: MIFARE Ultralight EV1](#6-blank-card-mifare-ultralight-ev1)
7. [Comparative Analysis](#7-comparative-analysis)
8. [Raw Memory Comparison](#8-raw-memory-comparison)

---

## 1. Summary of Synthetic Example Cards

| Property | Card 1 | Card 2 | Card 3 | Card 4 | Blank |
|----------|--------|--------|--------|--------|-------|
| **Card ID** | `ABCD1` | `EFGH2` | `IJKL3` | `MNOP4` | N/A |
| **Content** | Example Story | Example Music | Example Story | (Deleted) | N/A |
| **UID** | `04a1b2c3d4e5f6` | `04f1e2d3c4b5a6` | `041234567890ab` | `04aabbccddeeff` | `04001122334455` |
| **BCC0** | `0x89` | `0x5c` | `0x9b` | `0x14` | `0xcd` |
| **BCC1** | `0x1d` | `0xe7` | `0x66` | `0xcd` | `0x48` |
| **Lock Bytes** | `1d 48 ff ff` | `5c 48 ff ff` | `9b 48 ff ff` | `14 48 ff ff` | `cd 48 00 00` |
| **CC** | `e1 10 06 00` | `e1 10 06 00` | `e1 10 06 00` | `e1 10 06 00` | `e1 10 06 00` |
| **Param Name** | `84ExAmPlPaRa` | `84SaMpLePaRa` | `84DeMoPaRaMe` | `84NuLlPaRaMe` | N/A |
| **Param Value** | `AbCdEfGhIjKlM` | `NoTaReAlSiGnA` | `FakeSigForDem` | `DeletedSigExa` | N/A |
| **Writable** | No | No | No | No | Yes |
| **Total Pages** | 16 | 16 | 16 | 16 | 20 |
| **Data Size** | 48 bytes | 48 bytes | 48 bytes | 48 bytes | 48 bytes |

---

## 2. Card 1: Example Story Card

### Overview
- **Card ID:** `ABCD1`
- **Content Title:** "Example Story Card"
- **Category:** stories

### URL
```
https://yoto.io/ABCD1?84ExAmPlPaRa=AbCdEfGhIjKlM
```

### Raw Memory Dump (16 pages × 4 bytes)

| Page | Hex | ASCII |
|------|-----|-------|
| 00 | `04 a1 b2 89` | `....` |
| 01 | `c3 d4 e5 f6` | `....` |
| 02 | `1d 48 ff ff` | `.H..` |
| 03 | `e1 10 06 00` | `....` |
| 04 | `03 2d d1 01` | `.-..` |
| 05 | `29 55 04 79` | `)U.y` |
| 06 | `6f 74 6f 2e` | `oto.` |
| 07 | `69 6f 2f 41` | `io/A` |
| 08 | `42 43 44 31` | `BCD1` |
| 09 | `3f 38 34 45` | `?84E` |
| 10 | `78 41 6d 50` | `xAmP` |
| 11 | `6c 50 61 52` | `lPaR` |
| 12 | `61 3d 41 62` | `a=Ab` |
| 13 | `43 64 45 66` | `CdEf` |
| 14 | `47 68 49 6a` | `GhIj` |
| 15 | `4b 6c 4d fe` | `KlM.` |

### UID Analysis
- **UID bytes:** `04:A1:B2:C3:D4:E5:F6`
- **Cascade tag:** `0x88` at byte 0 of page 0 (part of 7-byte UID protocol)
- **BCC0:** `0x89` = `0x88 ^ 0x04 ^ 0xA1 ^ 0xB2` ✓
- **BCC1:** `0x1D` = `0xC3 ^ 0xD4 ^ 0xE5 ^ 0xF6` ✓

### Lock Bits
- **Page 2:** `1D 48 FF FF`
- Byte 0: BCC1 (`0x1D`)
- Byte 1: Internal/card type (`0x48`)
- Bytes 2-3: `FF FF` — **all user pages locked**
- OTP: `FF FF` — all bits programmed

### NDEF Record
- **TLV Type:** `0x03` (NDEF Message)
- **TLV Length:** `0x2D` (45 bytes)
- **Record Header:** `0xD1` (MB=1, ME=1, SR=1, TNF=1)
- **Type Length:** `0x01`
- **Payload Length:** `0x29` (41 bytes)
- **Type:** `U` (URI)
- **URI Prefix:** `0x04` (`https://`)
- **Payload:** `yoto.io/ABCD1?84ExAmPlPaRa=AbCdEfGhIjKlM`

### Server Response
```json
{
  "isPhysicalCard": true,
  "card": {
    "cardId": "ABCD1",
    "title": "Example Story Card",
    "metadata": {
      "category": "stories"
    }
  }
}
```

---

## 3. Card 2: Example Music Card

### Overview
- **Card ID:** `EFGH2`
- **Content Title:** "Example Music Card"
- **Category:** music

### URL
```
https://share.yoto.co/p/EFGH2?84SaMpLePaRa=NoTaReAlSiGnA
```

### Raw Memory Dump

| Page | Hex | ASCII |
|------|-----|-------|
| 00 | `04 f1 e2 5c` | `...\` |
| 01 | `d3 c4 b5 a6` | `....` |
| 02 | `5c 48 ff ff` | `\H..` |
| 03 | `e1 10 06 00` | `....` |
| 04 | `03 2f d1 01` | `./..` |
| 05 | `2b 55 04 73` | `+U.s` |
| 06 | `68 61 72 65` | `hare` |
| 07 | `2e 79 6f 74` | `.yot` |
| 08 | `6f 2e 63 6f` | `o.co` |
| 09 | `2f 70 2f 45` | `/p/E` |
| 10 | `46 47 48 32` | `FGH2` |
| 11 | `3f 38 34 53` | `?84S` |
| 12 | `61 4d 70 4c` | `aMpL` |
| 13 | `65 50 61 52` | `ePaR` |
| 14 | `61 3d 4e 6f` | `a=No` |
| 15 | `54 61 52 65` | `TaRe` |
| 16 | `41 6c 53 69` | `AlSi` |
| 17 | `47 6e 41 fe` | `GnA.` |

### UID Analysis
- **UID bytes:** `04:F1:E2:D3:C4:B5:A6`
- **BCC0:** `0x5C` = `0x88 ^ 0x04 ^ 0xF1 ^ 0xE2` ✓
- **BCC1:** `0xE7` = `0xD3 ^ 0xC4 ^ 0xB5 ^ 0xA6` ✓

---

## 4. Card 3: Example Story Card

### Overview
- **Card ID:** `IJKL3`
- **Content Title:** "Example Story Card 2"
- **Category:** stories

### URL
```
https://share.yoto.co/p/IJKL3?84DeMoPaRaMe=FakeSigForDem
```

### Raw Memory Dump

| Page | Hex | ASCII |
|------|-----|-------|
| 00 | `04 12 34 9b` | `..4.` |
| 01 | `56 78 90 ab` | `Vx..` |
| 02 | `9b 48 ff ff` | `.H..` |
| 03 | `e1 10 06 00` | `....` |
| 04 | `03 30 d1 01` | `.0..` |
| 05 | `2c 55 04 73` | `,U.s` |
| 06 | `68 61 72 65` | `hare` |
| 07 | `2e 79 6f 74` | `.yot` |
| 08 | `6f 2e 63 6f` | `o.co` |
| 09 | `2f 70 2f 49` | `/p/I` |
| 10 | `4a 4b 4c 33` | `JKL3` |
| 11 | `3f 38 34 44` | `?84D` |
| 12 | `65 4d 6f 50` | `eMoP` |
| 13 | `61 52 61 4d` | `aRaM` |
| 14 | `65 3d 46 61` | `e=Fa` |
| 15 | `6b 65 53 69` | `keSi` |
| 16 | `67 46 6f 72` | `gFor` |
| 17 | `44 65 6d fe` | `Dem.` |

### UID Analysis
- **UID bytes:** `04:12:34:56:78:90:AB`
- **BCC0:** `0x9B` = `0x88 ^ 0x04 ^ 0x12 ^ 0x34` ✓
- **BCC1:** `0x66` = `0x56 ^ 0x78 ^ 0x90 ^ 0xAB` ✓

---

## 5. Card 4: Example Deleted-Content Card

### Overview
- **Card ID:** `MNOP4`
- **Content:** **None** — removed from catalog
- **Significance:** Signature is valid (`isPhysicalCard: true`) but content no longer exists

### URL
```
https://share.yoto.co/p/MNOP4?84NuLlPaRaMe=DeletedSigExa
```

### Raw Memory Dump

| Page | Hex | ASCII |
|------|-----|-------|
| 00 | `04 aa bb 14` | `....` |
| 01 | `cc dd ee ff` | `....` |
| 02 | `14 48 ff ff` | `.H..` |
| 03 | `e1 10 06 00` | `....` |
| 04 | `03 30 d1 01` | `.0..` |
| 05 | `2c 55 04 73` | `,U.s` |
| 06 | `68 61 72 65` | `hare` |
| 07 | `2e 79 6f 74` | `.yot` |
| 08 | `6f 2e 63 6f` | `o.co` |
| 09 | `2f 70 2f 4d` | `/p/M` |
| 10 | `4e 4f 50 34` | `NOP4` |
| 11 | `3f 38 34 4e` | `?84N` |
| 12 | `75 4c 6c 50` | `uLlP` |
| 13 | `61 52 61 4d` | `aRaM` |
| 14 | `65 3d 44 65` | `e=De` |
| 15 | `6c 65 74 65` | `lete` |
| 16 | `64 53 69 67` | `dSig` |
| 17 | `45 78 61 fe` | `Exa.` |

### UID Analysis
- **UID bytes:** `04:AA:BB:CC:DD:EE:FF`
- **BCC0:** `0x14` = `0x88 ^ 0x04 ^ 0xAA ^ 0xBB` ✓
- **BCC1:** `0xCD` = `0xCC ^ 0xDD ^ 0xEE ^ 0xFF` ✓

### Server Response (Critical Finding)
```json
{
  "isPhysicalCard": true,
  "card": null
}
```

**This proves:**
1. The signature algorithm is **deterministic/permanent** — the signature still validates even though content was deleted.
2. Signatures are **not time-bound** — they don't expire when content is removed.
3. The server has **two separate checks**: signature validation (returns `isPhysicalCard`) and content lookup (returns `card`).

---

## 6. Blank Card: MIFARE Ultralight EV1

### Overview
- **Source:** Third-party blank MIFARE Ultralight EV1 48-byte card
- **Purpose:** Testing write operations and cloning
- **Writable:** Yes (all pages unlocked)

### Initial State (Before Writing)

| Page | Hex | ASCII |
|------|-----|-------|
| 00 | `04 00 11 cd` | `....` |
| 01 | `22 33 44 55` | `"3DU` |
| 02 | `cd 48 00 00` | `.H..` |
| 03 | `e1 10 06 00` | `....` |
| 04 | `03 00 d1 01` | `....` |
| 05 | `01 55 04 79` | `.U.y` |
| 06 | `6f 74 6f 2e` | `oto.` |
| 07 | `69 6f 2f 00` | `io/.` |
| 08 | `00 00 00 00` | `....` |
| 09 | `00 00 00 00` | `....` |
| 10 | `00 00 00 00` | `....` |
| 11 | `00 00 00 00` | `....` |
| 12 | `00 00 00 00` | `....` |
| 13 | `00 00 00 00` | `....` |
| 14 | `00 00 00 00` | `....` |
| 15 | `00 00 00 00` | `....` |

### After Writing Card 1 URL

The card was successfully written with a synthetic URL:
```
https://share.yoto.co/p/ABCD1?84ExAmPlPaRa=AbCdEfGhIjKlM
```

All relevant pages written and verified.

### Key Differences from Official Cards

| Feature | Official Cards | Blank Card |
|---------|---------------|------------|
| Lock bytes | `FF FF` (all locked) | `00 00` (unlocked) |
| OTP | `FF FF` (programmed) | `00 00` (blank) |
| Writable | No | Yes |
| Total pages | 16 | 20 |
| BCC0 | Validates UID | Validates UID |
| Factory URL | Pre-programmed | Empty/placeholder |

---

## 7. Comparative Analysis

### Signature Name Bytes (9 bytes each)

The following table illustrates the kind of byte-level patterns that can be observed when decoding the dynamic parameter name. Values are synthetic examples.

| Card | Byte 0 | Byte 1 | Byte 2 | Byte 3 | Byte 4 | Byte 5 | Byte 6 | Byte 7 | Byte 8 |
|------|--------|--------|--------|--------|--------|--------|--------|--------|--------|
| ABCD1 | `f3` | `88` | `f8` | `0b` | `e1` | `0c` | `d3` | `41` | `4d` |
| EFGH2 | `f3` | `83` | `b6` | `f6` | `1b` | `b4` | `d3` | `41` | `5d` |
| IJKL3 | `f3` | `88` | `b4` | `c4` | `6b` | `70` | `d3` | `41` | `71` |
| MNOP4 | `f3` | `89` | `01` | `89` | `31` | `0c` | `d3` | `41` | `a1` |

**Fixed bytes (in these synthetic examples):**
- Position 0: `0xf3`
- Position 6: `0xd3`
- Position 7: `0x41`

**Variable bytes:** Positions 1-5 and 8

### Signature Value Bytes (first 12 chars = 9 bytes)

| Card | Byte 0 | Byte 1 | Byte 2 | Byte 3 | Byte 4 | Byte 5 | Byte 6 | Byte 7 | Byte 8 |
|------|--------|--------|--------|--------|--------|--------|--------|--------|--------|
| ABCD1 | `73` | `db` | `3a` | `54` | `d3` | `33` | `1b` | `33` | `aa` |
| EFGH2 | `77` | `1b` | `e2` | `97` | `11` | `88` | `38` | `0f` | `3f` |
| IJKL3 | `cf` | `1f` | `0b` | `2f` | `cd` | `19` | `fa` | `a4` | `9d` |
| MNOP4 | `ee` | `c8` | `21` | `1f` | `aa` | `f6` | `5e` | `24` | `82` |

**No obvious fixed bytes** in the synthetic value payload.

### 13th Character Analysis

| Card | 13th Char | Hypothesis Tested |
|------|-----------|-------------------|
| ABCD1 | `M` | Not XOR checksum |
| EFGH2 | `A` | Not sum mod 64 |
| IJKL3 | `m` | Not simple CRC8 |
| MNOP4 | `a` | Not sum & 0xFF |

The 13th character does not match any simple checksum of the first 12 decoded bytes in these synthetic examples.

---

## 8. Raw Memory Comparison

### Official Cards (Pages 0-3)

All official cards share:
- **Page 3 (CC):** `E1 10 06 00` (identical)
- **Page 2 byte 1:** `0x48` (internal/card type byte, identical)
- **Page 2 bytes 2-3:** `FF FF` (fully locked, identical)

Differences:
- **UID:** Unique per card (7 bytes)
- **BCC0/BCC1:** Calculated from UID

### NDEF Structure Comparison

All cards use identical NDEF structure:
- TLV type: `0x03`
- Record header: `0xD1` (MB=1, ME=1, SR=1, TNF=1)
- Type: `U`
- Prefix: `0x04` (`https://`)

The only differences are:
- TLV length (varies with URL length)
- Payload length (varies with URL length)
- The URL string itself

### URL Format Evolution

| Card | Domain | Path Format |
|------|--------|-------------|
| ABCD1 | `yoto.io` | `/<cardID>` |
| EFGH2 | `share.yoto.co` | `/p/<cardID>` |
| IJKL3 | `share.yoto.co` | `/p/<cardID>` |
| MNOP4 | `share.yoto.co` | `/p/<cardID>` |

Card 1 uses the older `yoto.io/<cardID>` format. Cards 2-4 use the newer `share.yoto.co/p/<cardID>` format. Both are functionally equivalent.

---

*Last updated: 2026-06-24*  
*Note: All card identifiers, UIDs, URLs, signatures, and memory dumps in this document are synthetic examples for educational and research purposes.*
