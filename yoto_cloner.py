#!/usr/bin/env python3
"""
Yoto Card Cloner - Exact byte-for-byte card cloning tool.

Reads all pages from a source Yoto card and writes them to a blank
MIFARE Ultralight compatible card. This is useful for backing up
cards or creating working duplicates using the cache-based workaround.

WARNING: The destination card must be blank/unlocked. Official Yoto
cards typically have factory lock bits set and cannot be overwritten.
"""

import sys
import time
from smartcard.System import readers
from smartcard.scard import SCARD_PROTOCOL_T1


def read_all_pages(conn, max_page=15):
    """Read all pages from a card."""
    pages = {}
    for page in range(max_page + 1):
        data, sw1, sw2 = conn.transmit([0xFF, 0xB0, 0x00, page, 0x04])
        if sw1 == 0x90:
            pages[page] = bytes(data)
        else:
            pages[page] = None
    return pages


def write_page_direct(conn, page, data):
    """Write a 4-byte page using direct MIFARE WRITE (0xA2)."""
    apdu = [0xFF, 0x00, 0x00, 0x00, 0x06, 0xA2, page] + list(data)
    _, sw1, sw2 = conn.transmit(apdu)
    return sw1 == 0x90


def write_page_pcsc(conn, page, data):
    """Write a 4-byte page using PC/SC UPDATE BINARY."""
    apdu = [0xFF, 0xD6, 0x00, page, 0x04] + list(data)
    _, sw1, sw2 = conn.transmit(apdu)
    return sw1 == 0x90


def clone_card(src_reader_idx=0, dst_reader_idx=None, use_direct=True):
    """Clone from source reader to destination reader."""
    r = readers()
    if len(r) < 1:
        print("[-] No readers found!")
        return False

    if len(r) < 2 and dst_reader_idx is None:
        print("[-] Only one reader found. Insert destination card after reading source.")
        dst_reader_idx = src_reader_idx

    src_reader = r[src_reader_idx]
    dst_reader = r[dst_reader_idx] if dst_reader_idx is not None else src_reader

    # Read source card
    print(f"[+] Using source reader: {src_reader}")
    src_conn = src_reader.createConnection()
    try:
        src_conn.connect(protocol=SCARD_PROTOCOL_T1)
    except Exception as e:
        print(f"[-] No source card present: {e}")
        return False

    print("[+] Reading source card...")
    src_pages = read_all_pages(src_conn)
    src_conn.disconnect()

    uid = src_pages.get(0, b"") + src_pages.get(1, b"")[:1]
    print(f"[+] Source UID: {uid.hex()}")
    print(f"[+] Pages read: {sum(1 for p in src_pages.values() if p is not None)}/16")

    # Show hex dump
    print("\n[+] Source card dump:")
    for page in sorted(src_pages):
        data = src_pages[page]
        if data:
            ascii_repr = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
            print(f"  Page {page:02d}: {data.hex()} | {ascii_repr}")

    # Check lock bits
    if src_pages.get(2):
        lock_bytes = src_pages[2][2:4]
        print(f"\n[+] Source lock bytes: {lock_bytes.hex()}")
        if lock_bytes[0] & 0x0F:
            print("    WARNING: Source card has lock bits set (factory locked)")

    # If same reader, prompt for card swap
    if src_reader_idx == dst_reader_idx:
        input("\n[?] Remove source card and insert blank destination card, then press Enter...")

    # Write destination card
    print(f"\n[+] Using destination reader: {dst_reader}")
    dst_conn = dst_reader.createConnection()
    try:
        dst_conn.connect(protocol=SCARD_PROTOCOL_T1)
    except Exception as e:
        print(f"[-] No destination card present: {e}")
        return False

    print("[+] Writing to destination card...")

    # Read destination current state
    dst_pages = read_all_pages(dst_conn)
    if dst_pages.get(2):
        dst_lock = dst_pages[2][2:4]
        print(f"[+] Destination lock bytes: {dst_lock.hex()}")
        if dst_lock[0] & 0x0F:
            print("[!] WARNING: Destination card appears locked. Write may fail.")

    success = True
    for page in sorted(src_pages):
        src_data = src_pages[page]
        if src_data is None:
            continue

        # Don't overwrite UID pages (0-1) unless explicitly requested
        if page <= 1:
            print(f"  [SKIP] Page {page:02d} (UID - not overwritten)")
            continue

        # Try PC/SC first, then direct
        if use_direct:
            ok = write_page_direct(dst_conn, page, src_data)
        else:
            ok = write_page_pcsc(dst_conn, page, src_data)

        if ok:
            # Verify
            time.sleep(0.05)
            data, sw1, sw2 = dst_conn.transmit([0xFF, 0xB0, 0x00, page, 0x04])
            if sw1 == 0x90 and bytes(data) == src_data:
                print(f"  [OK] Page {page:02d} written and verified")
            else:
                print(f"  [FAIL] Page {page:02d} verification failed")
                success = False
        else:
            print(f"  [FAIL] Page {page:02d} write failed")
            success = False

    dst_conn.disconnect()

    if success:
        print("\n[+] Clone completed successfully!")
    else:
        print("\n[-] Clone completed with errors.")

    return success


def main():
    print("=" * 70)
    print("YOTO CARD CLONER")
    print("=" * 70)
    print("Clones a Yoto card byte-for-byte to a blank MIFARE Ultralight card.")
    print("WARNING: Destination card must be blank and unlocked.")
    print("=" * 70)

    r = readers()
    print(f"\n[+] Found {len(r)} reader(s):")
    for i, reader in enumerate(r):
        print(f"    [{i}] {reader}")

    if len(r) >= 2:
        print("\n[+] Two readers detected - ready for direct card-to-card cloning.")
        clone_card(src_reader_idx=0, dst_reader_idx=1)
    else:
        print("\n[+] One reader detected - will prompt for card swap.")
        clone_card(src_reader_idx=0, dst_reader_idx=0)


if __name__ == "__main__":
    main()
