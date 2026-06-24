# Yoto Card URL Signature Format — Analysis

> **Purpose:** Educational overview of the Yoto URL signing format observed during reverse-engineering research.  
> **Note:** Specific card IDs, URLs, batch groupings, and byte values in this document are **synthetic examples** for illustrative purposes. They do not correspond to any real purchased card or live content. The high-level structural findings are consistent with observations from research.

---

## Executive Summary

Yoto has migrated from an older `?p=` signature format to a newer `?NAME=VALUE` format.

| Aspect | Old Format | New Format |
|--------|-----------|------------|
| Example | `?p=AbCdEfGhIjKlM` | `?84ExAmPlPaRa=AbCdEfGhIjKlM` |
| Param name | Fixed (`p`) | Dynamic (12 chars, card-specific) |
| Param value | 13 chars | 13 chars |
| Base URL | `share.yoto.co/p/{id}` | `yoto.io/{id}` → redirects to share.yoto.co |
| API endpoint | `api.yotoplay.com/card/{id}?p=` | Validation via share.yoto.co HTML/API |
| Status | Deprecated — returns errors | Active — used by newer cards |

**Key finding:** The parameter **name** is not random — it is **base64url-encoded structured binary data** (9 bytes). The parameter **value** contains **base64url-encoded data** in its first 12 chars (9 bytes) plus a 13th char whose purpose remains unidentified. The signature is **cryptographically bound** to the card ID; any mutation of name, value, or card ID causes validation to fail.

**The signing algorithm is server-side only and cannot be forged** without access to Yoto's signing key(s).

---

## 1. URL Structure

### New Format

```
https://yoto.io/{cardId}?{12-char-param-name}={13-char-param-value}
```

Example (synthetic):
```
https://yoto.io/ABCD1?84ExAmPlPaRa=AbCdEfGhIjKlM
```

This redirects (HTTP 302) to:
```
https://share.yoto.co/p/ABCD1?84ExAmPlPaRa=AbCdEfGhIjKlM
```

### Old Format (Deprecated)

```
https://share.yoto.co/p/{cardId}?p={13-char-signature}
```

Example (synthetic):
```
https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM
```

**Status:** Returns `isPhysicalCard=None` / no card metadata on share.yoto.co. The public API endpoint `api.yotoplay.com/card/{id}?p=` also returns 404 for tested cards.

---

## 2. Parameter Name Analysis

### Encoding

The parameter name is **exactly 12 characters** from the base64url alphabet (`A-Z`, `a-z`, `0-9`, `-`, `_`).

When decoded with base64url, every name produces **exactly 9 bytes**.

```python
name = "84ExAmPlPaRa"
decoded = base64.urlsafe_b64decode(name)  # => 9 bytes (synthetic example)
```

### Byte Structure

| Bytes | Content | Analysis |
|-------|---------|----------|
| 0 | Format marker | e.g. `0xf3` for `84`-prefixed names; `0x83` for `g4`-prefixed names |
| 1-4 | Variable data | May encode batch ID, timestamp, or card metadata |
| 5-8 | Variable data | Shows batch grouping patterns in observed data |

### Format Markers

| Prefix | Decoded byte 0 | Likely meaning |
|--------|---------------|----------------|
| `84` | `0xf3` | Version/format marker |
| `g4` | `0x83` | Distinct version/format marker |

The `0xf3` vs `0x83` difference is **not** a simple bit flip. They appear to be distinct format/version identifiers.

### Batch Grouping Patterns

In observed data, cards cluster into groups sharing common byte patterns in positions 5-8 of the decoded parameter name. The following table illustrates the *kind* of pattern observed; values are synthetic.

| Group bytes (synthetic) | Example cards | Count |
|-------------------------|---------------|-------|
| `0cd341xx` | ABCD1, EFGH2, IJKL3, MNOP4 | 4 |
| `b4d341xx` | QRST5, UVWX6, YZAB7 | 3 |

**Interpretation:** These groupings suggest that bytes 5-8 may encode a **batch or production run identifier**. Cards manufactured in the same batch may share the same prefix. The last 1-2 bytes within each group likely identify the specific card within that batch.

### Timestamp Hypothesis (Rejected)

Interpreting bytes 1-4 as little-endian uint32 produces values that fall within a plausible date range, but the distribution is too scattered and doesn't correlate with known card release dates. **No clear timestamp encoding was found.**

### Card ID Encoding (Rejected)

The card ID (base62-decoded) does **not** appear directly in the name bytes, nor was a simple XOR relationship found between the card ID and any 4-byte segment of the name.

---

## 3. Parameter Value Analysis

### Encoding

The parameter value is **exactly 13 characters** from the base64url alphabet.

**Critical finding:** The **first 12 characters** of every value cleanly decode via base64url to **exactly 9 bytes**. The 13th character does **not** form a valid base64 continuation (13 chars = 1 mod 4, which is invalid for base64).

```python
value = "AbCdEfGhIjKlM"
first_12 = value[:12]  # "AbCdEfGhIjKl"
decoded = base64.urlsafe_b64decode(first_12 + '==')  # => 9 bytes
# 13th char: "M" — does not continue the base64 stream
```

### Value Byte Patterns (first 12 chars decoded)

The decoded 9 bytes show **no obvious structure** — they appear uniformly random, consistent with a cryptographic signature or MAC:

- No null bytes (`0x00`)
- Only rare instances of `0xff`
- Byte distribution appears uniform (no significant bias)

### The 13th Character

| Property | Finding |
|----------|---------|
| Alphabet | Uses full base64url charset |
| Distribution | No significant clustering; appears random |
| Checksum hypothesis | **Rejected** — tested XOR, sum, CRC8, CRC32, Adler32, Fletcher-16; none matched more than a small fraction of observed cards |

**Leading hypotheses for the 13th char:**

1. **Truncated signature:** The value could be a 10-byte (80-bit) signature where 9 bytes are base64-encoded as 12 chars and the 10th byte's top 6 bits are encoded as the 13th char (2 bits discarded). This is awkward but technically possible.

2. **Checksum over a larger message:** The 13th char could be a 6-bit checksum computed over the combined name+value bytes, or over the card ID + name + value. Simple checksums failed, but a custom algorithm is possible.

3. **Version/rotation indicator:** The 13th char could indicate which signing key or algorithm version was used. However, observed cards from the same batch have different 13th chars, making this less likely.

4. **Separate data channel:** The 13th char could encode a separate 6-bit value (e.g., card type, region code) that is independent of the signature.

**Most likely:** The value is a **truncated or custom-encoded cryptographic signature** (e.g., HMAC-SHA256 truncated to ~80 bits and encoded in a non-standard way).

---

## 4. Validation Behavior

### share.yoto.co as Validation Oracle

The share.yoto.co page acts as a **signature validation oracle**. We tested multiple mutations:

| Test | Result |
|------|--------|
| Correct URL | `isPhysicalCard=True` + card metadata |
| Mutate 1 char in name | Fails (no `__NEXT_DATA__` or `card: null`) |
| Mutate 1 char in value | Fails |
| Swap name from card A → card B | Fails |
| Swap value from card A → card B | Fails |
| Swap both name+value from card A → card B | Fails |
| Use correct sig on wrong card ID | Fails |
| Remove query params entirely | Fails |
| Reverse value | Fails |

**Conclusion:** The signature is **cryptographically bound** to the card ID. Both the name and value are required, and they cannot be mixed between cards.

### "Not Found" vs Valid Content

Observed cards with valid signatures can return one of two states:

- Full card metadata (title, chapters, cover art, etc.)
- `card: null` with page title "Not found" — content has been delisted

This confirms: **the signature is permanent and independent of content availability**. A card's content can be deleted from Yoto's catalog, but the signature remains valid.

---

## 5. Signing Architecture

### Server-Side Only

- **APK:** The Yoto Android app does NOT generate signatures. It calls `GET /card/{id}/linkUrl/user?uid={uid}&originalUrl={url}` and the server returns a signed URL.
- **Firmware:** The player firmware does NOT validate signatures locally. It sends the full URL to `api.yotoplay.com/card/{id}/linkUrl?uid={uid}&originalUrl={url}` for server-side validation.
- **Web:** share.yoto.co validates signatures server-side before serving card metadata.

### Probable Signature Structure

Based on all evidence, the most likely signing architecture is:

```
Parameter Name  (12 chars = 9 bytes base64url)
  ├── Byte 0:     Format/version marker (e.g. 0xf3 or 0x83)
  ├── Bytes 1-4:  Batch/timestamp/metadata
  └── Bytes 5-8:  Batch ID + card index within batch

Parameter Value (13 chars)
  ├── Chars 1-12: base64url(9-byte cryptographic signature)
  └── Char 13:    Unknown — possibly truncation residue, checksum, or metadata

Validation:
  Server recomputes or looks up signature for (card_id, name_bytes)
  and compares against the provided value.
```

The signature algorithm is likely a **standard HMAC** (e.g., HMAC-SHA256) that is **truncated to ~78-80 bits** and encoded in a custom base64url variant. The signing key is stored server-side only.

---

## 6. Comparison: Official vs Custom vs MYO Cards

Observed cards use the **same signing format** regardless of type — there is no distinction between official, custom, or MYO cards at the URL signature level. The differences are:

| Type | Signature | Content on share.yoto.co |
|------|-----------|--------------------------|
| Official (active) | Valid `?NAME=VALUE` | Full metadata |
| Official (delisted) | Valid `?NAME=VALUE` | `card: null` ("Not found") |
| Custom | Valid `?NAME=VALUE` | Varies |
| MYO | Valid `?NAME=VALUE` | Varies |

---

## 7. Security Implications

### Cannot Forge Signatures

With limited data points and no access to the signing key, **signature forgery is computationally infeasible**. The signature space is ~78+ bits, far too large for brute force.

### Cloning Still Works

Since signatures are **per-card and permanent**, a valid card's URL (including signature) can be:
1. Copied to a blank MIFARE Ultralight card (verified in earlier testing)
2. Used until Yoto rotates signing keys or invalidates the specific signature

### No Downgrade to Old Format

The old `?p=` format is **no longer accepted** by share.yoto.co or the public API. Newer manufactured cards use the `?NAME=VALUE` format.

---

## 8. Open Questions

| Question | Status |
|----------|--------|
| Exact signing algorithm | **Unknown** — likely truncated HMAC, but algorithm and key are server-side |
| Purpose of 13th value char | **Unknown** — not a simple checksum; possibly truncation residue or metadata |
| Meaning of `0xf3` vs `0x83` format markers | **Partially understood** — distinct version/format identifiers |
| Encoding of bytes 1-4 | **Unknown** — not a simple timestamp or raw card ID |
| Whether signatures expire | **Unknown** — observed signatures remain valid |
| Key rotation strategy | **Unknown** — no evidence of rotation in observed data |

---

## 9. Tools & Methods

The analysis can be reproduced on any collected card URL corpus using standard Python:

```python
import base64

url = "https://yoto.io/ABCD1?84ExAmPlPaRa=AbCdEfGhIjKlM"
query = url.split('?')[1]
name, value = query.split('=')

# Decode parameter name (12 chars -> 9 bytes)
name_decoded = base64.urlsafe_b64decode(name + '=' * (4 - len(name) % 4))
print(f"Name: {name} -> {name_decoded.hex()}")

# Decode first 12 chars of value (12 chars -> 9 bytes)
value_decoded = base64.urlsafe_b64decode(value[:12] + '==')
print(f"Value (first 9 bytes): {value_decoded.hex()}")
print(f"13th char: {value[12]}")
```

---

## 10. Summary

The Yoto card URL signing system has evolved from a simple `?p=signature` format to a more sophisticated `?NAME=VALUE` format where:

1. The **parameter name** encodes structured metadata (9 bytes: version marker + batch ID + card index)
2. The **parameter value** encodes a cryptographic signature (~9 bytes + 1 unknown char)
3. **Validation is server-side only** and cryptographically strict
4. **Signatures are permanent** and bound to the card ID
5. **Batch groupings** are visible in the decoded name bytes
6. **Forgery is infeasible** without the signing key

The system is well-designed for its purpose: preventing unauthorized card creation while allowing the player to verify card authenticity through a simple server API call.

---

*Document version: 1.1*  
*Last updated: 2026-06-24*  
*Note: All card identifiers, URLs, signatures, and byte examples in this document are synthetic examples for educational and research purposes.*
