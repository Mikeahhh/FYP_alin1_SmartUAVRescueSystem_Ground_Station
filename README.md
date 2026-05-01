<div align="center">

# FYP_alin1_SmartUAVRescueSystem_Ground_Station

**Project Alin-1 / Windows Ground Station for Air-Ground Collaborative Rescue**

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PyInstaller](https://img.shields.io/badge/PyInstaller-frozen%20.exe-2A6DB2)](https://pyinstaller.org/)
[![MQTT](https://img.shields.io/badge/MQTT-paho--mqtt-660066?logo=mqtt&logoColor=white)](https://www.eclipse.org/paho/)
[![Firebase](https://img.shields.io/badge/Firebase-Admin%20SDK-FFA000?logo=firebase&logoColor=white)](https://firebase.google.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows)]()

The operator console of the Project Alin-1 rescue-drone system. A bilingual (繁體中文 / English) Windows desktop application built on `customtkinter` and `tkintermapview`, which pulls live missions from Firebase, lets a human operator triage them on a map, and dispatches multi-waypoint flight plans to the drone over MQTT.

<sub>HKMU COMP S456 Final Year Project. Companion to <a href="../alin1-mobile">alin1-mobile</a> and <a href="../FYP_alin1_SmartUAVRescueSystem_Drone">FYP_alin1_SmartUAVRescueSystem_Drone</a>.</sub>

</div>

<p align="center">
  <img src="docs/screenshots/main_window.png" alt="Ground station main window showing the mission list, the Hong Kong map with waypoint polylines, and the live MQTT, Firebase and SOS panels" width="820"/>
</p>

---

## Table of Contents

1. [Overview](#1-overview)
2. [System Topology](#2-system-topology)
3. [Application Architecture](#3-application-architecture)
4. [User Interface](#4-user-interface)
5. [Mission Types](#5-mission-types)
6. [SOS Search-Pattern Generator](#6-sos-search-pattern-generator)
7. [MQTT Protocol](#7-mqtt-protocol)
8. [Firebase Schema](#8-firebase-schema)
9. [Authentication](#9-authentication)
10. [Project Layout](#10-project-layout)
11. [Run From Source](#11-run-from-source)
12. [Run the Frozen Executable](#12-run-the-frozen-executable)
13. [Re-package the Executable](#13-re-package-the-executable)
14. [Configuration](#14-configuration)
15. [Version History](#15-version-history)
16. [Security Notes](#16-security-notes)
17. [Credits](#17-credits)
18. [Licence](#18-licence)

---

## 1. Overview

The ground station is the only component in the Alin-1 system that talks to both Firebase and the drone. It exists because the project's access-control mandate forbids the mobile application from commanding an aircraft directly. A human operator must always be in the loop.

In a single console an operator can:

- See every active rescue request, booked event and quick-start session in real time, read from Firebase Realtime Database.
- Click a mission card to plot its waypoints on the map.
- Dispatch a multi-waypoint flight plan to the drone over MQTT, with optional return-to-launch and per-mission altitude / hover overrides.
- For an SOS request with a single coordinate (last-known victim position), generate either an expanding-square spiral or a lawn-mower grid search pattern around that point and dispatch it as one mission.
- Watch the drone's mission state stream back live: `ONLINE`, `NAVIGATING`, `HOVERING`, `ARRIVED`, `LANDING`.
- Abort a mission instantly with a queue-clearing MQTT message.

## 2. System Topology

<p align="center">
  <img src="docs/diagrams/01-system-topology.png" alt="System topology" width="780"/>
  <br/>
  <sub>Five-tier deployment of the Alin-1 system. The ground station (this repository) is the only component permitted to talk to both Firebase and the MQTT broker.</sub>
</p>

Per the supervision-meeting decision of 27 March 2026, all global trajectory generation lives on the ground station. The drone's onboard stack is restricted to local replanning (EGO-Planner) and obstacle avoidance, never to deciding *where* to go.

## 3. Application Architecture

<p align="center">
  <img src="docs/diagrams/02-app-architecture.png" alt="Application architecture" width="780"/>
  <br/>
  <sub>Internal structure of <code>ground_station.py</code>: a single-file customtkinter program with three windows (Login, Main, Admin) and an I/O layer that fans out to Firebase, MQTT and the SOS pattern generator.</sub>
</p>

`paho-mqtt` runs on its own background thread and would crash Tkinter if it touched widgets directly. The `_schedule_ui()` helper marshals every callback back onto the main loop via `root.after(0, ...)`. This was the V5-blocking bug in earlier versions and is now centralised so it cannot regress.

## 4. User Interface

<p align="center">
  <img src="docs/diagrams/03-ui-states.png" alt="User-interface state machine" width="780"/>
  <br/>
  <sub>Top-level UI state machine. The user role at login determines whether the operator sees the main mission window or the admin user-management panel.</sub>
</p>

The main window has three vertical panels:

| Panel | Width | Contents |
| --- | --- | --- |
| Left | 380 px | Scrollable mission cards, grouped per user, sub-grouped by mission type. Each card has a coloured status dot and a red Dispatch Drone button. |
| Centre | flex | Live `tkintermapview` map. Clicking a card drops markers and draws a polyline through its waypoints. |
| Right | 350 px | Top-right toolbar (language toggle, logout) above four stacked panels: MQTT, Drone Mission Status, Database (Firebase), SOS Search Pattern. |

A single button toggles the entire UI between English and 繁體中文, including labels, status text, button captions, the SOS panel and live status messages. All translatable strings live in the `LANGUAGES` dictionary at the top of `ground_station.py`.

## 5. Mission Types

The ground station recognises three mission shapes in Firebase RTDB and renders them differently:

<p align="center">
  <img src="docs/diagrams/04-mission-types.png" alt="Mission-type routing" width="780"/>
  <br/>
  <sub>All three Firebase mission shapes converge on the same <code>dispatch_mission()</code> entry point and the same MQTT topic.</sub>
</p>

| Source | UI status | Default RTL | Default search pattern |
| --- | --- | --- | --- |
| `QuickStartSessions` | green dot if `COMPLETED`, otherwise grey | yes | none, fly the recorded waypoints |
| `booked_events` | yellow dot | yes | none, fly the booked waypoints |
| `rescue_requests` | yellow / green / red, by `status` | yes | 200 m expanding-square spiral, generated automatically |

## 6. SOS Search-Pattern Generator

When a rescue request arrives with only a single victim coordinate, the ground station auto-generates a search pattern around that point. Implementation: [`sos_pattern.py`](sos_pattern.py).

### 6.1 Expanding-square spiral

A boustrophedon path that spirals outward from the centre. Leg length grows by `spacing_m` every two turns. Best for fastest coverage, since the drone always moves outward from the centre and the most likely victim location is searched first.

Default parameters: `radius_m = 200`, `spacing_m = 30`, giving roughly 49 waypoints.

### 6.2 Lawn-mower grid

Parallel north-south sweeps over a square bounding box, alternating direction. Best for exhaustive coverage of a known search area.

Default parameters: `width_m = 400`, `spacing_m = 40`, giving roughly 22 waypoints.

Both functions return an ordered list of `{latitude, longitude}` dictionaries, which the ground station wraps in the standard `multi_waypoint` MQTT payload before publication.

## 7. MQTT Protocol

Broker: `mosquitto` running on the drone's onboard NUC, default `192.168.31.146:1883`. Override the IP at the top of `ground_station.py` if the NUC moves.

| Direction | Topic | QoS | Purpose |
| --- | --- | --- | --- |
| GS to Drone | `alin1/mission/target_gps` | 1 | single-point dispatch (legacy V1 / V2) |
| GS to Drone | `alin1/mission/multi_waypoint` | 1 | multi-waypoint mission (V3+, the live protocol) |
| GS to Drone | `alin1/mission/abort` | 1 | emergency stop, queue clear |
| Drone to GS | `alin1/mission/status` | 1 | live mission state |

### 7.1 Multi-waypoint payload

```json
{
  "mission_id": "userA/event456",
  "mission_type": "event",
  "waypoints": [
    {"latitude": 22.319300, "longitude": 114.169400},
    {"latitude": 22.319400, "longitude": 114.169500}
  ],
  "return_to_launch": true,
  "altitude": 5.0,
  "hover_seconds": 5.0
}
```

`mission_type` is one of `rescue`, `event`, `session`, `sos-spiral` or `sos-grid`. The drone uses it only for logging; the dispatch logic is identical across all five.

### 7.2 Drone status messages

```json
{ "status": "NAVIGATING", "message": "WP 3 / 8" }
```

`status` is one of `ONLINE`, `NAVIGATING`, `HOVERING`, `ARRIVED`, `LANDING`, `ABORTED`, `REJECTED`, `OFFLINE`. The ground station colour-codes the right-panel display: lime for transit, spring-green for arrived, red for rejected, orange for offline.

## 8. Firebase Schema

<p align="center">
  <img src="docs/diagrams/05-firebase-schema.png" alt="Firebase data model" width="780"/>
  <br/>
  <sub>Realtime-Database entity-relationship diagram. The ground station reads the entire <code>users/*</code> subtree and writes only the rescue-request <code>status</code> field on accept.</sub>
</p>

The ground station only reads the `users/*` subtree and writes the rescue-request `status` field when accepting a mission. Everything else is one-way: the mobile application is the sole writer of new mission records.

## 9. Authentication

The login window queries `ground_station/{user|admin}/{username}` on Firebase RTDB and compares the stored `password` field. There is no hashing; credentials are protected only by Firebase security rules. The admin panel can add or delete `ground_station/user/*` accounts at runtime; admin accounts are seeded manually.

> Bypass for screenshot tooling: set the environment variable `GS_BYPASS_LOGIN=1` and the application jumps straight to the main window.

## 10. Project Layout

```
FYP_alin1_SmartUAVRescueSystem_Ground_Station/
├── README.md                     # this file
├── LICENSE                       # MIT
├── .gitignore
├── ground_station.py             # main entry point, ~1.3k lines
├── sos_pattern.py                # spiral and grid waypoint generator
├── ground_station_V5.spec        # PyInstaller recipe
├── ground_station_V5.exe         # packaged single-file executable, ~44 MB
├── icon.ico                      # window and executable icon
├── requirements.txt              # pip dependencies for source-mode runs
├── serviceAccountKey.json        # Firebase Admin SDK credentials (see §16)
└── docs/
    ├── diagrams/                 # rendered figures (PNG) and Mermaid sources (.mmd)
    │   ├── 01-system-topology.png / .mmd
    │   ├── 02-app-architecture.png / .mmd
    │   ├── 03-ui-states.png / .mmd
    │   ├── 04-mission-types.png / .mmd
    │   └── 05-firebase-schema.png / .mmd
    └── screenshots/
        └── main_window.png
```

## 11. Run From Source

```powershell
# 1. Clone
git clone https://github.com/Mikeahhh/FYP_alin1_SmartUAVRescueSystem_Ground_Station.git
cd FYP_alin1_SmartUAVRescueSystem_Ground_Station

# 2. Create a virtual environment (recommended)
python -m venv .venv
.venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run
python ground_station.py
```

`requirements.txt` is intentionally minimal: `customtkinter`, `tkintermapview`, `firebase-admin`, `paho-mqtt`. PyInstaller pulls everything else transitively when re-packaging.

## 12. Run the Frozen Executable

```
Double-click ground_station_V5.exe
```

A 44 MB single-file binary. The first launch takes 5 to 10 seconds while PyInstaller unpacks its bootloader cache to `%TEMP%`. The Firebase service-account key, the `customtkinter` and `tkintermapview` data folders, and `sos_pattern.py` are all bundled inside.

No Python installation is required.

## 13. Re-package the Executable

```powershell
pip install pyinstaller
pyinstaller ground_station_V5.spec --noconfirm --clean
# artefact: dist\ground_station_V5.exe
```

To bump the version, copy the spec file:

```powershell
copy ground_station_V5.spec ground_station_V6.spec
# Edit ground_station_V6.spec and change name='ground_station_V5' to 'ground_station_V6'
pyinstaller ground_station_V6.spec --noconfirm --clean
```

The spec hard-codes the path to the developer's `customtkinter` and `tkintermapview` site-packages. Edit the `datas=[...]` entries before re-packaging on a different machine.

## 14. Configuration

All tunables live at the top of `ground_station.py`:

| Constant | Default | Purpose |
| --- | --- | --- |
| `MQTT_BROKER` | `192.168.31.146` | Mosquitto IP on the NUC |
| `MQTT_PORT` | `1883` | Mosquitto port |
| `MQTT_TOPIC_MULTI` | `alin1/mission/multi_waypoint` | outgoing mission topic |
| `MQTT_TOPIC_STATUS` | `alin1/mission/status` | incoming drone status |
| `MQTT_TOPIC_ABORT` | `alin1/mission/abort` | emergency stop |
| `DEFAULT_FLIGHT_ALTITUDE` | `5.0` m | per-mission override sent in payload |
| `DEFAULT_HOVER_SECONDS` | `5.0` s | per-waypoint hover time |
| Firebase URL | `https://rescue-drone-fyp-e0c23-default-rtdb.firebaseio.com/` | RTDB endpoint |

## 15. Version History

| Version | Date | Notable changes |
| --- | --- | --- |
| V1 | 2026-04-11 | Initial release: single-point dispatch and basic MQTT |
| V2 | 2026-04-12 | PyInstaller packaging fixes |
| V3 | 2026-04-12 | Multi-waypoint dispatch with RTL and auto-LAND |
| V4 | 2026-04-15 | SOS search-pattern algorithm (spiral and grid) |
| V5 | 2026-04-16 | SOS panel internationalisation; full English / 繁體中文 coverage |

## 16. Security Notes

`serviceAccountKey.json` (Firebase Admin SDK private key) is committed to this repository so that the project supervisor and external markers can run the demonstration without provisioning their own Firebase project. This is a deliberate trade-off for academic submission and is not best practice for any real deployment.

If this code is forked for production use:

1. Remove `serviceAccountKey.json`, add it to `.gitignore`, and load the key from an environment variable instead.
2. Rotate the leaked key in the [Firebase Console / Service Accounts](https://console.firebase.google.com/) page.
3. Hash the `ground_station/{user|admin}` passwords (currently stored in plaintext in RTDB).
4. Move the MQTT broker behind TLS or authentication; the current setup is plaintext on a private LAN.

## 17. Credits

- Author: Wang Mingyang ([Mikeahhh](https://github.com/Mikeahhh))
- Supervisor: Dr. Liu Yalin (Alin), HKMU School of Science and Technology
- Course: COMP S456 Final Year Project
- Open-source dependencies: `customtkinter` (TomSchimansky), `tkintermapview` (TomSchimansky), `firebase-admin` (Google), `paho-mqtt` (Eclipse Foundation), `pyinstaller`. All upstream licences preserved.

## 18. Licence

[MIT](./LICENSE). Third-party Python packages retain their own licences (see `requirements.txt`).
