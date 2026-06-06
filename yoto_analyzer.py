#!/usr/bin/env python3
"""
Yoto URL Analyzer - Fetch and analyze Yoto share page content.

Validates URL signatures, extracts metadata, and downloads content info.
"""

import sys
import re
import json
import argparse
from urllib.parse import urlparse, parse_qs

import requests


def fetch_share_page(url):
    """Fetch the Yoto share page and extract embedded JSON data."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    try:
        resp = requests.get(url, headers=headers, timeout=15, allow_redirects=True)
        resp.raise_for_status()
    except requests.RequestException as e:
        return None, f"Request failed: {e}"

    html = resp.text
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
    if not m:
        return None, "No __NEXT_DATA__ found in page"

    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError as e:
        return None, f"JSON parse error: {e}"

    return data, None


def analyze_page(data):
    """Analyze the extracted page data."""
    props = data.get("props", {}).get("pageProps", {})
    result = {}

    result["content_id"] = props.get("contentId")
    result["card_id"] = props.get("cardId")
    result["is_physical_card"] = props.get("isPhysicalCard")
    result["qs_params"] = props.get("qsParams", {})
    result["device_locale"] = props.get("deviceLocale")
    result["page"] = props.get("page")

    card = props.get("card")
    if card:
        result["has_content"] = True
        result["title"] = card.get("title")
        result["slug"] = card.get("slug")
        result["sortkey"] = card.get("sortkey")
        result["share_count"] = card.get("shareCount")
        result["availability"] = card.get("availability")
        result["share_link_url"] = card.get("shareLinkUrl")
        result["created_at"] = card.get("createdAt")
        result["updated_at"] = card.get("updatedAt")

        meta = card.get("metadata", {})
        result["author"] = meta.get("author")
        result["category"] = meta.get("category")
        result["description"] = meta.get("description")
        result["series_title"] = meta.get("seriestitle")
        result["languages"] = meta.get("languages", [])

        media = meta.get("media", {})
        result["duration_sec"] = media.get("duration")
        result["file_size"] = media.get("fileSize")
        result["has_streams"] = media.get("hasStreams")

        cover = meta.get("cover", {})
        result["cover_image"] = cover.get("imageL")

        # Count tracks
        content = card.get("content", {})
        chapters = content.get("chapters", [])
        track_count = sum(len(ch.get("tracks", [])) for ch in chapters)
        result["chapter_count"] = len(chapters)
        result["track_count"] = track_count

        # Extract track URLs
        tracks = []
        for ch in chapters:
            ch_title = ch.get("title", "")
            ch_icon = ch.get("display", {}).get("icon16x16", "")
            for tr in ch.get("tracks", []):
                tracks.append({
                    "chapter": ch_title,
                    "title": tr.get("title"),
                    "duration": tr.get("duration"),
                    "format": tr.get("format"),
                    "url": tr.get("trackUrl"),
                    "icon": ch_icon,
                })
        result["tracks"] = tracks
    else:
        result["has_content"] = False

    return result


def test_signature_validation(content_id, param_name, param_value):
    """Test how the server validates signatures."""
    tests = []

    # Test 1: Correct params
    url = f"https://share.yoto.co/p/{content_id}?{param_name}={param_value}"
    data, err = fetch_share_page(url)
    if data:
        props = data.get("props", {}).get("pageProps", {})
        tests.append(("correct_params", props.get("isPhysicalCard"), props.get("card") is not None))

    # Test 2: Invalid value
    url = f"https://share.yoto.co/p/{content_id}?{param_name}=INVALIDINVALIDI"
    data, err = fetch_share_page(url)
    if data:
        props = data.get("props", {}).get("pageProps", {})
        tests.append(("invalid_value", props.get("isPhysicalCard"), props.get("card") is not None))

    # Test 3: No params
    url = f"https://share.yoto.co/p/{content_id}"
    data, err = fetch_share_page(url)
    if data:
        props = data.get("props", {}).get("pageProps", {})
        tests.append(("no_params", props.get("isPhysicalCard"), props.get("card") is not None))

    # Test 4: Wrong param name
    url = f"https://share.yoto.co/p/{content_id}?WRONGNAME-EM00FN={param_value}"
    data, err = fetch_share_page(url)
    if data:
        props = data.get("props", {}).get("pageProps", {})
        tests.append(("wrong_name", props.get("isPhysicalCard"), props.get("card") is not None))

    # Test 5: Wrong card ID with correct params
    url = f"https://share.yoto.co/p/FAKE1?{param_name}={param_value}"
    data, err = fetch_share_page(url)
    if data:
        props = data.get("props", {}).get("pageProps", {})
        tests.append(("wrong_cardid_valid_sig", props.get("isPhysicalCard"), props.get("card") is not None))

    return tests


def main():
    parser = argparse.ArgumentParser(description="Analyze Yoto card URLs")
    parser.add_argument("url", nargs="?", help="Yoto card URL to analyze")
    parser.add_argument("--test-sig", action="store_true", help="Run signature validation tests")
    parser.add_argument("--extract-tracks", action="store_true", help="Extract track download URLs")
    args = parser.parse_args()

    if not args.url:
        # If no URL provided, try to read from the card via dumper
        print("No URL provided. Use yoto_dumper.py to read the card first.")
        print("Example: python3 yoto_analyzer.py 'https://yoto.io/XXXXX?AAAAAA-BBBBBB=CCCCCCCCCCCCC'")
        sys.exit(1)

    print("=" * 70)
    print("YOTO URL ANALYZER")
    print("=" * 70)

    url = args.url
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    path = parsed.path.strip('/')

    print(f"\n[+] Input URL: {url}")
    print(f"[+] Card ID: {path}")
    print(f"[+] Query params: {dict(qs)}")

    param_name = list(qs.keys())[0] if qs else None
    param_value = qs[param_name][0] if param_name else None

    print("\n[+] Fetching share page...")
    data, err = fetch_share_page(url)
    if err:
        print(f"[-] Error: {err}")
        sys.exit(1)

    print("[+] Parsing page data...")
    analysis = analyze_page(data)

    print(f"\n[+] Page Analysis:")
    print(f"    Content ID: {analysis.get('content_id')}")
    print(f"    Card ID: {analysis.get('card_id')}")
    print(f"    Is Physical Card: {analysis.get('is_physical_card')}")
    print(f"    Has Content: {analysis.get('has_content')}")

    if analysis.get("has_content"):
        print(f"\n[+] Content Metadata:")
        print(f"    Title: {analysis.get('title')}")
        print(f"    Author: {analysis.get('author')}")
        print(f"    Category: {analysis.get('category')}")
        print(f"    Description: {analysis.get('description', '')[:100]}...")
        print(f"    Languages: {', '.join(analysis.get('languages', []))}")
        print(f"    Duration: {analysis.get('duration_sec')} seconds")
        print(f"    File size: {analysis.get('file_size')} bytes")
        print(f"    Chapters: {analysis.get('chapter_count')}")
        print(f"    Tracks: {analysis.get('track_count')}")
        print(f"    Cover: {analysis.get('cover_image')}")
        print(f"    Created: {analysis.get('created_at')}")
        print(f"    Updated: {analysis.get('updated_at')}")

        if args.extract_tracks:
            print(f"\n[+] Tracks:")
            for i, tr in enumerate(analysis.get("tracks", []), 1):
                print(f"    {i}. [{tr['chapter']}] {tr['title']} ({tr['duration']}s) [{tr['format']}]")
                print(f"       URL: {tr['url'][:80]}...")
    else:
        print("\n[-] No content available - URL signature may be invalid")

    if args.test_sig and param_name and param_value:
        print("\n[+] Running signature validation tests...")
        tests = test_signature_validation(path, param_name, param_value)
        print(f"\n    {'Test':<30} {'isPhysicalCard':<15} {'Has Content':<12}")
        print(f"    {'-'*30} {'-'*15} {'-'*12}")
        for name, is_phys, has_content in tests:
            print(f"    {name:<30} {str(is_phys):<15} {str(has_content):<12}")

    print("\n[+] Done.")


if __name__ == "__main__":
    main()
