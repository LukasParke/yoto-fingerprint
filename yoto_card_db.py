#!/usr/bin/env python3
"""
Yoto Card Database — Lookup, manage, and write cards from a known database.

This tool uses the principle that Yoto card signatures are:
  1. Per-card (bound to card ID)
  2. Permanent (do not expire)
  3. Server-side only (cannot be forged)

Therefore, if you have a database of known (card_id, url) pairs, you can
clone any card in the database by writing its URL to a blank NFC tag.

Usage:
    python yoto_card_db.py list                          # List all cards
    python yoto_card_db.py search "pigeon"               # Search by title
    python yoto_card_db.py lookup ABCD1                  # Lookup by card ID
    python yoto_card_db.py write ABCD1                   # Write card to blank tag
    python yoto_card_db.py server --port 8080            # Start lookup API
    python yoto_card_db.py import --file more_cards.json # Add cards to DB
"""

import argparse
import json
import sys
import urllib.parse
from pathlib import Path

from smartcard.System import readers
from smartcard.scard import SCARD_PROTOCOL_T1


DB_PATH = Path(__file__).parent / "card_database.json"
# NOTE: card_database.json is user-provided and must never be committed to the repository.
# It typically contains real card identifiers and should be kept private.


def load_db():
    """Load the card database from disk."""
    if not DB_PATH.exists():
        print(f"[-] Database not found at {DB_PATH}")
        print("    Run: python yoto_format_validator.py --auto to build corpus first")
        sys.exit(1)
    
    with open(DB_PATH) as f:
        return json.load(f)


def save_db(db):
    """Save the card database to disk."""
    with open(DB_PATH, 'w') as f:
        json.dump(db, f, indent=2)


def find_card(db, query):
    """Find a card by ID or partial title match."""
    query = query.lower()
    matches = []
    
    for entry in db:
        if entry['card_id'].lower() == query:
            return [entry]  # Exact ID match
        title = (entry.get('title') or '').lower()
        if query in title:
            matches.append(entry)
    
    return matches


def print_card(entry, index=None):
    """Pretty-print a card entry."""
    prefix = f"[{index}] " if index is not None else ""
    status = "✅" if entry.get('content_available') else "⚠️"
    print(f"{prefix}{status} {entry['card_id']:<8s} | {entry.get('title', 'Unknown') or 'Unknown'}")
    print(f"     URL: {entry['url']}")
    print(f"     UID: {entry.get('uid', 'N/A')}")
    print(f"     Type: {entry.get('card_type', 'N/A')}")
    print(f"     Content available: {entry.get('content_available', False)}")
    print()


def write_page(conn, page, data):
    """Write a 4-byte page to the card."""
    apdu = [0xFF, 0xD6, 0x00, page, 0x04] + list(data)
    _, sw1, sw2 = conn.transmit(apdu)
    return sw1 == 0x90


def build_ndef_uri(url):
    """Build NDEF message pages for a URL."""
    url_bytes = url.encode('utf-8')
    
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
    
    # NDEF record: header + type_length + payload_length + type + payload
    header = 0xD1  # MB=1, ME=1, CF=0, SR=1, IL=0, TNF=1
    record = bytes([header, 1, 1 + len(payload), ord('U'), prefix_byte]) + payload
    
    # Wrap in TLV
    ndef_tlv = bytes([0x03, len(record)]) + record
    terminator = bytes([0xFE])
    
    full_message = ndef_tlv + terminator
    
    # Pad to page boundary (4 bytes per page)
    while len(full_message) % 4 != 0:
        full_message += b'\x00'
    
    # Split into 4-byte pages starting at page 4
    pages = []
    for i in range(0, len(full_message), 4):
        pages.append(full_message[i:i+4])
    
    return pages


def write_card_to_tag(url):
    """Write a card URL to a blank MIFARE Ultralight tag."""
    r = readers()
    if not r:
        print("[-] No readers found!")
        return False
    
    reader = r[0]
    conn = reader.createConnection()
    try:
        conn.connect(protocol=SCARD_PROTOCOL_T1)
    except Exception as e:
        print(f"[-] No card present: {e}")
        return False
    
    print(f"[+] Writing URL: {url}")
    
    # Build NDEF pages
    pages = build_ndef_uri(url)
    
    # Write starting at page 4
    for i, page_data in enumerate(pages):
        page_num = 4 + i
        if not write_page(conn, page_num, page_data):
            print(f"[-] Failed to write page {page_num}")
            conn.disconnect()
            return False
        print(f"  Wrote page {page_num}: {page_data.hex()}")
    
    conn.disconnect()
    print("[+] Card written successfully")
    return True


def cmd_list(args):
    """List all cards in the database."""
    db = load_db()
    
    available = [e for e in db if e.get('content_available')]
    unavailable = [e for e in db if not e.get('content_available')]
    
    print(f"\nTotal cards: {len(db)}")
    print(f"With active content: {len(available)}")
    print(f"Signatures only (no content): {len(unavailable)}\n")
    
    print("=" * 70)
    print("CARDS WITH ACTIVE CONTENT")
    print("=" * 70)
    for i, entry in enumerate(available, 1):
        print_card(entry, i)
    
    if unavailable:
        print("=" * 70)
        print("SIGNATURES ONLY (CONTENT DELISTED)")
        print("=" * 70)
        for i, entry in enumerate(unavailable, 1):
            print_card(entry, i)


def cmd_lookup(args):
    """Lookup a card by ID."""
    db = load_db()
    matches = find_card(db, args.query)
    
    if not matches:
        print(f"[-] No card found matching '{args.query}'")
        return
    
    if len(matches) == 1:
        print()
        print_card(matches[0])
    else:
        print(f"\n[+] {len(matches)} matches found:\n")
        for i, entry in enumerate(matches, 1):
            print_card(entry, i)


def cmd_search(args):
    """Search cards by title."""
    cmd_lookup(args)  # Same logic


def cmd_write(args):
    """Write a card from the database to a blank NFC tag."""
    db = load_db()
    matches = find_card(db, args.query)
    
    if not matches:
        print(f"[-] No card found matching '{args.query}'")
        return
    
    if len(matches) > 1:
        print(f"[!] Multiple matches found. Please use exact card ID:\n")
        for i, entry in enumerate(matches, 1):
            print_card(entry, i)
        return
    
    entry = matches[0]
    print()
    print_card(entry)
    
    if not args.yes:
        confirm = input("Place blank MIFARE Ultralight card on reader and press Enter to write (or 'n' to cancel): ")
        if confirm.lower() == 'n':
            print("Cancelled")
            return
    
    write_card_to_tag(entry['url'])


def cmd_import(args):
    """Import additional cards into the database."""
    db = load_db()
    
    with open(args.file) as f:
        new_entries = json.load(f)
    
    if isinstance(new_entries, dict):
        # Convert dict format to list
        new_entries = [{'card_id': k, **v} for k, v in new_entries.items()]
    
    existing_ids = {e['card_id'] for e in db}
    added = 0
    updated = 0
    
    for entry in new_entries:
        card_id = entry.get('card_id')
        if not card_id:
            continue
        
        if card_id in existing_ids:
            # Update existing entry
            for i, e in enumerate(db):
                if e['card_id'] == card_id:
                    db[i].update(entry)
                    updated += 1
                    break
        else:
            db.append(entry)
            added += 1
    
    save_db(db)
    print(f"[+] Added {added} new cards, updated {updated} existing cards")
    print(f"[+] Database now has {len(db)} total cards")


def cmd_export(args):
    """Export database in various formats."""
    db = load_db()
    
    if args.format == 'json':
        with open(args.output, 'w') as f:
            json.dump(db, f, indent=2)
    elif args.format == 'urls':
        with open(args.output, 'w') as f:
            for entry in db:
                f.write(entry['url'] + '\n')
    elif args.format == 'csv':
        import csv
        with open(args.output, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['card_id', 'title', 'url', 'content_available'])
            for entry in db:
                writer.writerow([
                    entry['card_id'],
                    entry.get('title', ''),
                    entry['url'],
                    entry.get('content_available', False)
                ])
    
    print(f"[+] Exported {len(db)} cards to {args.output}")


def cmd_server(args):
    """Start a local HTTP API for card lookups."""
    try:
        from flask import Flask, jsonify, request
    except ImportError:
        print("[-] Flask not installed. Run: pip install flask")
        sys.exit(1)
    
    app = Flask(__name__)
    db = load_db()
    db_by_id = {e['card_id']: e for e in db}
    
    @app.route('/')
    def index():
        return jsonify({
            'cards_total': len(db),
            'cards_with_content': len([e for e in db if e.get('content_available')]),
            'endpoints': [
                'GET /cards — list all cards',
                'GET /cards/<card_id> — lookup card by ID',
                'GET /search?q=<query> — search by title',
            ]
        })
    
    @app.route('/cards')
    def list_cards():
        return jsonify([{
            'card_id': e['card_id'],
            'title': e.get('title'),
            'url': e['url'],
            'content_available': e.get('content_available', False)
        } for e in db])
    
    @app.route('/cards/<card_id>')
    def get_card(card_id):
        if card_id in db_by_id:
            e = db_by_id[card_id]
            return jsonify({
                'card_id': e['card_id'],
                'title': e.get('title'),
                'url': e['url'],
                'share_url': e.get('share_url'),
                'content_available': e.get('content_available', False),
                'param_name': e.get('param_name'),
                'param_value': e.get('param_value'),
            })
        return jsonify({'error': 'Card not found'}), 404
    
    @app.route('/search')
    def search_cards():
        query = request.args.get('q', '').lower()
        matches = find_card(db, query)
        return jsonify([{
            'card_id': e['card_id'],
            'title': e.get('title'),
            'url': e['url'],
            'content_available': e.get('content_available', False)
        } for e in matches])
    
    @app.route('/card/<card_id>/linkUrl', methods=['GET'])
    def link_url(card_id):
        """Emulate the Yoto player API endpoint."""
        uid = request.args.get('uid', '')
        original_url = request.args.get('originalUrl', '')
        
        if card_id in db_by_id:
            e = db_by_id[card_id]
            return jsonify({
                'url': e['url'],
                'isPhysicalCard': True,
                'card': {
                    'title': e.get('title'),
                    'contentId': e.get('content_id')
                } if e.get('content_available') else None
            })
        return jsonify({'error': 'Card not found'}), 404
    
    print(f"[+] Starting Yoto Card DB API on http://{args.host}:{args.port}")
    print(f"[+] Loaded {len(db)} cards")
    app.run(host=args.host, port=args.port, debug=args.debug)


def main():
    parser = argparse.ArgumentParser(description="Yoto Card Database Tool")
    subparsers = parser.add_subparsers(dest='command', help='Command')
    
    # list
    subparsers.add_parser('list', help='List all cards in database')
    
    # lookup
    lookup_parser = subparsers.add_parser('lookup', help='Lookup card by ID')
    lookup_parser.add_argument('query', help='Card ID to lookup')
    
    # search
    search_parser = subparsers.add_parser('search', help='Search cards by title')
    search_parser.add_argument('query', help='Search query')
    
    # write
    write_parser = subparsers.add_parser('write', help='Write card to blank NFC tag')
    write_parser.add_argument('query', help='Card ID or title')
    write_parser.add_argument('--yes', '-y', action='store_true', help='Skip confirmation')
    
    # import
    import_parser = subparsers.add_parser('import', help='Import cards into database')
    import_parser.add_argument('--file', required=True, help='JSON file to import')
    
    # export
    export_parser = subparsers.add_parser('export', help='Export database')
    export_parser.add_argument('--format', choices=['json', 'urls', 'csv'], default='json')
    export_parser.add_argument('--output', '-o', default='yoto_cards_export.json')
    
    # server
    server_parser = subparsers.add_parser('server', help='Start lookup API server')
    server_parser.add_argument('--host', default='0.0.0.0')
    server_parser.add_argument('--port', type=int, default=8080)
    server_parser.add_argument('--debug', action='store_true')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    commands = {
        'list': cmd_list,
        'lookup': cmd_lookup,
        'search': cmd_search,
        'write': cmd_write,
        'import': cmd_import,
        'export': cmd_export,
        'server': cmd_server,
    }
    
    commands[args.command](args)


if __name__ == '__main__':
    main()
