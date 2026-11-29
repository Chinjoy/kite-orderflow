"""
update_token.py - Kite Connect Token Generator & Updater

Generates a fresh daily Kite access token and saves it to access_token.txt.
Supports two login methods:
  1. Automated Zero-Click Headless Login (requires KITE_USER_ID, KITE_PASSWORD, and KITE_TOTP_SECRET in config.py)
  2. Manual Web Login (opens login URL in browser, extracts request_token from redirect)
"""

import os
import sys
import json
import urllib.parse
from datetime import datetime

try:
    import requests
    from kiteconnect import KiteConnect
except ImportError:
    print("Please install requirements: pip install kiteconnect requests pyotp")
    sys.exit(1)

import config

TOKEN_FILE = os.path.join(config.BASE_DIR, "access_token.txt")

def automated_login():
    """Attempts headless automated login using user credentials and TOTP."""
    if not (config.KITE_USER_ID and config.KITE_PASSWORD and config.KITE_TOTP_SECRET):
        return None

    try:
        import pyotp
    except ImportError:
        print("[!] pyotp not installed. Install with: pip install pyotp")
        return None

    print("[*] Attempting automated headless Kite login via TOTP...")
    http_session = requests.Session()

    try:
        # Step 1: Initial login page request
        login_url = f"https://kite.trade/connect/login?v=3&api_key={config.KITE_API_KEY}"
        init_res = http_session.get(login_url, timeout=10)
        auth_url = init_res.url

        # Step 2: Submit User ID & Password
        login_res = http_session.post(
            "https://kite.zerodha.com/api/login",
            data={"user_id": config.KITE_USER_ID, "password": config.KITE_PASSWORD},
            timeout=10
        )
        login_data = json.loads(login_res.content)
        if "data" not in login_data or "request_id" not in login_data["data"]:
            print(f"[-] Login credentials rejected: {login_data.get('message', login_data)}")
            return None

        request_id = login_data["data"]["request_id"]

        # Step 3: Submit 2FA TOTP
        totp_code = pyotp.TOTP(config.KITE_TOTP_SECRET).now()
        twofa_res = http_session.post(
            "https://kite.zerodha.com/api/twofa",
            data={
                "user_id": config.KITE_USER_ID,
                "request_id": request_id,
                "twofa_value": totp_code
            },
            timeout=10
        )
        twofa_data = json.loads(twofa_res.content)
        if twofa_data.get("status") != "success":
            print(f"[-] 2FA failed: {twofa_data.get('message', twofa_data)}")
            return None

        # Step 4: Final authorization redirect
        final_redirect_url = auth_url + "&skip_session=true"
        redirect_res = http_session.get(final_redirect_url, allow_redirects=True, timeout=10)
        parsed = urllib.parse.parse_qs(urllib.parse.urlparse(redirect_res.url).query)
        
        if "request_token" in parsed:
            req_token = parsed["request_token"][0]
            print(f"[+] Automated request_token acquired successfully!")
            return req_token
        else:
            print(f"[-] Could not extract request_token from final redirect: {redirect_res.url}")
            return None

    except Exception as e:
        print(f"[-] Automated login error: {e}")
        return None

def manual_login():
    """Interactive web browser login fallback."""
    login_url = f"https://kite.trade/connect/login?v=3&api_key={config.KITE_API_KEY}"
    print("\n" + "="*70)
    print(" MANUAL KITE LOGIN")
    print("="*70)
    print("1. Open this login link in your browser:")
    print(f"\n   {login_url}\n")
    print("2. Log in with your Zerodha credentials and TOTP.")
    print("3. After login, your browser will redirect to a URL like:")
    print("   http://127.0.0.1/?action=login&status=success&request_token=xxxxxx...")
    print("="*70)

    user_input = input("\nPaste the redirected URL (or just the request_token): ").strip()
    if not user_input:
        print("[-] No input provided. Exiting.")
        sys.exit(1)

    if "request_token=" in user_input:
        parsed = urllib.parse.parse_qs(urllib.parse.urlparse(user_input).query)
        if "request_token" in parsed:
            return parsed["request_token"][0]
    return user_input

def main():
    if not config.KITE_API_KEY or config.KITE_API_KEY == "your_kite_api_key_here":
        print("[-] Please set your KITE_API_KEY in config.py or via environment variable.")
        sys.exit(1)
    if not config.KITE_API_SECRET or config.KITE_API_SECRET == "your_kite_api_secret_here":
        print("[-] Please set your KITE_API_SECRET in config.py or via environment variable.")
        sys.exit(1)

    # 1. Try automated login if credentials are provided
    req_token = automated_login()

    # 2. Fall back to manual browser login
    if not req_token:
        req_token = manual_login()

    # 3. Exchange request_token for access_token
    print("\n[*] Exchanging request_token with Kite Connect API...")
    try:
        kite = KiteConnect(api_key=config.KITE_API_KEY)
        session_data = kite.generate_session(req_token, api_secret=config.KITE_API_SECRET)
        access_token = session_data["access_token"]
        kite.set_access_token(access_token)

        # 4. Verify credentials
        profile = kite.profile()
        user_name = profile.get("user_name", "Kite Trader")
        user_id = profile.get("user_id", "Unknown")

        # 5. Save to access_token.txt
        with open(TOKEN_FILE, "w") as f:
            f.write(access_token)

        print("\n" + "="*70)
        print(f" [SUCCESS] Authenticated successfully!")
        print(f" User: {user_name} ({user_id})")
        print(f" Saved Access Token to: {TOKEN_FILE}")
        print(f" Valid until: Tomorrow morning ~06:00 AM IST")
        print("="*70)
        print("\nYou can now start the terminal by running: python data_fetcher.py")

    except Exception as e:
        print(f"\n[-] Authentication failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()

