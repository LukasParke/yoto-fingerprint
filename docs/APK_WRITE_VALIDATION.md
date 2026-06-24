# APK Card Write Validation

> Exact mechanism the Yoto Android app uses to decide whether an NFC card can be written to.
> Based on decompilation of `com.yotoplay.yoto` APK.

## Two-Layer Validation

The app has **no client-side URL format check** in the NFC write flow itself. Instead, it relies on a combination of low-level NFC tech detection and server-side validation.

---

## Layer 1: NFC Tech Detection (`MainActivity.onTagDiscovered`)

When you tap a card in "Link by Phone" mode, this method runs:

```java
android.nfc.tech.Ndef r1 = android.nfc.tech.Ndef.get(tag);
if (r1 == null) {
    // Tag is NOT NDEF-formatted (truly blank factory card)
    // serial = ""
    // originalUrl = ""
}
```

**If `Ndef.get(tag)` returns null** (the card has never been NDEF-formatted), the app **never even reads the UID**. It stores an empty serial number and empty URL, then proceeds to the ViewModel.

**If `Ndef.get(tag)` succeeds** (the card is NDEF-formatted, even if empty), it reads the UID and attempts to extract the URL from the first NDEF record.

---

## Layer 2: Serial Number Check (`Vc/B$a.invokeSuspend`)

In the `PhoneLinkCardBottomSheetViewModel`, before calling the server API:

```java
String serialNumber = ...;  // from the tag
if (serialNumber.length() <= 0) {
    // SKIPS the API call entirely
    logger.log("Nfc serial number is empty");
    liveData.postValue(false);  // triggers error toast
    return;
}
```

**This is the first hard block.** A truly blank card that isn't NDEF-formatted will have an empty serial at this point, so the API is never called. The user sees the generic "Link card by phone" error toast.

---

## Layer 3: Server-Side `originalUrl` Validation

If the serial number IS present (NDEF-formatted card), the app calls:

```
GET /card/{cardId}/linkUrl/user?uid={serial}&originalUrl={url_from_tag}
```

The **server requires `originalUrl` to be a valid existing Yoto URL**. The decompiled repository layer shows three outcomes:

| Server Response | Code Path | Result |
|-----------------|-----------|--------|
| Success (`200` with `PhoneLinkResponse`) | `"Get link url success"` | App writes new URL to tag |
| Not Found (`404` / null body) | `"Get link url not found"` | App posts `false` → error toast |
| HTTP Error | `"Get link url error: {code}"` | App posts `false` → error toast |

If `originalUrl` is empty (blank NDEF card) or contains a non-Yoto URL, the server returns **null / 404**. The app then falls through to `Vc/B.r()` with an empty URL string:

```java
public final Object r(String url, Tag tag, ...) {
    if (url.length() == 0) {
        // Empty URL from server — write aborted
        liveData.postValue(false);
        return;
    }
    // ... only reaches here if server provided a valid signed URL
}
```

---

## Why Blank Cards Fail

| Card State | `Ndef.get()` | Serial | `originalUrl` | API Called? | Result |
|------------|-------------|--------|---------------|-------------|--------|
| **Truly blank** (no NDEF) | `null` | `""` | `""` | ❌ No | `"Nfc serial number is empty"` |
| **NDEF empty** (formatted, no records) | Valid | UID | `""` | ✅ Yes | Server 404 → error toast |
| **Non-Yoto URL** | Valid | UID | `https://example.com` | ✅ Yes | Server 404 → error toast |
| **Existing Yoto card** | Valid | UID | `https://share.yoto.co/p/...` | ✅ Yes | Server returns new signed URL → write succeeds |

---

## Key Finding

**The app itself does NOT validate the card URL client-side.** The `MainActivity.onTagDiscovered` method blindly passes whatever it reads (or doesn't read) to the `PhoneLinkCardBottomSheetViewModel`, which blindly passes it to the server API.

The actual gatekeeper is the **server endpoint `/card/{cardId}/linkUrl/user`**, which:
1. Requires a non-empty UID (`serialNumber`)
2. Requires a valid existing Yoto URL in `originalUrl`
3. Returns a new signed URL only if both conditions are met

This means you **cannot** use the Yoto app to write to a completely blank card because the server won't generate a signed URL without an existing valid Yoto URL to "upgrade." The "Link by Phone" feature is designed for **re-linking existing Yoto cards** (MYO or official), not for initializing blank cards.

---

## Relevant Decompiled Files

| File | Role |
|------|------|
| `com/yotoplay/yoto/MainActivity.java` | `onTagDiscovered()` — NFC tag detection |
| `Vc/B.java` | `PhoneLinkCardBottomSheetViewModel` — write orchestration |
| `Vc/B$a.java` | Coroutine that checks serial and calls API |
| `Vc/B$c.java` | `Ndef.writeNdefMessage()` execution |
| `Vc/A.java` | `PhoneLinkCardBottomSheet` — UI observer |
| `Zc/e.java` | `CardRepository.U()` — API call wrapper |
| `ad/d.java` | `CardApiService.n()` — business logic layer |
| `ad/InterfaceC3503c.java` | Retrofit interface for `GET /card/{id}/linkUrl/user` |

---

*Last updated: 2026-06-06*
