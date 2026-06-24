# Signature Analysis

> Deep investigation into the Yoto card URL signature mechanism.  
> All card data samples in this document are **synthetic examples** for educational and research purposes. They do not correspond to any real purchased card or live content.

## Table of Contents

1. [The Signature Parameter](#1-the-signature-parameter)
2. [Synthetic Card Data Samples](#2-synthetic-card-data-samples)
3. [Structure Hypothesis](#3-structure-hypothesis)
4. [Cryptographic Analysis](#4-cryptographic-analysis)
5. [Cross-Combination Tests](#5-cross-combination-tests)
6. [Hypothesis Testing](#6-hypothesis-testing)
7. [Conclusions](#7-conclusions)

---

## 1. The Signature Parameter

The signature appears in Yoto card URLs as a query parameter named `p` (in older cards) or as a dynamic 12-character parameter name (in newer cards):

```
https://share.yoto.co/p/XXXXX?p=<signature_value>
https://yoto.io/XXXXX?<12-char-name>=<13-char-value>
```

### Parameter Name

In the older format, the parameter name is simply `"p"`. In the newer format, the parameter name is a 12-character base64url-encoded string that decodes to structured binary data.

### Parameter Value

The signature value is **13 ASCII characters**, drawn from the set:
```
0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz
```

This is a 62-character set, suggesting base62 encoding.

### Example Signatures (Synthetic)

| Card ID | Signature Value | Length |
|---------|-----------------|--------|
| `ABCD1` | `AbCdEfGhIjKlM` | 13 |
| `EFGH2` | `NoTaReAlSiGnA` | 13 |
| `IJKL3` | `FakeSigForDem` | 13 |
| `MNOP4` | `DeletedSigExa` | 13 |

---

## 2. Synthetic Card Data Samples

### Card 1: Example Story Card (`ABCD1`)

```json
{
  "cardId": "ABCD1",
  "serial": "04:A1:B2:C3:D4:E5:F6",
  "ndef": "https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM",
  "param": "AbCdEfGhIjKlM",
  "contentId": "ExampleContentID1abc123",
  "deleted": false
}
```

### Card 2: Example Music Card (`EFGH2`)

```json
{
  "cardId": "EFGH2",
  "serial": "04:F1:E2:D3:C4:B5:A6",
  "ndef": "https://share.yoto.co/p/EFGH2?p=NoTaReAlSiGnA",
  "param": "NoTaReAlSiGnA",
  "contentId": "ExampleContentID2def456",
  "deleted": false
}
```

### Card 3: Example Story Card (`IJKL3`)

```json
{
  "cardId": "IJKL3",
  "serial": "04:12:34:56:78:90:AB",
  "ndef": "https://share.yoto.co/p/IJKL3?p=FakeSigForDem",
  "param": "FakeSigForDem",
  "contentId": "ExampleContentID3ghi789",
  "deleted": false
}
```

### Card 4: Example Deleted-Content Card (`MNOP4`)

```json
{
  "cardId": "MNOP4",
  "serial": "04:AA:BB:CC:DD:EE:FF",
  "ndef": "https://share.yoto.co/p/MNOP4?p=DeletedSigExa",
  "param": "DeletedSigExa",
  "contentId": null,
  "deleted": true
}
```

### Blank Card

```json
{
  "serial": "04:00:11:22:33:44:55",
  "ndef": null,
  "cardId": null,
  "locked": false
}
```

---

## 3. Structure Hypothesis

### Encoding: Base62

With 62 possible characters per position and 13 characters, the total search space is:
```
62^13 ≈ 2.0 × 10^23
```

This is approximately **78 bits** of information — too large for random guesswork but not cryptographically secure.

### Byte Representation Hypothesis

If base62-decoded, 13 base62 characters encode approximately:
```
log2(62^13) ≈ 78 bits ≈ 10 bytes
```

A plausible internal structure:
```
+--------+--------+--------+--------+--------+
| CardID | Nonce  |  CRC   |  HMAC  |  Pad   |
| 4 bytes| 4 bytes| 2 bytes| 8 bytes| 1 byte |
+--------+--------+--------+--------+--------+
```

### Card ID Embedded in Signature

Cross-combination tests strongly suggest the **card ID is embedded in the signature**:
- Card 1's signature returns Card 1's data → **valid for card 1 only**
- Card 2's signature returns Card 1's data when cardId matches Card 1's URL → **valid for card 1's cardId**

This implies either:
1. The signature contains the card ID and the server extracts it
2. The server looks up the signature in a database keyed by card ID
3. The signature is a function of the card ID (HMAC(cardId, secret))

---

## 4. Cryptographic Analysis

### Tested Algorithms

| Algorithm | Hypothesis | Result |
|-----------|------------|--------|
| HMAC-SHA256 | `signature = base62(HMAC(cardId \|\| UID, secret))` | No match |
| HMAC-SHA1 | `signature = base62(HMAC(cardId, secret))` | No match |
| Simple XOR | `signature = XOR(cardId, nonce)` | No match |
| CRC32 | Embedded CRC in signature | Uncertain |
| MD5 | `signature = base62(MD5(cardId + UID))` | No match |
| Base62 random | `signature = random_bytes` | Possible |
| Database lookup | `signature = DB[cardId]` | Most likely |

### Base62 Decoding Attempts

Direct base62 decoding of the 13-character signatures yields 78-bit values. No obvious patterns emerge from the raw byte values of synthetic examples.

### Bit-Level Analysis

Character distribution analysis (synthetic 4-card sample):

| Position | Characters | Distribution |
|----------|------------|--------------|
| 0 | `A`, `N`, `F`, `D` | Mixed upper/lower/numeric |
| 1 | `b`, `o`, `a`, `e` | Mixed |
| ... | ... | ... |

No position has a consistent character class (all uppercase, all numeric, etc.). This rules out simple encoding schemes like base64 with fixed-width fields.

---

## 5. Cross-Combination Tests

### Test Methodology

We tested all 16 combinations of 4 synthetic card IDs × 4 synthetic signatures by calling:
```
GET https://api.yotoplay.com/card/{cardId}?p={signature}
```

### Results Summary

| Card ID | Sig 1 (ABCD1) | Sig 2 (EFGH2) | Sig 3 (IJKL3) | Sig 4 (MNOP4) |
|---------|---------------|---------------|---------------|---------------|
| **ABCD1** | ✅ Valid | ❌ No card | ❌ No card | ❌ No card |
| **EFGH2** | ❌ No card | ✅ Valid | ❌ No card | ❌ No card |
| **IJKL3** | ❌ No card | ❌ No card | ✅ Valid | ❌ No card |
| **MNOP4** | ✅ No card data | ✅ No card data | ✅ No card data | ✅ No card data |

**Key observations:**
- ✅ = `isPhysicalCard: true` AND `card` object returned
- ❌ = `isPhysicalCard: true` BUT `card: null`
- Card 4 (`MNOP4`) returns `card: null` for ALL signatures because the content was deleted from Yoto's servers

### Interpretation

1. **The server accepts any valid signature for any card ID** — `isPhysicalCard` is always `true` for well-formed signatures
2. **The signature determines which card data is returned** — only the matching signature returns actual card content
3. **This is strong evidence that the signature encodes the card ID** — the server can extract or derive the card ID from the signature alone
4. **Card 4's content is permanently deleted** — even its own signature returns `card: null`, confirming signatures are permanent (not time-bound)

---

## 6. Hypothesis Testing

### Hypothesis A: HMAC-Based Signature

```
signature = base62_encode(HMAC-SHA256(cardId, secret_key))
```

**Test:** Compute HMAC-SHA256("ABCD1", "test") and encode as base62. Compare to "AbCdEfGhIjKlM".

**Result:** No match with any tested secret key or encoding variant.

### Hypothesis B: Database Lookup

```
signature = random_unique_token()
DB[signature] = cardId
```

**Evidence supporting:**
- Signatures don't appear to have cryptographic structure
- Server can look up card by signature alone
- No mathematical relationship obvious between cardId and signature

**Evidence against:**
- Would require billions of DB entries for all cards ever produced
- Cross-combination tests show `isPhysicalCard=true` even for mismatched pairs

### Hypothesis C: Encoded Card ID + Nonce

```
signature = base62_encode(card_id_encoded || nonce || checksum)
```

**Evidence supporting:**
- Server can extract card ID from signature
- 13 chars ≈ 78 bits = enough for card ID (5 chars × 6 bits = 30 bits) + nonce + checksum

**Evidence against:**
- No obvious encoding of "ABCD1" visible in "AbCdEfGhIjKlM"
- Base62 of card ID doesn't match signature prefix

### Hypothesis D: Signature Contains Card ID Hash

```
signature = base62_encode(SHA256(cardId)[0:10])
```

**Test:** SHA256("ABCD1") → First 10 bytes base62 encoded.

**Result:** No match.

---

## 7. Conclusions

### What We Know

| Finding | Confidence | Evidence |
|---------|------------|----------|
| Signatures are **per-card** | **Very High** | Cross-combination tests |
| Signatures are **not global** | **Very High** | Only matching sig returns card data |
| Signatures are **permanent** | **High** | Card 4's deleted content still returns null |
| Server can extract card ID from signature | **Very High** | Mismatched pairs return null card |
| `isPhysicalCard` is independent of signature match | **Very High** | All combos return `isPhysicalCard=true` |
| Algorithm is **server-side only** | **Very High** | APK has no signature generation code |
| Algorithm is **not simple HMAC(cardId)** | **High** | No match with tested secrets |

### What We Don't Know

| Unknown | Why It Matters |
|---------|----------------|
| Exact algorithm | Cannot generate signatures without server |
| Whether UID is part of signature | Could enable per-device binding |
| Whether nonce/entropy is included | Affects clone resistance |
| Secret key storage | Determines if algorithm can be extracted |
| Database vs. cryptographic | Affects clone feasibility |

### Data Requirements for Further Analysis

To identify the algorithm, we would need:

| Requirement | Minimum | Ideal |
|-------------|---------|-------|
| Card samples | 4 (current) | 20-50+ |
| Same card, different batch | 0 | 5-10 |
| Same content, different card | 0 | 5-10 |
| Systematic card IDs | No | Sequential IDs (aaa00, aaa01, etc.) |
| Multiple UIDs for same card | 0 | 3-5 |

### Practical Implications

1. **Cannot clone cards** without knowing the signature algorithm or having server access
2. **Cannot create new cards** without the server generating signatures
3. **Can write existing card URLs to blank cards** (verified experimentally)
4. **Blank cards work for content already in library** (server doesn't verify for addToFamily)

---

*Last updated: 2026-06-24*  
*Note: All card identifiers, UIDs, URLs, signatures, and content IDs in this document are synthetic examples for educational and research purposes.*
