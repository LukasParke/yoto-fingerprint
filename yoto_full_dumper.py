#!/usr/bin/env python3
"""
Yoto Full Card Dumper - Comprehensive extraction of ALL Yoto card data.

Dumps:
- Raw memory (all pages)
- UID and chip identification
- NDEF URI record with full URL decoding
- Lock bits and write protection status
- Card type detection (official vs blank vs EV1)
- JSON export for batch analysis

Usage:
    python yoto_full_dumper.py                    # Interactive mode
    python yoto_full_dumper.py --json output.json # Save to JSON
    python yoto_full_dumper.py --batch            # Batch mode (press Enter between cards)
    python yoto_full_dumper.py --auto             # Auto-detect mode (place cards, automatic)
"""

import json
import sys
import argparse
import time
import select
import os
from datetime import datetime
from smartcard.System import readers
from smartcard.scard import SCARD_PROTOCOL_T1


NDEF_PREFIXES = {
    0x00: '',
    0x01: 'http://www.',
    0x02: 'https://www.',
    0x03: 'http://',
    0x04: 'https://',
    0x05: 'tel:',
    0x06: 'mailto:',
}


def read_page(conn, page):
    """Read a 4-byte page."""
    data, sw1, sw2 = conn.transmit([0xFF, 0xB0, 0x00, page, 0x04])
    if sw1 == 0x90:
        return bytes(data)
    return None


def read_all_pages(conn, max_pages=64):
    """Read as many pages as the card supports."""
    pages = []
    for page in range(max_pages):
        result = read_page(conn, page)
        if result is None:
            break
        pages.append(result)
    return pages


def decode_uid(pages):
    """Extract UID from pages 0-1."""
    if len(pages) < 2:
        return None
    # 7-byte UID: first 3 bytes of page 0 + all 4 bytes of page 1
    uid_bytes = pages[0][:3] + pages[1]
    return uid_bytes.hex()


def decode_cc(pages):
    """Decode Capability Container from page 3."""
    if len(pages) < 4:
        return None
    cc = pages[3]
    return {
        'raw': cc.hex(),
        'magic': f'0x{cc[0]:02x}',
        'version': f'{cc[1] >> 4}.{cc[1] & 0x0f}',
        'data_size': cc[2] * 8,
        'read_access': 'always' if (cc[3] & 0x0f) == 0 else 'restricted',
        'write_access': 'always' if (cc[3] >> 4) == 0 else 'restricted',
    }


def decode_lock_bits(pages):
    """Decode lock bits from page 2."""
    if len(pages) < 3:
        return None
    page2 = pages[2]
    return {
        'raw': page2.hex(),
        'bcc1': f'0x{page2[0]:02x}',
        'internal': f'0x{page2[1]:02x}',
        'lock_bytes': f'0x{page2[2]:02x}{page2[3]:02x}',
        'pages_3_7_locked': bool(page2[2] & 0x01),
        'pages_8_15_locked': bool(page2[2] & 0x02),
        'otp_locked': bool(page2[3] & 0x01),
        'all_locked': page2[2] == 0xff and page2[3] == 0xff,
    }


def decode_ndef(pages):
    """Decode NDEF message from card pages."""
    if len(pages) < 4:
        return None

    # Start from page 3 (CC page), but NDEF data starts after CC
    # For Ultralight, CC is page 3, NDEF starts at page 4
    data = b''.join(pages[4:])

    # Find NDEF TLV
    if len(data) < 2:
        return None

    # Parse TLVs
    pos = 0
    while pos < len(data):
        tlv_type = data[pos]
        if tlv_type == 0x00:  # NULL TLV
            pos += 1
            continue
        if tlv_type == 0xFE:  # Terminator TLV
            break
        if tlv_type == 0x03:  # NDEF Message TLV
            if pos + 1 >= len(data):
                break
            length = data[pos + 1]
            if pos + 2 + length > len(data):
                break
            ndef_data = data[pos + 2:pos + 2 + length]
            return parse_ndef_message(ndef_data)
        # Skip unknown TLV
        if pos + 1 >= len(data):
            break
        length = data[pos + 1]
        pos += 2 + length

    return None


def parse_ndef_message(data):
    """Parse an NDEF message containing URI record(s)."""
    if len(data) < 5:
        return None

    pos = 0
    records = []

    while pos < len(data):
        if pos >= len(data):
            break

        header = data[pos]
        pos += 1

        mb = bool(header & 0x80)
        me = bool(header & 0x40)
        cf = bool(header & 0x20)
        sr = bool(header & 0x10)
        il = bool(header & 0x08)
        tnf = header & 0x07

        if pos >= len(data):
            break
        type_length = data[pos]
        pos += 1

        if sr:
            if pos >= len(data):
                break
            payload_length = data[pos]
            pos += 1
        else:
            if pos + 3 >= len(data):
                break
            payload_length = int.from_bytes(data[pos:pos+4], 'big')
            pos += 4

        id_length = 0
        if il:
            if pos >= len(data):
                break
            id_length = data[pos]
            pos += 1

        if pos + type_length > len(data):
            break
        type_data = data[pos:pos+type_length]
        pos += type_length

        if pos + id_length > len(data):
            break
        id_data = data[pos:pos+id_length]
        pos += id_length

        if pos + payload_length > len(data):
            break
        payload = data[pos:pos+payload_length]
        pos += payload_length

        record = {
            'header': f'0x{header:02x}',
            'mb': mb,
            'me': me,
            'tnf': tnf,
            'type': type_data.decode('utf-8', errors='replace') if type_data else '',
            'payload_length': payload_length,
            'payload_hex': payload.hex(),
        }

        # Decode URI if it's a Well Known Type URI record
        if tnf == 1 and type_data == b'U' and len(payload) > 0:
            prefix_code = payload[0]
            prefix = NDEF_PREFIXES.get(prefix_code, f'[prefix:{prefix_code}]')
            uri = prefix + payload[1:].decode('utf-8', errors='replace')
            record['uri'] = uri
            record['uri_prefix_code'] = prefix_code

        records.append(record)

        if me:
            break

    return records


def detect_card_type(pages):
    """Detect card type based on memory layout and lock bits."""
    if len(pages) < 4:
        return 'unknown'

    cc = pages[3]
    lock = decode_lock_bits(pages)

    # Check for EV1 signature
    # EV1 cards have GET_VERSION command support, but we can't test that via PC/SC easily
    # Instead, use heuristics

    data_size = cc[2] * 8 if cc[0] == 0xE1 else 0

    if lock and lock['all_locked']:
        if data_size == 48:
            return 'mifare_ultralight_locked_48b'
        return 'mifare_ultralight_locked'

    if data_size == 48:
        return 'mifare_ultralight_ev1_48b_or_ntag213'
    if data_size == 144:
        return 'ntag216'
    if data_size == 64:
        return 'ntag213'

    return 'unknown/blank'


def test_write_protection(conn):
    """Test if pages 4+ are writable."""
    results = {}
    for page in [4, 8, 12]:
        orig = read_page(conn, page)
        if orig is None:
            results[page] = {'readable': False}
            continue

        # Try writing test pattern
        test_data = bytes([0xDE, 0xAD, 0xBE, 0xEF])
        apdu = [0xFF, 0xD6, 0x00, page, 0x04] + list(test_data)
        _, sw1, sw2 = conn.transmit(apdu)
        write_ok = (sw1 == 0x90)

        # Read back
        after = read_page(conn, page)
        actually_changed = (after == test_data)

        # Restore original
        if write_ok:
            apdu = [0xFF, 0xD6, 0x00, page, 0x04] + list(orig)
            conn.transmit(apdu)

        results[page] = {
            'readable': True,
            'write_apdu_ok': write_ok,
            'actually_writable': actually_changed,
            'original': orig.hex(),
            'after_test': after.hex() if after else None,
        }

    return results


def dump_card():
    """Dump all data from a Yoto card."""
    r = readers()
    if not r:
        print("[-] No readers found!")
        return None

    reader = r[0]
    conn = reader.createConnection()
    try:
        conn.connect(protocol=SCARD_PROTOCOL_T1)
    except Exception as e:
        return None

    # Read all pages
    pages = read_all_pages(conn, max_pages=64)

    # Run tests
    write_test = test_write_protection(conn)

    conn.disconnect()

    # Build result
    uid = decode_uid(pages)
    cc = decode_cc(pages)
    lock = decode_lock_bits(pages)
    ndef_records = decode_ndef(pages)
    card_type = detect_card_type(pages)

    result = {
        'timestamp': datetime.utcnow().isoformat() + 'Z',
        'reader': str(reader),
        'uid': uid,
        'card_type': card_type,
        'total_pages': len(pages),
        'total_bytes': len(pages) * 4,
        'capability_container': cc,
        'lock_bits': lock,
        'write_test': write_test,
        'ndef_records': ndef_records,
        'raw_pages': [p.hex() for p in pages],
    }

    # Extract URL for convenience
    if ndef_records:
        for rec in ndef_records:
            if 'uri' in rec:
                result['url'] = rec['uri']
                break

    return result


def print_dump(result):
    """Pretty-print card dump."""
    if result is None:
        return

    print("\n" + "=" * 70)
    print("YOTO FULL CARD DUMP")
    print("=" * 70)

    print(f"\n[UID]")
    print(f"  {result['uid']}")

    print(f"\n[Card Type]")
    print(f"  {result['card_type']}")

    print(f"\n[Memory]")
    print(f"  Pages: {result['total_pages']}")
    print(f"  Bytes: {result['total_bytes']}")

    if result['capability_container']:
        cc = result['capability_container']
        print(f"\n[Capability Container]")
        print(f"  Raw:        {cc['raw']}")
        print(f"  Magic:      {cc['magic']}")
        print(f"  Version:    {cc['version']}")
        print(f"  Data size:  {cc['data_size']} bytes")
        print(f"  Read:       {cc['read_access']}")
        print(f"  Write:      {cc['write_access']}")

    if result['lock_bits']:
        lb = result['lock_bits']
        print(f"\n[Lock Bits]")
        print(f"  Raw:           {lb['raw']}")
        print(f"  BCC1:          {lb['bcc1']}")
        print(f"  Lock bytes:    {lb['lock_bytes']}")
        print(f"  Pages 3-7:     {'LOCKED' if lb['pages_3_7_locked'] else 'unlocked'}")
        print(f"  Pages 8-15:    {'LOCKED' if lb['pages_8_15_locked'] else 'unlocked'}")
        print(f"  OTP:           {'LOCKED' if lb['otp_locked'] else 'unlocked'}")
        print(f"  All locked:    {lb['all_locked']}")

    print(f"\n[Write Protection Test]")
    for page, test in result['write_test'].items():
        status = "WRITABLE" if test.get('actually_writable') else "LOCKED/READ-ONLY"
        print(f"  Page {page:2d}: {status}")

    print(f"\n[NDEF Records]")
    if result['ndef_records']:
        for i, rec in enumerate(result['ndef_records']):
            print(f"  Record {i}:")
            print(f"    Type:     {rec['type']}")
            print(f"    TNF:      {rec['tnf']}")
            if 'uri' in rec:
                print(f"    URI:      {rec['uri']}")
    else:
        print("  No NDEF records found")

    if 'url' in result:
        print(f"\n[Extracted URL]")
        print(f"  {result['url']}")

    print(f"\n[Raw Memory Dump]")
    for i, page_hex in enumerate(result['raw_pages']):
        page_bytes = bytes.fromhex(page_hex)
        ascii_str = ''.join(chr(b) if 32 <= b < 127 else '.' for b in page_bytes)
        print(f"  Page {i:02d}: {page_hex}  |{ascii_str}|")

    print("=" * 70)


def print_preview(result):
    """Print a compact one-line preview of a card dump."""
    uid = result.get('uid', 'unknown')
    card_type = result.get('card_type', 'unknown')
    url = result.get('url', 'no URL')
    locked = result.get('lock_bits', {}).get('all_locked', False)
    lock_str = "LOCKED" if locked else "unlocked"
    pages = result.get('total_pages', 0)
    print(f"    UID={uid} | {pages} pages | {lock_str} | type={card_type}")
    print(f"    URL: {url}")


def is_card_present(reader):
    """Check if a card is present on the reader without crashing."""
    conn = reader.createConnection()
    try:
        conn.connect(protocol=SCARD_PROTOCOL_T1)
        conn.disconnect()
        return True
    except Exception:
        return False


def auto_mode(json_file=None):
    """Auto-detect mode: poll reader, dump cards as they're placed."""
    r = readers()
    if not r:
        print("[-] No readers found!")
        sys.exit(1)

    reader = r[0]
    print(f"[+] Reader: {reader}")
    print("[+] Auto-detect mode active. Place a card to scan it.")
    print("[+] Remove card when done. Press 'q' + Enter to quit.")
    print("")

    all_results = []
    last_uid = None
    card_present = False
    dumped_this_session = set()  # UIDs dumped since last removal

    while True:
        # Check for quit input (non-blocking)
        if select.select([sys.stdin], [], [], 0)[0]:
            line = sys.stdin.readline().strip().lower()
            if line == 'q':
                break

        # Check card presence
        present = is_card_present(reader)

        if present and not card_present:
            # Card was just placed
            card_present = True
            print(f"[+] Card detected! Dumping...")

            result = dump_card()
            if result:
                uid = result.get('uid')

                # Skip if we already dumped this UID since last removal
                if uid and uid in dumped_this_session:
                    print(f"[!] Already dumped UID {uid} — remove and re-insert to re-dump")
                else:
                    if uid:
                        dumped_this_session.add(uid)
                        last_uid = uid

                    print(f"[+] Dump complete!")
                    print_preview(result)
                    all_results.append(result)

                    if json_file:
                        with open(json_file, 'w') as f:
                            json.dump(all_results, f, indent=2)
                        print(f"[+] Saved {len(all_results)} card(s) to {json_file}")
            else:
                print("[-] Failed to read card")

            print("")

        elif not present and card_present:
            # Card was just removed
            card_present = False
            dumped_this_session.clear()
            print("[+] Card removed. Ready for next card.")
            print("")

        time.sleep(0.3)

    print(f"\n[+] Total cards dumped: {len(all_results)}")
    if json_file:
        print(f"[+] Corpus saved to: {json_file}")


def batch_mode(json_file=None):
    """Original batch mode: press Enter between cards."""
    all_results = []
    print("Batch mode: Place card, press Enter to dump. Empty line to quit.")
    while True:
        inp = input("\nPlace card and press Enter (or type 'q' to quit): ").strip()
        if inp.lower() == 'q' or not inp:
            break
        result = dump_card()
        if result:
            print_dump(result)
            all_results.append(result)
            if json_file:
                with open(json_file, 'w') as f:
                    json.dump(all_results, f, indent=2)
                print(f"[+] Saved {len(all_results)} card(s) to {json_file}")
        else:
            print("[-] No card detected")

    print(f"\n[+] Total cards dumped: {len(all_results)}")


def main():
    parser = argparse.ArgumentParser(description="Comprehensive Yoto card dumper")
    parser.add_argument("--json", metavar="FILE", help="Save dump to JSON file")
    parser.add_argument("--batch", action="store_true", help="Batch mode - press Enter between cards")
    parser.add_argument("--auto", action="store_true", help="Auto-detect mode - place cards automatically")
    args = parser.parse_args()

    if args.auto:
        auto_mode(json_file=args.json)
    elif args.batch:
        batch_mode(json_file=args.json)
    else:
        result = dump_card()
        if result:
            print_dump(result)
            if args.json:
                with open(args.json, 'w') as f:
                    json.dump(result, f, indent=2)
                print(f"[+] Saved to {args.json}")
        else:
            print("[-] No card detected")
            sys.exit(1)


if __name__ == "__main__":
    main()
