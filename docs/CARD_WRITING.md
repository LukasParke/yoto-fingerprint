# Card Writing Guide

> Complete guide to reading, writing, and cloning Yoto NFC cards.
> Requires MIFARE Ultralight EV1 compatible NFC reader.

## Table of Contents

1. [Hardware Requirements](#1-hardware-requirements)
2. [Software Requirements](#2-software-requirements)
3. [Reading Cards](#3-reading-cards)
4. [Writing Cards](#4-writing-cards)
5. [Cloning Cards](#5-cloning-cards)
6. [Creating Custom Cards](#6-creating-custom-cards)
7. [Troubleshooting](#7-troubleshooting)
8. [Safety Warnings](#8-safety-warnings)

---

## 1. Hardware Requirements

### NFC Reader

| Requirement | Minimum | Recommended |
|-------------|---------|-------------|
| **Protocol** | ISO/IEC 14443 Type A | ISO/IEC 14443 Type A |
| **Tag type** | MIFARE Ultralight | MIFARE Ultralight EV1 |
| **Interface** | PC/SC (USB CCID) | PC/SC (USB CCID) |
| **Readers tested** | ACS ACR1252 | ACS ACR1252 |

### Compatible Readers

- **ACS ACR122U** — Basic, widely available
- **ACS ACR1252** — Dual reader, tested and working
- **Identiv uTrust 3700 F** — Compact, reliable
- **Any PC/SC compliant reader** supporting MIFARE Ultralight

### NFC Tags

| Tag Type | Capacity | Works? | Notes |
|----------|----------|--------|-------|
| MIFARE Ultralight | 48 bytes | Yes | Original, cheapest |
| MIFARE Ultralight EV1 | 48 bytes | **Yes** | Recommended, 7-byte UID |
| MIFARE Ultralight C | 148 bytes | Unknown | Larger capacity |
| NTAG213 | 144 bytes | Unknown | Different family |
| NTAG215 | 504 bytes | Unknown | Larger capacity |
| NTAG216 | 888 bytes | Unknown | Largest capacity |

**Note:** Yoto official cards use MIFARE Ultralight EV1 (or equivalent) with 48-byte user memory.

---

## 2. Software Requirements

### System Dependencies

```bash
# Linux (Ubuntu/Debian)
sudo apt-get install pcscd libpcsclite1 pcsc-tools

# macOS
brew install pcsc-lite

# Start PC/SC daemon
sudo systemctl start pcscd
```

### Python Environment

```bash
# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install pyscard requests beautifulsoup4
```

### Python Packages

| Package | Version | Purpose |
|---------|---------|---------|
| `pyscard` | 2.2.1 | PC/SC smart card communication |
| `requests` | Latest | HTTP API calls |
| `beautifulsoup4` | Latest | HTML parsing (APK download) |

---

## 3. Reading Cards

### Using `yoto_full_dumper.py`

```bash
python yoto_full_dumper.py
```

**Interactive mode:**
1. Place card on reader
2. Tool automatically detects and dumps card
3. Remove card when prompted
4. Repeat for multiple cards

**Batch mode:**
```bash
python yoto_full_dumper.py --batch 10 --json output.json
```

### Output Format

```json
{
  "serial": "04:A1:B2:C3:D4:E5:F6",
  "ndef": "https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM",
  "cardId": "ABCD1",
  "param": "AbCdEfGhIjKlM",
  "contentId": "ExampleContentID1abc123",
  "uid": "04A1B2C3D4E5F6",
  "card_type": "MIFARE Ultralight",
  "locked": true,
  "pages": 16,
  "user_memory": 48
}
```

### Decoding NDEF

The dumper automatically:
1. Reads all 16 pages (64 bytes)
2. Parses TLV structure
3. Extracts URI record
4. Decodes URL
5. Identifies card type
6. Tests write protection

---

## 4. Writing Cards

### Using `yoto_writer.py`

```bash
python yoto_writer.py "https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM"
```

**Flags:**
- `--yes` — Auto-confirm without prompting
- `--direct` — Use direct MIFARE WRITE command instead of UPDATE BINARY

### Writing Process

1. **Detect card:** Reader polls for card presence
2. **Read current data:** Shows current NDEF content
3. **Build NDEF message:** Encodes URL into NDEF format
4. **Write pages:** Writes data page by page (pages 5-15)
5. **Verify:** Reads back and confirms data

### NDEF Encoding

The writer builds the NDEF message as follows:

```python
def build_ndef_uri(url):
    # 1. Determine URI prefix code
    prefix_byte = 0x00  # No prefix
    if url.startswith("https://www."):
        prefix_byte = 0x02
        payload = url[12:]
    elif url.startswith("https://"):
        prefix_byte = 0x04
        payload = url[8:]
    # ... etc

    # 2. Build NDEF record
    header = 0xD1  # MB=1, ME=1, SR=1, TNF=Well-known
    record = bytes([
        header,
        0x01,           # Type length = 1
        1 + len(payload),  # Payload length
        ord('U'),       # Type = 'U' (URI)
        prefix_byte,    # URI prefix code
    ]) + payload.encode()

    # 3. Build TLV
    tlv = bytes([0x03, len(record)]) + record

    # 4. Pad to page boundaries
    # 5. Add terminator 0xFE if space permits

    return pages
```

### Example Write Session

```
$ python yoto_writer.py "https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM"

Place card on reader...
Card detected! UID: 04:00:11:22:33:44:55
Current NDEF: None
Writing URL: https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM

Writing page 05: 03 22 D1 01 ... OK
Writing page 06: 1E 55 04 73 ... OK
...

Verify: Reading back...
Read NDEF: https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM
SUCCESS: Verified!
```

---

## 5. Cloning Cards

### What Works

You can clone a Yoto card by:
1. Reading the original card's NDEF URL
2. Writing the same URL to a blank card

**Verified working:** We successfully wrote an official card's URL to a blank MIFARE Ultralight EV1 card.

### Limitations

| Aspect | Cloneable? | Notes |
|--------|------------|-------|
| **URL** | Yes | NDEF message can be copied |
| **UID** | No | Factory-programmed, read-only |
| **Signature** | Yes | Part of the URL |
| **Content access** | Depends | Server validates signature |

### UID Mismatch

Cloned cards will have a different UID from the original:
- Original: `04:A1:B2:C3:D4:E5:F6`
- Clone: `04:00:11:22:33:44:55`

**The Yoto server does not appear to validate UID** — it only validates the signature in the URL.

### Clone Detection

Yoto could potentially detect clones by:
1. Tracking which UIDs have been seen for each card ID
2. Flagging cards with mismatched UID/signature pairs
3. Limiting the number of activations per card

There is **no evidence** that Yoto currently does any of these.

---

## 6. Creating Custom Cards

### Without Server Access

You **cannot** create valid Yoto cards without server-generated signatures because:
- The signature algorithm is server-side only
- The APK fetches signed URLs from `/card/{id}/linkUrl/user`
- No signature generation code exists in firmware or APK

### With Server Access

If you have a valid Yoto account and the card is in your library:

1. **Via Yoto App:**
   - Open playlist → "Link to a card" → "Link by Phone"
   - Place blank card on phone
   - App fetches signed URL and writes to card

2. **Via API (requires auth):**
   ```
   GET /card/{cardId}/linkUrl/user?uid={tag_uid}&originalUrl={current_url}
   ```
   Response: `{"url": "https://share.yoto.co/p/XXX?p=NEW_SIG"}`

### Workarounds

| Method | Works? | Notes |
|--------|--------|-------|
| Copy existing card URL | Yes | Same content as original |
| Add to library via `addToFamily` | Yes | No signature needed |
| Generate signatures | No | Algorithm unknown |
| Brute force signatures | Impractical | 62^13 search space |

---

## 7. Troubleshooting

### Card Not Detected

| Symptom | Cause | Solution |
|---------|-------|----------|
| "No card detected" | Reader not connected | Check USB connection |
| | pcscd not running | `sudo systemctl start pcscd` |
| | Wrong card position | Center card on reader |
| | Card type unsupported | Use MIFARE Ultralight |

### Write Failures

| Symptom | Cause | Solution |
|---------|-------|----------|
| "Write failed" | Card is locked | Use unlocked blank card |
| | Wrong APDU | Try `--direct` flag |
| | Permission denied | Run with proper permissions |
| | Page out of range | Check card type |

### Verification Mismatch

| Symptom | Cause | Solution |
|---------|-------|----------|
| "Verify failed" | Write incomplete | Rewrite card |
| | Read error | Reposition card |
| | Encoding mismatch | Check URL format |

### PC/SC Errors

```bash
# List readers
pcsc_scan

# Check daemon status
sudo systemctl status pcscd

# Restart daemon
sudo systemctl restart pcscd

# Check for reader
python -c "from smartcard.System import readers; print(readers())"
```

---

## 8. Safety Warnings

### ⚠️ Locking Cards

Setting lock bytes to `FF FF` is **PERMANENT** and **IRREVERSIBLE**:
- Official Yoto cards come locked from factory
- Once locked, card cannot be rewritten
- Only lock cards you intend to keep permanently

### ⚠️ UID Cannot Be Changed

The 7-byte UID on MIFARE Ultralight EV1 is factory-programmed and read-only:
- Cannot be cloned to match original
- Cannot be modified
- Each card has a unique UID

### ⚠️ Content Access

Writing a valid URL to a card does NOT guarantee content access:
- Server may validate additional parameters
- Content may be deleted (like card `MNOP4`)
- Account may need to own the content

### ⚠️ Legal Considerations

- Yoto cards and content are subject to copyright
- Cloning cards for personal backup may be acceptable
- Distributing cloned cards or content is likely illegal
- This guide is for educational and research purposes

---

*Last updated: 2026-06-06*
