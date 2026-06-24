# Complete Firmware Analysis

> Exhaustive analysis of a user-provided Yoto Mini v2 firmware dump (e.g., `firmware/yoto_mini_v2.bin`), not included in this repository.
> Every subsystem, function, hardcoded string, URL, and hidden feature documented.

## Table of Contents

1. [Firmware Metadata](#1-firmware-metadata)
2. [Build Information](#2-build-information)
3. [Embedded Certificates & Keys](#3-embedded-certificates--keys)
4. [Hardcoded URLs & Endpoints](#4-hardcoded-urls--endpoints)
5. [Internal Command URIs](#5-internal-command-uris)
6. [NVS Configuration Keys](#6-nvs-configuration-keys)
7. [Event System](#7-event-system)
8. [NFC Subsystem](#8-nfc-subsystem)
9. [Walkman / Audio Subsystem](#9-walkman--audio-subsystem)
10. [Network & HTTP Subsystem](#10-network--http-subsystem)
11. [MQTT Subsystem](#11-mqtt-subsystem)
12. [Display Subsystem](#12-display-subsystem)
13. [Storage & SD Card](#13-storage--sd-card)
14. [Battery & Power Management](#14-battery--power-management)
15. [Bluetooth Subsystem](#15-bluetooth-subsystem)
16. [WiFi Subsystem](#16-wifi-subsystem)
17. [Command & Provisioning](#17-command--provisioning)
18. [Audio Codecs](#18-audio-codecs)
19. [File System Paths](#19-file-system-paths)
20. [Hidden / Debug Features](#20-hidden--debug-features)

---

## 1. Firmware Metadata

| Property | Value |
|----------|-------|
| **File** | User-provided firmware dump (e.g., `firmware/yoto_mini_v2.bin`) |
| **Size** | 8,388,608 bytes (8.00 MB) |
| **Format** | Raw ESP32 flash dump |
| **Device** | Yoto Mini v2 |
| **Processor** | ESP32 (Xtensa LX6 dual-core) |
| **Flash chip** | 8 MB QSPI |
| **SDK** | ESP-IDF (Espressif IoT Development Framework) |
| **RTOS** | FreeRTOS |

### Flash Layout

| Offset | Size | Content |
|--------|------|---------|
| `0x000000` | 4 KB | Bootloader (secondary stage) |
| `0x001000` | 28 KB | Bootloader primary |
| `0x008000` | 4 KB | Partition table |
| `0x009000` | ~220 KB | NVS (Non-Volatile Storage) |
| `0x040000` | ~3.5 MB | Application OTA_0 |
| `0x3F0000` | ~128 KB | Factory data / config |
| `0x3F8000` | ~32 KB | PHY init data |

### Image Headers

```
Offset 0x001000: segments=4, mode=2 (DIO), entry=0x400805d8
Offset 0x040000: segments=7, mode=2 (DIO), entry=0x400813a8
```

---

## 2. Build Information

### Source File Paths (Embedded in Binary)

```
//opt/atlassian/pipelines/agent/build/components/yoto_app/walkman.c
//opt/atlassian/pipelines/agent/build/components/my_board/yoto_v2/board_pins_config.c
```

**Key finding:** The firmware is built on **Atlassian Bitbucket Pipelines** (CI/CD). The build environment path reveals the project structure.

### Version Strings

```
https://version
https://api.yotoplay.com/device-v2/version
```

The player checks for firmware updates via the `/device-v2/version` endpoint.

---

## 3. Embedded Certificates & Keys

### Certificates Extracted from Firmware

| # | Type | Subject | Issuer | Size |
|---|------|---------|--------|------|
| 0 | **Client cert** | `CN=AWS IoT Certificate` | `OU=Amazon Web Services` | 1,219 bytes |
| 1 | Root CA | `C=US, O=Amazon, CN=Amazon Root CA 1` | `Starfield Services Root CA G2` | 1,647 bytes |
| 2 | Root CA | `Starfield Services Root CA G2` | Self-signed | 1,424 bytes |
| 3 | Root CA | `DigiCert Global Root G2` | Self-signed | 1,293 bytes |
| 4 | Root CA | `Amazon Root CA 1` | Self-signed | 1,187 bytes |
| 5 | Root CA | `DigiCert Global Root CA` | Self-signed | 1,337 bytes |
| 6 | Invalid | Corrupted/incomplete | — | 53 bytes |

### Private Key

| # | Type | Size |
|---|------|------|
| 0 | RSA Private Key (for AWS IoT client cert) | 1,674 bytes |

### JWT Token (Embedded in Firmware)

```
Header:  {"alg":"RS256","typ":"JWT"}
Payload: {"iss":"api.yotoplay.com",
          "pid":"y2upEXxatfd102Kws5QwBb52",
          "sub":"device-client",
          "aud":"https://api.yotoplay.com",
          "tid":"5bVp2SI5mhvh4grgA4cYDu",
          "iat":1751903184}
```

**Note:** This JWT is likely a test/example token. The `iat` (issued at) timestamp is July 7, 2025.

### Certificate Validation Behavior

- **No certificate pinning** — trusts any cert from Amazon/DigiCert/Starfield roots
- **Hostname verification enabled** — `mbedtls_ssl_set_hostname()` is called
- **Mutual TLS for MQTT** — player presents client certificate
- **Standard CA bundle** — uses ESP-IDF mbedtls certificate bundle

---

## 4. Hardcoded URLs & Endpoints

### Yoto API Endpoints

| URL | Method | Purpose |
|-----|--------|---------|
| `https://api.yotoplay.com/card/%s/linkUrl?uid=%02X...&originalUrl=%s` | GET | Card validation & signature check |
| `https://api.yotoplay.com/card/%s/media/%s?accel=true&nossl=true` | GET | Media download URL |
| `https://api.yotoplay.com/data/log/play` | POST | Playback telemetry |
| `https://api.yotoplay.com/device-v2/config?shortcuts=true` | GET | Device configuration |
| `https://api.yotoplay.com/device-v2/popCode` | POST | Pairing code registration |
| `https://api.yotoplay.com/device-v2/provision` | POST | Device provisioning |
| `https://api.yotoplay.com/device-v2/provision/verify` | GET | Provision verification |
| `https://api.yotoplay.com/device-v2/recondition` | POST | Factory reset/repair |
| `https://api.yotoplay.com/device-v2/status` | GET | Device status |
| `https://api.yotoplay.com/device-v2/version` | GET | Firmware version check |
| `https://sync.api.yotoplay.com/next?accel=true` | GET | Content sync |
| `https://sync.api.yotoplay.com/recache/` | GET | Content recache |
| `https://card-content.yotoplay.com/yoto/` | GET | Cover art / static content |

### MQTT Broker

```
mqtts://data.iot.eu-west-2.amazonaws.com
```

- **Protocol:** MQTT over WebSocket over TLS
- **Port:** 443
- **ALPN:** `x-amzn-mqtt-ca`
- **Auth:** Mutual TLS (X.509 client certificate)

### CDN / Content Delivery

```
https://yoto-card-api-prod-media.s3.eu-west-2.amazonaws.com/yoto/<hash>
```

- **Region:** `eu-west-2` (London)
- **Bucket:** `yoto-card-api-prod-media`
- **Expiry:** 604800 seconds (7 days) for presigned URLs
- **Integrity:** `#sha256=<content_hash>` suffix

---

## 5. Internal Command URIs

The firmware uses `https://` prefixed strings as **internal command identifiers** (not real HTTP URLs). These are dispatched through a command handler system:

| URI | Purpose |
|-----|---------|
| `https://alarmtest` | Test alarm functionality |
| `https://batt-minie-eve` | Battery test (Mini EVE) |
| `https://batt-minie-hpt` | Battery test (Mini HPT) |
| `https://batt-minie-utl` | Battery test (Mini UTL) |
| `https://batt-mini-hpt` | Battery test (Mini HPT) |
| `https://batt-mini-jy` | Battery test (Mini JY) |
| `https://batt-mini-utl` | Battery test (Mini UTL) |
| `https://batt-prof-read` | Battery profile read |
| `https://batt-v3-as` | Battery test (V3 AS) |
| `https://batt-v3e-as` | Battery test (V3E AS) |
| `https://build` | Build info |
| `https://display-white` | Display white test |
| `https://drain-it` | Battery drain test |
| `https://dvid` | Device ID |
| `https://EraseSDCard` | Erase SD card |
| `https://EraseSDCardNoMsg` | Erase SD card (no message) |
| `https://FormatSDCard` | Format SD card |
| `https://inspectiontest` | Production inspection test |
| `https://leds` | LED test |
| `https://listen-funkids.sharp-stream.com/funkids.aac?device=yoto` | Fun Kids radio stream |
| `https://offline` | Offline mode |
| `https://online` | Online mode |
| `https://oobWifi` | Out-of-box WiFi setup |
| `https://ota` | Over-the-air update |
| `https://ota-silent` | Silent OTA update |
| `https://preloadFullCheck` | Preloaded content check |
| `https://prodtest` | Production test mode |
| `https://recondition` | Device reconditioning |
| `https://reset` | Factory reset |
| `https://reset-no-factory` | Reset without factory defaults |
| `https://ResetWifi` | Reset WiFi credentials |
| `https://rssitest` | WiFi RSSI test |
| `https://sc-fault` | Smart config fault test |
| `https://sdlist-all` | List all SD files |
| `https://shutdown` | Shutdown device |
| `https://version` | Version info |

---

## 6. NVS Configuration Keys

The firmware stores persistent configuration in ESP32 NVS (Non-Volatile Storage). These keys are referenced throughout:

### Application Config Keys

| Key | Description |
|-----|-------------|
| `APP_ALARM_00` - `APP_ALARM_09` | Alarm slot configurations (10 alarms) |
| `APP_ALARMS` | Alarm system state |
| `APP_AMBIENT_RGB` | Ambient LED color |
| `APP_BATFULL_PCT` | Battery full percentage threshold |
| `APP_BATT_FAULT` | Battery fault status |
| `APP_BT_ENABLED` | Bluetooth enabled flag |
| `APP_BTHP_ON` | Bluetooth headphones on |
| `APP_DAYBRIGHT` | Daytime display brightness |
| `APP_DAYSNDOFF` | Daytime sound off time |
| `APP_DAY_TIME` | Day start time |
| `APP_DTIMEOUT` | Display timeout |
| `APP_DYDAILY` | Daily Yoto content |
| `APP_DYRADIO` | Daily radio station |
| `APP_EJECT_TIMER` | Card eject timer |
| `APP_EQ_PRESET` | Equalizer preset |
| `APP_FS_SCHEME` | File system scheme (SD/VFS) |
| `APP_LOCALE` | Locale/language |
| `APP_LOCK_ERR` | Lock error state |
| `APP_LOG_LEVEL` | Log verbosity level |
| `APP_MAX_BATT_B` | Max battery threshold B |
| `APP_MAX_ERRORS` | Max error count |
| `APP_MFLT_ENABLE` | Memfault telemetry enabled |
| `APP_MQTTLOG_OFF` | MQTT logging off |
| `APP_NAMBIENTRGB` | Night ambient LED color |
| `APP_NFCERRCRRCT` | NFC error correction |
| `APP_NIGHTBRIGHT` | Nighttime display brightness |
| `APP_NIGHTSNDOFF` | Nighttime sound off time |
| `APP_NIGHT_TIME` | Night start time |
| `APP_NTP` | NTP server config |
| `APP_NUI_VOL_CAP` | UI volume cap |
| `APP_NYDAILY` | Next daily content |
| `APP_NYRADIO` | Next radio station |
| `APP_REPEAT_ALL` | Repeat all flag |
| `APP_REPORT_MS` | Report interval (ms) |
| `APP_SHDTIMEOUT` | Shutdown timeout |
| `APP_SWITCH_DIFF` | Switch differential |
| `APP_SWITCH_LVL` | Switch level |
| `APP_SYSVOLH_MAX` | System volume headphone max |
| `APP_SYSVOL_MAX` | System volume max |
| `APP_TIME_FORMAT` | Time format (12h/24h) |
| `APP_TZ` | Timezone |
| `APP_UI_VOL_CAP` | UI volume cap |
| `APP_V3BVOLCAPS` | V3B volume caps |
| `APP_WLM_EVTUP` | Walkman event update |

---

## 7. Event System

The firmware uses an event-driven architecture. These are the defined event types:

### Input Events

| Event | Code | Description |
|-------|------|-------------|
| `EVT_PWRBTN_DOWN` | — | Power button pressed |
| `EVT_PWRBTN_UP` | — | Power button released |
| `EVT_RENC_UP` | — | Right encoder up |
| `EVT_RENC_DOWN` | — | Right encoder down |
| `EVT_RENC_CW` | — | Right encoder clockwise |
| `EVT_RENC_ACW` | — | Right encoder anticlockwise |
| `EVT_LRENC_UP` | — | Left encoder up |
| `EVT_LRENC_DOWN` | — | Left encoder down |
| `EVT_LENC_UP` | — | Left encoder up (alt) |
| `EVT_LENC_DOWN` | — | Left encoder down (alt) |
| `EVT_LENC_CW` | — | Left encoder clockwise |
| `EVT_LENC_ACW` | — | Left encoder anticlockwise |
| `EVT_NFC` | — | NFC card event |
| `EVT_HEADPHONES_IN` | — | Headphones inserted |
| `EVT_HEADPHONES_OUT` | — | Headphones removed |
| `EVT_CONNECTED_TO_POWER` | — | USB power connected |
| `EVT_DISCONNECTED_FROM_POWER` | — | USB power disconnected |
| `EVT_MAX` | — | Event count maximum |

### Peripheral Events

```
PERIPH_BLUETOOTH_AUDIO_STARTED
PERIPH_BLUETOOTH_AUDIO_SUSPENDED/STOPPED
PERIPH_BLUETOOTH_CONNECTED
PERIPH_BLUETOOTH_DISCONNECTED
```

### Background Event

```
BGD_CARDREMOVED
BGD_TRIGGER
```

---

## 8. NFC Subsystem

### Hardware

| Property | Value |
|----------|-------|
| **Chip** | STMicroelectronics CR95HF |
| **Interface** | SPI (inferred) |
| **Frequency** | 13.56 MHz |
| **Protocols** | ISO/IEC 14443 Type A/B, MIFARE |

### Key Functions

| Function | Purpose |
|----------|---------|
| `nfc_poll_task` | Main NFC polling task (FreeRTOS) |
| `nfc_hal_gate` | NFC HAL gate/lock |
| `nfc_get_card_id` | Extract card ID from NFC URL |
| `nfc_hal_read_card` | Read NDEF data from card |
| `nfc_hal_read_carduid` | Read card UID/serial number |
| `_cr95hf_Select_protocol` | Select NFC protocol |
| `_cr95hf_drv_antic1` | Anticollision level 1 |
| `_cr95hf_drv_reqa` | REQuest command Type A |
| `cr95hf_drv_card_present` | Check if card is present |

### NFC Polling Behavior

```
"I (%lu) %s: Initialising CR95HF NFC chip..."
"E (%lu) %s: nfc_hal_read_card() : invalid length arguments"
"E (%lu) %s: nfc_hal_read_carduid() : invalid length arguments"
"W (%lu) %s: cr95hf_drv_card_present timeout (returning card present==OK)"
"E (%lu) %s: nfc_hal_read_card failed to take lock"
"E (%lu) %s: nfc_start_mock: failed to take lock"
```

### Card Detection Flow

```
1. nfc_poll_task runs continuously
2. Calls cr95hf_drv_card_present() at intervals
3. If card detected:
   a. Read UID via nfc_hal_read_carduid()
   b. Read NDEF via nfc_hal_read_card()
   c. Parse URL from NDEF record
   d. Extract cardId via nfc_get_card_id()
4. If card removed:
   a. Trigger BGD_CARDREMOVED event
   b. Stop playback if physical card
```

### Card URL Validation

```
"W (%lu) %s: %s: _nfc_url is empty (or invalid) string, so ignoring"
"E (%lu) %s: Read invalid URL from card: %s"
"E (%lu) %s: NFC attempt %d - UID=%s, INVALID URL=%s"
"E (%lu) %s: Error parse url %s"
"I (%lu) %s: New card UID=%s, URL=%s"
"E (%lu) %s: Read NFC UID=%s, URL=%s"
"E (%lu) %s: NFC read value changed! UID=%s, URL=%s"
```

### Production Test Mode

```
"E (%lu) %s: Reading NFC %d times (@4Hz) & flagging any discrepancies"
"E (%lu) %s: NFC read test complete. %d uid/url change(s), %d url error(s)"
"E (%lu) %s: Exiting NFC test at read attempt %d, no card detected"
"E (%lu) %s: Exiting NFC test, read attempt %d FAILED, ret=%d"
"E (%lu) %s: Detected removal of production test card before NFC test was completed!"
"Scans once for a card. Displays NFC PASS if card detected, else NFC FAIL"
"Test NFC functionality by checking for presence of a card. Also allows writing to a card."
```

---

## 9. Walkman / Audio Subsystem

### Architecture

The "walkman" module (`components/yoto_app/walkman.c`) is the core audio playback engine.

### Key Functions

| Function | Purpose |
|----------|---------|
| `wm_gate` | Walkman gate/lock |
| `_wm_insert_card_blocking` | Handle card insertion |
| `_wm_set_inserted_card_type` | Set card type enum |
| `_wm_load_card` | Load card metadata |
| `_wm_play` | Start playback |
| `_wm_select` | Select chapter/track |
| `_wm_select_by_key` | Select by chapter/track key |
| `_wm_activate` | Activate walkman |
| `_wm_activate_unsafe` | Activate without locks |
| `_wm_destroy_current` | Stop current playback |
| `_wm_destroy_current_unsafe` | Stop without locks |
| `_wm_fetch_file` | Fetch audio file |
| `_wm_next_track_unsafe` | Next track |
| `_wm_prev_track_unsafe` | Previous track |
| `_wm_preview_track_next` | Preview next track |
| `_wm_preview_track_previous` | Preview previous track |
| `_wm_reselect_current_track` | Reselect current track |
| `wm_redraw` | Redraw display |
| `_wm_update_display` | Update display state |
| `wm_uninitialise` | Shutdown walkman |

### Audio Pipeline Elements

```
AUDIO_ELEMENT
audio_element_init
audio_element_set_tag
audio_element_set_uri
audio_element_task
audio_element_report_pos

AUDIO_PIPELINE
audio_pipeline_init
audio_pipeline_register
audio_pipeline_run

AUDIO_THREAD
audio_thread_create

audio_event_iface_init
audio_event_iface_set_listener
```

### Supported Codecs

```
DEC_MP3
DEC_AAC
DEC_OGG
DEC_OPUS
DEC_WAV
```

### Audio Hardware

| Component | Driver | Purpose |
|-----------|--------|---------|
| DAC | `es8156` | I2S DAC for audio output |
| Amplifier | `aw881xx` | Class-D amplifier |
| Equalizer | `equalizer` | Software EQ |
| Resampler | `FIR_RESAMPLE` | Sample rate conversion |

### Audio Board Configuration

```
AUDIO_BOARD
audio_board_init
audio_board_codec_init
AUDIO_HAL
audio_hal_init
```

### Playback State Machine

```
1. _wm_insert_card_blocking() — Card inserted
2. _wm_set_inserted_card_type(eCT_PHYSICAL) — Classify
3. _wm_load_card() — Load card_json
4. _wm_play() — Start audio pipeline
5. Audio pipeline runs with decoder + I2S output
6. _wm_destroy_current() — Stop on eject or command
```

### Card Type Enum

```
eCT_NONE      = 0  // No card
eCT_PHYSICAL  = 1  // Physical NFC card
eCT_DIGITAL   = 2  // Digital (app-initiated)
eCT_COMMAND   = 3  // System command
eCT_ALARM     = 4  // Alarm/timer
eCT_RHB_PRESS = 5  // Right-hand button press
```

---

## 10. Network & HTTP Subsystem

### HTTP Client

```
ESP_HTTP_CLIENT_EVENT
esp_http_client_init
esp_http_client_set_url
```

### TLS/SSL

```
ESP_ERR_ESP_TLS_CANNOT_CREATE_SOCKET
ESP_ERR_ESP_TLS_CANNOT_RESOLVE_HOSTNAME
ESP_ERR_ESP_TLS_CONNECTION_TIMEOUT
ESP_ERR_ESP_TLS_FAILED_CONNECT_TO_HOST
ESP_ERR_ESP_TLS_SOCKET_SETOPT_FAILED
ESP_ERR_ESP_TLS_TCP_CLOSED_FIN
ESP_ERR_ESP_TLS_UNSUPPORTED_PROTOCOL_FAMILY

mbedtls_ssl_config_defaults
mbedtls_ssl_set_hostname
mbedtls_ssl_conf_alpn_protocols
mbedtls_ssl_conf_own_cert
mbedtls_x509_crt_parse
```

### Transport Layer

```
ESP_ERR_TCP_TRANSPORT_BASE
ESP_ERR_TCP_TRANSPORT_CONNECTION_CLOSED_BY_FIN
ESP_ERR_TCP_TRANSPORT_CONNECTION_FAILED
ESP_ERR_TCP_TRANSPORT_CONNECTION_TIMEOUT
ESP_ERR_TCP_TRANSPORT_NO_MEM

esp_transport_read
esp_transport_ws_poll_connection_closed
esp_transport_ws_set_path
```

### Download System

| Function | Purpose |
|----------|---------|
| `download_media` | Download audio media |
| `_download_sync_element` | Download sync element |
| `bgDownload` | Background download task |
| `bytesDownloaded` | Download progress tracking |

### HTTP Parser (llhttp)

```
HPE_OK
HPE_CB_message_begin
HPE_CB_url
HPE_CB_header_field
HPE_CB_header_value
HPE_CB_headers_complete
HPE_CB_body
HPE_CB_message_complete
HPE_CB_status
HPE_CB_chunk_header
HPE_CB_chunk_complete
HPE_INVALID_EOF_STATE
HPE_INVALID_CONTENT_LENGTH
HPE_INVALID_CHUNK_SIZE
HPE_INVALID_HEADER_TOKEN
HPE_INVALID_URL
HPE_INVALID_METHOD
HPE_INVALID_PATH
HPE_INVALID_PORT
HPE_INVALID_QUERY_STRING
HPE_INVALID_FRAGMENT
HPE_INVALID_HOST
HPE_INVALID_VERSION
HPE_INVALID_INTERNAL_STATE
HPE_INVALID_CONSTANT
HPE_LF_EXPECTED
HPE_CLOSED_CONNECTION
HPE_PAUSED
HPE_STRICT
HPE_UNEXPECTED_CONTENT_LENGTH
HPE_HEADER_OVERFLOW
HPE_UNKNOWN
```

---

## 11. MQTT Subsystem

### Broker Connection

```
mqtts://data.iot.eu-west-2.amazonaws.com
```

### Key Functions

| Function | Purpose |
|----------|---------|
| `mqtt_task` | MQTT main task |
| `mqtt_client` | MQTT client instance |
| `mqtt_message_receive` | Receive MQTT messages |
| `mqtt_process_receive` | Process received messages |
| `mqtt_shutdown` | Shutdown MQTT |
| `mqtt_log_listener` | Log over MQTT |
| `esp_mqtt_client_init` | Initialize client |
| `esp_mqtt_client_set_uri` | Set broker URI |
| `esp_mqtt_client_create_transport` | Create transport |
| `esp_mqtt_connect` | Connect to broker |
| `esp_mqtt_set_config` | Set configuration |
| `esp_mqtt_set_ssl_transport_properties` | Set TLS properties |
| `esp_mqtt_handle_transport_read_error` | Handle transport errors |
| `_mqtt_cmd_unsubscribe_from_command_topic` | Unsubscribe from commands |
| `_mqtt_event_processor` | Process MQTT events |

### MQTT Events

```
MQTT_EVENT_BEFORE_CONNECT
MQTT_EVENT_CONNECTED
MQTT_EVENT_DISCONNECTED
MQTT_EVENT_SUBSCRIBED
MQTT_EVENT_UNSUBSCRIBED
MQTT_EVENT_PUBLISHED
MQTT_EVENT_DATA
MQTT_EVENT_ERROR
MQTT_ERROR_TYPE_CONNECTION_REFUSED
MQTT_ERROR_TYPE_TCP_TRANSPORT
```

### MQTT Topics

#### Command Topics (Player Subscribes)

```
device/{deviceId}/command/card-link
device/{deviceId}/command/card-play
device/{deviceId}/command/card-pause
device/{deviceId}/command/card-resume
device/{deviceId}/command/card-status
device/{deviceId}/command/card-stop
device/{deviceId}/command/card-update
command/#
```

#### Event Topics (Player Publishes)

```
device/{deviceId}/events
device/{deviceId}/progress
device/{deviceId}/status
log/device/{deviceId}/debug
```

#### Error Topics

```
saperr/mqtt/errno
saperr/mqtt/errorcode
saperr/mqtt/errortype
saperr/mqtt/esptls
saperr/mqtt/esptlsstack
saperr/mqtt/init
```

### MQTT Over Serial

```
"E (%lu) %s: MQTT over serial enabled"
"E (%lu) %s: MQTT over serial failed to setup"
"I (%lu) %s: MQTT over serial disabled"
```

The firmware supports MQTT over UART for debugging or testing.

---

## 12. Display Subsystem

### Hardware

| Property | Value |
|----------|-------|
| **Controller** | GC9306 (TFT LCD driver) |
| **Interface** | SPI |
| **Backlight** | PWM-controlled |

### Key Functions

| Function | Purpose |
|----------|---------|
| `gc9306_display_init` | Initialize display |
| `gc9306_display_on` | Turn display on |
| `gc9306_display_off` | Turn display off |
| `gc9306_display_power_reset` | Power reset |
| `gc9306_spi_init` | SPI initialization |
| `gc9306_draw_rect` | Draw rectangle |
| `gc9306_upscale_draw_pixels` | Pixel upscaling |
| `_gc9306_reset` | Hardware reset |
| `display_task` | Display task |
| `display_from_rgba` | Render RGBA image |
| `display_pngseq` | PNG sequence playback |
| `display_pngseq_play_frames` | Play PNG frames |

### Display Operations

```
DISPLAY_ANIMATION
DISPLAY_REFRESH_BRIGHTNESS
SET_DISPLAY_TEXT
SET_IMAGE_BUFF
SET_IMAGE_FILE
SET_IMAGE_ICON
CLEAR_BUFFERS
CLEAR_OVERLAY
POP_BACKGROUND
DRAW_PROGRESS_BAR
DRAW_VOLUME_BAR
_proc_brightness
_image_size_valid
_verify_png_buffer
YPNG_LOADING_ICON
```

### Brightness Control

```
APP_DAYBRIGHT
APP_NIGHTBRIGHT
dnowBrightness
```

---

## 13. Storage & SD Card

### File System

| Scheme | Path | Purpose |
|--------|------|---------|
| SD Card | `/sdcard/` | User content, card JSON, audio |
| VFS/Internal | `/system/` | System sounds, temp files, icons |

### SD Card Functions

```
sdmmc_card_init
sdmmc_card_recover_from_rcv_state
sdmmc_check_scr
sdmmc_host_set_card_clk
sdmmc_init_mmc_check_ext_csd
sdmmc_init_select_card
sdmmc_init_sd_blocklen
sdmmc_host_clock_update_command
_check_for_preloaded_sd_and_unmount
```

### File Paths

```
/sdcard/boot_cnt
/sdcard/cards
/sdcard/foo.txt
/sdcard/hello.txt
/sdcard/icons
/sdcard/nvs_confg.json
/sdcard/play_log
/sdcard/.preload.json
/sdcard/prodtest_renamed.txt
/sdcard/prodtest.txt
/sdcard/reset
/sdcard/%s
/sdcard/%s/%s
/sdcard/%s/%s_status
/sdcard/wmh.json

/system/icon_preview
/system/icons/leftwink
/system/icons/rightwink
/system/nvs_confg.json
/system/redir_res
/system/sounds/battery_fault_beep
/system/sounds/connected_to_power
/system/sounds/disconnected_from_power_2_of_3
/system/sounds/disconnected_from_power_3_of_3
/system/sounds/disconnected_from_power_low
/system/sounds/low_battery
/system/sounds/setup_complete_no_voice
/system/sounds/setup_fail
/system/sounds/setup_next
/system/sounds/test_no_sound
/system/sounds/welcome
/system/temp_bg_element
/system/temp_media_url
/system/temp_resolve
/system/ver_resp
```

### Preload System

```
/sdcard/.preload.json
"Preloaded content exists and is valid"
"Preloaded content exists but failed validation checks"
"Validity checking preloaded card: %s"
"No readable preloaded config file found (so assuming no PL content exists)"
"Found non-string cardID entry in preload config file!"
"Found non-numeric contentVersion entry in preload config file!"
"Found non-numeric sizeKB entry in preload config file!"
"Found non-string contentListSha entry in preload config file!"
```

---

## 14. Battery & Power Management

### Fuel Gauge

| Chip | Function |
|------|----------|
| `cw2215b` | Battery fuel gauge |

### Key Functions

```
cw2215b_get_current
cw2215b_get_temperature
_cw2215b_get_voltage
cw2215b_get_state_of_health
_cw2215b_write_profile
```

### Battery Profile System

```
batt_prof_get_active
BATT_PROFILE_ID
_batt_prof_lookup
_batt_prof_write_and_verify_profile_id
```

### Battery Thresholds

```
BATT_THRS_FLAT
BATT_THRS_OTA
BATT_THRS_SAP
BATT_THRS_START
BATT_THRS_WRNG
```

### Power Events

```
EVT_CONNECTED_TO_POWER
EVT_DISCONNECTED_FROM_POWER
```

### Power Management

```
fw_get_power_mgt_params
fw_power_man
_briefly_show_power_icon
battery_timer
battery_ui
```

### Charging

```
CHRG_SMART
batt_chrg_get_power_caps
check_ntc_voltage
```

### Battery Tests

```
https://batt-minie-eve
https://batt-minie-hpt
https://batt-minie-utl
https://batt-mini-hpt
https://batt-mini-jy
https://batt-mini-utl
https://batt-prof-read
https://batt-v3-as
https://batt-v3e-as
https://drain-it
```

---

## 15. Bluetooth Subsystem

### Stack

```
BLUETOOTH_INIT
BTDM_INIT
BTC_TASK
BTU_TASK
BLUE_HND
BLUE_MENU
BLUE_SERVICE
```

### Bluetooth Audio

```
PLAY_BLUETOOTH
btHndl_connect_src
__btHndl_connect_task
btHndl_disconnect
blue_service_create_stream
```

### A2DP

```
BT_TIMESTAMP
Advanced Audio
Advanced Audio Sink
```

### Configuration

```
APP_BT_ENABLED
APP_BTHP_ON
BTHP_DEF_VOL
BTHP_PAIRED
```

---

## 16. WiFi Subsystem

### Error Codes

```
ESP_ERR_WIFI_BASE
ESP_ERR_WIFI_CONN
ESP_ERR_WIFI_DISCARD
ESP_ERR_WIFI_IF
ESP_ERR_WIFI_INIT_STATE
ESP_ERR_WIFI_MAC
ESP_ERR_WIFI_MODE
ESP_ERR_WIFI_NOT_ASSOC
ESP_ERR_WIFI_NOT_CONNECT
ESP_ERR_WIFI_NOT_INIT
ESP_ERR_WIFI_NOT_STARTED
ESP_ERR_WIFI_NOT_STOPPED
ESP_ERR_WIFI_TWT_SETUP_REJECT
ESP_ERR_WIFI_TX_DISALLOW
```

### Connection Fail Reasons

```
WIFI_CONNECT_FAILED_REASON__AuthError
WIFI_CONNECT_FAILED_REASON__NetworkNotFound
```

### WiFi Tests

```
https://oobWifi
https://ResetWifi
https://rssitest
```

---

## 17. Command & Provisioning

### Provision Flow

```
"Provision the device against the Yoto Device Api and obtain a deviceId. Requires that the connect command has already been run and established a wifi connection. Returns PROVISION PASS or PROVISION FAIL"
```

### Command Handlers

```
_command_cardplay()
_command_cardupdate()
_command_download()
_command_refreshconfig()
_command_setvolume()
```

### Command Errors

```
"E (%lu) %s: _command_cardplay() : uri not found"
"E (%lu) %s: _command_cardupdate() : cardid not found"
"E (%lu) %s: _command_setvolume() : without volume label"
"E (%lu) %s: Command invoked without handlers"
"E (%lu) %s: Invalid command handler lookup"
"E (%lu) %s: Error executing command handler"
```

### Console/CLI

```
"Type 'help' to get the list of commands."
"Print the list of registered commands"
"Starting MQTT + popcode registration"
```

### Factory Test Commands

```
https://prodtest
https://inspectiontest
https://alarmtest
https://display-white
https://leds
https://sc-fault
https://sdlist-all
```

---

## 18. Audio Codecs

### MP3

```
MP3 decoder
mp3_codec_get
mp3_fill_buffer
mp3_parse_header
mp3_parse_header_error
```

### AAC/M4A

```
AAC decoder
aac_codec_get
aac_fill_buffer
aac_parse_header
M4A decoder
m4a_parse_audioinfo
mp4a parser
```

### Opus

```
OPUS decoder
opus_codec_get
```

### WAV

```
WAV decoder
wav_codec_get
```

### Ogg

```
OGG decoder
```

### Resampler

```
FIR_RESAMPLE
PITCH_ESP32_ASM
```

---

## 19. File System Paths

### System Sounds

```
/system/sounds/welcome
/system/sounds/setup_complete_no_voice
/system/sounds/setup_fail
/system/sounds/setup_next
/system/sounds/test_no_sound
/system/sounds/low_battery
/system/sounds/battery_fault_beep
/system/sounds/connected_to_power
/system/sounds/disconnected_from_power_low
/system/sounds/disconnected_from_power_2_of_3
/system/sounds/disconnected_from_power_3_of_3
```

### Icons

```
/system/icons/leftwink
/system/icons/rightwink
/system/icon_preview
```

### Temporary Files

```
/system/temp_media_url
/system/temp_resolve
/system/temp_bg_element
/system/redir_res
/system/ver_resp
```

### Card Storage Pattern

```
/sdcard/{cardId}/
/sdcard/{cardId}/card.json
/sdcard/{cardId}/tracks/{trackKey}.mp3
/sdcard/{cardId}_status
```

---

## 20. Hidden / Debug Features

### Production Test Mode

```
"Scans once for a card. Displays NFC PASS if card detected, else NFC FAIL"
"Test NFC functionality by checking for presence of a card. Also allows writing to a card."
"Optionally format, then test SD card is set up correctly and has enough free space: reads card info then writes and reads some file data from it. Returns [name,type,speed,size,free] plus SD PASS or SD FAIL"
```

### Factory Reset / Recondition

```
"Revert player back to factory state (remove Wi-Fi creds, clear SD card, set active partition to factory, etc)"
https://recondition
https://reset
https://reset-no-factory
https://EraseSDCard
https://EraseSDCardNoMsg
https://FormatSDCard
```

### Memfault Telemetry

```
APP_MFLT_ENABLE
memfault_reboot_tracking_collect_reset_info
memfault_platform_http_client_post_data
```

### Radio Stream

```
https://listen-funkids.sharp-stream.com/funkids.aac?device=yoto
```

### OTA Updates

```
https://ota
https://ota-silent
DONE_BOOT_OTA
OTA_TRIGGER
OTA_VAPI_START
OTA_VAPI_END
"D (%lu) %s: Cannot OTA because card is present."
```

### Smart Config Fault

```
https://sc-fault
```

### Battery Debug

```
https://batt-prof-read
```

### SD Card Inspection

```
https://sdlist-all
```

### SoftAP Files

```
softap/system/b32
softap/system/b8
softap/system/dma
softap/system/inter
```

### Console / REPL

```
"Type 'help' to get the list of commands."
"Print the list of registered commands"
"Starting MQTT + popcode registration"
"Provision the device against the Yoto Device Api and obtain a deviceId."
"Run a battery command"
"Apply r,g,b values to one or more rows/columns of the display. Returns DISPLAY PASS"
```

### Crash Handler

```
"abort() was called at PC 0x%08x"
"Add \"coredump\" to your partition.csv file"
```

---

## Appendix A: Complete String Statistics

| Category | Count |
|----------|-------|
| Total unique strings | 25,971 |
| Potential function names | 4,026 |
| Constants / macros | 999 |
| URLs / endpoints | 67 |
| Format strings | 4,051 |
| ESP log messages | 3,421 |
| MQTT topics / commands | 165 |
| File paths | 45 |

---

*Last updated: 2026-06-06*
