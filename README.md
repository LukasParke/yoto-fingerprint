# yoto-fingerprint

Comprehensive reverse-engineering toolkit and technical specification for Yoto NFC cards.

## Overview

This project contains tools and documentation for understanding, analyzing, and working with Yoto Player NFC cards at a hardware and platform level.

**Key findings:**
- Yoto cards are **MIFARE Ultralight** NFC tags with standard NDEF URI records
- URLs contain a **server-validated signature** required for content access
- Physical cards are **factory write-locked** with anti-cloning measures
- Player validation is multi-layered: **UID whitelist** + **account checks** + **signature validation**

## Hardware Used

- **Reader:** ACS ACR1252 Dual Reader (PC/SC compliant)
- **Card analyzed:** Official Yoto card — "The Pigeon Finds a Hot Dog!"

## Installation

```bash
# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Ensure pcscd is running (Linux)
sudo systemctl start pcscd
```

## Tools

### yoto_dumper.py

Read and comprehensively analyze a Yoto NFC card.

```bash
python3 yoto_dumper.py
```

Outputs:
- ATR and card type identification
- UID extraction
- Full 16-page memory dump
- NDEF TLV and record parsing
- URL structure analysis
- Write-protection tests

### yoto_analyzer.py

Fetch and analyze the Yoto share page for a given card URL.

```bash
# Basic analysis
python3 yoto_analyzer.py "https://yoto.io/1Xgoz?84j4C-EM00FN=c9s6VNMzGzOqh"

# Include signature validation tests
python3 yoto_analyzer.py "https://yoto.io/1Xgoz?84j4C-EM00FN=c9s6VNMzGzOqh" --test-sig

# Extract track download URLs
python3 yoto_analyzer.py "https://yoto.io/1Xgoz?84j4C-EM00FN=c9s6VNMzGzOqh" --extract-tracks
```

### yoto_writer.py

Write Yoto-format NDEF data to a blank MIFARE Ultralight card.

```bash
python3 yoto_writer.py "https://yoto.io/XXXXX?AAAAAA-BBBBBB=CCCCCCCCCCCCC"
```

**WARNING:** Only use on blank/test cards. Official cards are factory-locked and cannot be rewritten.

### yoto_cloner.py

Clone a Yoto card byte-for-byte to a blank MIFARE Ultralight card. Supports single-reader (swap cards) or dual-reader (direct clone) setups.

```bash
python3 yoto_cloner.py
```

**Use case:** Copy a MYO donor card to cheaper blank cards using the cache-based workaround documented in [SPECIFICATION.md](SPECIFICATION.md).

### yoto_validator.py

Validate a Yoto card URL without physical NFC hardware.

```bash
python3 yoto_validator.py "https://yoto.io/1Xgoz?84j4C-EM00FN=c9s6VNMzGzOqh"
```

Checks server-side signature validation and returns content metadata.

### yoto_batch_dumper.py

Interactively dump multiple Yoto cards to JSON files.

```bash
python3 yoto_batch_dumper.py
```

Place a card, press Enter to save, repeat. Files are saved to `dumps/` with UID and timestamp.

## Documentation

See [SPECIFICATION.md](SPECIFICATION.md) for the complete technical specification covering:

- Card hardware and memory layout
- NDEF data format
- URL structure and signature analysis
- Server-side and player-side validation
- Content delivery architecture
- Cloning workarounds and limitations
- Known unknowns

## Key Discoveries

### URL Signature is Global

The query parameter signature on Yoto card URLs validates **independently of the card ID**. The same signature returns `isPhysicalCard: true` for any card ID, including non-existent ones.

However, content is only served when both the signature is valid **AND** the card ID exists in Yoto's catalog.

### Player Doesn't Send Query Params

When requesting playback via MQTT/API, the Yoto Player only sends:
```json
{"uri": "https://yoto.io/<card_id>"}
```

Query parameters are stripped. This suggests player validation focuses on UID and account ownership rather than URL signature.

### Write Protection

Official cards use MIFARE lock bits and OTP bytes to prevent writing. Write commands return success but data does not change — indicating a factory-level lock or anti-tamper silicon.

## Credits & References

- [yackorder.org](https://yackorder.org) — Yoto reverse engineering community
- [cdnninja/yoto_api](https://github.com/cdnninja/yoto_api) — Python Yoto API wrapper
- [ldesgrange/toto-backup](https://github.com/ldesgrange/toto-backup) — Card content backup tool
- [yack-order/yoto-archival-downloader](https://github.com/yack-order/yoto-archival-downloader) — Archival downloader
- [tomisawesome.com](https://www.tomisawesome.com/thoughts/2025/11/05/how-to-make-custom-yoto-cards/) — Custom card guide
- [axrs.dev](https://axrs.dev/blog/2025-06-15-custom-yoto-nfc-cards/) — Custom NFC card research

## Known Limitations

### Signature Algorithm

The exact algorithm used to generate Yoto card URL signatures remains **unidentified**. Extensive brute-force attempts with common hash and HMAC algorithms found no matches. Reverse engineering likely requires:
- Access to the Yoto Android app APK (for client-side validation code)
- Multiple official card URLs for pattern analysis
- Firmware dump from a Yoto Player

### Card Writing Tests

Writing to blank cards is implemented but **untested** because no blank MIFARE Ultralight EV1 48-byte cards were available. To test:
1. Obtain blank MIFARE Ultralight EV1 48-byte cards (not 512-byte NTAG cards)
2. Run `python3 yoto_writer.py <url>` or `python3 yoto_cloner.py`
3. Verify with `python3 yoto_dumper.py`

## License

This project is for educational and research purposes. Respect copyright and Yoto's terms of service.
