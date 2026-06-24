# API Endpoints

> Complete catalog of all discovered Yoto API endpoints across firmware, APK, and direct testing.
> Base URL: `https://api.yotoplay.com`

## Table of Contents

1. [Authentication](#1-authentication)
2. [Card Endpoints](#2-card-endpoints)
3. [Device Endpoints](#3-device-endpoints)
4. [Content Endpoints](#4-content-endpoints)
5. [User Endpoints](#5-user-endpoints)
6. [Sync Endpoints](#6-sync-endpoints)
7. [CDN Endpoints](#7-cdn-endpoints)
8. [Endpoint Matrix](#8-endpoint-matrix)

---

## 1. Authentication

### Auth0 Device Code Flow

| Property | Value |
|----------|-------|
| **Auth URL** | `https://login.yotoplay.com/oauth/device/code` |
| **Token URL** | `https://login.yotoplay.com/oauth/token` |
| **Audience** | `https://api.yotoplay.com` |
| **Grant Type** | `urn:ietf:params:oauth:grant-type:device_code` |
| **Client ID** | (present in APK, not extracted) |

### MQTT Authentication

| Property | Value |
|----------|-------|
| **Broker** | `aqrphjqbp3u2z-ats.iot.eu-west-2.amazonaws.com` |
| **Port** | 443 (WebSocket over TLS) |
| **Authorizer** | `PublicJWTAuthorizer` |
| **Certificate** | X.509 client certificate embedded in firmware |

---

## 2. Card Endpoints

### `GET /card/{cardId}?p={signature}`

**Purpose:** Primary card validation endpoint. Returns card metadata if signature is valid for the card.

**Parameters:**
- `cardId` (path) — Card ID (e.g., `ABCD1`)
- `p` (query) — Signature value (13 characters, base62)

**Response (success):**
```json
{
  "isPhysicalCard": true,
  "card": {
    "title": "Card Title",
    "author": "Author Name",
    "contentId": "abc123...",
    "cover": {
      "imageL": "https://card-content.yotoplay.com/yoto/pub/..."
    },
    "chapters": [...]
  }
}
```

**Response (deleted card):**
```json
{
  "isPhysicalCard": true,
  "card": null
}
```

**Response (invalid signature for cardId):**
```json
{
  "isPhysicalCard": true,
  "card": null
}
```

**Key insight:** `isPhysicalCard` is true for any well-formed signature, but `card` is only populated when signature matches the card ID.

---

### `GET /card/{cardId}?addToFamily=true`

**Purpose:** Add a card to the user's family library.

**Parameters:**
- `cardId` (path) — Card ID
- `addToFamily` (query) — Must be `true`

**Auth:** Required (OAuth Bearer token)

**Behavior:** Does NOT verify the card signature. Any card ID can be added to library if it exists in the catalog.

---

### `GET /card/details/{cardId}`

**Purpose:** Get detailed card metadata.

**Parameters:**
- `cardId` (path) — Card ID

**Auth:** Required

---

### `GET /card/resolve/{cardId}?addToFamily={bool}`

**Purpose:** Resolve card ID to full metadata with track URLs.

**Parameters:**
- `cardId` (path) — Card ID
- `addToFamily` (query) — Boolean

**Auth:** Required

---

### `GET /card/{cardId}/linkUrl/user?uid={uid}&originalUrl={url}`

**Purpose:** Get a signed URL for linking a card via phone NFC.

**Parameters:**
- `cardId` (path) — Card ID
- `uid` (query) — NFC tag serial number (7-byte UID as hex, no colons)
- `originalUrl` (query) — Full URL currently on the NFC tag

**Auth:** Required (OAuth Bearer token)

**Response:**
```json
{"url": "https://share.yoto.co/p/XXXXX?p=NEW_SIGNATURE"}
```

**Found in:** APK decompilation (`ad/InterfaceC3503c.g()`)

---

### `GET /card/{cardId}/linkUrl?uid={uid}&originalUrl={url}`

**Purpose:** Player-side card link resolution.

**Parameters:**
- `cardId` (path) — Card ID
- `uid` (query) — Device UID (7-byte hex)
- `originalUrl` (query) — Full URL from NFC tag

**Auth:** Device certificate (MQTT auth context)

**Found in:** Firmware strings

---

### `GET /card/family/library?view=groups`

**Purpose:** List user's card library.

**Auth:** Required

---

### `POST /card/family/library`

**Purpose:** Add card to family library.

**Body:**
```json
{"cardId": "abc123"}
```

**Auth:** Required

---

### `DELETE /card/family/library/{cardId}`

**Purpose:** Remove card from library.

**Auth:** Required

---

### `GET /card/library/club`

**Purpose:** List "club" (subscription) cards.

**Auth:** Required

---

### `GET /card/s/{shareId}`

**Purpose:** Resolve a share link.

**Parameters:**
- `shareId` (path) — Share link ID

**Auth:** May be public or require auth

---

### `GET /card/{cardId}/media/{mediaId}?accel=true&nossl=true`

**Purpose:** Get media download URL.

**Parameters:**
- `cardId` (path) — Card ID
- `mediaId` (path) — Media/track ID
- `accel` (query) — CDN acceleration flag
- `nossl` (query) — Allow non-SSL connection

**Auth:** Required

**Found in:** Firmware strings

---

## 3. Device Endpoints

### `POST /device-v2/provision`

**Purpose:** Provision a new device.

**Auth:** Device certificate

---

### `GET /device-v2/provision/verify`

**Purpose:** Verify device provision status.

**Auth:** Device certificate

---

### `POST /device-v2/popCode`

**Purpose:** Register device pairing code.

**Auth:** Device certificate

---

### `GET /device-v2/version`

**Purpose:** Check latest firmware version.

**Auth:** Device certificate

---

### `GET /device-v2/config?shortcuts=true`

**Purpose:** Get device configuration.

**Auth:** Device certificate

---

### `GET /device-v2/devices/mine`

**Purpose:** List user's devices.

**Auth:** Required

---

### `POST /device-v2/{deviceId}/command/card-link`

**Purpose:** Link a card via player (MQTT command).

**Body:**
```json
{
  "cardId": "abc123",
  "deviceId": "device-uuid"
}
```

**Auth:** Required

---

### `POST /device/{deviceId}/command/activity-start`

**Purpose:** Legacy v1 activity start command.

**Auth:** Required

---

### `POST /device-v2/recondition`

**Purpose:** Device reconditioning (reset/repair).

**Auth:** Device certificate

---

## 4. Content Endpoints

### `GET /content/cardlists`

**Purpose:** Get card store catalog.

**Auth:** Required

---

### `DELETE /content/{cardId}`

**Purpose:** Delete content.

**Auth:** Required

---

## 5. User Endpoints

### `GET /user/family/mine`

**Purpose:** Get family members.

**Auth:** Required

---

## 6. Sync Endpoints

### `GET https://sync.api.yotoplay.com/next?accel=true`

**Purpose:** Content sync coordination.

**Auth:** Device certificate

---

### `GET https://sync.api.yotoplay.com/recache/`

**Purpose:** Content recache trigger.

**Auth:** Device certificate

---

## 7. CDN Endpoints

### Content Delivery

```
https://card-content.yotoplay.com/yoto/<hash>
```

Cover art and static content.

### Media Delivery (S3 Presigned)

```
https://yoto-card-api-prod-media.s3.eu-west-2.amazonaws.com/yoto/<hash>
    ?X-Amz-Algorithm=AWS4-HMAC-SHA256
    &X-Amz-Credential=<credential>
    &X-Amz-Date=<date>
    &X-Amz-Expires=604800
    &X-Amz-Security-Token=<token>
    &X-Amz-Signature=<sig>
    &X-Amz-SignedHeaders=host
    #sha256=<content_hash>
```

- **Region:** `eu-west-2` (London)
- **Bucket:** `yoto-card-api-prod-media`
- **Expiry:** 604800 seconds (7 days)
- **Integrity:** `#sha256=` suffix

---

## 8. Endpoint Matrix

### By Authentication Type

| Endpoint | Auth Type | Source |
|----------|-----------|--------|
| `/card/{id}?p=` | None (signature-based) | Direct testing |
| `/card/{id}?addToFamily=true` | OAuth Bearer | Direct testing |
| `/card/{id}/linkUrl/user` | OAuth Bearer | APK |
| `/card/{id}/linkUrl` | Device cert | Firmware |
| `/card/family/library` | OAuth Bearer | APK |
| `/device-v2/provision` | Device cert | Firmware |
| `/device-v2/{id}/command/*` | OAuth Bearer | APK |
| `/sync.api.yotoplay.com/*` | Device cert | Firmware |

### By HTTP Method

| GET | POST | DELETE |
|-----|------|--------|
| `/card/{id}` | `/card/family/library` | `/card/family/library/{id}` |
| `/card/details/{id}` | `/device-v2/{id}/command/card-link` | `/content/{id}` |
| `/card/resolve/{id}` | `/device/{id}/command/activity-start` | |
| `/card/{id}/linkUrl` | `/device-v2/provision` | |
| `/card/{id}/linkUrl/user` | `/device-v2/popCode` | |
| `/card/family/library` | `/device-v2/recondition` | |
| `/card/library/club` | | |
| `/card/s/{id}` | | |
| `/device-v2/version` | | |
| `/device-v2/config` | | |
| `/device-v2/devices/mine` | | |
| `/content/cardlists` | | |
| `/sync.api.yotoplay.com/next` | | |
| `/sync.api.yotoplay.com/recache` | | |
| `/user/family/mine` | | |

---

*Last updated: 2026-06-06*
