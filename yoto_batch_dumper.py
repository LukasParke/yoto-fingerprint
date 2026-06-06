#!/usr/bin/env python3
"""
Yoto Batch Card Dumper - Scan and save multiple Yoto cards.

Place a card on the reader, press Enter to dump, remove and repeat.
Saves each card's data as a JSON file with timestamp and UID in the filename.
"""

import json
import os
import sys
import time
from datetime import datetime

from smartcard.System import readers
from smartcard.scard import SCARD_PROTOCOL_T1


def read_all_pages(conn, max_page=15):
    """Read all pages from a card."""
    pages = {}
    for page in range(max_page + 1):
        data, sw1, sw2 = conn.transmit([0xFF, 0xB0, 0x00, page, 0x04])
        if sw1 == 0x90:
            pages[page] = data.hex() if data else None
        else:
            pages[page] = None
    return pages


def get_uid(conn):
    """Get card UID."""
    data, sw1, sw2 = conn.transmit([0xFF, 0xCA, 0x00, 0x00, 0x00])
    if sw1 == 0x90:
        return bytes(data).hex()
    return None


def dump_card(reader):
    """Dump a single card and return data dict."""
    conn = reader.createConnection()
    try:
        conn.connect(protocol=SCARD_PROTOCOL_T1)
    except Exception:
        return None

    uid = get_uid(conn)
    pages = read_all_pages(conn)
    atr = bytes(conn.getATR()).hex()
    conn.disconnect()

    # Extract URL from NDEF if present
    url = None
    if pages.get(4) and pages.get(5):
        # Simple NDEF payload extraction
        try:
            all_data = b"".join(bytes.fromhex(pages[p]) for p in sorted(pages) if pages.get(p))
            # Find NDEF TLV
            offset = 16  # Skip CC at page 3
            while offset < len(all_data) - 1:
                t = all_data[offset]
                if t == 0x03:
                    length = all_data[offset + 1]
                    ndef_data = all_data[offset + 2:offset + 2 + length]
                    # Parse URI record
                    if len(ndef_data) > 5 and ndef_data[0] == 0xD1 and ndef_data[3] == ord('U'):
                        prefix = ndef_data[4]
                        payload = ndef_data[5:]
                        prefixes = {0x01: "http://www.", 0x02: "https://www.",
                                    0x03: "http://", 0x04: "https://"}
                        url = prefixes.get(prefix, "") + payload.decode('utf-8', errors='replace')
                    break
                elif t == 0xFE:
                    break
                offset += 1
        except Exception:
            pass

    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "uid": uid,
        "atr": atr,
        "pages": pages,
        "url": url,
    }


def main():
    print("=" * 70)
    print("YOTO BATCH CARD DUMPER")
    print("=" * 70)
    print("Place a card on the reader and press Enter to dump.")
    print("Type 'q' and press Enter to quit.")
    print("=" * 70)

    r = readers()
    if not r:
        print("[-] No readers found!")
        sys.exit(1)

    reader = r[0]
    print(f"\n[+] Using reader: {reader}")

    os.makedirs("dumps", exist_ok=True)
    count = 0

    while True:
        inp = input("\n[?] Place card and press Enter (or 'q' to quit): ").strip().lower()
        if inp == 'q':
            break

        data = dump_card(reader)
        if not data:
            print("[-] No card detected or read failed.")
            continue

        uid = data.get("uid") or "unknown"
        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"dumps/yoto_{uid}_{ts}.json"

        with open(filename, "w") as f:
            json.dump(data, f, indent=2)

        count += 1
        print(f"[+] Dumped card {count}: UID={uid}")
        if data.get("url"):
            print(f"    URL: {data['url']}")
        print(f"    Saved to: {filename}")

    print(f"\n[+] Done. {count} card(s) dumped to dumps/")


if __name__ == "__main__":
    main()
