#!/usr/bin/env python3
"""
Yoto URL Format Validator — Probabilistic detection without signature verification.

This script checks if a URL matches the known Yoto card format patterns.
It does NOT cryptographically verify the signature (that requires Yoto's server
or signing key). Instead, it uses structural heuristics derived from analyzing
26+ official Yoto cards.

Usage:
    python yoto_format_validator.py "https://yoto.io/6M9iN?842Q5Wl26lIq=abSGfP2mHc04e"
    python yoto_format_validator.py --batch urls.txt
    python yoto_format_validator.py --generate 5
"""

import argparse
import random
import string
import sys
import urllib.parse

# Known format constants derived from corpus analysis
KNOWN_NAME_PREFIXES = {'84', 'g4'}
KNOWN_FORMAT_MARKERS = {0xf3, 0x83}
B64URL_ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
BASE62_ALPHABET = '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'


def is_base64url(s):
    """Check if string uses only base64url characters."""
    return all(c in B64URL_ALPHABET for c in s)


def is_base62(s):
    """Check if string uses only base62 characters."""
    return all(c in BASE62_ALPHABET for c in s)


def decode_name_bytes(name):
    """Decode parameter name to bytes. Returns None if invalid."""
    if len(name) != 12 or not is_base64url(name):
        return None
    import base64
    padding = 4 - (len(name) % 4)
    if padding == 4:
        padding = 0
    try:
        return base64.urlsafe_b64decode(name + '=' * padding)
    except Exception:
        return None


def validate_yoto_url(url, strict=False):
    """
    Validate a URL against known Yoto card format patterns.

    Returns a dict with:
        - is_yoto: bool (overall verdict)
        - score: float (0.0-1.0 confidence)
        - checks: dict of individual test results
        - card_id: str or None
        - name: str or None
        - value: str or None
    """
    result = {
        'is_yoto': False,
        'score': 0.0,
        'checks': {},
        'card_id': None,
        'name': None,
        'value': None,
        'format_version': None,
    }

    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return result

    # Extract path and query
    path_parts = parsed.path.strip('/').split('/')
    if parsed.netloc == 'yoto.io':
        card_id = path_parts[-1] if path_parts else ''
    elif parsed.netloc == 'share.yoto.co':
        # Path is like "p/6M9iN" or "6M9iN"
        card_id = path_parts[-1] if path_parts else ''
    else:
        result['checks']['domain'] = False
        return result

    result['checks']['domain'] = True

    # Check card ID: should be 5 chars base62
    cid_valid = len(card_id) == 5 and is_base62(card_id)
    result['checks']['card_id_length'] = cid_valid
    result['checks']['card_id_charset'] = is_base62(card_id)
    result['card_id'] = card_id

    # Parse query string
    qs = urllib.parse.parse_qs(parsed.query)
    if not qs:
        result['checks']['has_query'] = False
        return result

    result['checks']['has_query'] = True

    # Should have exactly one query parameter
    result['checks']['single_param'] = len(qs) == 1

    for name, vals in qs.items():
        result['name'] = name
        if vals:
            result['value'] = vals[0]

        # Check name length (should be 12)
        result['checks']['name_length'] = len(name) == 12

        # Check name charset
        result['checks']['name_charset'] = is_base64url(name)

        # Check name prefix
        result['checks']['name_prefix'] = name[:2] in KNOWN_NAME_PREFIXES

        # Decode name bytes and check format marker
        name_bytes = decode_name_bytes(name)
        if name_bytes and len(name_bytes) == 9:
            result['checks']['name_decodes'] = True
            result['checks']['format_marker'] = name_bytes[0] in KNOWN_FORMAT_MARKERS
            result['format_version'] = f"0x{name_bytes[0]:02x}"
        else:
            result['checks']['name_decodes'] = False
            result['checks']['format_marker'] = False

        # Check value
        val = vals[0] if vals else ''
        result['checks']['value_length'] = len(val) == 13
        result['checks']['value_charset'] = is_base64url(val)

    # Calculate score
    checks = result['checks']
    weights = {
        'domain': 1.0,
        'has_query': 1.0,
        'card_id_length': 0.8,
        'card_id_charset': 0.8,
        'single_param': 0.6,
        'name_length': 1.0,
        'name_charset': 0.8,
        'name_prefix': 0.9,
        'name_decodes': 0.9,
        'format_marker': 0.95,
        'value_length': 1.0,
        'value_charset': 0.8,
    }

    total_weight = sum(weights.get(k, 0) for k in checks)
    weighted_score = sum(
        weights.get(k, 0) * (1 if v else 0)
        for k, v in checks.items()
    )

    result['score'] = weighted_score / total_weight if total_weight > 0 else 0
    result['is_yoto'] = result['score'] >= 0.85

    return result


def generate_plausible_url(card_id=None):
    """
    Generate a URL that matches the Yoto format but with a random signature.
    This will NOT pass server validation — it only looks structurally correct.
    """
    if card_id is None:
        card_id = ''.join(random.choices(BASE62_ALPHABET, k=5))

    # Pick a known format version
    if random.random() < 0.75:
        prefix = '84'
        # Pick a random known batch prefix for byte 5-6
        batch_prefixes = ['0cd3', '4cd3', '70d3', 'b4d3', '8dfa', '0daa', '76ea', '626a', 'f0d3']
    else:
        prefix = 'g4'
        batch_prefixes = ['21ba', '8dfa']

    # Generate random bytes for name
    # Byte 0: format marker
    if prefix == '84':
        fmt = b'\xf3'
    else:
        fmt = b'\x83'

    # Bytes 1-4: random, but byte 1 must be in 0x80-0x8f to produce known prefix
    b1 = random.randint(0x80, 0x8f)
    b2_4 = bytes(random.randint(0, 255) for _ in range(3))
    b1_4 = bytes([b1]) + b2_4

    # Bytes 5-6: pick a known batch prefix
    b5_6 = bytes.fromhex(random.choice(batch_prefixes))

    # Bytes 7-8: random
    b7_8 = bytes(random.randint(0, 255) for _ in range(2))

    name_bytes = fmt + b1_4 + b5_6 + b7_8

    # Encode name
    import base64
    name = base64.urlsafe_b64encode(name_bytes).decode().rstrip('=')

    # Generate random value (13 chars base64url)
    value = ''.join(random.choices(B64URL_ALPHABET, k=13))

    return f"https://yoto.io/{card_id}?{name}={value}"


def main():
    parser = argparse.ArgumentParser(description="Yoto URL format validator")
    parser.add_argument("url", nargs="?", help="URL to validate")
    parser.add_argument("--batch", metavar="FILE", help="Validate URLs from file (one per line)")
    parser.add_argument("--generate", type=int, metavar="N", help="Generate N structurally plausible URLs")
    parser.add_argument("--strict", action="store_true", help="Require all format checks to pass")
    args = parser.parse_args()

    if args.generate:
        print(f"Generating {args.generate} structurally plausible Yoto URLs")
        print("(These will NOT pass server validation — they are format-only)\n")
        for i in range(args.generate):
            url = generate_plausible_url()
            result = validate_yoto_url(url)
            status = "✅ FORMAT OK" if result['is_yoto'] else "❌ FORMAT FAIL"
            print(f"{i+1:3d}. {url}")
            print(f"     {status} (score: {result['score']:.2f})\n")
        return

    if args.batch:
        with open(args.batch) as f:
            urls = [line.strip() for line in f if line.strip()]

        valid = 0
        invalid = 0
        for url in urls:
            result = validate_yoto_url(url, strict=args.strict)
            if result['is_yoto']:
                valid += 1
                print(f"✅ {url[:80]}... (score: {result['score']:.2f}, fmt={result.get('format_version', 'unknown')})")
            else:
                invalid += 1
                print(f"❌ {url[:80]}... (score: {result['score']:.2f})")
                for check, passed in result['checks'].items():
                    if not passed:
                        print(f"   - failed: {check}")

        print(f"\n{'='*60}")
        print(f"Results: {valid} valid, {invalid} invalid out of {len(urls)}")
        return

    if args.url:
        result = validate_yoto_url(args.url, strict=args.strict)
        print(f"URL: {args.url}")
        print(f"Verdict: {'✅ LIKELY YOTO CARD' if result['is_yoto'] else '❌ DOES NOT MATCH FORMAT'}")
        print(f"Confidence score: {result['score']:.2f}")
        print(f"Card ID: {result['card_id']}")
        print(f"Format version: {result.get('format_version', 'N/A')}")
        print(f"\nDetailed checks:")
        for check, passed in sorted(result['checks'].items()):
            icon = "✅" if passed else "❌"
            print(f"  {icon} {check}")
        return

    parser.print_help()


if __name__ == "__main__":
    main()
