#!/usr/bin/env python3
"""
Yoto Batch Card Writer - Write multiple Yoto URLs to blank NFC cards.

Usage:
    python yoto_batch_writer.py

Interactively prompts for URLs and writes each to a blank card.
Press Enter without a URL to quit.
"""

import sys
from yoto_writer import write_card


def main():
    print("=" * 70)
    print("YOTO BATCH CARD WRITER")
    print("=" * 70)
    print("Enter Yoto URLs one at a time. Place a blank card on the reader")
    print("for each URL. Press Enter on an empty line to quit.")
    print("=" * 70)

    urls = []
    while True:
        url = input("\nURL (or Enter to finish): ").strip()
        if not url:
            break
        urls.append(url)

    if not urls:
        print("[-] No URLs provided. Exiting.")
        return

    print(f"\n[+] Ready to write {len(urls)} card(s).")
    print("    Swap cards and press Enter when prompted.")

    for i, url in enumerate(urls, 1):
        input(f"\n--- Card {i}/{len(urls)} ---\nPlace blank card on reader, then press Enter...")
        success = write_card(url, auto_confirm=True)
        if success:
            print(f"[+] Card {i} written successfully!")
        else:
            print(f"[-] Card {i} write failed. Check that card is blank and writable.")

    print("\n[+] Batch write complete.")


if __name__ == "__main__":
    main()
