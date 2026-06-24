# APK Analysis

> Complete reverse-engineering analysis of the Yoto Android application (`com.yotoplay.yoto`).
> Based on decompilation of APK version downloaded from APKPure on 2026-06-06.

## Table of Contents

1. [APK Overview](#1-apk-overview)
2. [Architecture](#2-architecture)
3. [Decompilation Methodology](#3-decompilation-methodology)
4. [Card Linking Flow (NFC Writing)](#4-card-linking-flow-nfc-writing)
5. [API Service Layer](#5-api-service-layer)
6. [NFC Implementation](#6-nfc-implementation)
7. [Data Models](#7-data-models)
8. [Wiremock Test Fixtures](#8-wiremock-test-fixtures)
9. [Key Findings](#9-key-findings)
10. [Files of Interest](#10-files-of-interest)

---

## 1. APK Overview

| Property | Value |
|----------|-------|
| **Package** | `com.yotoplay.yoto` |
| **Source** | APKPure (`yoto_direct.apk` + `yoto.xapk`) — APK files are proprietary and not included in this repository |
| **Base APK Size** | 29,153,969 bytes (~29 MB) |
| **Total Files** | 1,991 (in base APK) |
| **DEX Files** | `classes.dex`, `classes2.dex`, `classes3.dex` |
| **Native Libraries** | Minimal (`libandroidx.graphics.path.so`, `libdatastore_shared_counter.so`) |
| **Framework** | Native Android (Kotlin/Java), NOT Flutter |
| **Min SDK** | Unknown (not extracted from manifest) |

**Note:** Despite finding the string `"Development platform is: Flutter"` in the DEX files, the app is primarily a native Android application. The Flutter reference appears to be from an analytics library or dependency, not the main application framework.

---

## 2. Architecture

### Package Structure

```
com.yotoplay.yoto/
├── cardlinking/          # NFC card linking UI and logic
│   ├── LinkCardFragment.java
│   ├── LinkCardByPlayerFragment.java
│   └── (ViewModels in Vc/ package)
├── datamodels/           # API request/response models
│   ├── PhoneLinkResponse.java
│   ├── LinkCardRequest.java
│   ├── LinkCardv1Request.java
│   ├── ShareLinkResponse.java
│   └── (JsonAdapter classes for Moshi)
├── playlists/            # Playlist creation UI
│   ├── AddAudioFragment.java
│   ├── EditPlaylistFragment.java
│   └── CreateNewPlaylistFragment.java
└── (Various UI packages)

Vc/                      # Card linking view models
├── A.java               # PhoneLinkCardBottomSheet
├── B.java               # PhoneLinkCardBottomSheetViewModel (NFC writing)
├── H.java               # NFC reader mode flag
├── l.java               # LinkCardDialogService
├── v.java               # LinkCardViewModel
└── w.java               # NFC tag state holder

Zc/                      # Repository/service layer
└── e.java               # Card repository (calls API)

ad/                      # API service layer
├── d.java               # CardApiService (business logic)
├── InterfaceC3503c.java # Retrofit interface (HTTP endpoints)
└── InterfaceC3503c implementations

Xc/                      # Network/HTTP infrastructure
Pe/                      # Logging and analytics
```

---

## 3. Decompilation Methodology

### Tools Used

| Tool | Version | Purpose |
|------|---------|---------|
| **jadx** | 1.4.7 | DEX to Java decompilation |
| `strings` | builtin | String extraction from DEX |
| `unzip` | builtin | APK extraction |

### Process

1. Downloaded `yoto.xapk` from APKPure (APK files are proprietary and not included in this repository)
2. Extracted base APK `com.yotoplay.yoto.apk` and config splits
3. Extracted DEX files and resources from base APK
4. Ran `jadx -d yoto_decompiled com.yotoplay.yoto.apk`
5. Searched decompiled sources for:
   - NFC-related classes (`NfcAdapter`, `NdefMessage`, `writeNdefMessage`)
   - Card linking classes (`LinkCard`, `PhoneLink`)
   - API endpoints (`card/`, `linkUrl`, `sharelink`)
   - URL patterns (`yoto.io`, `share.yoto.co`)

---

## 4. Card Linking Flow (NFC Writing)

This is the most critical discovery from the APK. The app contains a complete NFC card writing implementation for the "Link by Phone" feature.

### User Flow

```
User opens playlist → "Link to a card" → "Link by Phone"
    ↓
App shows PhoneLinkCardBottomSheet (Vc/A.java)
    ↓
App enables NFC reader mode
    ↓
User taps MYO card to phone
    ↓
App reads existing URL from card
    ↓
App calls server API /card/{cardId}/linkUrl/user
    ↓
Server returns signed URL
    ↓
App writes URL to NFC card via writeNdefMessage()
    ↓
Success toast shown
```

### Implementation Details

#### Entry Point: `Vc/B.java` — `PhoneLinkCardBottomSheetViewModel`

```java
public final class B extends Z {  // ViewModel
    // Dependencies:
    Zc.e cardLocalService;      // API repository
    Pe.f logger;                // Logging
    Pe.a analytics;             // Analytics

    // Called when NFC tag is detected
    public final void o(String cardId, String serialNumber, String originalUrl) {
        // Launches coroutine that:
        // 1. Calls API: cardLocalService.U(cardId, serialNumber, originalUrl)
        // 2. Gets PhoneLinkResponse with URL
        // 3. Calls r(url, tag) to write to NFC
    }
}
```

#### API Call: `Zc/e.java` — `CardRepository.U()`

```java
public final Object U(String cardId, String serialNumber, String originalUrl, InterfaceC7672e cont) {
    // Calls: ad.d.n(cardId, serialNumber, originalUrl)
    // Which calls: InterfaceC3503c.g(cardId, serialNumber, originalUrl)
}
```

#### Retrofit Endpoint: `ad/InterfaceC3503c.java`

```java
@f("/card/{cardId}/linkUrl/user")
Object g(
    @s("cardId") String cardId,
    @t("uid") String serialNumber,
    @t("originalUrl") String originalUrl,
    InterfaceC7672e<? super PhoneLinkResponse> callback
);
```

**HTTP Method:** `GET`
**Path:** `/card/{cardId}/linkUrl/user`
**Query Parameters:**
- `uid` — NFC tag serial number (7-byte UID as hex string)
- `originalUrl` — The URL currently on the NFC tag

**Response:** `PhoneLinkResponse`
```json
{"url": "https://share.yoto.co/p/XXXXX?..."}
```

#### NFC Write: `Vc/B.r()` — The Actual Write Method

```java
public final Object r(String url, android.nfc.Tag tag, InterfaceC7672e cont) {
    // 1. Parse URL
    android.net.Uri uri = android.net.Uri.parse(url);

    // 2. Create NDEF URI record
    android.nfc.NdefRecord record = android.nfc.NdefRecord.createUri(uri);

    // 3. Create NDEF message
    android.nfc.NdefMessage message = new android.nfc.NdefMessage(
        new android.nfc.NdefRecord[]{record}
    );

    // 4. Get NDEF interface for tag
    android.nfc.tech.Ndef ndef = android.nfc.tech.Ndef.get(tag);

    // 5. Check size
    if (ndef.getMaxSize() < message.toByteArray().length) {
        logger.c("Nfc Message size too big");
        return failure;
    }

    // 6. Check writable
    if (ndef.isWritable()) {
        ndef.connect();
        ndef.writeNdefMessage(message);
        ndef.close();
        logger.b("Success writing Nfc message");
        return success;
    } else {
        logger.c("Nfc Message is read only");
        return failure;
    }
}
```

#### Error Handling

The app handles these NFC write errors:
- `"Nfc Message size too big"` — Payload exceeds tag capacity
- `"Nfc Message is read only"` — Tag is locked
- `"Write message to nfc error"` — IOException during write
- `"Write message to nfc error, error getting tag"` — Tag connection failed
- `"Nfc serial number is empty"` — No UID read from tag

### "Link by Player" Flow

Alternative flow when user chooses to link via Yoto Player instead of phone NFC:

```
LinkCardFragment.y() → Vc/l.java → LinkCardDialogService
    ↓
Shows dialog: "Insert card into [Player Name]"
    ↓
Calls Zc.e.T() or Zc.e.V() depending on device type
    ↓
Sends MQTT command to player: device-v2/{deviceId}/command/card-link
    ↓
Player links card server-side
```

---

## 5. API Service Layer

### `ad/d.java` — CardApiService

This is the business logic layer that sits between the UI and the HTTP client.

#### Methods

| Method | Endpoint | Description |
|--------|----------|-------------|
| `a(cardId)` | `GET /card/details/{cardId}` | Card details |
| `b(cardId, addToFamily)` | `GET /card/resolve/{cardId}?addToFamily=` | Card resolve |
| `c(cardId)` | `POST /card/family/library` | Add card to library |
| `d(cardId)` | `DELETE /card/family/library/{cardId}` | Remove from library |
| `e()` | `GET /card/family/library?view=groups` | List library |
| `f(deviceId, request)` | `POST /device/{deviceId}/command/activity-start` | V1 link by player |
| `g(cardId, uid, originalUrl)` | `GET /card/{cardId}/linkUrl/user` | **Phone link URL** |
| `h(path, timezone)` | `GET {path}` | Generic card fetch |
| `i(path)` | `GET {path}` | Share link |
| `j(cardId)` | `DELETE /card/family/library/{cardId}` | Remove card |
| `k()` | `GET /card/library/club` | Club cards |
| `l(cardId)` | `DELETE /content/{cardId}` | Delete content |
| `m(deviceId, request)` | `POST /device-v2/{deviceId}/command/card-link` | Link by player |
| `n(cardId, uid, originalUrl)` | `GET /card/{cardId}/linkUrl/user` | **Phone link URL** |
| `o(deviceId, request)` | `POST /device/{deviceId}/command/activity-start` | V1 link |
| `p(cardId)` | `POST /card/family/library` | Add to library |

### `ad/InterfaceC3503c.java` — Retrofit HTTP Interface

This is the actual HTTP client interface using Retrofit annotations.

```java
public interface InterfaceC3503c {
    // GET /card/resolve/{cardId}?addToFamily={bool}
    @f("")
    Object a(@y String path, @yk.i("X-Yoto-Card-UID") String uid,
             @t("timezone") String tz, InterfaceC7672e<CardResponse> cb);

    // GET /card/{cardId}?addToFamily={bool}
    @f("")
    Object b(@y String path, @t("addToFamily") boolean addToFamily,
             InterfaceC7672e<CardResponse> cb);

    // POST /device-v2/{deviceId}/command/card-link
    @o("device-v2/{deviceId}/command/card-link")
    Object c(@s("deviceId") String deviceId, @yk.a LinkCardRequest req,
             InterfaceC7672e<E> cb);

    // POST /card/family/library
    @o("card/family/library")
    Object d(@yk.a AddCardRequest req, InterfaceC7672e<E> cb);

    // GET /card/family/library?view=groups
    @f("card/family/library?view=groups")
    Object e(InterfaceC7672e<CardsResponse> cb);

    // POST /device/{deviceId}/command/activity-start
    @o("device/{deviceId}/command/activity-start")
    Object f(@s("deviceId") String deviceId, @yk.a LinkCardv1Request req,
             InterfaceC7672e<E> cb);

    // GET /card/{cardId}/linkUrl/user?uid={uid}&originalUrl={url}
    @f("/card/{cardId}/linkUrl/user")
    Object g(@s("cardId") String cardId, @t("uid") String uid,
             @t("originalUrl") String originalUrl,
             InterfaceC7672e<PhoneLinkResponse> cb);

    // GET generic
    @f("")
    Object h(@y String path, @t("timezone") String tz,
             InterfaceC7672e<CardResponse> cb);

    // GET share link
    @f("")
    Object i(@y String path, InterfaceC7672e<ShareLinkResponse> cb);

    // DELETE /card/family/library/{cardId}
    @yk.b("card/family/library/{cardId}")
    Object j(@s("cardId") String cardId, InterfaceC7672e<x<C6738E>> cb);

    // GET /card/library/club
    @f("/card/library/club")
    Object k(InterfaceC7672e<ClubCardsResponse> cb);

    // DELETE /content/{cardId}
    @yk.b("content/{cardId}")
    Object l(@s("cardId") String cardId, InterfaceC7672e<x<C6738E>> cb);
}
```

### Authentication

The APK contains references to Auth0 device code flow:
- Auth URL: `https://login.yotoplay.com/oauth/device/code`
- Token URL: `https://login.yotoplay.com/oauth/token`
- Audience: `https://api.yotoplay.com`

All `/card/` endpoints (except some public ones) require OAuth Bearer token authentication.

---

## 6. NFC Implementation

### Android NFC APIs Used

The app uses standard Android NFC APIs:

| API | Purpose |
|-----|---------|
| `android.nfc.NfcAdapter` | NFC adapter access |
| `android.nfc.NfcManager` | NFC system service |
| `android.nfc.NdefMessage` | NDEF message construction |
| `android.nfc.NdefRecord` | NDEF record construction |
| `android.nfc.tech.Ndef` | NDEF tag operations |
| `enableReaderMode()` | Enable NFC reader mode |
| `disableReaderMode()` | Disable NFC reader mode |
| `writeNdefMessage()` | Write NDEF to tag |
| `isWritable()` | Check if tag is writable |
| `getMaxSize()` | Get tag capacity |

### NFC Tag Detection Flow

```java
// Vc/w.java — NFC tag state holder
public final class w {
    public static final w f24434a = new w();
    public androidx.lifecycle.E f24435b = new androidx.lifecycle.E(null);
    public androidx.lifecycle.E f24436c = new androidx.lifecycle.E(null);
    public android.nfc.Tag f24437d = null;
    public String f24438e = "";
    public String f24439f = "";
}
```

When a tag is detected:
1. Tag object stored in `w.f24437d`
2. Tag serial number extracted to `w.f24438e`
3. Original URL from tag stored in `w.f24439f`
4. LiveData observers notified (`w.f24435b`, `w.f24436c`)
5. `PhoneLinkCardBottomSheetViewModel` reacts to state changes

---

## 7. Data Models

### PhoneLinkResponse

```kotlin
data class PhoneLinkResponse(
    var url: String?  // The signed URL to write to the tag
)
```

### LinkCardRequest

```kotlin
data class LinkCardRequest(
    val cardId: String,
    val deviceId: String,
    // ... other fields
)
```

### LinkCardv1Request

Legacy v1 request format for older player firmware.

### ShareLinkResponse

```kotlin
data class ShareLinkResponse(
    val shareLinkUrl: String,
    val shareLinkCreatedAt: String,
    val shareCount: Int,
    val shareLimit: Int
)
```

---

## 8. Wiremock Test Fixtures

The APK contains Wiremock JSON mappings in `assets/wiremock/mappings/`. These are test fixtures used during development/testing.

### Endpoints Covered

| File | Method | Endpoint | Description |
|------|--------|----------|-------------|
| `addToFamily.json` | GET | `/card/5678?addToFamily=false` | Add card to family |
| `getCardDetails_afr13.json` | GET | `/card/details/afr13` | Card details ("Hotel Flamingo") |
| `getCardResolve_afr13.json` | GET | `/card/resolve/afr13` | Card resolve with track URLs |
| `getCardShareLimit*.json` | GET | `/card/s/...` | Share link limits |
| `getCMSCardList.json` | GET | `/content/cardlists` | Card store catalog |
| `getDevices.json` | GET | `/device-v2/devices/mine` | Family devices |
| `getFamily.json` | GET | `/user/family/mine` | Family members |
| `getLibrary.json` | GET | `/card/family/library` | User's card library |
| `postPlayOnPlayer.json` | POST | `/device-v2/DefaultPlayer/command/card-play` | Play command |

### Notable Findings in Fixtures

**`getCardDetails_afr13.json`** contains a complete card response with:
- Card metadata (title, author, cover art)
- Chapter and track listings
- AWS S3 presigned URLs for audio files
- Content integrity hashes (`#sha256=`)

**`getCMSCardList.json`** contains the card store catalog with card IDs like:
- `2vMDD` — "Rainy Car Ride"
- `7J70K` — "Train Journey"
- `hUwFH` — "Hairdryer"
- `jhxiS` — "Washing Machine"
- And many more

---

## 9. Key Findings

### The App Does NOT Generate Signatures Locally

**Critical finding:** The signature algorithm is **server-side only**. The app fetches signed URLs from the authenticated API endpoint `/card/{cardId}/linkUrl/user`.

**Evidence:**
1. No signature generation code found anywhere in the APK
2. No `share.yoto.co/p/` URL construction logic
3. The `linkUrl/user` endpoint requires authentication (returns 401 without token)
4. `PhoneLinkResponse` simply contains a `url` string from the server

### The App DOES Write to NFC Tags

**Evidence:**
1. `Vc/B.r()` contains full `Ndef.writeNdefMessage()` implementation
2. `Vc/B$c` (inner class) handles the actual write with connect/write/close
3. Error messages confirm write attempts: `"Attempt to write to nfc card"`, `"Success writing Nfc message"`
4. Write protection checks: `isWritable()`, `getMaxSize()`

### MYO Cards Come Pre-Programmed

The app reads an existing URL from the MYO card, sends it to the server, and writes back the server-validated URL. This implies:
- MYO cards are factory-programmed with a base URL
- The server "activates" or "validates" the URL during linking
- The written URL may be identical to the original or may be a canonical version

### No Evidence of UID Whitelist in APK

The APK does not contain any hardcoded UID whitelist or blacklist. UID validation (if any) would be server-side.

### Share Links vs Physical Cards

The app distinguishes between:
- **Physical cards:** NFC tags with `share.yoto.co/p/` URLs
- **Share links:** Digital sharing URLs (`/card/s/...`) for sending cards to friends

---

## 10. Files of Interest

### Most Important Decompiled Files

| File | Purpose |
|------|---------|
| `Vc/B.java` | **PhoneLinkCardBottomSheetViewModel** — contains NFC write logic |
| `Vc/A.java` | **PhoneLinkCardBottomSheet** — UI for phone linking |
| `Vc/B$c.java` | Inner class that actually calls `writeNdefMessage()` |
| `ad/InterfaceC3503c.java` | **Retrofit HTTP interface** — all API endpoints |
| `ad/d.java` | **CardApiService** — business logic layer |
| `Zc/e.java` | **CardRepository** — repository pattern implementation |
| `com/yotoplay/yoto/datamodels/PhoneLinkResponse.java` | Phone link response model |
| `com/yotoplay/yoto/datamodels/LinkCardRequest.java` | Link card request model |
| `com/yotoplay/yoto/cardlinking/LinkCardFragment.java` | Main card linking UI |

### Interesting Strings Found

| String | Location | Significance |
|--------|----------|--------------|
| `"Attempt to write to nfc card"` | `Vc/B.java` | Confirms write intent |
| `"Success writing Nfc message"` | `Vc/B$c.java` | Confirms write success |
| `"Write message to nfc error"` | `Vc/B$c.java` | Error handling |
| `"Nfc Message is read only"` | `Vc/B$c.java` | Locked tag detection |
| `"Link card"` | `Zc/e.java` | Link operation logging |
| `"Link card v1"` | `Zc/e.java` | Legacy v1 link operation |
| `"Get link url success"` | `Zc/e.java` | API success logging |
| `"Get link url not found"` | `Zc/e.java` | API 404 handling |
| `"Sharelink uri from card:"` | strings | Share link extraction |
| `"Create a Sharelink"` | strings | UI text |

---

*Last updated: 2026-06-06*
