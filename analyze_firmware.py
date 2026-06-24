#!/usr/bin/env python3
"""Analyze Yoto firmware dump for signature-related strings and code."""

import sys

def find_strings(data, terms):
    print('Searching for interesting strings:')
    for term in terms:
        count = data.count(term)
        if count > 0:
            print(f'  {term!r}: {count} occurrences')
            idx = data.find(term)
            shown = 0
            while idx != -1 and shown < 3:
                context = data[max(0,idx-40):idx+len(term)+40]
                printable = ''
                for b in context:
                    if 32 <= b < 127:
                        printable += chr(b)
                    elif b == 0:
                        printable += '|'
                    else:
                        printable += '.'
                print(f'    at 0x{idx:06x}: {printable}')
                idx = data.find(term, idx+1)
                shown += 1

def show_context(data, needle, radius=80):
    idx = data.find(needle)
    if idx == -1:
        print(f'  Not found: {needle!r}')
        return
    context = data[max(0,idx-radius):idx+len(needle)+radius]
    printable = ''
    for b in context:
        if 32 <= b < 127:
            printable += chr(b)
        elif b == 0:
            printable += '\n'
        else:
            printable += '.'
    print(f'  Around 0x{idx:06x}:')
    for line in printable.split('\n'):
        if line.strip():
            print(f'    {line}')

def main():
    # This tool expects a user-provided firmware dump at firmware/yoto_mini_v2.bin.
    # Firmware dumps are proprietary and are not included in this repository.
    with open('firmware/yoto_mini_v2.bin', 'rb') as f:
        data = f.read()

    print(f'Firmware size: {len(data)} bytes ({len(data)/1024/1024:.2f} MB)')
    print()

    # Search for interesting strings
    terms = [
        b'yoto.io', b'yoto.co', b'yotoplay',
        b'signature', b'invalid signature', b'valid signature',
        b'cardId', b'contentId', b'card_id',
        b'NFC', b'NDEF', b'CR95HF', b'Ultralight',
        b'physical', b'isPhysicalCard',
        b'sha256', b'SHA256', b'HMAC', b'hmac',
        b'encrypt', b'decrypt', b'AES', b'RSA',
        b'hash', b'Hash', b'checksum', b'CheckSum',
        b'token', b'Token', b'auth', b'Auth',
        b'key', b'KEY', b'secret', b'SECRET',
        b'crypto', b'base64', b'Base64', b'urlsafe',
        b'query', b'param', b'qs',
        b'validate', b'verify', b'check',
        b'URL', b'url',
        b'http', b'HTTP',
    ]
    find_strings(data, terms)

    print()
    print('=' * 60)
    print('Context around key strings:')
    print()

    show_context(data, b'invalid signature', 100)
    print()
    show_context(data, b'invalid signature OR failed to read', 100)
    print()
    show_context(data, b'cardId', 100)
    print()
    show_context(data, b'CR95HF NFC chip', 100)
    print()
    show_context(data, b'NDEF record', 100)
    print()
    show_context(data, b'Found the requested signature for a file', 100)

    # Also search for our known card IDs and signatures to see if they're hardcoded
    print()
    print('=' * 60)
    print('Searching for known card IDs/signatures in firmware:')
    known_ids = [b'ABCD1', b'EFGH2', b'IJKL3', b'MNOP4']
    for kid in known_ids:
        idx = data.find(kid)
        if idx != -1:
            print(f'  FOUND card ID {kid!r} at 0x{idx:06x}!')
        else:
            print(f'  Not found: {kid!r}')

if __name__ == '__main__':
    main()
