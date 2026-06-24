# Yoto Android App 3.36 — Card Linking / NFC Restriction Analysis

> **Version analyzed:** `com.yotoplay.yoto` v3.36 (versionCode 15265)  
> **Source:** APKPure XAPK downloaded 2026-06-24  
> **APK SHA-256:** `e60dad1180c714bee3dfbdb6866ebd00533289f40819e3703fc0e7b1326c7be5`  
> **Purpose:** Educational/research — compare the latest release against prior reverse-engineering notes and look for new card restrictions.

---

## 1. Executive Summary

The 3.36 build (2026-06-11) is a **minor bug-fix / performance release** per Yoto’s own changelog. Static analysis of the decompiled APK shows **no new client-side card restrictions** compared with the behavior already documented in this repo. The card-linking/NFC flow is structurally unchanged:

1. The app reads the tag UID and existing NDEF URL.
2. It calls `GET /card/{cardId}/linkUrl/user?uid={uid}&originalUrl={url}` to obtain a server-signed URL.
3. It writes the returned URL to the tag via `Ndef.writeNdefMessage()`.
4. The server is still the gatekeeper: empty serial numbers, read-only tags, oversized NDEF payloads, and invalid `originalUrl` values are rejected.

What **is** visible in this build is a richer set of **content-access entitlement fields** (`Ownership`, `Subscriptions`, `ClubStore`, `scanToAdd`, `shareLimit`) that the app uses to decide which cards can be viewed, shared, or linked in the UI. These are business-rule restrictions, not NFC protocol restrictions.

---

## 2. APK Metadata

| Property | Value |
|----------|-------|
| Package | `com.yotoplay.yoto` |
| Version | 3.36 |
| Version code | 15265 |
| Min SDK | 29 (Android 10) |
| Target SDK | 35 |
| Permissions | 24 (includes `android.permission.NFC`) |
| Activities | 32 |
| Services | 17 |
| Receivers | 9 |

---

## 3. Card Linking / NFC Flow (unchanged)

### 3.1 Tag discovery in `MainActivity.onTagDiscovered`

File: `com/yotoplay/yoto/MainActivity.java` (line ~1456)

```java
public void onTagDiscovered(Tag nfcTag) {
    ...
    Ndef ndef = Ndef.get(nfcTag);
    if (ndef != null) {
        ndef.connect();
        if (ndef.isConnected()) {
            // read UID
            byte[] id2 = nfcTag.getId();
            // read first NDEF URI record payload and strip yotoDomain prefix
            ...
        }
    }
    ...
    if (str4.length() > 0) {  // serial number
        F0(str3, str4);       // scannedCardId, serialNumber
    }
}
```

Key points:
- The app still requires a UID (`str4`).
- It still extracts the card ID / original URL from the first NDEF URI record.
- If the tag is not NDEF-formatted, `Ndef.get(tag)` returns `null` and both UID and URL are empty; the write path then fails at the serial-number check.

### 3.2 Phone-link ViewModel (`bd.C3943B`, formerly `Vc/B`)

File: `bd/C3943B.java` (formerly `com/yotoplay/yoto/Vc/B.java`)

The method `o(cardId, serialNumber, originalUrl)` still:

1. Rejects empty serial numbers before any network call:

```java
if (this.f40915k.length() <= 0) {
    this.f40916l.l().c(this.f40916l.n(), "Nfc serial number is empty");
    this.f40916l.m().l(Ah.b.a(false));
    return C8259E.f75253a;
}
```

2. Calls `cardLocalService.U(cardId, uid, originalUrl)` → `GET /card/{cardId}/linkUrl/user?uid={uid}&originalUrl={originalUrl}`.
3. Writes the returned `PhoneLinkResponse.url` to the tag via `Ndef.writeNdefMessage()`.

### 3.3 NFC write checks

File: `bd/C3943B.java` (inner class `c`)

```java
if (this.f40924k.getMaxSize() < this.f40925l.toByteArray().length) {
    ... "Nfc Message size too big" ...
}
if (this.f40924k.isWritable()) {
    if (this.f40924k.isConnected() && this.f40927n.length() > 0) {
        this.f40924k.writeNdefMessage(this.f40925l);
    }
    ... "Success writing Nfc message" ...
} else {
    ... "Nfc Message is read only" ...
}
```

Same client-side checks as before: size limit, `isWritable()`, and connection state. There is **no new UID whitelist, lock-bit check, or card-generation check** in this code.

---

## 4. API Surface (unchanged)

File: `gd/c.java` (Retrofit service)

| Endpoint | Purpose |
|----------|---------|
| `GET /card/{cardId}/linkUrl/user?uid=...&originalUrl=...` | Phone-link signed URL |
| `POST device-v2/{deviceId}/command/card-link` | Link card via player |
| `POST device/{deviceId}/command/activity-start` | Legacy v1 player link |
| `POST card/family/library` | Add card to family library |
| `GET card/family/library?view=groups` | List family library |
| `GET /card/library/club` | Club Collection cards |
| `GET card/sharelink/{cardId}` | Get shareable link |
| `GET content/{cardId}` / `GET card/{cardId}` | Card details |
| `GET card/resolve/{cardId}?addToFamily=` | Resolve shared/public card |
| `DELETE card/family/library/{cardId}` | Remove from library |

No new endpoints related to card restrictions or NFC validation were added.

---

## 5. Content-Access / Entitlement Fields (newly prominent)

### 5.1 `Ownership`

File: `com/yotoplay/yoto/datamodels/Ownership.java`

```java
public final class Ownership {
    public final Boolean userHasRole;
    public final Boolean cardIsFree;
    public final Boolean cardIsMadeByUser;
    public final Boolean cardIsInFamilyLibrary;
    public final Boolean cardIsCreatedByFamily;
    public final Boolean isShareLink;
    public final Boolean canAccess;
    public final Boolean isAccessibleUsingSubscription;
}
```

These fields appear to drive UI decisions such as:
- Whether a card can be played.
- Whether a card can be shared.
- Whether a card can be linked to a MYO card.

The server computes these; the client honors them. There is no evidence the client enforces a hard block on NFC writing based on these flags — the server-controlled `linkUrl/user` endpoint is the gate.

### 5.2 `Sharing` model — `shareLimit`

File: `com/yotoplay/yoto/datamodels/Sharing.java`

```java
public final class Sharing {
    public final String linkCreatedAt;
    public final String linkUrl;
    public final Integer shareCount;
    public final Integer shareLimit;
}
```

A `shareLimit` field now travels with the share-link metadata. This is consistent with UI strings found in `R.java`:

- `share_content_dialog_limit_button_text`
- `share_content_dialog_limit_text`
- `share_content_dialog_limit_title`

This suggests Yoto may be capping how many times a given share link can be consumed, but it does **not** change the NFC write mechanics.

### 5.3 `Card.scanToAdd`

File: `com/yotoplay/yoto/datamodels/Card.java`

```java
public final Boolean scanToAdd;
```

Default `true`. If set `false`, the card likely cannot be added to a library by scanning/clicking a share link. Again, this is a server/UI policy, not an NFC restriction.

### 5.4 `GeneralCard.clubAvailability` / `Subscriptions`

Files: `GeneralCard.java`, `Subscriptions.java`

```java
public final List<ClubStore> clubAvailability;
```

```java
public final class Subscriptions {
    public final String store;
    public final String validUntil;
}
```

Club-subscription entitlement data is now bundled with card responses. The UI uses this to show/hide Club Collection content, but it does not gate the NFC write flow itself.

---

## 6. What Was NOT Found

The following hypothetical new restrictions were searched for and **not observed** in v3.36:

| Hypothetical restriction | Evidence | Status |
|--------------------------|----------|--------|
| UID whitelist / blocked UID list | No list lookup in NFC flow | Not present |
| Card-generation / chip-version check | No `GET_VERSION` / EV1 logic in app | Not present |
| Lock-bit parsing / write-lock enforcement | No lock-bit reads; relies on `isWritable()` | Not present |
| Offline signature validation | All signatures still fetched from `/linkUrl/user` | Not present |
| New “unsupported card” error paths beyond existing toasts | No new strings or branches found | Not present |
| Client-side URL signature format validation | None; server validates `originalUrl` | Not present |
| Regional / account-level block on linking | No client check; server returns errors via API | Not present |

---

## 7. Implications for the Toolkit

- `yoto_writer.py` / `yoto_cloner.py` behavior remains consistent with this APK: if the tag is writable and the payload fits, the write succeeds at the NFC layer.
- The real gate for **official card content** is still server-side signature generation at `/card/{cardId}/linkUrl/user`.
- Cloning a writable tag with an already-signed URL still works for offline/cached content; creating a **new** valid signature still requires the Yoto server.
- New content-access fields (`Ownership`, `shareLimit`, `scanToAdd`) mostly affect whether a user can initiate a link/share in the UI, not whether a physical clone plays.

---

## 8. Files of Interest in v3.36

| Path | Purpose |
|------|---------|
| `com/yotoplay/yoto/MainActivity.java` | NFC reader-mode callback, tag parsing |
| `bd/C3943B.java` | Phone-link bottom sheet ViewModel, NFC write |
| `bd/C3942A.java` | Phone-link bottom sheet UI |
| `bd/C3972w.java` | NFC tag state holder (UID, URL, tag object) |
| `gd/c.java` | Retrofit card API interface |
| `gd/d.java` | Card API service wrapper |
| `fd/e.java` | Card repository / local service |
| `com/yotoplay/yoto/datamodels/Ownership.java` | Entitlement flags |
| `com/yotoplay/yoto/datamodels/Sharing.java` | Share-link metadata incl. `shareLimit` |
| `com/yotoplay/yoto/datamodels/Card.java` | Includes `scanToAdd` flag |
| `com/yotoplay/yoto/datamodels/GeneralCard.java` | Includes `clubAvailability` |

---

## 9. Methodology

1. Downloaded the latest XAPK from APKPure (`https://d.apkpure.net/b/XAPK/com.yotoplay.yoto?version=latest`).
2. Verified manifest: version 3.36, versionCode 15265.
3. Extracted base APK and decompiled with Jadx v1.5.1 (`/tmp/jadx/bin/jadx -d out apk`).
4. Grepped decompiled sources for NFC/card/restriction keywords.
5. Compared flow against existing `docs/APK_ANALYSIS.md`, `docs/APK_WRITE_VALIDATION.md`, and `docs/SIGNATURE_FORMAT_ANALYSIS.md`.

---

*Analysis completed 2026-06-24.*
