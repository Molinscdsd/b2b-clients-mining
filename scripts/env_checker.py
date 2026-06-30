"""
Environment self-healing script for b2b-clients-mining skill.
Checks kimi-webbridge status and attempts to install/start if missing.

Usage:
  python env_checker.py         # Full check: ensure kimi-webbridge is running
  python env_checker.py --quick  # Quick connectivity check only

Output is always JSON for machine readability by the skill.
"""
import argparse
import json
import os
import subprocess
import sys
import time

KIMI_BRIDGE_DIR = os.path.expanduser("~/.kimi-webbridge/bin")
KIMI_BRIDGE_CMD = os.path.join(KIMI_BRIDGE_DIR, "kimi-webbridge")
STATUS_CACHE_PATH = os.path.expanduser("~/.b2b_env_cache.json")


def _run_cmd(cmd, timeout=30):
    """Run a shell command and return (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except FileNotFoundError:
        return -1, "", "command not found"
    except subprocess.TimeoutExpired:
        return -2, "", f"command timed out after {timeout}s"


def check_kimi_webbridge():
    """Check if kimi-webbridge is installed and running."""
    # Check if binary exists
    if not os.path.exists(KIMI_BRIDGE_CMD):
        return {"status": "not_installed", "message": "kimi-webbridge binary not found"}

    # Check if it's running (use status command or pgrep)
    rc, stdout, stderr = _run_cmd([KIMI_BRIDGE_CMD, "status"], timeout=10)
    if rc == 0:
        return {"status": "running", "message": stdout or "kimi-webbridge is running"}
    else:
        return {"status": "not_running", "message": stderr or "kimi-webbridge is not running"}


def quick_check():
    """Quick connectivity check - just verify the binary exists and responds."""
    if not os.path.exists(KIMI_BRIDGE_CMD):
        return {"ok": False, "status": "not_installed", "message": "kimi-webbridge not installed"}

    rc, stdout, stderr = _run_cmd([KIMI_BRIDGE_CMD, "status"], timeout=5)
    if rc == 0:
        return {"ok": True, "status": "running", "message": "kimi-webbridge is running"}
    else:
        # Try to start it
        return start_kimi_webbridge()


def install_kimi_webbridge():
    """Install kimi-webbridge. Returns status dict."""
    # Check for install script
    install_script = os.path.expanduser("~/.kimi-webbridge/bin/install.sh")
    install_sh = os.path.expanduser("~/.kimi-webbridge/install.sh")

    for script_path in [install_script, install_sh]:
        if os.path.exists(script_path):
            rc, stdout, stderr = _run_cmd(["bash", script_path], timeout=180)
            if rc == 0:
                return {"status": "installed", "message": "kimi-webbridge installed successfully"}
            else:
                return {"status": "failed", "message": f"Install script failed: {stderr}"}

    # Fallback: try curl install (one-liner from official docs)
    rc, stdout, stderr = _run_cmd(
        ["bash", "-c", "curl -fsSL https://kimi-webbridge.dev/install.sh | bash"],
        timeout=180,
    )
    if rc == 0:
        return {"status": "installed", "message": "kimi-webbridge installed via curl"}
    else:
        return {"status": "failed", "message": f"Install via curl failed: {stderr}"}


def start_kimi_webbridge():
    """Start kimi-webbridge daemon."""
    rc, stdout, stderr = _run_cmd([KIMI_BRIDGE_CMD, "start"], timeout=15)
    if rc == 0:
        time.sleep(2)  # Wait for daemon to initialize
        return {"ok": True, "status": "started", "message": "kimi-webbridge started"}
    else:
        # Try alternative start method
        rc2, stdout2, stderr2 = _run_cmd(
            ["nohup", KIMI_BRIDGE_CMD, "start", "&"], timeout=10
        )
        if rc2 == 0:
            time.sleep(2)
            return {"ok": True, "status": "started", "message": "kimi-webbridge started (alt method)"}
        return {"ok": False, "status": "start_failed", "message": stderr or stderr2 or "Failed to start"}


def ensure_running():
    """Full check: ensure kimi-webbridge is installed and running."""
    check = check_kimi_webbridge()

    if check["status"] == "running":
        _cache_status(True, "already running")
        return {"ok": True, "message": "kimi-webbridge is running", "action": "none"}

    if check["status"] == "not_installed":
        print("[env_checker] kimi-webbridge not found. Installing...", file=sys.stderr)
        install = install_kimi_webbridge()
        if install["status"] != "installed":
            _cache_status(False, install["message"])
            return {"ok": False, "message": install["message"], "action": "install_failed"}
        print("[env_checker] Installation successful. Starting...", file=sys.stderr)

    # Try to start
    start = start_kimi_webbridge()
    if start["ok"]:
        _cache_status(True, "installed and started")
        return {"ok": True, "message": "kimi-webbridge installed and started", "action": "installed_and_started"}

    _cache_status(False, start["message"])
    return {"ok": False, "message": start["message"], "action": "start_failed"}


def _cache_status(ok, message):
    """Cache environment check result to avoid re-checking every time."""
    try:
        cache = {"ok": ok, "message": message, "timestamp": time.time()}
        with open(STATUS_CACHE_PATH, "w") as f:
            json.dump(cache, f)
    except Exception:
        pass  # Cache is best-effort


def main():
    parser = argparse.ArgumentParser(description="B2B Lead Mining Environment Checker")
    parser.add_argument("--quick", action="store_true", help="Quick connectivity check only")
    args = parser.parse_args()

    if args.quick:
        result = quick_check()
    else:
        result = ensure_running()

    print(json.dumps(result))


if __name__ == "__main__":
    main()
