# NDEF Format Specification

> Complete specification of the NDEF encoding used on Yoto NFC cards.
> Based on actual card dumps from MIFARE Ultralight EV1 tags.

## Table of Contents

1. [Tag Memory Layout](#1-tag-memory-layout)
2. [NDEF Message Structure](#2-ndef-message-structure)
3. [TLV Encoding](#3-tlv-encoding)
4. [URI Record Format](#4-uri-record-format)
5. [Parameter Name Encoding](#5-parameter-name-encoding)
6. [Card Types Detected](#6-card-types-detected)
7. [Encoding Examples](#7-encoding-examples)
8. [Writing NDEF to Tags](#8-writing-ndef-to-tags)

---

## 1. Tag Memory Layout

### MIFARE Ultralight EV1

Yoto cards use **MIFARE Ultralight EV1** (or equivalent) tags with the following memory layout:

| Page | Bytes | Content | Writable |
|------|-------|---------|----------|
| 0 | 0-3 | Serial Number (UID0-UID3) | No (factory) |
| 1 | 4-7 | Serial Number (UID4-UID6) + BCC0 | No (factory) |
| 2 | 8-11 | Internal / Lock Bytes | No (factory) |
| 3 | 12-15 | OTP / Lock Bytes | No (factory) |
| 4 | 16-19 | **Capability Container (CC)** | Yes |
| 5 | 20-23 | **NDEF TLV Header** | Yes |
| 6 | 24-27 | **NDEF Message Data** | Yes |
| ... | ... | ... | ... |
| 15 | 60-63 | **NDEF Data / Lock Bytes** | Yes (until locked) |

### Total Memory

- **User memory:** 48 bytes (pages 4-15)
- **CC size:** 4 bytes (page 4)
- **NDEF data:** Up to 44 bytes (pages 5-15)
- **Lock bytes:** Pages 2-3 (OTP area), page 15 (user lock)

### Capability Container (Page 4)

```
Byte 0: 0xE1  — NDEF Magic Number
Byte 1: 0x10  — Version 1.0, Mapping version
Byte 2: 0x06  — Data area size (in multiples of 8 bytes): 6 × 8 = 48 bytes
Byte 3: 0x00  — Read/write access (0x00 = full access, no protection)
```

### Lock Status

| Card Type | Lock Bytes | Status |
|-----------|------------|--------|
| Official Yoto cards | `FF FF` | **Factory locked** — permanently read-only |
| Blank MYO cards | `00 00` | **Writable** — can be written freely |

---

## 2. NDEF Message Structure

### NDEF Message Format

```
+--------+-------------------+--------+
| 0x03   | Length (1 byte)   | NDEF   |
| (TLV   | or 0xFF + 2-byte  | Record |
| Type)  | length            | Data   |
+--------+-------------------+--------+
```

### NDEF Record Format

```
+--------+--------+--------+--------+--------+
| Flags  | TNF    | Type   | ID     | Payload|
|        |        | Length | Length | Length |
| 1 byte | 1 byte | 1 byte | 1 byte | 1 byte |
+--------+--------+--------+--------+--------+
| Type   | ID     | Payload                         |
| String | String | Data                            |
+--------+--------+---------------------------------+
```

### Record Header Byte

```
Bit 7 (MB): Message Begin     = 1 (first and only record)
Bit 6 (ME): Message End       = 1 (first and only record)
Bit 5 (CF): Chunk Flag        = 0 (not chunked)
Bit 4 (SR): Short Record      = 1 (payload length < 256)
Bit 3 (IL): ID Length Present = 0 (no ID field)
Bits 2-0 (TNF): Type Name Format = 001 (Well-known type)

Combined: 0xD1
```

---

## 3. TLV Encoding

### TLV Structure on Yoto Cards

```
+--------+--------+------------------+------------------+
| 0x03   | Length | NDEF Record Data | Padding + 0xFE   |
| (Type) |        |                  | (Terminator)     |
+--------+--------+------------------+------------------+
```

### TLV Type Bytes

| Value | Meaning |
|-------|---------|
| `0x00` | NULL (padding) |
| `0x01` | Lock Control |
| `0x02` | Memory Control |
| `0x03` | **NDEF Message** |
| `0xFD` | Proprietary |
| `0xFE` | **Terminator** |

### TLV Length Encoding

- If length < 255: Single byte (`0xXX`)
- If length ≥ 255: `0xFF` followed by 2-byte big-endian length

On Yoto cards (48-byte tags), all NDEF messages fit in a single-byte length field.

---

## 4. URI Record Format

### NDEF URI Record Type

| Field | Value | Size |
|-------|-------|------|
| TNF | `0x01` (Well-known type) | 1 bit |
| Type | `"U"` (URI record) | 1 byte |
| URI Identifier Code | Varies | 1 byte |
| URI Payload | Remaining bytes | Variable |

### URI Identifier Codes

| Code | Prefix | Example |
|------|--------|---------|
| `0x00` | None | Custom URI |
| `0x01` | `http://www.` | `http://www.example.com` |
| `0x02` | `https://www.` | `https://www.example.com` |
| `0x03` | `http://` | `http://example.com` |
| `0x04` | `https://` | `https://example.com` |
| `0x05` | `tel:` | `tel:+1234567890` |
| `0x06` | `mailto:` | `mailto:test@example.com` |

Yoto cards use **code `0x04`** for `https://`.

### Full URI Record Structure

```
+--------+--------+--------+--------+--------+--------+
| 0xD1   | 0x01   | 0x??   | 0x55   | 0x04   | URL    |
| Header | Type   | PlLen  | 'U'    | https  | Payload|
|        | Len=1  |        |        | prefix |        |
+--------+--------+--------+--------+--------+--------+
```

---

## 5. Parameter Name Encoding

### The "p" Parameter

The query parameter name `"p"` in Yoto URLs is encoded using a multi-byte sequence in the NDEF payload. This is NOT standard NDEF encoding.

### Decoded Bytes

The 9 bytes that decode to `"p"` have the following structure:

| Position | Hex | Binary | Description |
|----------|-----|--------|-------------|
| 0 | `0xf3` | `1111 0011` | Fixed |
| 1 | varies | `???? ????` | Variable |
| 2 | varies | `???? ????` | Variable |
| 3 | varies | `???? ????` | Variable |
| 4 | varies | `???? ????` | Variable |
| 5 | varies | `???? ????` | Variable |
| 6 | `0xd3` | `1101 0011` | Fixed |
| 7 | `0x41` | `0100 0001` | Fixed (ASCII 'A') |
| 8 | varies | `???? ????` | Variable |

### Decoding Hypothesis

The encoding may be a form of:
1. **Byte stuffing** — High bits (`0xf3`, `0xd3`) are length or type markers
2. **Custom TLV** — Application-specific encoding within the URI payload
3. **Obfuscation** — Intentional encoding to make reverse engineering harder

### Alternative Explanation

The "p" parameter may actually be standard NDEF but with the parameter name encoded differently due to the way the Yoto app writes URLs. The APK uses `NdefRecord.createUri(uri)` which should produce standard NDEF. The unusual byte pattern may be an artifact of how `pyscard` or our dumper reads the data.

**Note:** Further analysis with a raw hex dump from the NFC reader (without NDEF parsing) would clarify the actual on-tag encoding.

---

## 6. Card Types Detected

### Official Yoto Cards (Factory)

| Property | Value |
|----------|-------|
| **Tag type** | MIFARE Ultralight EV1 (or equivalent) |
| **UID** | 7 bytes (e.g., `04:A1:B2:C3:D4:E5:F6`) |
| **BCC0** | Valid (checksum for first 3 UID bytes) |
| **BCC1** | Valid (checksum for last 4 UID bytes) |
| **User memory** | 48 bytes (16 pages) |
| **Lock bytes** | `FF FF` (factory locked) |
| **CC** | `E1 10 06 00` |

### Blank MYO Cards

| Property | Value |
|----------|-------|
| **Tag type** | MIFARE Ultralight EV1 |
| **UID** | 7 bytes (e.g., `04:00:11:22:33:44:55`) |
| **User memory** | 48 bytes |
| **Lock bytes** | `00 00` (unlocked) |
| **CC** | `E1 10 06 00` |
| **NDEF** | Empty (no NDEF message) |

### Blank Tag Detection

A tag is considered "blank" when:
- NDEF TLV type is not `0x03` (no NDEF message)
- Pages 5+ are all `00 00 00 00` or `FF FF FF FF`
- No readable URI record

---

## 7. Encoding Examples

### Card 1: `ABCD1` (Full Dump — Synthetic Example)

```
Page  0: 04 A1 B2 C3   UID0-UID3
Page  1: D4 E5 F6 89   UID4-UID6 + BCC0
Page  2: 1D 48 FF FF   Internal + Lock
Page  3: E1 10 06 00   CC (Magic + Version + Size + Access)
Page  4: 00 00 00 00   (Lock/Reserved)
Page  5: 03 22 D1 01   TLV: Type=0x03, Len=0x22, NDEF Header
Page  6: 1E 55 04 73   Type='U', PlLen=0x1E, Prefix=https, 's'
Page  7: 68 61 72 65   'hare'
Page  8: 2E 79 6F 74   '.yot'
Page  9: 6F 2E 63 6F   'o.co'
Page 10: 2F 70 2F 41   '/p/A'
Page 11: 42 43 44 31   'BCD1'
Page 12: F3 A1 8B F3   Parameter encoding start
Page 13: B2 D3 41 8A   Parameter encoding + 'A'
Page 14: 4B 41 4F 6D   'KA' + 'Om'
Page 15: 76 73 4E 6B   'vsNk' + Lock bytes FF FF
```

**Decoded URL:** `https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM`

### NDEF Record Breakdown

```
TLV Header:    03 22           (Type=NDEF, Length=34 bytes)
NDEF Header:   D1              (MB=1, ME=1, SR=1, TNF=Well-known)
Type Length:   01              (1 byte type)
Payload Length:1E              (30 bytes payload)
Type:          55              ('U' = URI record)
URI Code:      04              (https://)
Payload:       73 68 61 72 65 2E 79 6F 74 6F 2E 63 6F 2F 70 2F 31 58 67 6F 7A ...
               ("share.yoto.co/p/ABCD1...")
Terminator:    FE              (TLV terminator, or implied by lock)
```

### Card 2: `EFGH2` (Synthetic Example)

```
Page  0: 04 F1 E2 D3
Page  1: C4 B5 A6 5C
Page  2: 5C 48 FF FF
Page  3: E1 10 06 00
Page  5: 03 22 D1 01
Page  6: 1E 55 04 73
Page  7: 68 61 72 65
Page  8: 2E 79 6F 74
Page  9: 6F 2E 63 6F
Page 10: 2F 70 2F 45
Page 11: 46 47 48 32   'EFGH2'
Page 12: F3 A2 88 F3   (parameter encoding)
Page 13: B3 D3 41 8B   (parameter encoding)
Page 14: 4E 6F 54 61   'NoTa'
Page 15: 52 65 41 6C   'ReAl' + Lock bytes FF FF
```

**Decoded URL:** `https://share.yoto.co/p/EFGH2?p=NoTaReAlSiGnA`

---

## 8. Writing NDEF to Tags

### Standard Method: NDEF Format

```python
import ndef

# Create URI record
record = ndef.UriRecord('https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM')

# Create message
message = ndef.NdefMessage([record])

# Write to tag (using nfcpy or similar library)
# tag.ndef.message = message.to_buffer()
```

### Low-Level Method: Direct Page Write

For MIFARE Ultralight tags that don't support standard NDEF write:

```python
def write_page(conn, page, data):
    """Write 4 bytes to a page using MIFARE WRITE command."""
    apdu = [0xFF, 0xD6, 0x00, page, 0x04] + list(data)
    data, sw1, sw2 = conn.transmit(apdu)
    return sw1 == 0x90

# Write NDEF message page by page
for page_num, page_data in enumerate(ndef_pages, start=4):
    write_page(conn, page_num, page_data)
```

### Required Steps

1. **Format tag** (if not already formatted):
   - Write CC: `E1 10 06 00` to page 4
   - Ensure pages 0-3 have valid UID and lock bytes

2. **Write NDEF message**:
   - Build TLV structure (Type=0x03, Length, NDEF record)
   - Pad remaining pages with `0x00`
   - Add terminator `0xFE` if needed

3. **Lock tag** (optional, permanent):
   - Set lock bytes to `FF FF` to prevent rewriting
   - **Warning:** This is irreversible

### Verification

After writing, verify by:
1. Reading back all pages
2. Parsing NDEF message
3. Confirming URL matches intended value
4. Testing with Yoto Player (if available)

---

*Last updated: 2026-06-06*
