import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import firebase_admin
from firebase_admin import credentials, db
from tkintermapview import TkinterMapView
import json
import time
import paho.mqtt.client as paho_mqtt
from datetime import datetime
import sys
import os

# SOS rescue search-pattern generator (per Yalin 3/27 architecture decision:
# Ground Station owns global trajectory generation; UAV restricted to local stack).
try:
    from sos_pattern import generate_spiral, generate_grid
    _SOS_PATTERN_OK = True
except Exception as _sos_imp_err:
    _SOS_PATTERN_OK = False
    print(f"[WARN] sos_pattern import failed: {_sos_imp_err}")

# paho-mqtt 2.x 兼容
try:
    from paho.mqtt.client import CallbackAPIVersion
    _PAHO_V2 = True
except ImportError:
    _PAHO_V2 = False

# ====================== 資源路徑輔助函數 (打包成exe後必需) ======================
def get_resource_path(relative_path):
    """取得正確的檔案路徑（支援直接執行 python 與打包成exe）"""
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        # 正在執行 .exe 的情況
        base_path = sys._MEIPASS
    else:
        # 直接執行 python 的情況
        base_path = os.path.abspath(".")
    
    return os.path.join(base_path, relative_path)


# ====================== MQTT 配置 ======================
MQTT_BROKER = "192.168.31.146"
MQTT_PORT = 1883
MQTT_TOPIC_TARGET = "alin1/mission/target_gps"            # legacy single-point
MQTT_TOPIC_MULTI  = "alin1/mission/multi_waypoint"        # new multi-waypoint protocol
MQTT_TOPIC_STATUS = "alin1/mission/status"
MQTT_TOPIC_ABORT  = "alin1/mission/abort"

# Default flight params (drone-side mqtt_bridge has its own defaults from yaml,
# these are just sent in the payload to override per-mission if user wants)
DEFAULT_FLIGHT_ALTITUDE = 5.0
DEFAULT_HOVER_SECONDS   = 5.0

# ====================== 語言字典 ======================
LANGUAGES = {
    "zh": {
        "title": "救援無人機地面站 - v0.2",
        "left_title": "使用者與任務",
        "drone_title": "無人機任務狀態",
        "drone_text": "等待任務...",
        "mqtt_title": "MQTT 連線狀態",
        "mqtt_text": "未連線",
        "mqtt_connect_btn": "連接 MQTT",
        "mqtt_disconnect_btn": "斷開 MQTT",
        "fb_title": "資料庫連線狀態",
        "fb_connected": "已連線",
        "reload_btn": "重新載入資料",
        "lang_btn": "切換英文",
        "logout_btn": "登出",
        "sessions_title": "QuickStartSessions",
        "events_title": "Booked Events",
        "rescue_requests_title": "救援請求",
        "no_data": "暫無資料，或載入失敗",
        "login_title": "登入",
        "identity": "身份",
        "user": "使用者",
        "admin": "管理員",
        "username": "使用者名稱",
        "password": "密碼",
        "login_btn": "登入",
        "login_error": "帳號或密碼錯誤",
        "add_user": "新增使用者",
        "delete_user": "刪除使用者",
        "user_list": "使用者列表",
        "new_username": "新使用者名稱",
        "new_password": "新密碼",
        "confirm_delete": "確定要刪除使用者 {} 嗎？",
        "admin_panel_title": "管理員面板 - Ground Station 使用者",
        "manage_users": "管理 Ground Station 使用者",
        "start_date": "開始日期",
        "start_time": "開始時間",
        "end_date": "結束日期",
        "end_time": "結束時間",
        "status": "狀態",
        "event_title": "活動名稱",
        "event_date": "活動日期",
        "dispatch_btn": "派遣無人機",
        "dispatch_confirm": "確定派遣無人機到此位置？\nLat: {}\nLon: {}",
        "dispatch_success": "任務已派遣！\n目標: ({}, {})",
        "mqtt_not_connected": "MQTT 未連線，無法派遣無人機",
        "sos_title": "SOS 救援搜索模式",
        "sos_subtitle": "最後已知位置 + 半徑 → 自動生成搜索航點",
        "sos_lat_label": "緯度:",
        "sos_lon_label": "經度:",
        "sos_radius_label": "半徑 (米):",
        "sos_status_idle": "模式: 待命",
        "sos_status_fmt": "模式: {} ({} 個航點)",
        "sos_spiral_btn": "螺旋派遣無人機",
        "sos_grid_btn": "網格派遣無人機",
        "sos_module_err": "sos_pattern 模組未載入",
        "sos_invalid_input": "緯度、經度或半徑格式錯誤",
        "sos_generation_err": "搜索路徑生成失敗",
    },
    "en": {
        "title": "Rescue Drone Ground Station - v0.2",
        "left_title": "Users & Missions",
        "drone_title": "Drone Mission Status",
        "drone_text": "Awaiting mission...",
        "mqtt_title": "MQTT Connection",
        "mqtt_text": "Disconnected",
        "mqtt_connect_btn": "Connect MQTT",
        "mqtt_disconnect_btn": "Disconnect MQTT",
        "fb_title": "Database Connection Status",
        "fb_connected": "Connected",
        "reload_btn": "Reload Data",
        "lang_btn": "Switch to Chinese",
        "logout_btn": "Logout",
        "sessions_title": "QuickStart Sessions",
        "events_title": "Booked Events",
        "rescue_requests_title": "Rescue Requests",
        "no_data": "No data available or load failed",
        "login_title": "Login",
        "identity": "Identity",
        "user": "User",
        "admin": "Admin",
        "username": "Username",
        "password": "Password",
        "login_btn": "Login",
        "login_error": "Incorrect username or password",
        "add_user": "Add User",
        "delete_user": "Delete User",
        "user_list": "User List",
        "new_username": "New Username",
        "new_password": "New Password",
        "confirm_delete": "Confirm delete user {}?",
        "admin_panel_title": "Admin Panel - Ground Station Users",
        "manage_users": "Manage Ground Station Users",
        "start_date": "Start Date",
        "start_time": "Start Time",
        "end_date": "End Date",
        "end_time": "End Time",
        "status": "Status",
        "event_title": "Event Title",
        "event_date": "Event Date",
        "dispatch_btn": "Dispatch Drone",
        "dispatch_confirm": "Dispatch drone to this location?\nLat: {}\nLon: {}",
        "dispatch_success": "Mission dispatched!\nTarget: ({}, {})",
        "mqtt_not_connected": "MQTT not connected, cannot dispatch",
        "sos_title": "SOS Rescue Pattern",
        "sos_subtitle": "Last-known coord + radius -> auto search route",
        "sos_lat_label": "Lat:",
        "sos_lon_label": "Lon:",
        "sos_radius_label": "Radius (m):",
        "sos_status_idle": "Pattern: idle",
        "sos_status_fmt": "Pattern: {} ({} WPs)",
        "sos_spiral_btn": "Spiral Dispatch Drone",
        "sos_grid_btn": "Grid Dispatch Drone",
        "sos_module_err": "sos_pattern module not loaded",
        "sos_invalid_input": "Invalid lat/lon/radius",
        "sos_generation_err": "Pattern generation failed",
    }
}

current_lang = "zh"

# ====================== Firebase 初始化 ======================
try:
    # 使用 get_resource_path 解決打包後找不到 json 的問題
    json_path = get_resource_path("serviceAccountKey.json")
    
    cred = credentials.Certificate(json_path)
    firebase_admin.initialize_app(cred, {
        'databaseURL': 'https://rescue-drone-fyp-e0c23-default-rtdb.firebaseio.com/'
    })
    rt_db = db.reference('/')
    print("Firebase 初始化成功")
except Exception as e:
    messagebox.showerror("錯誤", f"Firebase 初始化失敗：\n{e}")
    exit(1)

# ====================== 全域變數 ======================
root = None
left_title = None
scroll_frame = None
map_widget = None
drone_status_label = None
fb_status_label = None
reload_button = None
lang_button = None
drone_title_label = None
fb_title_label = None
logout_btn = None

# SOS panel widgets (for language toggle)
sos_title_label = None
sos_subtitle_label = None
sos_lat_label_widget = None
sos_lon_label_widget = None
sos_radius_label_widget = None
sos_status_label = None
sos_spiral_btn_widget = None
sos_grid_btn_widget = None
sos_current_pattern = None   # None when idle; otherwise (pattern_kind, wp_count) for re-rendering status on lang toggle

# MQTT
mqtt_client = None
mqtt_connected = False
mqtt_status_label = None
mqtt_title_label = None
mqtt_connect_btn_widget = None

# ====================== 安全 configure 輔助函式 ======================
def safe_configure(widget, **kwargs):
    """安全地更新 widget，防止 widget 已 destroy 時出錯"""
    if widget is None:
        return
    try:
        if widget.winfo_exists():
            widget.configure(**kwargs)
    except Exception:
        pass  # widget 已毀，忽略錯誤

# ====================== 登出函式 ======================
def logout(current_window):
    disconnect_mqtt()
    if current_window and current_window.winfo_exists():
        current_window.destroy()
    show_login_page()

# ====================== 語言切換函式 ======================
def toggle_language():
    global current_lang
    current_lang = "en" if current_lang == "zh" else "zh"

def update_language():
    lang = LANGUAGES[current_lang]
    if root is not None and root.winfo_exists():
        root.title(lang["title"])
        safe_configure(left_title, text=lang["left_title"])
        safe_configure(drone_title_label, text=lang["drone_title"])
        safe_configure(mqtt_title_label, text=lang["mqtt_title"])
        safe_configure(fb_title_label, text=lang["fb_title"])
        safe_configure(reload_button, text=lang["reload_btn"])
        safe_configure(lang_button, text=lang["lang_btn"])
        safe_configure(logout_btn, text=lang["logout_btn"])

        if mqtt_connect_btn_widget:
            btn_text = lang["mqtt_disconnect_btn"] if mqtt_connected else lang["mqtt_connect_btn"]
            safe_configure(mqtt_connect_btn_widget, text=btn_text)

        # SOS panel
        safe_configure(sos_title_label, text=lang["sos_title"])
        safe_configure(sos_subtitle_label, text=lang["sos_subtitle"])
        safe_configure(sos_lat_label_widget, text=lang["sos_lat_label"])
        safe_configure(sos_lon_label_widget, text=lang["sos_lon_label"])
        safe_configure(sos_radius_label_widget, text=lang["sos_radius_label"])
        safe_configure(sos_spiral_btn_widget, text=lang["sos_spiral_btn"])
        safe_configure(sos_grid_btn_widget, text=lang["sos_grid_btn"])
        # Dynamic status: re-render in current language
        if sos_current_pattern is None:
            safe_configure(sos_status_label, text=lang["sos_status_idle"])
        else:
            kind, count = sos_current_pattern
            safe_configure(
                sos_status_label,
                text=lang["sos_status_fmt"].format(kind, count),
            )

# ====================== MQTT 功能 ======================
def connect_mqtt():
    global mqtt_client, mqtt_connected

    if mqtt_connected:
        disconnect_mqtt()
        return

    if _PAHO_V2:
        mqtt_client = paho_mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION1,
            client_id="ground_station_" + str(int(time.time()))
        )
    else:
        mqtt_client = paho_mqtt.Client(client_id="ground_station_" + str(int(time.time())))

    mqtt_client.on_connect = _on_mqtt_connect
    mqtt_client.on_disconnect = _on_mqtt_disconnect
    mqtt_client.on_message = _on_mqtt_message

    try:
        print(f"Connecting to MQTT broker: {MQTT_BROKER}:{MQTT_PORT}")
        mqtt_client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
        mqtt_client.loop_start()
    except Exception as e:
        messagebox.showerror("MQTT Error", f"Cannot connect:\n{e}")
        safe_configure(mqtt_status_label, text="Connection Failed", text_color="red")

def disconnect_mqtt():
    global mqtt_client, mqtt_connected

    if mqtt_client:
        try:
            mqtt_client.loop_stop()
            mqtt_client.disconnect()
        except Exception:
            pass
        mqtt_client = None

    mqtt_connected = False

    safe_configure(mqtt_status_label,
                   text=LANGUAGES[current_lang]["mqtt_text"],
                   text_color="orange")

    safe_configure(mqtt_connect_btn_widget,
                   text=LANGUAGES[current_lang]["mqtt_connect_btn"])

def _schedule_ui(func):
    """Schedule a UI update on the main Tkinter thread (MQTT callbacks run on a background thread)"""
    if root and root.winfo_exists():
        root.after(0, func)

def _on_mqtt_connect(client, userdata, flags, rc):
    global mqtt_connected
    if rc == 0:
        mqtt_connected = True
        client.subscribe(MQTT_TOPIC_STATUS, qos=1)
        print("MQTT connected, subscribed to drone status")

        _schedule_ui(lambda: safe_configure(mqtt_status_label,
                       text="已連線" if current_lang == "zh" else "Connected",
                       text_color="spring green"))

        _schedule_ui(lambda: safe_configure(mqtt_connect_btn_widget,
                       text=LANGUAGES[current_lang]["mqtt_disconnect_btn"]))
    else:
        print(f"MQTT connect failed, rc={rc}")
        _schedule_ui(lambda: safe_configure(mqtt_status_label,
                       text=f"Failed (rc={rc})", text_color="red"))

def _on_mqtt_disconnect(client, userdata, rc):
    global mqtt_connected
    mqtt_connected = False
    print(f"MQTT disconnected (rc={rc})")

    _schedule_ui(lambda: safe_configure(mqtt_status_label,
                   text="已斷線" if current_lang == "zh" else "Disconnected",
                   text_color="orange"))

    _schedule_ui(lambda: safe_configure(mqtt_connect_btn_widget,
                   text=LANGUAGES[current_lang]["mqtt_connect_btn"]))

def _on_mqtt_message(client, userdata, msg):
    if msg.topic == MQTT_TOPIC_STATUS:
        try:
            data = json.loads(msg.payload.decode())
            status = data.get("status", "UNKNOWN")
            message = data.get("message", "")
            display = status
            if message:
                display += f"\n{message}"

            if drone_status_label:
                if status in ("ONLINE", "NAVIGATING"):
                    color = "lime"
                elif status == "ARRIVED":
                    color = "spring green"
                elif status == "OFFLINE":
                    color = "orange"
                elif status == "REJECTED":
                    color = "red"
                else:
                    color = "white"

                _schedule_ui(lambda d=display, c=color: safe_configure(drone_status_label, text=d, text_color=c))
        except Exception as e:
            print(f"MQTT message parse error: {e}")

# ====================== 派遣無人機（多航點）======================
def dispatch_mission(waypoints, user_id, mission_id, mission_type="event", return_to_launch=True):
    """Send a multi-waypoint mission to the drone via MQTT.

    `waypoints` is a list of (lat, lon) tuples (>= 1 element). For rescue requests
    it will typically be a single-element list.
    """
    lang = LANGUAGES[current_lang]

    if not mqtt_connected or mqtt_client is None:
        messagebox.showerror("Error", lang["mqtt_not_connected"])
        return

    if not waypoints:
        messagebox.showerror("Error", "No valid waypoints to dispatch")
        return

    n = len(waypoints)
    first = waypoints[0]
    last = waypoints[-1]
    if n == 1:
        confirm_msg = lang["dispatch_confirm"].format(f"{first[0]:.6f}", f"{first[1]:.6f}")
    else:
        confirm_msg = (
            f"Dispatch {n} waypoints?\n"
            f"First: {first[0]:.6f}, {first[1]:.6f}\n"
            f"Last:  {last[0]:.6f}, {last[1]:.6f}\n"
            f"Return to launch: {return_to_launch}"
        )

    if not messagebox.askyesno("Confirm Dispatch", confirm_msg):
        return

    payload = json.dumps({
        "mission_id": f"{user_id}/{mission_id}",
        "mission_type": mission_type,
        "waypoints": [{"latitude": float(la), "longitude": float(lo)} for la, lo in waypoints],
        "return_to_launch": bool(return_to_launch),
        "altitude": DEFAULT_FLIGHT_ALTITUDE,
        "hover_seconds": DEFAULT_HOVER_SECONDS,
    })
    mqtt_client.publish(MQTT_TOPIC_MULTI, payload, qos=1)
    print(f"Dispatched [{mission_type}]: {n} waypoints, mission={user_id}/{mission_id}, RTL={return_to_launch}")

    if mission_type == "rescue":
        try:
            rt_db.child(f"users/{user_id}/rescue_requests/{mission_id}/status").set("ACCEPTED")
        except Exception as e:
            print(f"Firebase status update failed: {e}")

    messagebox.showinfo("Success", lang["dispatch_success"].format(f"{first[0]:.6f}", f"{first[1]:.6f}"))
    refresh_data()


def dispatch_drone(lat, lon, user_id, mission_id, mission_type="rescue"):
    """Backward-compat thin wrapper for single-point dispatch."""
    return dispatch_mission(
        waypoints=[(lat, lon)],
        user_id=user_id,
        mission_id=mission_id,
        mission_type=mission_type,
        return_to_launch=(mission_type != "rescue"),
    )


def _add_dispatch_button(card, waypoints, user_id, mission_id, mission_type, return_to_launch=True):
    """為卡片附加一個「派遣無人機」按鈕，永遠顯示，發送整個 waypoints 序列"""
    btn = ctk.CTkButton(
        card,
        text=LANGUAGES[current_lang]["dispatch_btn"],
        command=lambda wps=tuple(waypoints), uid=user_id, mid=mission_id,
                       mt=mission_type, rtl=return_to_launch:
            dispatch_mission(list(wps), uid, mid, mt, rtl),
        fg_color="#E53935",
        hover_color="#C62828",
        height=28,
        font=("Segoe UI", 12, "bold")
    )
    btn.pack(anchor="e", padx=12, pady=(4, 8))


def _dispatch_rescue_spiral(lat, lon, user_id, mission_id, radius_m=200.0, spacing_m=30.0):
    """Auto-generate an expanding-square spiral search pattern around the
    victim's last known coordinate (per Yalin 3/27 GS-as-C2 decision) and
    dispatch as a multi-waypoint rescue mission.
    """
    if not _SOS_PATTERN_OK:
        messagebox.showerror("Error", "sos_pattern module not loaded")
        return
    try:
        wp_dicts = generate_spiral(lat, lon, radius_m=radius_m, spacing_m=spacing_m)
    except Exception as e:
        messagebox.showerror("Error", f"Spiral generation failed: {e}")
        return
    wp_tuples = [(w["latitude"], w["longitude"]) for w in wp_dicts]
    dispatch_mission(
        waypoints=wp_tuples,
        user_id=user_id,
        mission_id=mission_id,
        mission_type="rescue",
        return_to_launch=True,
    )


def _add_rescue_spiral_button(card, lat, lon, user_id, mission_id, radius_m=200.0):
    """Add a spiral-dispatch button to a rescue card (replaces the single-point
    dispatch — per Yalin 3/27 the GS owns trajectory generation)."""
    btn = ctk.CTkButton(
        card,
        text=f"🌀 SOS Spiral Search ({int(radius_m)} m)",
        command=lambda la=lat, lo=lon, uid=user_id, mid=mission_id, r=radius_m:
            _dispatch_rescue_spiral(la, lo, uid, mid, radius_m=r),
        fg_color="#E53935",
        hover_color="#C62828",
        height=32,
        font=("Segoe UI", 12, "bold"),
    )
    btn.pack(anchor="e", padx=12, pady=(4, 8))


def _all_valid_latlons_from_dict(points_dict):
    """從 points dict 中提取所有有效的 (lat, lon)，按 key 排序保證順序"""
    if not isinstance(points_dict, dict):
        return []
    out = []
    for k in sorted(points_dict.keys(), key=lambda x: (str(x))):
        pt = points_dict[k]
        if isinstance(pt, dict) and "latitude" in pt and "longitude" in pt:
            try:
                out.append((float(pt["latitude"]), float(pt["longitude"])))
            except (TypeError, ValueError):
                continue
    return out


def _all_valid_latlons_from_list(points_list):
    """從 waypoints list 中提取所有有效的 (lat, lon)，保持原順序"""
    if not isinstance(points_list, list):
        return []
    out = []
    for pt in points_list:
        if isinstance(pt, dict) and "latitude" in pt and "longitude" in pt:
            try:
                out.append((float(pt["latitude"]), float(pt["longitude"])))
            except (TypeError, ValueError):
                continue
    return out

# ====================== 重新載入資料 ======================
def refresh_data():
    print("開始重新載入資料...")

    for widget in scroll_frame.winfo_children():
        widget.destroy()

    global mission_cards
    mission_cards = []

    users_data = rt_db.child("users").get() or {}
    print(f"取得使用者數量: {len(users_data)}")

    if not users_data:
        empty = ctk.CTkLabel(scroll_frame, text=LANGUAGES[current_lang]["no_data"], text_color="gray")
        empty.pack(pady=100)
        safe_configure(fb_status_label, text="無資料" if current_lang == "zh" else "No data", text_color="yellow")
        root.after(2000, lambda: safe_configure(fb_status_label,
                                                text=LANGUAGES[current_lang]["fb_connected"],
                                                text_color="spring green"))
        return

    for user_id, user_info in sorted(users_data.items()):
        if not isinstance(user_info, dict):
            continue
        print(f"處理使用者: {user_id}")

        user_label = ctk.CTkLabel(scroll_frame, text=f"User: {user_id}", font=("Segoe UI", 15, "bold"))
        user_label.pack(anchor="w", pady=(15, 5))

        # QuickStartSessions
        if "QuickStartSessions" in user_info and isinstance(user_info["QuickStartSessions"], dict):
            session_label = ctk.CTkLabel(scroll_frame, text=LANGUAGES[current_lang]["sessions_title"], font=("Segoe UI", 14))
            session_label.pack(anchor="w", pady=(10, 3))

            for sid, sdata in user_info["QuickStartSessions"].items():
                if not isinstance(sdata, dict):
                    continue
                start_time = sdata.get("startTime", "未知")
                end_time = sdata.get("endTime", "未知")
                status = sdata.get("status", "未知")

                start_date = start_time.split('T')[0] if 'T' in str(start_time) else "未知"
                start_t = start_time.split('T')[1].split('.')[0] if 'T' in str(start_time) else "未知"
                end_date = end_time.split('T')[0] if 'T' in str(end_time) else "未知"
                end_t = end_time.split('T')[1].split('.')[0] if 'T' in str(end_time) else "未知"

                card = create_mission_card(
                    scroll_frame,
                    title=sid,
                    subtitle=f"{LANGUAGES[current_lang]['start_date']}: {start_date}\n"
                             f"{LANGUAGES[current_lang]['start_time']}: {start_t}\n"
                             f"{LANGUAGES[current_lang]['end_date']}: {end_date}\n"
                             f"{LANGUAGES[current_lang]['end_time']}: {end_t}",
                    status="active" if status == "COMPLETED" else "normal",
                    extra_info=f"{LANGUAGES[current_lang]['status']}: {status}"
                )
                card.bind("<Button-1>", lambda e, d=json.dumps(sdata), t="session": on_card_click(d, t))
                mission_cards.append(card)

                latlons = _all_valid_latlons_from_dict(sdata.get("points", {}))
                if latlons:
                    _add_dispatch_button(card, latlons, user_id, sid, "session", return_to_launch=True)

        # booked_events
        if "booked_events" in user_info and isinstance(user_info["booked_events"], dict):
            event_label = ctk.CTkLabel(scroll_frame, text=LANGUAGES[current_lang]["events_title"], font=("Segoe UI", 14))
            event_label.pack(anchor="w", pady=(15, 3))

            for eid, edata in user_info["booked_events"].items():
                if not isinstance(edata, dict):
                    continue
                date = edata.get("date", "未知")
                start_time = edata.get("startTime", "未知")
                end_time = edata.get("endTime", "未知")
                title = edata.get("title", "未知")

                card = create_mission_card(
                    scroll_frame,
                    title=eid,
                    subtitle=f"{LANGUAGES[current_lang]['event_title']}: {title}\n"
                             f"{LANGUAGES[current_lang]['event_date']}: {date}\n"
                             f"{LANGUAGES[current_lang]['start_time']}: {start_time}\n"
                             f"{LANGUAGES[current_lang]['end_time']}: {end_time}",
                    status="warning",
                    extra_info=""
                )
                card.bind("<Button-1>", lambda e, d=json.dumps(edata), t="event": on_card_click(d, t))
                mission_cards.append(card)

                latlons = _all_valid_latlons_from_list(edata.get("waypoints", []))
                if latlons:
                    _add_dispatch_button(card, latlons, user_id, eid, "event", return_to_launch=True)

        # rescue_requests
        if "rescue_requests" in user_info and isinstance(user_info["rescue_requests"], dict):
            rescue_label = ctk.CTkLabel(
                scroll_frame,
                text=LANGUAGES[current_lang]["rescue_requests_title"],
                font=("Segoe UI", 14)
            )
            rescue_label.pack(anchor="w", pady=(15, 3))

            requests = user_info["rescue_requests"]
            sorted_requests = sorted(
                requests.items(),
                key=lambda x: int(x[0]) if str(x[0]).isdigit() else 0,
                reverse=True
            )

            for req_id, req_data in sorted_requests:
                if not isinstance(req_data, dict):
                    continue

                try:
                    ts_ms = int(req_id)
                    dt = datetime.fromtimestamp(ts_ms / 1000)
                    time_display = dt.strftime("%Y-%m-%d %H:%M:%S")
                except (ValueError, OSError):
                    time_display = str(req_id)

                status = req_data.get("status", "UNKNOWN").upper()

                if status == "PENDING":
                    card_status = "warning"
                elif status in ("ACCEPTED", "IN_PROGRESS"):
                    card_status = "active"
                elif status in ("COMPLETED", "SUCCESS"):
                    card_status = "active"
                elif status in ("CANCELLED", "FAILED", "REJECTED"):
                    card_status = "critical"
                else:
                    card_status = "normal"

                card = create_mission_card(
                    scroll_frame,
                    title=time_display,
                    subtitle="",
                    status=card_status,
                    extra_info=f"{LANGUAGES[current_lang]['status']}: {status}"
                )

                card.bind("<Button-1>", lambda e, d=json.dumps(req_data), t="rescue": on_card_click(d, t))
                mission_cards.append(card)

                rlat = req_data.get("latitude")
                rlon = req_data.get("longitude")
                if rlat is not None and rlon is not None:
                    try:
                        rlat_f = float(rlat)
                        rlon_f = float(rlon)
                        # Per Yalin 3/27: GS owns trajectory generation.
                        # Rescue cards now auto-generate a 200 m spiral search
                        # pattern around the victim's last known coordinate.
                        _add_rescue_spiral_button(card, rlat_f, rlon_f, user_id, req_id,
                                                   radius_m=200.0)
                    except (TypeError, ValueError):
                        pass

    safe_configure(fb_status_label, text="已重新載入" if current_lang == "zh" else "Reloaded", text_color="yellow")
    root.after(2000, lambda: safe_configure(fb_status_label,
                                            text=LANGUAGES[current_lang]["fb_connected"],
                                            text_color="spring green"))
    print("資料載入完成")

# ====================== 地圖點擊處理 ======================
last_click_time = 0

def on_card_click(data_str, mission_type):
    global last_click_time
    now = time.time()
    if now - last_click_time < 0.5:
        return
    last_click_time = now

    try:
        data = json.loads(data_str)
    except (json.JSONDecodeError, TypeError):
        return

    coords = []
    markers_to_add = []

    if mission_type == "rescue":
        lat = data.get("latitude")
        lon = data.get("longitude")
        if lat is not None and lon is not None:
            try:
                lat_f = float(lat)
                lon_f = float(lon)
                coords.append((lat_f, lon_f))
                markers_to_add.append((lat_f, lon_f, "Rescue Request"))
            except (TypeError, ValueError):
                pass

    elif mission_type == "session":
        points = data.get("points", {})
        if isinstance(points, dict):
            for k, pt in points.items():
                if isinstance(pt, dict) and "latitude" in pt and "longitude" in pt:
                    try:
                        lat = float(pt["latitude"])
                        lon = float(pt["longitude"])
                        coords.append((lat, lon))
                        markers_to_add.append((lat, lon, k))
                    except (TypeError, ValueError):
                        continue

    elif mission_type == "event":
        points = data.get("waypoints", [])
        if isinstance(points, list):
            for i, pt in enumerate(points):
                if isinstance(pt, dict) and "latitude" in pt and "longitude" in pt:
                    try:
                        lat = float(pt["latitude"])
                        lon = float(pt["longitude"])
                        coords.append((lat, lon))
                        markers_to_add.append((lat, lon, f"WP {i+1}"))
                    except (TypeError, ValueError):
                        continue

    if not coords:
        return

    map_widget.delete_all_marker()
    map_widget.delete_all_path()

    for lat, lon, text in markers_to_add:
        map_widget.set_marker(lat, lon, text=text)

    if len(coords) >= 2:
        map_widget.set_path(coords)

    avg_lat = sum(c[0] for c in coords) / len(coords)
    avg_lon = sum(c[1] for c in coords) / len(coords)
    map_widget.set_position(avg_lat, avg_lon)
    map_widget.set_zoom(17 if len(coords) == 1 else 14)

# ====================== 建立卡片 ======================
def create_mission_card(parent, title, subtitle="", status="normal", extra_info=""):
    card = ctk.CTkFrame(parent, fg_color="#1f2a44", corner_radius=10, border_width=1, border_color="#3a4a6b")
    card.pack(fill="x", pady=6, padx=5, ipady=8)

    title_frame = ctk.CTkFrame(card, fg_color="transparent")
    title_frame.pack(fill="x", padx=12, pady=(8, 4))

    title_label = ctk.CTkLabel(title_frame, text=title, font=("Segoe UI", 15, "bold"))
    title_label.pack(side="left")

    dot_color = "#00ff9d" if status == "active" else \
                "#ffcc00" if status == "warning" else \
                "#ff4444" if status == "critical" else "#888888"

    status_dot = ctk.CTkLabel(title_frame, text="●", text_color=dot_color, font=("Arial", 16))
    status_dot.pack(side="right")

    if subtitle:
        sub_label = ctk.CTkLabel(card, text=subtitle, font=("Segoe UI", 12), text_color="gray")
        sub_label.pack(anchor="w", padx=12, pady=(0, 4))

    if extra_info:
        info_label = ctk.CTkLabel(card, text=extra_info, font=("Segoe UI", 11), text_color="#aaa")
        info_label.pack(anchor="w", padx=12)

    def on_enter(e):
        card.configure(fg_color="#2c3e50")
    def on_leave(e):
        card.configure(fg_color="#1f2a44")
    card.bind("<Enter>", on_enter)
    card.bind("<Leave>", on_leave)

    return card

# ====================== 登入頁面 ======================
def show_login_page():
    login_window = ctk.CTk()
    login_window.title(LANGUAGES[current_lang]["login_title"])
    login_window.geometry("400x450")
    login_window.resizable(False, False)
    login_window.configure(fg_color="#0d1b2a")

    lang_btn = ctk.CTkButton(
        login_window,
        text=LANGUAGES[current_lang]["lang_btn"],
        width=140,
        height=32,
        fg_color="transparent",
        hover_color="#3a3a3a",
        border_width=1,
        border_color="#555555"
    )
    lang_btn.place(relx=1.0, rely=0.0, anchor="ne", x=-20, y=15)

    title_label = ctk.CTkLabel(login_window, text=LANGUAGES[current_lang]["login_title"], font=("Segoe UI", 24, "bold"))
    title_label.pack(pady=50)

    identity_label = ctk.CTkLabel(login_window, text=LANGUAGES[current_lang]["identity"])
    identity_label.pack(pady=5)

    identity_var = ctk.StringVar(value=LANGUAGES[current_lang]["user"])
    identity_menu = ctk.CTkOptionMenu(
        login_window,
        values=[LANGUAGES[current_lang]["user"], LANGUAGES[current_lang]["admin"]],
        variable=identity_var
    )
    identity_menu.pack(pady=5)

    username_entry = ctk.CTkEntry(login_window, placeholder_text=LANGUAGES[current_lang]["username"], width=250)
    username_entry.pack(pady=10)

    password_entry = ctk.CTkEntry(login_window, placeholder_text=LANGUAGES[current_lang]["password"], show="*", width=250)
    password_entry.pack(pady=10)

    login_btn = ctk.CTkButton(
        login_window,
        text=LANGUAGES[current_lang]["login_btn"],
        command=lambda: attempt_login(
            login_window, identity_var, username_entry, password_entry, error_label
        ),
        width=200
    )
    login_btn.pack(pady=20)

    error_label = ctk.CTkLabel(login_window, text="", font=("Segoe UI", 12))
    error_label.pack(pady=10)

    def on_enter_key(event):
        attempt_login(login_window, identity_var, username_entry, password_entry, error_label)

    username_entry.bind("<Return>", on_enter_key)
    password_entry.bind("<Return>", on_enter_key)
    login_btn.bind("<Return>", on_enter_key)

    def switch_lang():
        toggle_language()
        login_window.title(LANGUAGES[current_lang]["login_title"])
        title_label.configure(text=LANGUAGES[current_lang]["login_title"])
        identity_label.configure(text=LANGUAGES[current_lang]["identity"])
        identity_menu.configure(values=[LANGUAGES[current_lang]["user"], LANGUAGES[current_lang]["admin"]])
        identity_menu.set(LANGUAGES[current_lang]["user"])
        username_entry.configure(placeholder_text=LANGUAGES[current_lang]["username"])
        password_entry.configure(placeholder_text=LANGUAGES[current_lang]["password"])
        login_btn.configure(text=LANGUAGES[current_lang]["login_btn"])
        lang_btn.configure(text=LANGUAGES[current_lang]["lang_btn"])

    lang_btn.configure(command=switch_lang)

    login_window.mainloop()

def attempt_login(login_window, identity_var, username_entry, password_entry, error_label):
    identity = identity_var.get()
    username = username_entry.get().strip()
    password = password_entry.get().strip()

    if identity == LANGUAGES[current_lang]["admin"]:
        path = f"ground_station/admin/{username}"
        admin_data = rt_db.child(path).get()
        if admin_data is not None and isinstance(admin_data, dict) and admin_data.get("password") == password:
            login_window.destroy()
            show_admin_panel()
        else:
            error_label.configure(text=LANGUAGES[current_lang]["login_error"], text_color="red")
    else:
        path = f"ground_station/user/{username}"
        user_data = rt_db.child(path).get()
        if user_data is not None and isinstance(user_data, dict) and user_data.get("password") == password:
            login_window.destroy()
            show_main_window()
        else:
            error_label.configure(text=LANGUAGES[current_lang]["login_error"], text_color="red")

# ====================== Admin 管理面板 ======================
def show_admin_panel():
    admin_window = ctk.CTk()
    admin_window.title(LANGUAGES[current_lang]["admin_panel_title"])
    admin_window.geometry("600x600")
    admin_window.configure(fg_color="#0d1b2a")

    tools_frame = ctk.CTkFrame(admin_window, fg_color="transparent")
    tools_frame.place(relx=1.0, rely=0.0, anchor="ne", x=-20, y=15)

    lang_btn = ctk.CTkButton(
        tools_frame,
        text=LANGUAGES[current_lang]["lang_btn"],
        width=140,
        height=32,
        fg_color="transparent",
        hover_color="#3a3a3a",
        border_width=1,
        border_color="#555555"
    )
    lang_btn.pack(anchor="e")

    logout_btn = ctk.CTkButton(
        tools_frame,
        text=LANGUAGES[current_lang]["logout_btn"],
        width=120,
        height=32,
        command=lambda: logout(admin_window),
        fg_color="red",
        hover_color="#c62828"
    )
    logout_btn.pack(anchor="e", pady=5)

    title_label = ctk.CTkLabel(admin_window, text=LANGUAGES[current_lang]["manage_users"], font=("Segoe UI", 20, "bold"))
    title_label.pack(pady=(60, 20))

    user_listbox = tk.Listbox(admin_window, height=15, width=50, font=("Segoe UI", 12))
    user_listbox.pack(pady=10)

    def load_users():
        user_listbox.delete(0, tk.END)
        users = rt_db.child("ground_station/user").get() or {}
        for uid in users.keys():
            user_listbox.insert(tk.END, uid)

    load_users()

    add_frame = ctk.CTkFrame(admin_window)
    add_frame.pack(pady=10)

    new_username_entry = ctk.CTkEntry(add_frame, placeholder_text=LANGUAGES[current_lang]["new_username"])
    new_username_entry.pack(side="left", padx=5)

    new_password_entry = ctk.CTkEntry(add_frame, placeholder_text=LANGUAGES[current_lang]["new_password"], show="*")
    new_password_entry.pack(side="left", padx=5)

    def add_user():
        username = new_username_entry.get().strip()
        password = new_password_entry.get().strip()
        if username and password:
            rt_db.child("ground_station/user").child(username).set({
                "username": username,
                "password": password,
                "role": "user"
            })
            messagebox.showinfo("成功", f"已新增使用者 {username}")
            load_users()
            new_username_entry.delete(0, tk.END)
            new_password_entry.delete(0, tk.END)
        else:
            messagebox.showerror("錯誤", "請輸入完整資訊")

    add_btn = ctk.CTkButton(add_frame, text=LANGUAGES[current_lang]["add_user"], command=add_user)
    add_btn.pack(side="left", padx=5)

    def delete_user():
        selected = user_listbox.curselection()
        if selected:
            username = user_listbox.get(selected[0])
            if messagebox.askyesno("確認", LANGUAGES[current_lang]["confirm_delete"].format(username)):
                rt_db.child("ground_station/user").child(username).delete()
                messagebox.showinfo("成功", f"已刪除 {username}")
                load_users()

    delete_btn = ctk.CTkButton(admin_window, text=LANGUAGES[current_lang]["delete_user"], command=delete_user, fg_color="red")
    delete_btn.pack(pady=20)

    def switch_lang_admin():
        toggle_language()
        admin_window.title(LANGUAGES[current_lang]["admin_panel_title"])
        title_label.configure(text=LANGUAGES[current_lang]["manage_users"])
        new_username_entry.configure(placeholder_text=LANGUAGES[current_lang]["new_username"])
        new_password_entry.configure(placeholder_text=LANGUAGES[current_lang]["new_password"])
        add_btn.configure(text=LANGUAGES[current_lang]["add_user"])
        delete_btn.configure(text=LANGUAGES[current_lang]["delete_user"])
        lang_btn.configure(text=LANGUAGES[current_lang]["lang_btn"])
        logout_btn.configure(text=LANGUAGES[current_lang]["logout_btn"])

    lang_btn.configure(command=switch_lang_admin)

    admin_window.mainloop()

# ====================== 主控制介面 ======================
def show_main_window():
    global root, left_title, scroll_frame, map_widget
    global drone_status_label, fb_status_label, reload_button, lang_button
    global drone_title_label, fb_title_label, logout_btn
    global mqtt_status_label, mqtt_title_label, mqtt_connect_btn_widget

    root = ctk.CTk()
    root.title(LANGUAGES[current_lang]["title"])
    root.geometry("1400x850")
    root.minsize(1200, 700)
    root.configure(fg_color="#0d1b2a")

    # ---- 左側面板: 任務列表 ----
    left_frame = ctk.CTkFrame(root, width=380, corner_radius=0, fg_color="#1b263b")
    left_frame.pack(side="left", fill="y")

    left_title = ctk.CTkLabel(left_frame, text="", font=("Segoe UI", 18, "bold"))
    left_title.pack(pady=(20, 10))

    scroll_frame = ctk.CTkScrollableFrame(left_frame, fg_color="transparent")
    scroll_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    global mission_cards
    mission_cards = []

    # ---- 右側面板: 狀態與控制 (must be packed BEFORE the expand=True center
    # frame, otherwise tkinter pack lets center eat all remaining horizontal
    # space and right_frame collapses to width 0) ----
    right_frame = ctk.CTkFrame(root, width=350, corner_radius=0, fg_color="#1b263b")
    right_frame.pack(side="right", fill="y")
    right_frame.pack_propagate(False)

    # ---- 中央面板: 地圖 ----
    center_frame = ctk.CTkFrame(root, fg_color="#0d1b2a")
    center_frame.pack(side="left", fill="both", expand=True)

    map_widget = TkinterMapView(center_frame, width=800, height=800, corner_radius=0)
    map_widget.pack(fill="both", expand=True)
    map_widget.set_position(22.3193, 114.1694)
    map_widget.set_zoom(12)

    # 工具欄 (語言 + 登出)
    tools_frame = ctk.CTkFrame(right_frame, fg_color="transparent")
    tools_frame.pack(anchor="ne", padx=15, pady=15)

    lang_button = ctk.CTkButton(
        tools_frame,
        text=LANGUAGES[current_lang]["lang_btn"],
        width=140,
        height=32,
        fg_color="transparent",
        hover_color="#3a3a3a",
        border_width=1,
        border_color="#555555"
    )
    lang_button.pack(anchor="e")

    logout_btn = ctk.CTkButton(
        tools_frame,
        text=LANGUAGES[current_lang]["logout_btn"],
        width=140,
        height=32,
        fg_color="red",
        hover_color="#c62828"
    )
    logout_btn.pack(anchor="e", pady=5)

    # ---- MQTT 連線面板 ----
    mqtt_panel = ctk.CTkFrame(right_frame)
    mqtt_panel.pack(fill="x", padx=15, pady=10)

    mqtt_title_label = ctk.CTkLabel(mqtt_panel, text="", font=("Segoe UI", 16, "bold"))
    mqtt_title_label.pack(anchor="w", pady=5)

    mqtt_status_label = ctk.CTkLabel(mqtt_panel, text="", font=("Segoe UI", 14), text_color="orange")
    mqtt_status_label.pack(anchor="w", pady=5)

    mqtt_broker_label = ctk.CTkLabel(
        mqtt_panel,
        text=f"Broker: {MQTT_BROKER}:{MQTT_PORT}",
        font=("Segoe UI", 11),
        text_color="#888"
    )
    mqtt_broker_label.pack(anchor="w", pady=(0, 5))

    mqtt_connect_btn_widget = ctk.CTkButton(
        mqtt_panel,
        text=LANGUAGES[current_lang]["mqtt_connect_btn"],
        command=connect_mqtt
    )
    mqtt_connect_btn_widget.pack(pady=10, fill="x")

    # ---- 無人機任務狀態面板 ----
    drone_panel = ctk.CTkFrame(right_frame)
    drone_panel.pack(fill="x", padx=15, pady=10)

    drone_title_label = ctk.CTkLabel(drone_panel, text="", font=("Segoe UI", 16, "bold"))
    drone_title_label.pack(anchor="w", pady=5)

    drone_status_label = ctk.CTkLabel(drone_panel, text="", font=("Segoe UI", 14), text_color="orange")
    drone_status_label.pack(anchor="w", pady=8)

    # ---- Firebase 狀態面板 ----
    fb_panel = ctk.CTkFrame(right_frame)
    fb_panel.pack(fill="x", padx=15, pady=10)

    fb_title_label = ctk.CTkLabel(fb_panel, text="", font=("Segoe UI", 16, "bold"))
    fb_title_label.pack(anchor="w", pady=5)

    fb_status_label = ctk.CTkLabel(fb_panel, text="", font=("Segoe UI", 14), text_color="spring green")
    fb_status_label.pack(anchor="w", pady=5)

    reload_button = ctk.CTkButton(fb_panel, text=LANGUAGES[current_lang]["reload_btn"], command=refresh_data)
    reload_button.pack(pady=12, fill="x")

    # ---- SOS Search Pattern Generator panel (per Yalin 3/27 GS-as-C2 decision) ----
    global sos_title_label, sos_subtitle_label
    global sos_lat_label_widget, sos_lon_label_widget, sos_radius_label_widget
    global sos_status_label, sos_spiral_btn_widget, sos_grid_btn_widget

    lang = LANGUAGES[current_lang]

    sos_panel = ctk.CTkFrame(right_frame, fg_color="#3a1f1f", border_width=1, border_color="#E53935")
    sos_panel.pack(fill="x", padx=15, pady=10)

    sos_title_label = ctk.CTkLabel(
        sos_panel, text=lang["sos_title"], font=("Segoe UI", 16, "bold"),
        text_color="#FF6B6B",
    )
    sos_title_label.pack(anchor="w", padx=10, pady=(8, 4))

    sos_subtitle_label = ctk.CTkLabel(
        sos_panel, text=lang["sos_subtitle"],
        font=("Segoe UI", 11), text_color="#cccccc",
    )
    sos_subtitle_label.pack(anchor="w", padx=10)

    sos_input_frame = ctk.CTkFrame(sos_panel, fg_color="transparent")
    sos_input_frame.pack(fill="x", padx=10, pady=(6, 4))

    sos_lat_label_widget = ctk.CTkLabel(sos_input_frame, text=lang["sos_lat_label"], width=50)
    sos_lat_label_widget.grid(row=0, column=0, padx=2)
    sos_lat_entry = ctk.CTkEntry(sos_input_frame, width=110)
    sos_lat_entry.insert(0, "22.352")
    sos_lat_entry.grid(row=0, column=1, padx=2)

    sos_lon_label_widget = ctk.CTkLabel(sos_input_frame, text=lang["sos_lon_label"], width=50)
    sos_lon_label_widget.grid(row=0, column=2, padx=2)
    sos_lon_entry = ctk.CTkEntry(sos_input_frame, width=110)
    sos_lon_entry.insert(0, "114.183")
    sos_lon_entry.grid(row=0, column=3, padx=2)

    sos_radius_label_widget = ctk.CTkLabel(
        sos_input_frame, text=lang["sos_radius_label"], width=90,
    )
    sos_radius_label_widget.grid(row=1, column=0, columnspan=2, pady=(6, 0))
    sos_radius_entry = ctk.CTkEntry(sos_input_frame, width=110)
    sos_radius_entry.insert(0, "200")
    sos_radius_entry.grid(row=1, column=2, columnspan=2, pady=(6, 0))

    sos_status_label = ctk.CTkLabel(
        sos_panel, text=lang["sos_status_idle"],
        font=("Segoe UI", 11), text_color="#bbbbbb",
    )
    sos_status_label.pack(anchor="w", padx=10, pady=(4, 0))

    def _run_pattern(pattern_kind):
        global sos_current_pattern
        lang_now = LANGUAGES[current_lang]
        if not _SOS_PATTERN_OK:
            messagebox.showerror("Error", lang_now["sos_module_err"])
            return
        try:
            lat_v = float(sos_lat_entry.get())
            lon_v = float(sos_lon_entry.get())
            radius = float(sos_radius_entry.get())
        except ValueError:
            messagebox.showerror("Error", lang_now["sos_invalid_input"])
            return
        try:
            if pattern_kind == "spiral":
                wps_dicts = generate_spiral(lat_v, lon_v, radius_m=radius, spacing_m=30.0)
            else:
                wps_dicts = generate_grid(lat_v, lon_v, width_m=2 * radius, spacing_m=40.0)
        except Exception as e:
            messagebox.showerror("Error", f"{lang_now['sos_generation_err']}: {e}")
            return
        wps_tuples = [(w["latitude"], w["longitude"]) for w in wps_dicts]
        sos_current_pattern = (pattern_kind, len(wps_tuples))
        sos_status_label.configure(
            text=lang_now["sos_status_fmt"].format(pattern_kind, len(wps_tuples)),
            text_color="#FFD166",
        )
        mission_id = f"sos-{pattern_kind}-{int(time.time())}"
        dispatch_mission(
            waypoints=wps_tuples,
            user_id="rescue",
            mission_id=mission_id,
            mission_type="rescue",
            return_to_launch=True,
        )

    sos_btn_frame = ctk.CTkFrame(sos_panel, fg_color="transparent")
    sos_btn_frame.pack(fill="x", padx=10, pady=(6, 10))

    sos_spiral_btn_widget = ctk.CTkButton(
        sos_btn_frame, text=lang["sos_spiral_btn"], fg_color="#E53935",
        hover_color="#C62828", command=lambda: _run_pattern("spiral"),
    )
    sos_spiral_btn_widget.pack(side="left", expand=True, fill="x", padx=(0, 4))

    sos_grid_btn_widget = ctk.CTkButton(
        sos_btn_frame, text=lang["sos_grid_btn"], fg_color="#E53935",
        hover_color="#C62828", command=lambda: _run_pattern("grid"),
    )
    sos_grid_btn_widget.pack(side="left", expand=True, fill="x", padx=(4, 0))

    # ---- 語言切換 ----
    def switch_lang_main():
        toggle_language()
        update_language()
        refresh_data()
        logout_btn.configure(text=LANGUAGES[current_lang]["logout_btn"])

    lang_button.configure(command=switch_lang_main)
    logout_btn.configure(command=lambda: logout(root))

    # ---- 關閉視窗時清理 ----
    def on_closing():
        disconnect_mqtt()
        if root and root.winfo_exists():
            root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)

    # ---- 初始化 ----
    update_language()
    refresh_data()

    print("主介面已載入")
    root.mainloop()

# ====================== 啟動：顯示登入頁面 ======================
# Dev shortcut: GS_BYPASS_LOGIN=1 jumps straight to main window (for screenshot tooling)
if os.environ.get("GS_BYPASS_LOGIN", "").strip() == "1":
    show_main_window()
else:
    show_login_page()