#!/usr/bin/env python3
"""
Yoto Card Writer - Write Yoto-format NDEF data to NFC cards.

Supports MIFARE Ultralight and compatible tags.
WARNING: Writing to cards can brick them if lock bits are set incorrectly.
Use with caution and only on blank/test cards.
"""

import sys
import argparse
from smartcard.System import readers
from smartcard.scard import SCARD_PROTOCOL_T1


def build_ndef_uri(url):
    """Build a minimal NDEF URI record for MIFARE Ultralight."""
    url_bytes = url.encode('utf-8')

    # URI prefix table for NDEF Well Known Type
    prefixes = {
        b'http://www.': 0x01,
        b'https://www.': 0x02,
        b'http://': 0x03,
        b'https://': 0x04,
    }

    prefix_byte = 0x00
    payload = url_bytes
    for pfx, code in prefixes.items():
        if url_bytes.startswith(pfx):
            prefix_byte = code
            payload = url_bytes[len(pfx):]
            break

    # NDEF Record Header
    # MB=1, ME=1, CF=0, SR=1, IL=0, TNF=1 (Well Known Type)
    header = 0xD1
    type_length = 1
    payload_length = 1 + len(payload)  # 1 for prefix byte

    record = bytes([header, type_length, payload_length, ord('U'), prefix_byte]) + payload

    # Build TLV structure
    # Page 3: Capability Container (E1 10 06 00)
    cc = bytes([0xE1, 0x10, 0x06, 0x00])

    # NDEF TLV
    ndef_tlv = bytes([0x03, len(record)]) + record

    # Padding to fill remaining space (fill with 0x00)
    total_user = 48  # 12 pages * 4 bytes
    used = len(cc) + len(ndef_tlv)
    padding = bytes([0x00] * (total_user - used - 1))

    # Terminator TLV
    terminator = bytes([0xFE])

    full_data = cc + ndef_tlv + padding + terminator

    # Split into 4-byte pages
    pages = [full_data[i:i+4] for i in range(0, len(full_data), 4)]

    return pages


def write_page(conn, page, data):
    """Write a 4-byte page using PC/SC UPDATE BINARY."""
    apdu = [0xFF, 0xD6, 0x00, page, 0x04] + list(data)
    _, sw1, sw2 = conn.transmit(apdu)
    return sw1 == 0x90


def write_page_direct(conn, page, data):
    """Write a 4-byte page using direct MIFARE WRITE (0xA2)."""
    apdu = [0xFF, 0x00, 0x00, 0x00, 0x06, 0xA2, page] + list(data)
    _, sw1, sw2 = conn.transmit(apdu)
    return sw1 == 0x90


def write_card(url, use_direct=False, auto_confirm=False):
    """Write Yoto URL to a blank MIFARE Ultralight card."""
    r = readers()
    if not r:
        print("[-] No readers found!")
        return False

    reader = r[0]
    print(f"[+] Using reader: {reader}")

    conn = reader.createConnection()
    try:
        conn.connect(protocol=SCARD_PROTOCOL_T1)
    except Exception as e:
        print(f"[-] No card present: {e}")
        return False

    print("[+] Card connected")

    # Read current state
    print("\n[+] Reading current card state...")
    orig_pages = []
    for page in range(16):
        data, sw1, sw2 = conn.transmit([0xFF, 0xB0, 0x00, page, 0x04])
        if sw1 == 0x90:
            orig_pages.append(bytes(data))
        else:
            orig_pages.append(None)

    print(f"    Page 0 (UID):  {orig_pages[0].hex() if orig_pages[0] else 'N/A'}")
    print(f"    Page 1 (UID):  {orig_pages[1].hex() if orig_pages[1] else 'N/A'}")
    print(f"    Page 2 (Lock): {orig_pages[2].hex() if orig_pages[2] else 'N/A'}")
    print(f"    Page 3 (CC):   {orig_pages[3].hex() if orig_pages[3] else 'N/A'}")

    # Check if card is already locked
    if orig_pages[2]:
        lock_byte = orig_pages[2][0]
        if lock_byte & 0x02:  # Pages 4-7 locked
            print("\n[!] WARNING: Card appears to have lock bits set for pages 4-7")
            print("    Write may fail silently or return error.")

    # Build NDEF data
    print(f"\n[+] Building NDEF data for URL: {url}")
    pages = build_ndef_uri(url)

    print(f"[+] Writing {len(pages)} pages (pages 3-{3+len(pages)-1}):")
    for i, page_data in enumerate(pages):
        page_num = 3 + i
        print(f"    Page {page_num:02d}: {page_data.hex()}")

    # Confirm
    if not auto_confirm:
        confirm = input("\n[?] Proceed with write? This may permanently alter the card. [y/N] ")
        if confirm.lower() != 'y':
            print("[-] Aborted.")
            conn.disconnect()
            return False

    # Write pages
    success = True
    for i, page_data in enumerate(pages):
        page_num = 3 + i
        if use_direct:
            ok = write_page_direct(conn, page_num, page_data)
        else:
            ok = write_page(conn, page_num, page_data)

        if ok:
            # Verify
            data, sw1, sw2 = conn.transmit([0xFF, 0xB0, 0x00, page_num, 0x04])
            if sw1 == 0x90 and bytes(data) == page_data:
                print(f"    [OK] Page {page_num:02d} written and verified")
            else:
                print(f"    [FAIL] Page {page_num:02d} write returned OK but verification failed")
                success = False
        else:
            print(f"    [FAIL] Page {page_num:02d} write failed")
            success = False

    conn.disconnect()

    if success:
        print("\n[+] Card written successfully!")
    else:
        print("\n[-] Card write partially or fully failed.")

    return success


def main():
    parser = argparse.ArgumentParser(description="Write Yoto-format NDEF data to NFC cards")
    parser.add_argument("url", help="Yoto URL to write (e.g., https://yoto.io/XXXXX?AAAAAA-BBBBBB=CCCCCCCCCCCCC)")
    parser.add_argument("--direct", action="store_true", help="Use direct MIFARE WRITE command instead of PC/SC")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt")
    args = parser.parse_args()

    print("=" * 70)
    print("YOTO CARD WRITER")
    print("=" * 70)
    print("WARNING: Only use on blank/test cards. Official cards are usually locked.")
    print("=" * 70)

    write_card(args.url, use_direct=args.direct, auto_confirm=args.yes)


if __name__ == "__main__":
    main()
