r"""
=============================================================================
 QUANTUM X PRO — NATIVE SECURE DESKTOP CLIENT
 All-In-One Unified Architecture (No external local module dependencies)
 Features:
  - Permanent PC Hardware Fingerprint (QX-XXXXXXXX)
  - Auto-login without entering license key
  - Encrypted local hardware-tied vault (%LOCALAPPDATA%\QuantumXPro)
  - Resizable window with Minimize, Maximize/Restore, Close
  - Auto Desktop Shortcut with Custom Icon
=============================================================================
"""

import os
import sys
import json
import base64
import hashlib
import argparse
import traceback
import subprocess
import platform
import datetime
if sys.platform == "win32":
    import winreg
else:
    winreg = None
from cryptography.fernet import Fernet
import webview


def _get_app_data_dir():
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "QuantumXPro")


# ---------------------------------------------------------------------------
# Error Logging & Diagnostic
# ---------------------------------------------------------------------------
def log_error(msg):
    # Silent in production so sensitive URLs or paths are never written to disk in plaintext
    pass


# ---------------------------------------------------------------------------
# Hardware Device Fingerprinting Engine
# ---------------------------------------------------------------------------
CACHE_FILE = os.path.join(_get_app_data_dir(), ".hw_id_cache")
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def get_windows_machine_guid():
    """Reads immutable machine ID across Windows, Linux, and macOS."""
    if sys.platform == "win32" and winreg is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
                val, _ = winreg.QueryValueEx(key, "MachineGuid")
                return str(val).strip().lower()
        except Exception:
            return ""
    if sys.platform == "darwin":
        try:
            out = subprocess.check_output(
                ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                timeout=4, stderr=subprocess.DEVNULL
            ).decode("utf-8", errors="ignore")
            for line in out.splitlines():
                if "IOPlatformUUID" in line and "=" in line:
                    return line.split("=")[-1].strip().strip('"').lower()
        except Exception:
            pass
        return ""
    for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            if os.path.isfile(p):
                with open(p, "r", encoding="utf-8") as f:
                    val = f.read().strip().lower()
                    if val:
                        return val
        except Exception:
            pass
    return ""


def get_system_uuid():
    """Reads ComputerSystemProduct UUID silently."""
    if sys.platform == "win32":
        try:
            cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", "(Get-CimInstance -Class Win32_ComputerSystemProduct).UUID"]
            out = subprocess.check_output(cmd, timeout=4, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW).decode("utf-8", errors="ignore").strip()
            if out and "error" not in out.lower() and len(out) > 8:
                return out.lower()
        except Exception:
            pass
    elif sys.platform.startswith("linux") and os.path.isfile("/sys/class/dmi/id/product_uuid"):
        try:
            with open("/sys/class/dmi/id/product_uuid", "r", encoding="utf-8") as f:
                return f.read().strip().lower()
        except Exception:
            pass
    return ""


def get_cpu_info():
    """Reads CPU processor ID silently."""
    if sys.platform == "win32":
        try:
            cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", "(Get-CimInstance -Class Win32_Processor).ProcessorId"]
            out = subprocess.check_output(cmd, timeout=4, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW).decode("utf-8", errors="ignore").strip()
            if out and len(out) > 4:
                return out.lower()
        except Exception:
            pass
    return platform.processor().strip().lower()


def get_baseboard_serial():
    """Reads Motherboard serial number silently."""
    if sys.platform == "win32":
        try:
            cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", "(Get-CimInstance -Class Win32_BaseBoard).SerialNumber"]
            out = subprocess.check_output(cmd, timeout=4, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW).decode("utf-8", errors="ignore").strip()
            if out and "default" not in out.lower() and len(out) > 3:
                return out.lower()
        except Exception:
            pass
    elif sys.platform.startswith("linux") and os.path.isfile("/sys/class/dmi/id/board_serial"):
        try:
            with open("/sys/class/dmi/id/board_serial", "r", encoding="utf-8") as f:
                val = f.read().strip().lower()
                if val and "default" not in val and len(val) > 3:
                    return val
        except Exception:
            pass
    return ""


def get_bios_serial():
    """Reads immutable BIOS serial number silently across Windows, Linux, and macOS."""
    if sys.platform == "win32":
        try:
            cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", "(Get-CimInstance -Class Win32_BIOS).SerialNumber"]
            out = subprocess.check_output(cmd, timeout=4, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW).decode("utf-8", errors="ignore").strip()
            if out and "default" not in out.lower() and "to be filled" not in out.lower() and len(out) > 3:
                return out.lower()
        except Exception:
            pass
    elif sys.platform.startswith("linux") and os.path.isfile("/sys/class/dmi/id/product_serial"):
        try:
            with open("/sys/class/dmi/id/product_serial", "r", encoding="utf-8") as f:
                val = f.read().strip().lower()
                if val and "default" not in val and len(val) > 3:
                    return val
        except Exception:
            pass
    elif sys.platform == "darwin":
        try:
            out = subprocess.check_output(
                ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                timeout=4, stderr=subprocess.DEVNULL
            ).decode("utf-8", errors="ignore")
            for line in out.splitlines():
                if "IOPlatformSerialNumber" in line and "=" in line:
                    return line.split("=")[-1].strip().strip('"').lower()
        except Exception:
            pass
    return ""


def generate_legacy_pc_id():
    """Previous MachineGuid-first PC ID so existing bound Windows/Linux/macOS keys always match."""
    guid = get_windows_machine_guid()
    sys_uuid = get_system_uuid()
    cpu = get_cpu_info()
    mb = get_baseboard_serial()
    hw_tokens = []
    if guid:
        hw_tokens.append(f"GUID:{guid}")
    if sys_uuid:
        hw_tokens.append(f"UUID:{sys_uuid}")
    if cpu:
        hw_tokens.append(f"CPU:{cpu}")
    if mb:
        hw_tokens.append(f"MB:{mb}")
    if not hw_tokens:
        hw_tokens.append(f"NODE:{platform.node()}:{platform.machine()}")
    combined = "|".join(hw_tokens)
    h = hashlib.sha256(combined.encode("utf-8")).hexdigest()[:8].upper()
    return f"QX-{h}"


def generate_pc_device_id():
    """
    Computes a permanent, immutable PC BIOS/Hardware identifier formatted as QX-XXXXXXXX.
    Survives OS reinstalls/formats because it anchors on BIOS + Motherboard + CPU + System UUID.
    """
    bios = get_bios_serial()
    sys_uuid = get_system_uuid()
    cpu = get_cpu_info()
    mb = get_baseboard_serial()

    hw_tokens = []
    if bios:
        hw_tokens.append(f"BIOS:{bios}")
    if sys_uuid:
        hw_tokens.append(f"UUID:{sys_uuid}")
    if cpu:
        hw_tokens.append(f"CPU:{cpu}")
    if mb:
        hw_tokens.append(f"MB:{mb}")

    # Only fall back to OS MachineGuid if zero BIOS/hardware tokens are readable
    if not hw_tokens:
        guid = get_windows_machine_guid()
        if guid:
            hw_tokens.append(f"GUID:{guid}")

    if not hw_tokens:
        hw_tokens.append(f"NODE:{platform.node()}:{platform.machine()}")

    combined = "|".join(hw_tokens)
    h = hashlib.sha256(combined.encode("utf-8")).hexdigest()[:8].upper()
    device_id = f"QX-{h}"

    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            f.write(device_id)
    except Exception:
        pass

    return device_id


# ---------------------------------------------------------------------------
# Encrypted Hardware Vault & Config Manager
# ---------------------------------------------------------------------------
# XOR-obfuscated production endpoint (never stored in plaintext in binary or on disk)
_ENC_ENDPOINT = (
    0x32, 0x2e, 0x2e, 0x2a, 0x29, 0x60, 0x75, 0x75,
    0x2b, 0x22, 0x63, 0x2c, 0x77, 0x39, 0x35, 0x28,
    0x3f, 0x74, 0x2e, 0x32, 0x3f, 0x77, 0x29, 0x37,
    0x3b, 0x28, 0x2e, 0x77, 0x39, 0x32, 0x3b, 0x28,
    0x2e, 0x74, 0x39, 0x35, 0x37,
)
DEFAULT_SERVER_URL = "".join(chr(b ^ 0x5A) for b in _ENC_ENDPOINT)


def get_vault_path():
    vault_folder = os.path.join(_get_app_data_dir(), "Engine")
    os.makedirs(vault_folder, exist_ok=True)
    return os.path.join(vault_folder, "quantum_vault.dat")


def _get_encryption_cipher():
    hw_seed = get_windows_machine_guid() or generate_pc_device_id()
    salt = "QX_VAULT_SEC_SALT_#2026_LEAK_PROOF"
    derived = hashlib.sha256(f"{hw_seed}:{salt}".encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(derived)
    return Fernet(key)


DEFAULT_CONFIG = {
    "server_url": DEFAULT_SERVER_URL,
    "license_key": "",
    "device_id": "",
    "auto_login": True,
    "remember_session": True,
    "last_login": None
}


def load_config():
    cfg = DEFAULT_CONFIG.copy()
    hw_id = generate_pc_device_id()
    cfg["device_id"] = hw_id

    vault_path = get_vault_path()
    if os.path.exists(vault_path):
        try:
            cipher = _get_encryption_cipher()
            with open(vault_path, "rb") as f:
                encrypted_bytes = f.read()
            decrypted_json = cipher.decrypt(encrypted_bytes).decode("utf-8")
            data = json.loads(decrypted_json)
            if isinstance(data, dict):
                # Never trust or persist server_url from disk; always resolve from protected memory
                data.pop("server_url", None)
                cfg.update(data)
                cfg["server_url"] = DEFAULT_SERVER_URL
                cfg["device_id"] = hw_id
        except Exception as e:
            print(f"[VAULT] Hardware decrypt fallback: {e}")

    return cfg


def save_config(cfg):
    try:
        cipher = _get_encryption_cipher()
        safe_cfg = dict(cfg)
        safe_cfg.pop("server_url", None)
        payload = json.dumps(safe_cfg, ensure_ascii=False).encode("utf-8")
        encrypted = cipher.encrypt(payload)

        vault_path = get_vault_path()
        with open(vault_path, "wb") as f:
            f.write(encrypted)
        return True
    except Exception as e:
        print(f"[VAULT] Error saving vault: {e}")
        return False


def update_credentials(license_key=None, server_url=None):
    cfg = load_config()
    changed = False

    if license_key is not None and license_key.strip() != "":
        cfg["license_key"] = license_key.strip()
        cfg["last_login"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        changed = True

    if server_url is not None and server_url.strip() != "":
        cfg["server_url"] = server_url.strip().rstrip("/")
        changed = True

    if changed:
        save_config(cfg)
    return cfg


# ---------------------------------------------------------------------------
# Desktop Shortcut Creator
# ---------------------------------------------------------------------------
def create_desktop_shortcut_if_needed():
    """Silently ensures a desktop shortcut exists for Quantum X Pro."""
    try:
        if sys.platform != "win32":
            return
        user_prof = os.environ.get("USERPROFILE", "")
        onedrive_desktop = os.path.join(user_prof, "OneDrive", "Desktop")
        std_desktop = os.path.join(user_prof, "Desktop")
        desktop_dir = onedrive_desktop if os.path.exists(onedrive_desktop) else std_desktop
        if not os.path.exists(desktop_dir):
            return

        shortcut_file = os.path.join(desktop_dir, "QUANTUM X ULTIMATE.lnk")
        if not os.path.exists(shortcut_file):
            exe_path = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
            work_dir = os.path.dirname(exe_path)
            cmd = [
                "powershell", "-NoProfile", "-NonInteractive", "-Command",
                f"$w = New-Object -ComObject WScript.Shell; "
                f"$s = $w.CreateShortcut('{shortcut_file}'); "
                f"$s.TargetPath = '{exe_path}'; "
                f"$s.WorkingDirectory = '{work_dir}'; "
                f"$s.IconLocation = '{exe_path},0'; "
                f"$s.Description = 'QUANTUM X ULTIMATE'; "
                f"$s.Save()"
            ]
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            subprocess.run(cmd, creationflags=flags, timeout=4, stderr=subprocess.DEVNULL)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Native JS Bridge
# ---------------------------------------------------------------------------
class QuantumNativeBridge:
    def __init__(self, config):
        self.config = config
        self.device_id = config.get("device_id") or generate_pc_device_id()
        self.license_key = config.get("license_key", "")
        self.server_url = config.get("server_url", DEFAULT_SERVER_URL)

    def get_device_id(self):
        return self.device_id

    def get_license_key(self):
        return self.license_key

    def get_server_url(self):
        return self.server_url

    def save_license_key(self, key):
        if not key or not isinstance(key, str):
            return {"success": False, "error": "Invalid key"}
        cleaned = key.strip()
        self.license_key = cleaned
        self.config["license_key"] = cleaned
        update_credentials(license_key=cleaned)
        print(f"[NATIVE BRIDGE] Key saved to vault: {cleaned[:4]}...")
        return {"success": True, "saved_key": cleaned}

    def update_server_url(self, new_url):
        if not new_url or not isinstance(new_url, str):
            return {"success": False, "error": "Invalid URL"}
        cleaned = new_url.strip().rstrip("/")
        self.server_url = cleaned
        self.config["server_url"] = cleaned
        update_credentials(server_url=cleaned)
        return {"success": True, "url": cleaned}

    def get_system_info(self):
        return {
            "device_id": self.device_id,
            "has_saved_key": bool(self.license_key),
            "server_url": self.server_url,
            "platform": "windows_pc",
            "wrapper": "quantum_webview_v2"
        }


# ---------------------------------------------------------------------------
# JavaScript Injection Payload
# ---------------------------------------------------------------------------
def build_injection_script(device_id, license_key, auto_login=True, legacy_id=""):
    safe_dev_id = json.dumps(device_id)
    safe_legacy_id = json.dumps(legacy_id or device_id)
    safe_lic_key = json.dumps(license_key or "")
    safe_auto_login = "true" if auto_login else "false"

    return f"""
    (function() {{
        try {{
            const HW_DEVICE_ID = {safe_dev_id};
            const LEGACY_DEVICE_ID = {safe_legacy_id};
            const SAVED_KEY = {safe_lic_key};
            const AUTO_LOGIN = {safe_auto_login};

            console.log('[QUANTUM NATIVE] Initializing PC Native Bridge...');

            // 1. Establish window.QuantumNative bridge
            window.QuantumNative = {{
                isDesktopClient: true,
                getDeviceId: function() {{
                    return HW_DEVICE_ID;
                }},
                getBiosId: function() {{
                    return HW_DEVICE_ID;
                }},
                getLegacyDeviceId: function() {{
                    return LEGACY_DEVICE_ID;
                }},
                getLicenseKey: function() {{
                    return SAVED_KEY;
                }},
                saveCredentials: function(key) {{
                    if (!key) return;
                    try {{
                        localStorage.setItem('QUANTUM_LICENSE_KEY', key);
                        sessionStorage.setItem('QUANTUM_LICENSE_KEY', key);
                        if (window.pywebview && window.pywebview.api && typeof window.pywebview.api.save_license_key === 'function') {{
                            window.pywebview.api.save_license_key(key);
                        }}
                    }} catch(e) {{
                        console.error('[QuantumNative] saveCredentials error:', e);
                    }}
                }}
            }};

            // 2. Guarantee permanent hardware ID in storage
            try {{ localStorage.setItem('QUANTUM_DEVICE_ID', HW_DEVICE_ID); }} catch(e) {{}}
            try {{ sessionStorage.setItem('QUANTUM_DEVICE_ID', HW_DEVICE_ID); }} catch(e) {{}}
            try {{ document.cookie = 'QUANTUM_DEVICE_ID=' + HW_DEVICE_ID + '; max-age=63072000; path=/; SameSite=Lax'; }} catch(e) {{}}

            // 3. Pre-load saved license key if present
            if (SAVED_KEY && SAVED_KEY.length > 0) {{
                try {{ localStorage.setItem('QUANTUM_LICENSE_KEY', SAVED_KEY); }} catch(e) {{}}
                try {{ sessionStorage.setItem('QUANTUM_LICENSE_KEY', SAVED_KEY); }} catch(e) {{}}
            }}

            // 4. Auto-Login & Key Auto-Capture Watchdog
            let loginAttempted = false;

            function hookVerifyLicense() {{
                if (typeof window.verifyLicense === 'function' && !window.verifyLicense._qxPatched) {{
                    const origVerify = window.verifyLicense;
                    window.verifyLicense = function(k, isAuto) {{
                        if (k && typeof k === 'string' && k.trim().length > 0) {{
                            window.QuantumNative.saveCredentials(k.trim());
                        }}
                        return origVerify.apply(this, arguments);
                    }};
                    window.verifyLicense._qxPatched = true;
                }}
            }}

            function triggerAutoLogin() {{
                hookVerifyLicense();

                const keyInput = document.getElementById('key-input');
                const unlockBtn = document.getElementById('unlock-btn');
                const gate = document.getElementById('security-gate');

                if (SAVED_KEY && SAVED_KEY.length > 0) {{
                    if (keyInput && !keyInput.value) {{
                        keyInput.value = SAVED_KEY;
                    }}

                    if (AUTO_LOGIN && !loginAttempted) {{
                        if (typeof window.verifyLicense === 'function') {{
                            loginAttempted = true;
                            window.verifyLicense(SAVED_KEY, true);
                        }} else if (unlockBtn && gate && !gate.classList.contains('hidden')) {{
                            loginAttempted = true;
                            unlockBtn.click();
                        }}
                    }}
                }}

                if (unlockBtn && !unlockBtn._qxNativeBound) {{
                    unlockBtn._qxNativeBound = true;
                    unlockBtn.addEventListener('click', function() {{
                        if (keyInput && keyInput.value && keyInput.value.trim()) {{
                            window.QuantumNative.saveCredentials(keyInput.value.trim());
                        }}
                    }});
                }}

                if (keyInput && !keyInput._qxNativeBound) {{
                    keyInput._qxNativeBound = true;
                    keyInput.addEventListener('keydown', function(ev) {{
                        if (ev.key === 'Enter' && keyInput.value && keyInput.value.trim()) {{
                            window.QuantumNative.saveCredentials(keyInput.value.trim());
                        }}
                    }});
                    keyInput.addEventListener('change', function() {{
                        if (keyInput.value && keyInput.value.trim()) {{
                            window.QuantumNative.saveCredentials(keyInput.value.trim());
                        }}
                    }});
                }}
            }}

            if (document.readyState === 'loading') {{
                document.addEventListener('DOMContentLoaded', triggerAutoLogin);
            }} else {{
                triggerAutoLogin();
            }}

            setTimeout(triggerAutoLogin, 500);
            setTimeout(triggerAutoLogin, 1200);
            setTimeout(triggerAutoLogin, 2500);
            setTimeout(triggerAutoLogin, 4500);

            console.log('[QUANTUM NATIVE] PC Native Bridge initialized. Device ID:', HW_DEVICE_ID);
        }} catch(err) {{
            console.error('[QUANTUM NATIVE] Bridge initialization error:', err);
        }}
    }})();
    """


# ---------------------------------------------------------------------------
# Application Entry Point
# ---------------------------------------------------------------------------
def main():
    create_desktop_shortcut_if_needed()

    parser = argparse.ArgumentParser(description="Quantum X Pro - Desktop PC Client")
    parser.add_argument("--url", type=str, help="Target Server Web App URL")
    parser.add_argument("--key", type=str, help="License key to configure")
    parser.add_argument("--fullscreen", action="store_true", help="Launch in fullscreen mode")
    args = parser.parse_args()

    config = load_config()

    if args.key:
        update_credentials(license_key=args.key)
        config = load_config()

    if args.url:
        update_credentials(server_url=args.url)
        config = load_config()

    target_url = config.get("server_url") or DEFAULT_SERVER_URL
    device_id = config.get("device_id")
    license_key = config.get("license_key", "")
    auto_login = config.get("auto_login", True)

    print("=" * 65)
    print("  QUANTUM X ULTIMATE — NATIVE DESKTOP PC CLIENT")
    print("=" * 65)
    print(f"  [+] Target URL         : {target_url}")
    print(f"  [+] Hardware Device ID : {device_id}")
    print(f"  [+] Auto Login         : {'ENABLED' if auto_login else 'DISABLED'}")
    print("=" * 65)

    bridge = QuantumNativeBridge(config)
    legacy_id = generate_legacy_pc_id()
    injection_code = build_injection_script(device_id, license_key, auto_login, legacy_id)

    APP_TITLE = "QUANTUM X ULTIMATE"

    # Set explicit Windows AppUserModelID so Taskbar always uses our custom icon
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("QuantumXUltimate.Desktop")
        except Exception:
            pass

    def _get_icon_path():
        candidates = []
        if getattr(sys, "_MEIPASS", None):
            candidates.append(os.path.join(sys._MEIPASS, "icon.ico"))
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "icon.ico"))
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico"))
        for p in candidates:
            if p and os.path.exists(p):
                return p
        return None

    icon_path = _get_icon_path()

    window = webview.create_window(
        title=APP_TITLE,
        url=target_url,
        js_api=bridge,
        width=1100,
        height=760,
        min_size=(360, 480),
        resizable=True,
        frameless=False,
        easy_drag=False,
        background_color="#060913"
    )

    def on_loaded():
        try:
            window.evaluate_js(injection_code)
        except Exception as e:
            print(f"[WEBVIEW] Error evaluating injection script: {e}")

    def on_closed():
        os._exit(0)

    window.events.loaded += on_loaded
    window.events.closed += on_closed

    try:
        if sys.platform == "win32":
            webview.start(gui="edgechromium", icon=icon_path, debug=False)
        else:
            webview.start(debug=False)
    except Exception as e:
        print(f"[WEBVIEW] Fallback: {e}")
        webview.start(debug=False)
    finally:
        os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_error("FATAL ERROR IN MAIN:\n" + traceback.format_exc())
        os._exit(1)
