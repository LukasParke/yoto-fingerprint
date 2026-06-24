# Tools Documentation

> Complete documentation for all tools in the yoto-fingerprint project.

## Table of Contents

1. [Overview](#1-overview)
2. [yoto_full_dumper.py](#2-yoto_full_dumperpy)
3. [yoto_writer.py](#3-yoto_writerpy)
4. [yoto_batch_writer.py](#4-yoto_batch_writerpy)
5. [analyze_firmware.py](#5-analyze_firmwarepy)
6. [Helper Functions](#6-helper-functions)
7. [Common Patterns](#7-common-patterns)

---

## 1. Overview

| Tool | Purpose | Input | Output |
|------|---------|-------|--------|
| `yoto_full_dumper.py` | Read and analyze NFC cards | Card on reader | JSON dump + analysis |
| `yoto_writer.py` | Write URL to blank card | URL string | Written card |
| `yoto_batch_writer.py` | Write multiple URLs interactively | URLs (prompted) | Multiple written cards |
| `analyze_firmware.py` | Search firmware dump | Binary file | String matches |

---

## 2. yoto_full_dumper.py

### Purpose

Comprehensive NFC card reader that dumps all pages, decodes NDEF, identifies card type, and tests write protection.

### Usage

```bash
# Interactive mode (default)
python yoto_full_dumper.py

# Batch mode: dump N cards to JSON
python yoto_full_dumper.py --batch 10 --json cards.json
```

### Arguments

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--batch` | int | 0 | Number of cards to dump in batch mode |
| `--json` | str | None | Output file for JSON batch results |

### Interactive Mode Flow

1. Waits for card placement
2. Detects card and reads all pages
3. Parses NDEF message
4. Extracts URL, card ID, signature
5. Tests write protection on pages 4, 8, 12
6. Detects card type (Ultralight/NTAG/etc.)
7. Displays results
8. Prompts to continue or quit

### Output Format (Interactive)

```
UID:        04:A1:B2:C3:D4:E5:F6
Type:       MIFARE Ultralight
CC:         E1 10 06 00
NDEF:       https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM
Card ID:    ABCD1
Param:      AbCdEfGhIjKlM
Locked:     True
Pages:      16
User Mem:   48 bytes
Write test: Page 4: Locked | Page 8: Locked | Page 12: Locked
```

### Output Format (JSON Batch)

```json
[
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
    "user_memory": 48,
    "write_test": {"page_4": false, "page_8": false, "page_12": false}
  }
]
```

### Key Functions

```python
def decode_ndef(pages):
    """Parse NDEF TLV structure from raw page data.
    Returns: (url, card_id, param, content_id) or (None, None, None, None)
    """

def test_write_protection(conn):
    """Test if pages 4, 8, 12 are writable.
    Returns: dict of page -> bool (True = writable)
    """

def detect_card_type(pages):
    """Detect card type based on CC and lock bytes.
    Returns: str (e.g., 'MIFARE Ultralight', 'Unknown')
    """
```

---

## 3. yoto_writer.py

### Purpose

Writes a Yoto-format NDEF URI record to a blank MIFARE Ultralight card.

### Usage

```bash
# Basic usage
python yoto_writer.py "https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM"

# Auto-confirm (no prompts)
python yoto_writer.py "https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM" --yes

# Use direct MIFARE WRITE command
python yoto_writer.py "https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM" --direct
```

### Arguments

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `url` | str | (required) | URL to write to card |
| `--yes` | flag | False | Auto-confirm without prompting |
| `--direct` | flag | False | Use MIFARE WRITE instead of UPDATE BINARY |

### Writing Method

The tool supports two APDU methods:

#### Method 1: UPDATE BINARY (default)

```
CLA=0xFF, INS=0xD6, P1=0x00, P2=page, Lc=0x04, Data=4 bytes
```

#### Method 2: MIFARE WRITE (direct)

```
CLA=0xFF, INS=0xD6, P1=0x00, P2=page, Lc=0x04, Data=4 bytes
```

Both methods use the same APDU structure but `--direct` skips some initialization checks.

### NDEF Encoding Logic

```python
def build_ndef_uri(url):
    """Build NDEF URI record pages for MIFARE Ultralight.

    Steps:
    1. Parse URL and determine prefix code
    2. Build NDEF record (header + type + payload)
    3. Build TLV (0x03 + length + record)
    4. Pad to page boundaries (4 bytes)
    5. Return list of 4-byte page data
    """
```

### Supported URI Prefixes

| Prefix | Code | Example |
|--------|------|---------|
| `http://www.` | 0x01 | `http://www.example.com` |
| `https://www.` | 0x02 | `https://www.example.com` |
| `http://` | 0x03 | `http://example.com` |
| `https://` | 0x04 | `https://example.com` |

### Write Verification

After writing, the tool:
1. Reads back all written pages
2. Reconstructs the NDEF message
3. Compares to the original URL
4. Reports success or failure

---

## 4. yoto_batch_writer.py

### Purpose

Interactive tool for writing multiple cards sequentially. Prompts for URLs and waits for card swaps between writes.

### Usage

```bash
python yoto_batch_writer.py
```

### Flow

1. Prompts for URL (or 'q' to quit)
2. Waits for card placement
3. Writes URL to card
4. Verifies write
5. Prompts to remove card
6. Loop back to step 1

### Example Session

```
Enter URL to write (or 'q' to quit): https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM

Place blank card on reader...
Card detected! UID: 04:00:11:22:33:44:55

Writing URL to card...
Page 05: OK
Page 06: OK
...

Verifying...
SUCCESS! URL written and verified.

Remove card and press Enter to continue...

Enter URL to write (or 'q' to quit): q
Goodbye!
```

---

## 5. analyze_firmware.py

### Purpose

Searches a binary firmware dump for interesting strings and patterns.

### Usage

```bash
python analyze_firmware.py <firmware.bin>
```

### Features

- Extracts ASCII strings (minimum 4 characters)
- Searches for Yoto domain names
- Searches for API endpoint patterns
- Searches for NFC-related strings
- Searches for cryptographic references
- Searches for "signature" strings (with context)

### Search Patterns

| Pattern | Purpose |
|---------|---------|
| `yoto.io`, `yotoplay.com` | Domain references |
| `api.yotoplay.com`, `sync.api.yotoplay.com` | API endpoints |
| `card/`, `/card/` | Card API paths |
| `CR95HF`, `NFC`, `NDEF` | NFC subsystem |
| `mbedtls`, `sha256`, `RSA` | Cryptography |
| `signature` | Signature validation (note: mostly image parsing) |
| `certificate`, `private key` | Certificate data |
| `device-v2`, `command` | Device command system |

### Example Output

```
Searching user-provided firmware dump (e.g., firmware/yoto_mini_v2.bin, not included in this repository)...

=== Yoto Domains ===
Found 'yoto.io' at offset 0x04e0c3
Found 'yotoplay.com' at offset 0x04c2c7 (14 occurrences)
Found 'card-content.yotoplay.com' at offset 0x04d718

=== API Endpoints ===
Found 'api.yotoplay.com' at offset 0x04c2c7 (10 occurrences)
Found 'sync.api.yotoplay.com' at offset 0x05541c

=== NFC References ===
Found 'CR95HF' at offset 0x04217b
Found 'NDEF' at offset 0x05f423
Found 'nfc_get_card_id' at offset 0x06006e

=== Cryptographic ===
Found 'mbedtls_sha256_ret' at offset 0x07c0a0
Found 'Base64 failed' at offset 0x07c0a0

=== Certificates ===
Found 'AWS_PRIVATE_KEY' at offset 0x00b054
Found 'BEGIN RSA PRIVATE KEY' at offset 0x00b054
```

---

## 6. Helper Functions

### Common Utilities

All tools share these patterns:

#### Card Connection

```python
from smartcard.System import readers
from smartcard.util import toHexString

# Get first reader
reader = readers()[0]
conn = reader.createConnection()
conn.connect()
```

#### Read Page

```python
def read_page(conn, page):
    """Read 4 bytes from a page."""
    apdu = [0xFF, 0xB0, 0x00, page, 0x04]
    data, sw1, sw2 = conn.transmit(apdu)
    if sw1 == 0x90:
        return bytes(data)
    return None
```

#### Write Page

```python
def write_page(conn, page, data):
    """Write 4 bytes to a page."""
    apdu = [0xFF, 0xD6, 0x00, page, 0x04] + list(data)
    data, sw1, sw2 = conn.transmit(apdu)
    return sw1 == 0x90
```

#### Detect Card

```python
def wait_for_card(conn):
    """Wait for card insertion."""
    import time
    while True:
        try:
            conn.connect()
            return True
        except:
            time.sleep(0.5)
```

---

## 7. Common Patterns

### APDU Reference

| Command | APDU | Description |
|---------|------|-------------|
| Read page | `FF B0 00 {page} 04` | Read 4 bytes from page |
| Write page | `FF D6 00 {page} 04 {data}` | Write 4 bytes to page |
| Get UID | `FF CA 00 00 00` | Get card UID |
| Get ATR | (connect) | Answer To Reset |

### MIFARE Ultralight Page Map

| Page | Content | Access |
|------|---------|--------|
| 0 | UID0-3 | Read-only |
| 1 | UID4-6 + BCC0 | Read-only |
| 2 | Internal/Lock | Read-only |
| 3 | OTP | Read-only |
| 4 | CC | Read/write (until locked) |
| 5-15 | User data | Read/write (until locked) |

### NDEF TLV Types

| Value | Type |
|-------|------|
| 0x00 | NULL |
| 0x01 | Lock Control |
| 0x02 | Memory Control |
| 0x03 | NDEF Message |
| 0xFD | Proprietary |
| 0xFE | Terminator |

### Status Words

| SW1 | SW2 | Meaning |
|-----|-----|---------|
| 90 | 00 | Success |
| 63 | 00 | Warning |
| 64 | 00 | Error |
| 6A | 82 | File not found |
| 6A | 86 | Incorrect P1/P2 |
| 6D | 00 | INS not supported |

---

*Last updated: 2026-06-06*
