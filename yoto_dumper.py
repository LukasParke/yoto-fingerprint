#!/usr/bin/env python3
"""
Yoto Card Dumper - Comprehensive NFC card analysis tool.

Reads and analyzes Yoto NFC cards via PC/SC compliant readers.
Supports MIFARE Ultralight and compatible tags.
"""

import sys
import struct
from smartcard.System import readers
from smartcard.scard import SCARD_PROTOCOL_T1


def get_readers():
    """List available PC/SC readers."""
    return readers()


def connect(reader):
    """Connect to a card on the given reader."""
    conn = reader.createConnection()
    try:
        conn.connect(protocol=SCARD_PROTOCOL_T1)
        return conn
    except Exception as e:
        return None


def transmit(conn, apdu):
    """Transmit APDU and return (data, sw1, sw2)."""
    return conn.transmit(apdu)


def get_uid(conn):
    """Get card UID."""
    data, sw1, sw2 = transmit(conn, [0xFF, 0xCA, 0x00, 0x00, 0x00])
    if sw1 == 0x90:
        return bytes(data)
    return None


def read_page(conn, page):
    """Read a 4-byte page via PC/SC."""
    data, sw1, sw2 = transmit(conn, [0xFF, 0xB0, 0x00, page, 0x04])
    if sw1 == 0x90:
        return bytes(data)
    return None


def read_pages_direct(conn, start_page):
    """Read 16 bytes (4 pages) via direct MIFARE READ command."""
    data, sw1, sw2 = transmit(conn, [0xFF, 0x00, 0x00, 0x00, 0x02, 0x30, start_page])
    if sw1 == 0x90:
        return bytes(data)
    return None


def get_card_type(atr):
    """Identify card type from ATR historical bytes."""
    if len(atr) < 16:
        return "Unknown"
    # Historical bytes for MIFARE family
    hb = atr[11:14] if len(atr) >= 14 else []
    if len(hb) >= 3:
        if hb[0] == 0x03:
            sizes = {0x00: "MIFARE Mini", 0x01: "MIFARE 1K", 0x02: "MIFARE 4K",
                     0x03: "MIFARE Ultralight", 0x04: "MIFARE Ultralight C",
                     0x05: "MIFARE Ultralight EV1", 0x06: "MIFARE Ultralight Nano",
                     0x07: "MIFARE DESFire", 0x08: "MIFARE Plus"}
            size_code = hb[2]
            return sizes.get(size_code, f"MIFARE family (code {size_code:02x})")
    return f"Unknown ATR: {bytes(atr).hex()}"


def parse_ndef_tlv(data, start_offset=12):
    """Parse NDEF TLV structure from raw card memory.

    Args:
        data: Raw card bytes
        start_offset: Byte offset to start parsing (default 12 = page 3, CC area)
    """
    offset = start_offset
    result = {"tlvs": []}
    while offset < len(data) - 1:
        t = data[offset]
        if t == 0x00:
            result["tlvs"].append(("NULL", 0, b""))
            offset += 1
            continue
        if t == 0xFE:
            result["tlvs"].append(("TERMINATOR", 0, b""))
            break
        if t == 0x03:
            length = data[offset + 1]
            if length == 0xFF and offset + 3 < len(data):
                length = struct.unpack(">H", data[offset+2:offset+4])[0]
                ndef_data = data[offset+4:offset+4+length]
                offset += 4 + length
            else:
                ndef_data = data[offset+2:offset+2+length]
                offset += 2 + length
            result["tlvs"].append(("NDEF", length, ndef_data))
            result["ndef"] = ndef_data
            continue
        # Unknown TLV
        result["tlvs"].append((f"UNKNOWN_0x{t:02x}", 0, b""))
        offset += 1
    return result


def parse_ndef_record(data):
    """Parse a single NDEF record."""
    if len(data) < 3:
        return None
    header = data[0]
    mb = bool(header & 0x80)
    me = bool(header & 0x40)
    cf = bool(header & 0x20)
    sr = bool(header & 0x10)
    il = bool(header & 0x08)
    tnf = header & 0x07

    offset = 1
    type_length = data[offset]
    offset += 1

    if sr:
        payload_length = data[offset]
        offset += 1
    else:
        payload_length = struct.unpack(">I", data[offset:offset+4])[0]
        offset += 4

    id_length = 0
    if il:
        id_length = data[offset]
        offset += 1

    type_data = data[offset:offset+type_length]
    offset += type_length
    id_data = data[offset:offset+id_length]
    offset += id_length
    payload = data[offset:offset+payload_length]

    tnf_names = {
        0: "Empty", 1: "NFC Well Known Type", 2: "Media Type",
        3: "Absolute URI", 4: "External Type", 5: "Unknown",
        6: "Unchanged", 7: "Reserved"
    }

    uri_prefixes = {
        0x00: "", 0x01: "http://www.", 0x02: "https://www.",
        0x03: "http://", 0x04: "https://", 0x05: "tel:",
        0x06: "mailto:", 0x07: "ftp://anonymous:anonymous@",
        0x08: "ftp://ftp.", 0x09: "ftps://", 0x0A: "sftp://",
        0x0B: "smb://", 0x0C: "nfs://", 0x0D: "ftp://",
        0x0E: "dav://", 0x0F: "news:", 0x10: "telnet://",
        0x11: "imap:", 0x12: "rtsp://", 0x13: "urn:",
        0x14: "pop:", 0x15: "sip:", 0x16: "sips:",
        0x17: "tftp:", 0x18: "btspp://", 0x19: "btl2cap://",
        0x1A: "btgoep://", 0x1B: "tcpobex://", 0x1C: "irdaobex://",
        0x1D: "file://", 0x1E: "urn:epc:id:", 0x1F: "urn:epc:tag:",
        0x20: "urn:epc:pat:", 0x21: "urn:epc:raw:", 0x22: "urn:epc:",
        0x23: "urn:nfc:"
    }

    uri = None
    if tnf == 1 and type_data == b'U' and payload:
        prefix = uri_prefixes.get(payload[0], f"[{payload[0]:02x}]")
        uri = prefix + payload[1:].decode('utf-8', errors='replace')

    return {
        "header": {"mb": mb, "me": me, "cf": cf, "sr": sr, "il": il, "tnf": tnf, "tnf_name": tnf_names.get(tnf, "?")},
        "type": bytes(type_data),
        "id": bytes(id_data),
        "payload": bytes(payload),
        "uri": uri,
        "remaining": data[offset+payload_length:]
    }


def analyze_url(url):
    """Analyze a Yoto card URL."""
    from urllib.parse import urlparse, parse_qs
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    path = parsed.path.strip('/')

    result = {
        "url": url,
        "card_id": path,
        "card_id_len": len(path),
        "query_params": dict(qs),
    }

    for key, values in qs.items():
        result["param_name"] = key
        result["param_name_len"] = len(key)
        result["param_value"] = values[0]
        result["param_value_len"] = len(values[0])

    return result


def test_write_protection(conn, reader):
    """Test if card pages are write-protected."""
    import time
    results = {}
    for page in [4, 8, 12]:
        # Read current value
        orig = read_page(conn, page)
        if not orig:
            results[page] = "UNREADABLE"
            continue

        # Try direct MIFARE WRITE (PC/SC UPDATE BINARY always fails on these cards)
        test_data = [0xFF, 0x00, 0x00, 0x00, 0x06, 0xA2, page, 0x00, 0x00, 0x00, 0x00]
        data, sw1, sw2 = transmit(conn, test_data)
        results[f"page_{page}_direct"] = f"sw={sw1:02x}{sw2:02x}"

        # The direct write may put the card in HALT; try re-reading with reconnection
        time.sleep(0.05)
        after = read_page(conn, page)
        if after is None:
            # Card may need reselection after HALT
            try:
                conn.disconnect()
            except Exception:
                pass
            time.sleep(0.1)
            try:
                conn = reader.createConnection()
                conn.connect(protocol=SCARD_PROTOCOL_T1)
            except Exception:
                results[f"page_{page}_locked"] = "RECONNECT_FAIL"
                continue
            after = read_page(conn, page)

        if after is None:
            results[f"page_{page}_locked"] = "READ_FAIL"
        elif after == orig:
            results[f"page_{page}_locked"] = True  # Data unchanged = write blocked
        else:
            results[f"page_{page}_locked"] = False  # Data changed = write succeeded
            results[f"page_{page}_before"] = orig.hex()
            results[f"page_{page}_after"] = after.hex()
    return results, conn


def main():
    print("=" * 70)
    print("YOTO CARD DUMPER v2.0 - Comprehensive NFC Analysis")
    print("=" * 70)

    r = get_readers()
    print(f"\n[+] Found {len(r)} reader(s):")
    for i, reader in enumerate(r):
        print(f"    [{i}] {reader}")

    if not r:
        print("[-] No readers found!")
        sys.exit(1)

    reader = r[0]
    print(f"\n[+] Using: {reader}")

    conn = connect(reader)
    if not conn:
        print("[-] No card present or connection failed!")
        sys.exit(1)

    print("[+] Card connected")

    atr = bytes(conn.getATR())
    print(f"\n[+] ATR: {atr.hex()}")
    print(f"[+] Card type: {get_card_type(atr)}")

    uid = get_uid(conn)
    if uid:
        print(f"[+] UID: {uid.hex()}")
        print(f"    UID length: {len(uid)} bytes")
        if len(uid) == 7:
            print(f"    NXP manufacturer byte: {uid[0]:02x}")
    else:
        print("[-] Could not read UID")

    # Read all pages
    print("\n[+] Card memory dump:")
    print("-" * 70)
    all_data = b""
    for page in range(16):
        data = read_page(conn, page)
        if data:
            all_data += data
            ascii_repr = "".join(chr(b) if 32 <= b < 127 else '.' for b in data)
            print(f"  Page {page:02d} (0x{page:02x}): {data.hex()} | {ascii_repr}")
        else:
            print(f"  Page {page:02d}: READ FAILED")
            if page > 10:
                break
    print("-" * 70)
    print(f"[+] Total bytes read: {len(all_data)}")

    # Parse NDEF (skip CC at pages 0-3, start from page 4)
    print("\n[+] NDEF Analysis:")
    tlv_result = parse_ndef_tlv(all_data, start_offset=16)
    for ttype, length, data in tlv_result.get("tlvs", []):
        if ttype == "NDEF":
            print(f"    NDEF TLV found: {length} bytes")
            rec = parse_ndef_record(data)
            if rec:
                print(f"    Record Type: {rec['type']} ({rec['header']['tnf_name']})")
                print(f"    MB/ME: {rec['header']['mb']}/{rec['header']['me']}")
                print(f"    Payload length: {len(rec['payload'])}")
                if rec['uri']:
                    print(f"    URI: {rec['uri']}")
                    url_analysis = analyze_url(rec['uri'])
                    print(f"    Card ID: {url_analysis['card_id']} ({url_analysis['card_id_len']} chars)")
                    print(f"    Param name: {url_analysis.get('param_name', 'N/A')} ({url_analysis.get('param_name_len', 0)} chars)")
                    print(f"    Param value: {url_analysis.get('param_value', 'N/A')} ({url_analysis.get('param_value_len', 0)} chars)")
        elif ttype == "TERMINATOR":
            print(f"    Terminator TLV (0xFE)")
        elif ttype == "NULL":
            pass
        else:
            print(f"    {ttype} TLV")

    # Test write protection
    print("\n[+] Write protection test:")
    wp, conn = test_write_protection(conn, reader)
    for key, val in wp.items():
        print(f"    {key}: {val}")

    # Capability Container analysis
    if len(all_data) >= 16:
        cc = all_data[12:16]
        print(f"\n[+] Capability Container (page 3): {cc.hex()}")
        print(f"    Magic number: {cc[0]:02x} ({'NDEF' if cc[0] == 0xE1 else 'UNKNOWN'})")
        print(f"    Version: {cc[1] >> 4}.{(cc[1] >> 0) & 0x0f}")
        print(f"    Data area size: {cc[2] * 8} bytes")
        print(f"    Read access: {(cc[3] >> 4) & 0x0f}")
        print(f"    Write access: {(cc[3] >> 0) & 0x0f}")

    # Full hex dump
    print("\n[+] Full hex dump:")
    for i in range(0, len(all_data), 16):
        chunk = all_data[i:i+16]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        ascii_part = "".join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
        print(f"  {i:04x}:  {hex_part:<48}  {ascii_part}")

    conn.disconnect()
    print("\n[+] Done.")


if __name__ == "__main__":
    main()
