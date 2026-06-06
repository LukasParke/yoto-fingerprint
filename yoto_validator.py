#!/usr/bin/env python3
"""
Yoto URL Validator - Check if a Yoto card URL is valid.

Queries the Yoto share page API to verify:
- Whether the signature is valid (isPhysicalCard)
- Whether content exists for the card ID
- Content metadata (title, author, duration, etc.)

This is useful for testing cards without physical NFC hardware,
or for validating URLs before writing them to blank cards.
"""

import json
import re
import sys
import argparse
from urllib.parse import urlparse, parse_qs

import requests


def validate_url(url):
    """Validate a Yoto URL by querying the share page."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

    try:
        resp = requests.get(url, headers=headers, timeout=15, allow_redirects=True)
        resp.raise_for_status()
    except requests.RequestException as e:
        return {"valid": False, "error": f"Request failed: {e}"}

    # Extract __NEXT_DATA__
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', resp.text, re.DOTALL)
    if not m:
        return {"valid": False, "error": "No __NEXT_DATA__ found"}

    try:
        data = json.loads(m.group(1))
    except Exception as e:
        return {"valid": False, "error": f"JSON parse error: {e}"}

    props = data.get("props", {}).get("pageProps", {})
    result = {
        "valid": True,
        "url": url,
        "content_id": props.get("contentId"),
        "is_physical_card": props.get("isPhysicalCard"),
        "has_content": props.get("card") is not None,
    }

    card = props.get("card")
    if card:
        result["title"] = card.get("title")
        result["author"] = card.get("metadata", {}).get("author")
        result["duration"] = card.get("metadata", {}).get("media", {}).get("duration")
        result["category"] = card.get("metadata", {}).get("category")
        result["tracks"] = sum(
            len(ch.get("tracks", []))
            for ch in card.get("content", {}).get("chapters", [])
        )

    return result


def main():
    parser = argparse.ArgumentParser(description="Validate Yoto card URLs")
    parser.add_argument("url", nargs="?", help="Yoto URL to validate")
    args = parser.parse_args()

    if not args.url:
        print("Usage: python3 yoto_validator.py <yoto_url>")
        print("Example: python3 yoto_validator.py 'https://yoto.io/1Xgoz?84j4C-EM00FN=c9s6VNMzGzOqh'")
        sys.exit(1)

    print("=" * 60)
    print("YOTO URL VALIDATOR")
    print("=" * 60)

    parsed = urlparse(args.url)
    print(f"\n[+] Input URL: {args.url}")
    print(f"[+] Path (card ID): {parsed.path.strip('/')}")
    print(f"[+] Query: {parsed.query}")

    print("\n[+] Querying Yoto share page...")
    result = validate_url(args.url)

    if not result.get("valid"):
        print(f"\n[-] Validation failed: {result.get('error')}")
        sys.exit(1)

    print(f"\n[+] Results:")
    print(f"    Content ID: {result.get('content_id')}")
    print(f"    Is Physical Card: {result.get('is_physical_card')}")
    print(f"    Has Content: {result.get('has_content')}")

    if result.get("has_content"):
        print(f"\n[+] Content Details:")
        print(f"    Title: {result.get('title')}")
        print(f"    Author: {result.get('author')}")
        print(f"    Category: {result.get('category')}")
        print(f"    Duration: {result.get('duration')} seconds")
        print(f"    Tracks: {result.get('tracks')}")
        print(f"\n[+] URL is VALID and has associated content.")
    else:
        if result.get("is_physical_card"):
            print(f"\n[!] Signature is valid but no content found for this card ID.")
        else:
            print(f"\n[-] Signature is INVALID. This URL would not work in a Yoto Player.")


if __name__ == "__main__":
    main()
