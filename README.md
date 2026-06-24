# yoto-fingerprint

Comprehensive reverse-engineering toolkit and technical specification for Yoto NFC cards.

> **Purpose:** This repository is provided for **educational, learning, and security research purposes only**. It documents NFC and API behavior observed from publicly available hardware in order to understand how the Yoto platform works, and to support responsible research into device and protocol security.
>
> Much of the hardware exploration and methodology here is informed by the excellent community work in the [Adafruit guide: Hacking the Yoto Music Players](https://learn.adafruit.com/hacking-the-yoto-music-players/circuitpython-helper-library), which demonstrates reading and writing Yoto NFC cards with CircuitPython.
>
> Please use this knowledge responsibly and in accordance with Yoto's terms of service.

## Overview

This project contains tools and documentation for understanding, analyzing, and working with Yoto Player NFC cards at a hardware and platform level.

**Key findings:**
- Yoto cards are **MIFARE Ultralight** NFC tags with standard NDEF URI records
- URLs contain a **server-validated per-card signature** required for official content access
- Physical cards are **factory write-locked** with anti-cloning measures
- The player sends the **full URL (including query params)** to the server for validation
- **Cloning works** for offline/cached content; creating new official card signatures requires the server signing key

## Hardware Used

- **Reader:** ACS ACR1252 Dual Reader (PC/SC compliant)
- **Cards analyzed:** 4 official Yoto cards + 1 blank MIFARE Ultralight EV1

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

| Tool | Purpose | Docs |
|------|---------|------|
| `yoto_full_dumper.py` | Read and analyze NFC cards | [TOOLS.md](docs/TOOLS.md#2-yoto_full_dumperpy) |
| `yoto_writer.py` | Write URL to blank card | [TOOLS.md](docs/TOOLS.md#3-yoto_writerpy) |
| `yoto_batch_writer.py` | Write multiple cards interactively | [TOOLS.md](docs/TOOLS.md#4-yoto_batch_writerpy) |
| `analyze_firmware.py` | Search firmware dump for strings | [TOOLS.md](docs/TOOLS.md#5-analyze_firmwarepy) |

### Quick Start

```bash
# Read a card
python3 yoto_full_dumper.py

# Write a URL to a blank card
python3 yoto_writer.py "https://share.yoto.co/p/EXAMP?p=AbCdEfGhIjKlM" --yes

# Batch dump cards to JSON
python3 yoto_full_dumper.py --batch 10 --json cards.json
```

See [TOOLS.md](docs/TOOLS.md) for complete documentation including APDU reference and common patterns.

## Documentation

The project includes comprehensive documentation in the `docs/` directory:

| Document | Contents |
|----------|----------|
| [SPECIFICATION.md](SPECIFICATION.md) | Master technical specification — hardware, NDEF, URLs, validation |
| [docs/CARDS_ANALYZED.md](docs/CARDS_ANALYZED.md) | Complete raw dumps of all analyzed cards |
| [docs/APK_ANALYSIS.md](docs/APK_ANALYSIS.md) | Full APK reverse engineering — NFC write flow, API endpoints |
| [docs/FIRMWARE_ANALYSIS.md](docs/FIRMWARE_ANALYSIS.md) | ESP32 firmware dump analysis — CR95HF chip, API strings |
| [docs/SIGNATURE_ANALYSIS.md](docs/SIGNATURE_ANALYSIS.md) | Deep dive into the signature mechanism |
| [docs/API_ENDPOINTS.md](docs/API_ENDPOINTS.md) | Complete catalog of all discovered API endpoints |
| [docs/PLAYER_ARCHITECTURE.md](docs/PLAYER_ARCHITECTURE.md) | Player hardware and software architecture |
| [docs/NDEF_FORMAT.md](docs/NDEF_FORMAT.md) | NDEF encoding specification with byte-level breakdowns |
| [docs/CARD_WRITING.md](docs/CARD_WRITING.md) | Guide to reading, writing, and cloning cards |
| [docs/TOOLS.md](docs/TOOLS.md) | Complete tool documentation and APDU reference |
| [docs/APK_WRITE_VALIDATION.md](docs/APK_WRITE_VALIDATION.md) | Exact mechanism of APK card write validation |
| [docs/FIRMWARE_CARD_VALIDATION.md](docs/FIRMWARE_CARD_VALIDATION.md) | How the player decides to play a card |
| [docs/SELF_HOSTED_YOTO_CLOUD.md](docs/SELF_HOSTED_YOTO_CLOUD.md) | Service design for self-hosting Yoto cloud |
| [docs/FIRMWARE_COMPLETE_ANALYSIS.md](docs/FIRMWARE_COMPLETE_ANALYSIS.md) | Complete firmware dump analysis — all functions, strings, URLs |
| [docs/FIRMWARE_MODIFICATION_GUIDE.md](docs/FIRMWARE_MODIFICATION_GUIDE.md) | Practical guide to reading, patching, and reflashing firmware |
| [docs/OTA_GUIDE.md](docs/OTA_GUIDE.md) | Complete OTA system analysis and firmware deployment guide |

## Key Discoveries

### URL Signature is Per-Card (Not Global)

The query parameter signature on Yoto card URLs is **bound to the specific card ID**. Cross-combination tests prove:
- Card A's signature + Card A's ID → `isPhysicalCard=true`, content served
- Card A's signature + Card B's ID → `isPhysicalCard=true`, **no content**

The signature is validated server-side; without the signing key, new signatures cannot be generated.

### APK Contains NFC Card Writing

The Yoto Android app contains a complete NFC writing implementation. The "Link by Phone" flow:
1. Reads existing URL from MYO card
2. Calls authenticated API: `GET /card/{id}/linkUrl/user?uid={uid}&originalUrl={url}`
3. Server returns signed URL
4. App writes URL to card via `Ndef.writeNdefMessage()`

**The app does NOT generate signatures locally.**

### Player Sends Full URL Including Query Params

Firmware analysis reveals the player sends the **complete original URL** to the API:
```
GET https://api.yotoplay.com/card/<cardId>/linkUrl?uid=<device_uid>&originalUrl=<full_url>
```

The server validates the signature in `originalUrl` before returning content.

### Blank Card Writing Verified

We successfully wrote an official card's URL to a blank MIFARE Ultralight EV1 card. The written card:
- Presents the correct NDEF URI record
- Is readable by standard NFC tools
- Contains the full URL including signature

### NFC Chip: CR95HF

The Yoto Mini v2 firmware explicitly references the **STMicroelectronics CR95HF** NFC controller, not the more common PN532.

## Credits & References

- [yackorder.org](https://yackorder.org) — Yoto reverse engineering community
- [cdnninja/yoto_api](https://github.com/cdnninja/yoto_api) — Python Yoto API wrapper
- [ldesgrange/toto-backup](https://github.com/ldesgrange/toto-backup) — Card content backup tool
- [yack-order/yoto-archival-downloader](https://github.com/yack-order/yoto-archival-downloader) — Archival downloader
- [tomisawesome.com](https://www.tomisawesome.com/thoughts/2025/11/05/how-to-make-custom-yoto-cards/) — Custom card guide
- [axrs.dev](https://axrs.dev/blog/2025-06-15-custom-yoto-nfc-cards/) — Custom NFC card research
- [Adafruit Yoto Hacking Guide](https://learn.adafruit.com/hacking-yoto-music-players) — Firmware dump methodology

## Known Limitations

### Signature Algorithm

The exact algorithm used to generate Yoto card URL signatures remains **unidentified** and is **server-side only** (HMAC or similar). Reverse engineering likely requires:
- Access to Yoto's server signing key (infeasible)
- 20-50+ card URLs for statistical pattern analysis

With only 4 data points, cryptographic pattern identification is impossible. The APK confirms signatures are fetched from the server — no generation code exists client-side.

### Card Writing

Writing to blank cards is **implemented and tested** on MIFARE Ultralight EV1 48-byte cards. Official cards remain unwritable due to factory lock bits. Creating new valid card signatures requires server access (via the Yoto app or API).

## License

This project is for educational and research purposes. Respect copyright and Yoto's terms of service. The sample card data in this repository is synthetic and is intended for documentation and testing only; it does not correspond to live card signatures or purchased content.

### Proprietary / Sensitive Files Not Included

The following items are intentionally excluded from this repository and must be obtained/provided by the user:
- Yoto Android APK files (proprietary)
- Yoto player firmware dumps (proprietary)
- Decompiled APK source trees (copyrighted)
- Real card databases (`card_database.json`, `corpus.json`, etc.) — these may contain purchased card credentials and must not be shared publicly
