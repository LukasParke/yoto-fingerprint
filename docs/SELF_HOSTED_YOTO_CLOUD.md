# Self-Hosted Yoto Cloud Emulation

> Complete service design for hosting your own Yoto-compatible cloud infrastructure.
> Based on firmware string analysis, APK reverse engineering, and API research.

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [DNS Configuration](#2-dns-configuration)
3. [TLS / Certificate Requirements](#3-tls--certificate-requirements)
4. [HTTP API Service](#4-http-api-service)
5. [MQTT Broker Service](#5-mqtt-broker-service)
6. [Content Delivery (CDN)](#6-content-delivery-cdn)
7. [Card JSON Format](#7-card-json-format)
8. [Player Provisioning Flow](#8-player-provisioning-flow)
9. [Full Request/Response Examples](#9-full-requestresponse-examples)
10. [Hardware Modifications](#10-hardware-modifications)

---

## 1. Architecture Overview

```
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│ Yoto Player │────▶│ Your Router  │────▶│ Your DNS Server │
│  (ESP32)    │     │ (Pi-hole/    │     │ (dnsmasq/       │
│             │     │   unbound)   │     │   custom)       │
└─────────────┘     └──────────────┘     └─────────────────┘
                                                │
        ┌───────────────────────────────────────┼───────────┐
        ▼                                       ▼           ▼
┌───────────────┐                    ┌────────────────┐  ┌──────────┐
│ HTTP API      │◄───────────────────│ MQTT Broker    │  │ CDN      │
│ (api.yoto.)   │                    │ (mqtts://)     │  │ (content)│
│ nginx/Go/Rust │                    │ EMQX/Mosquitto │  │ nginx    │
└───────────────┘                    └────────────────┘  └──────────┘
```

### Services You Must Host

| Service | Purpose | Protocol | Port |
|---------|---------|----------|------|
| **DNS** | Redirect Yoto domains to your IPs | DNS | 53 |
| **HTTP API** | Card validation, metadata, commands | HTTPS | 443 |
| **MQTT Broker** | Real-time commands & telemetry | MQTTS over WebSocket | 443 |
| **CDN** | Audio file delivery | HTTPS | 443 |

---

## 2. DNS Configuration

### Domains to Redirect

The firmware hardcodes these domains. **All must resolve to your server IP:**

| Domain | Used For | Redirect To |
|--------|----------|-------------|
| `api.yotoplay.com` | Card API, device config, provisioning | Your API server IP |
| `sync.api.yotoplay.com` | Content sync coordination | Your API server IP |
| `card-content.yotoplay.com` | Cover art, static assets | Your CDN server IP |
| `data.iot.eu-west-2.amazonaws.com` | MQTT broker (AWS IoT) | Your MQTT broker IP |
| `login.yotoplay.com` | Auth0 device code flow | Your auth server IP |
| `yoto-card-api-prod-media.s3.eu-west-2.amazonaws.com` | Audio file downloads | Your CDN server IP |

### dnsmasq Configuration Example

```bash
# /etc/dnsmasq.d/yoto.conf
# Redirect all Yoto domains to your homelab server

address=/api.yotoplay.com/192.168.1.100
address=/sync.api.yotoplay.com/192.168.1.100
address=/card-content.yotoplay.com/192.168.1.100
address=/data.iot.eu-west-2.amazonaws.com/192.168.1.100
address=/login.yotoplay.com/192.168.1.100
address=/yoto-card-api-prod-media.s3.eu-west-2.amazonaws.com/192.168.1.100
```

### Pi-hole Configuration

In Pi-hole, add these domains to **Local DNS > DNS Records**:

| Domain | IP Address |
|--------|------------|
| `api.yotoplay.com` | `192.168.1.100` |
| `sync.api.yotoplay.com` | `192.168.1.100` |
| `card-content.yotoplay.com` | `192.168.1.100` |
| `data.iot.eu-west-2.amazonaws.com` | `192.168.1.100` |

### Router-Level DNS (OpenWrt)

```bash
# /etc/config/dhcp
config domain
    option name 'api.yotoplay.com'
    option ip '192.168.1.100'

config domain
    option name 'sync.api.yotoplay.com'
    option ip '192.168.1.100'

config domain
    option name 'card-content.yotoplay.com'
    option ip '192.168.1.100'

config domain
    option name 'data.iot.eu-west-2.amazonaws.com'
    option ip '192.168.1.100'
```

---

## 3. TLS / Certificate Requirements

### The Certificate Problem

The firmware embeds these **root CAs** (extracted from the binary):

1. `Amazon Root CA 1`
2. `Starfield Services Root CA G2`
3. `DigiCert Global Root G2`
4. `DigiCert Global Root CA`

The player **does NOT do certificate pinning** — it trusts any cert signed by these CAs. However, it **does do hostname verification** via `mbedtls_ssl_set_hostname()`.

### Solution: Get Valid Certificates

**Option A: Use Let's Encrypt (Easiest)**

Let's Encrypt is cross-signed by `ISRG Root X1`, which is trusted by most modern CA bundles. The ESP-IDF mbedtls certificate bundle **may** include it. If not, you must use Option B or C.

```bash
certbot certonly --standalone -d api.yotoplay.com \
    -d sync.api.yotoplay.com \
    -d card-content.yotoplay.com \
    -d data.iot.eu-west-2.amazonaws.com
```

**Option B: Use a Certificate from Amazon ACM or DigiCert**

Since the player explicitly trusts Amazon and DigiCert roots, get a cert from:
- AWS Certificate Manager (Amazon Root CA 1)
- DigiCert (DigiCert Global Root G2)

**Option C: Modify Firmware (Most Reliable)**

Patch the firmware to:
1. Add your own CA certificate to the embedded root CA list
2. Or disable hostname verification entirely

See [FIRMWARE_PATCHING.md](FIRMWARE_PATCHING.md) for details.

### MQTT Mutual TLS

The MQTT connection uses **mutual TLS** — the player presents a client certificate.

Your MQTT broker must:
1. Accept TLS connections on port 443
2. Support WebSocket transport
3. **Verify client certificates** (or disable verification)
4. Accept the `x-amzn-mqtt-ca` ALPN protocol

---

## 4. HTTP API Service

### Required Endpoints

Based on firmware string analysis and APK research:

#### Card Resolution

```
GET /card/{cardId}/linkUrl?uid={deviceUid}&originalUrl={originalUrl}
```

**Query Parameters:**
- `cardId` — 5-char card ID from URL path
- `uid` — 7-byte hex device UID
- `originalUrl` — Full URL from NFC tag including signature

**Response (200 OK):**
```json
{
  "url": "https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM",
  "card": {
    "title": "Your Card Title",
    "author": "Your Name",
    "contentId": "your-content-id",
    "cover": {
      "imageL": "https://card-content.yotoplay.com/yoto/cover.png"
    },
    "chapters": [
      {
        "key": "chapter-1-uuid",
        "title": "Chapter 1",
        "tracks": [
          {
            "key": "track-1-uuid",
            "title": "Track 1",
            "duration": 300,
            "format": "mp3"
          }
        ]
      }
    ]
  }
}
```

**Response (404 Not Found):**
```json
{
  "isPhysicalCard": true,
  "card": null
}
```

#### Media Download URL

```
GET /card/{cardId}/media/{mediaId}?accel=true&nossl=true
```

**Response:**
```json
{
  "url": "https://yoto-card-api-prod-media.s3.eu-west-2.amazonaws.com/yoto/audio.mp3?X-Amz-..."
}
```

#### Device Provisioning

```
POST /device-v2/provision
GET  /device-v2/provision/verify
POST /device-v2/popCode
```

**Provisioning Request:**
```json
{
  "deviceId": "your-device-uuid",
  "hardwareVersion": "2.0",
  "firmwareVersion": "4.0.0"
}
```

**Provisioning Response:**
```json
{
  "deviceId": "your-device-uuid",
  "status": "active",
  "token": "device-jwt-token"
}
```

#### Device Status

```
GET /device-v2/status
GET /device-v2/version
GET /device-v2/config?shortcuts=true
```

**Config Response:**
```json
{
  "shortcuts": [
    {"id": 1, "cardId": "shortcut1", "chapterKey": "ch1", "trackKey": "tr1"},
    {"id": 2, "cardId": "shortcut2", "chapterKey": "ch1", "trackKey": "tr1"}
  ],
  "volumeLimit": 80,
  "maxVolume": 100,
  "bluetoothEnabled": false,
  "equalizerPreset": "default"
}
```

#### Content Sync

```
GET /sync.api.yotoplay.com/next?accel=true
```

**Response:**
```json
{
  "cards": [
    {
      "cardId": "ABCD1",
      "contentId": "abc123",
      "version": 1,
      "action": "download"
    }
  ],
  "media": [
    {
      "cardId": "ABCD1",
      "trackKey": "track-1-uuid",
      "url": "https://cdn.yourserver.com/audio.mp3",
      "sha256": "abc123..."
    }
  ]
}
```

#### Playback Telemetry

```
POST /data/log/play
```

**Request:**
```json
{
  "deviceId": "uuid",
  "cardId": "ABCD1",
  "trackKey": "track-uuid",
  "duration": 300,
  "position": 150,
  "event": "play_end"
}
```

---

## 5. MQTT Broker Service

### Broker Requirements

| Requirement | Value |
|-------------|-------|
| **Protocol** | MQTT over WebSocket over TLS |
| **Port** | 443 |
| **ALPN** | `x-amzn-mqtt-ca` |
| **Client Auth** | Mutual TLS (X.509 client certificates) |
| **QoS** | 1 (at least once) |

### EMQX Configuration Example

```hocon
# /etc/emqx/emqx.conf

listeners.wss.default {
  bind = "0.0.0.0:443"
  max_connections = 1024
  ssl_options {
    certfile = "/etc/emqx/certs/server.crt"
    keyfile = "/etc/emqx/certs/server.key"
    cacertfile = "/etc/emqx/certs/ca.crt"
    verify = verify_peer
    fail_if_no_peer_cert = true
  }
  websocket {
    mqtt_path = "/mqtt"
  }
}
```

### Topic Structure

#### Player Subscribes To (Commands)

```
device/{deviceId}/command/card-link
device/{deviceId}/command/card-play
device/{deviceId}/command/card-pause
device/{deviceId}/command/card-stop
device/{deviceId}/command/card-resume
device/{deviceId}/command/card-status
device/{deviceId}/command/card-update
device/{deviceId}/command/volume
device/{deviceId}/command/refreshconfig
device/{deviceId}/command/download
```

#### Player Publishes To (Events)

```
device/{deviceId}/events
device/{deviceId}/progress
device/{deviceId}/status
log/device/{deviceId}/debug
```

#### Message Format: Card Play Command

```json
{
  "cardId": "ABCD1",
  "chapterKey": "chapter-1-uuid",
  "trackKey": "track-1-uuid",
  "position": 0
}
```

#### Message Format: Volume Command

```json
{
  "volume": 50
}
```

#### Message Format: Status Event

```json
{
  "deviceId": "uuid",
  "status": "online",
  "battery": 85,
  "volume": 50,
  "cardInserted": true,
  "cardId": "ABCD1",
  "playbackState": "playing",
  "trackPosition": 150,
  "trackDuration": 300
}
```

### Mosquitto Alternative

```bash
# /etc/mosquitto/conf.d/yoto.conf
listener 443 0.0.0.0
protocol websockets

# TLS
cafile /etc/mosquitto/certs/ca.crt
certfile /etc/mosquitto/certs/server.crt
keyfile /etc/mosquitto/certs/server.key
require_certificate true
use_identity_as_username true

# ACL
acl_file /etc/mosquitto/acl
```

---

## 6. Content Delivery (CDN)

### Audio File Storage

Store audio files in a structure the player expects:

```
/srv/yoto-content/
├── ABCD1/
│   ├── card.json
│   ├── cover.png
│   └── tracks/
│       ├── track-1-uuid.mp3
│       ├── track-2-uuid.mp3
│       └── ...
├── EFGH2/
│   ├── card.json
│   └── ...
```

### nginx Configuration

```nginx
server {
    listen 443 ssl http2;
    server_name card-content.yotoplay.com yoto-card-api-prod-media.s3.eu-west-2.amazonaws.com;

    ssl_certificate /etc/letsencrypt/live/card-content.yotoplay.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/card-content.yotoplay.com/privkey.pem;

    root /srv/yoto-content;

    location /yoto/ {
        alias /srv/yoto-content/;
        add_header Cache-Control "public, max-age=604800";
    }

    location / {
        # Presigned URL emulation
        try_files $uri $uri/ =404;
        add_header Cache-Control "public, max-age=604800";
    }
}
```

### Audio Format Requirements

| Format | Supported |
|--------|-----------|
| MP3 | Yes |
| AAC/M4A | Yes |
| WAV | Yes |
| FLAC | Possible |
| Ogg Vorbis | Possible |
| Opus | Possible |

The firmware contains decoders for: MP3, AAC, M4A, WAV, Opus.

---

## 7. Card JSON Format

### Complete Card JSON Schema

```json
{
  "cardId": "ABCD1",
  "title": "Peppa's Very Noisy Day",
  "author": "Ladybird",
  "description": "A fun story about Peppa Pig",
  "category": "stories",
  "contentId": "ExampleContentID1abc123",
  "contentVersion": 1,
  "cover": {
    "imageL": "https://card-content.yotoplay.com/yoto/cover.png",
    "imageS": "https://card-content.yotoplay.com/yoto/cover-small.png"
  },
  "chapters": [
    {
      "key": "chapter-1-uuid",
      "title": "Chapter 1",
      "icon": "https://card-content.yotoplay.com/yoto/ch1-icon.png",
      "tracks": [
        {
          "key": "track-1-uuid",
          "title": "Track 1",
          "duration": 300,
          "format": "mp3",
          "type": "audio",
          "url": "https://yoto-card-api-prod-media.s3.eu-west-2.amazonaws.com/yoto/track1.mp3"
        }
      ]
    }
  ],
  "metadata": {
    "language": "en",
    "ageRange": "3-8",
    "duration": 900
  }
}
```

### Key Fields

| Field | Required | Description |
|-------|----------|-------------|
| `cardId` | Yes | 5-character card ID |
| `title` | Yes | Card title for display |
| `author` | No | Author name |
| `contentId` | Yes | UUID for content tracking |
| `contentVersion` | Yes | Integer version for cache invalidation |
| `cover.imageL` | Yes | Large cover art URL |
| `chapters[].key` | Yes | UUID for chapter |
| `chapters[].title` | Yes | Chapter title |
| `chapters[].tracks[].key` | Yes | UUID for track |
| `chapters[].tracks[].title` | Yes | Track title |
| `chapters[].tracks[].duration` | Yes | Track length in seconds |
| `chapters[].tracks[].format` | Yes | `mp3`, `aac`, `m4a`, `wav` |
| `chapters[].tracks[].url` | No | Direct URL (or use media endpoint) |

---

## 8. Player Provisioning Flow

### Step 1: WiFi Connection

Player connects to WiFi using credentials stored in NVS.

### Step 2: Device Provisioning

```
POST https://api.yotoplay.com/device-v2/provision
```

Player sends hardware info, receives:
- `deviceId` — unique device UUID
- `token` — JWT for subsequent API calls

### Step 3: MQTT Connection

Player connects to:
```
mqtts://data.iot.eu-west-2.amazonaws.com:443
```

With:
- Client certificate (from firmware)
- Private key (from firmware)
- WebSocket transport
- ALPN: `x-amzn-mqtt-ca`

### Step 4: Sync

```
GET https://sync.api.yotoplay.com/next?accel=true
```

Player downloads card metadata and queued content.

### Step 5: Ready

Player displays "online" status and waits for card insertion or MQTT commands.

---

## 9. Full Request/Response Examples

### Card Insertion → Playback Flow

**1. Player reads NFC card:**
```
UID: 04A1B2C3D4E5F6
URL: https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM
```

**2. Player calls linkUrl:**
```
GET /card/ABCD1/linkUrl?uid=04A1B2C3D4E5F6&originalUrl=https%3A%2F%2Fshare.yoto.co%2Fp%2FABCD1%3Fp%3DAbCdEfGhIjKlM
Authorization: Bearer {device_jwt}
```

**3. Your server responds:**
```json
{
  "url": "https://share.yoto.co/p/ABCD1?p=AbCdEfGhIjKlM",
  "card": {
    "title": "Peppa's Very Noisy Day",
    "author": "Ladybird",
    "contentId": "ExampleContentID1abc123",
    "cover": {
      "imageL": "https://card-content.yotoplay.com/yoto/cover.png"
    },
    "chapters": [
      {
        "key": "ch1",
        "title": "Story",
        "tracks": [
          {"key": "tr1", "title": "Part 1", "duration": 300}
        ]
      }
    ]
  }
}
```

**4. Player downloads card JSON to SD:**
```
GET https://card-content.yotoplay.com/yoto/ABCD1/card.json
→ saves to /sdcard/ABCD1/card.json
```

**5. Player checks cache for audio:**
```
File: /sdcard/ABCD1/tracks/tr1.mp3
→ Found? Play from SD
→ Not found? Call media endpoint
```

**6. Player calls media endpoint (if cache miss):**
```
GET /card/ABCD1/media/tr1?accel=true&nossl=true
```

**7. Your server responds with download URL:**
```json
{
  "url": "https://yoto-card-api-prod-media.s3.eu-west-2.amazonaws.com/yoto/tr1.mp3"
}
```

**8. Player downloads audio, validates SHA256, plays:**
```
Download: https://yoto-card-api-prod-media.../tr1.mp3
Save: /sdcard/ABCD1/tracks/tr1.mp3
Validate: SHA256(abc123...) == expected
Play: _wm_play()
```

---

## 10. Hardware Modifications

### Required Access

To reflash the firmware, you need:

1. **UART access** to the ESP32 (3.3V, TX, RX, GND)
2. **USB-to-Serial adapter** (CP2102, FT232, CH340)
3. **esptool.py** installed

### Extracting Firmware

```bash
# Read entire 8MB flash
esptool.py --port /dev/ttyUSB0 read_flash 0x000000 0x800000 yoto_backup.bin
```

### Reflashing Modified Firmware

```bash
# Erase and write modified firmware
esptool.py --port /dev/ttyUSB0 erase_flash
esptool.py --port /dev/ttyUSB0 write_flash 0x000000 yoto_modified.bin
```

### Adafruit Guide Reference

The [Adafruit Hacking Yoto Music Players guide](https://learn.adafruit.com/hacking-yoto-music-players) documents:
- Opening the player case
- Locating the ESP32 UART pads
- Connecting a serial adapter
- Using esptool.py for read/write operations

---

## Appendix A: Minimal Viable Server (Go Example)

```go
package main

import (
    "encoding/json"
    "net/http"
    "strings"
)

type CardResponse struct {
    URL  string `json:"url"`
    Card *Card  `json:"card"`
}

type Card struct {
    Title    string    `json:"title"`
    ContentID string   `json:"contentId"`
    Cover    Cover     `json:"cover"`
    Chapters []Chapter `json:"chapters"`
}

type Cover struct {
    ImageL string `json:"imageL"`
}

type Chapter struct {
    Key    string  `json:"key"`
    Title  string  `json:"title"`
    Tracks []Track `json:"tracks"`
}

type Track struct {
    Key      string `json:"key"`
    Title    string `json:"title"`
    Duration int    `json:"duration"`
    Format   string `json:"format"`
}

func main() {
    http.HandleFunc("/card/", handleCard)
    http.HandleFunc("/device-v2/", handleDevice)
    http.HandleFunc("/sync.api.yotoplay.com/", handleSync)
    http.ListenAndServeTLS(":443", "server.crt", "server.key", nil)
}

func handleCard(w http.ResponseWriter, r *http.Request) {
    cardID := strings.Split(r.URL.Path, "/")[2]
    
    resp := CardResponse{
        URL: "https://share.yoto.co/p/" + cardID + "?p=VALIDSIG",
        Card: &Card{
            Title:     "My Custom Card",
            ContentID: "my-content",
            Cover:     Cover{ImageL: "https://card-content.yotoplay.com/yoto/cover.png"},
            Chapters: []Chapter{{
                Key:   "ch1",
                Title: "Story",
                Tracks: []Track{{
                    Key: "tr1", Title: "Part 1", Duration: 300, Format: "mp3",
                }},
            }},
        },
    }
    
    json.NewEncoder(w).Encode(resp)
}
```

---

*Last updated: 2026-06-06*
