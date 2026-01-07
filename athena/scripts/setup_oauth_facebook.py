#!/usr/bin/env python3
"""
Facebook OAuth Setup Script for Project Athena.

This script performs the one-time OAuth2 flow for Facebook access.
Run this script to authorize the application and store tokens.

Note: Some permissions may require Facebook App review for production use.

Usage:
    python setup_oauth_facebook.py
"""

import asyncio
import http.server
import json
import os
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

import aiohttp
from dotenv import load_dotenv


# OAuth configuration
FACEBOOK_AUTH_URL = "https://www.facebook.com/v18.0/dialog/oauth"
FACEBOOK_TOKEN_URL = "https://graph.facebook.com/v18.0/oauth/access_token"
REDIRECT_URI = "http://localhost:8080/callback"

# Requested permissions
# Note: Some of these may require Facebook App review
SCOPES = [
    "public_profile",
    "user_birthday",
    "user_friends",  # For friends' birthdays (requires review)
    "pages_read_engagement",  # For event pages (requires review)
]


class CallbackHandler(http.server.BaseHTTPRequestHandler):
    """HTTP handler for OAuth callback."""
    
    authorization_code = None
    
    def do_GET(self):
        """Handle GET request from OAuth redirect."""
        parsed = urllib.parse.urlparse(self.path)
        
        if parsed.path == "/callback":
            query = urllib.parse.parse_qs(parsed.query)
            
            if "code" in query:
                CallbackHandler.authorization_code = query["code"][0]
                self.send_response(200)
                self.send_header("Content-type", "text/html")
                self.end_headers()
                self.wfile.write(b"""
                    <html>
                    <head><title>Authorization Successful</title></head>
                    <body style="font-family: Arial, sans-serif; text-align: center; padding: 50px;">
                        <h1 style="color: #1877F2;">Facebook Authorization Successful!</h1>
                        <p>You can close this window and return to the terminal.</p>
                    </body>
                    </html>
                """)
            else:
                error = query.get("error", ["Unknown error"])[0]
                error_description = query.get("error_description", [""])[0]
                self.send_response(400)
                self.send_header("Content-type", "text/html")
                self.end_headers()
                self.wfile.write(f"""
                    <html>
                    <head><title>Authorization Failed</title></head>
                    <body style="font-family: Arial, sans-serif; text-align: center; padding: 50px;">
                        <h1 style="color: #f44336;">Authorization Failed</h1>
                        <p>Error: {error}</p>
                        <p>{error_description}</p>
                    </body>
                    </html>
                """.encode())
        else:
            self.send_response(404)
            self.end_headers()
    
    def log_message(self, format, *args):
        """Suppress HTTP server logging."""
        pass


async def exchange_code_for_tokens(
    code: str,
    client_id: str,
    client_secret: str
) -> dict:
    """Exchange authorization code for access token."""
    params = {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": REDIRECT_URI,
    }
    
    async with aiohttp.ClientSession() as session:
        async with session.get(FACEBOOK_TOKEN_URL, params=params) as response:
            if response.status != 200:
                error = await response.text()
                raise RuntimeError(f"Token exchange failed: {error}")
            
            return await response.json()


async def exchange_for_long_lived_token(
    short_token: str,
    client_id: str,
    client_secret: str
) -> dict:
    """Exchange short-lived token for long-lived token (~60 days)."""
    params = {
        "grant_type": "fb_exchange_token",
        "client_id": client_id,
        "client_secret": client_secret,
        "fb_exchange_token": short_token,
    }
    
    async with aiohttp.ClientSession() as session:
        async with session.get(FACEBOOK_TOKEN_URL, params=params) as response:
            if response.status != 200:
                error = await response.text()
                raise RuntimeError(f"Long-lived token exchange failed: {error}")
            
            return await response.json()


def main():
    """Run the OAuth setup flow."""
    # Load environment variables
    env_path = Path(__file__).parent.parent / ".env"
    load_dotenv(env_path)
    
    app_id = os.getenv("FACEBOOK_APP_ID")
    app_secret = os.getenv("FACEBOOK_APP_SECRET")
    encryption_key = os.getenv("OAUTH_ENCRYPTION_KEY")
    
    if not app_id or not app_secret:
        print("Error: FACEBOOK_APP_ID and FACEBOOK_APP_SECRET must be set in .env")
        sys.exit(1)
    
    if not encryption_key:
        print("Error: OAUTH_ENCRYPTION_KEY must be set in .env")
        sys.exit(1)
    
    print("=" * 60)
    print("Facebook OAuth Setup for Project Athena")
    print("=" * 60)
    print()
    print("Note: Some permissions (user_friends, pages_read_engagement)")
    print("may require Facebook App review for production use.")
    print()
    
    # Build authorization URL
    params = {
        "client_id": app_id,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": ",".join(SCOPES),
    }
    auth_url = f"{FACEBOOK_AUTH_URL}?{urllib.parse.urlencode(params)}"
    
    # Start local server for callback
    server = http.server.HTTPServer(("localhost", 8080), CallbackHandler)
    server_thread = threading.Thread(target=server.handle_request)
    server_thread.start()
    
    print("Opening browser for Facebook authorization...")
    print()
    print("If the browser doesn't open automatically, visit this URL:")
    print(auth_url)
    print()
    
    webbrowser.open(auth_url)
    
    # Wait for callback
    server_thread.join(timeout=300)  # 5 minute timeout
    server.server_close()
    
    if not CallbackHandler.authorization_code:
        print("Error: Authorization timed out or failed")
        sys.exit(1)
    
    print("Authorization code received!")
    print("Exchanging for tokens...")
    
    # Exchange code for short-lived token
    try:
        tokens = asyncio.run(exchange_code_for_tokens(
            CallbackHandler.authorization_code,
            app_id,
            app_secret
        ))
    except Exception as e:
        print(f"Error exchanging code for tokens: {e}")
        sys.exit(1)
    
    # Exchange for long-lived token
    print("Exchanging for long-lived token...")
    try:
        long_lived = asyncio.run(exchange_for_long_lived_token(
            tokens["access_token"],
            app_id,
            app_secret
        ))
        tokens = long_lived
    except Exception as e:
        print(f"Warning: Could not get long-lived token: {e}")
        print("Using short-lived token instead.")
    
    # Store tokens using OAuthManager
    from src.utils.config import Config
    from src.services.oauth_manager import OAuthManager, OAuthService
    
    config = Config.load()
    oauth_manager = OAuthManager(config)
    
    asyncio.run(oauth_manager.store_tokens(
        service=OAuthService.FACEBOOK,
        access_token=tokens["access_token"],
        refresh_token=None,  # Facebook uses long-lived tokens
        expires_in=tokens.get("expires_in", 5184000),  # ~60 days default
        scope=",".join(SCOPES),
    ))
    
    print()
    print("=" * 60)
    print("SUCCESS! Facebook tokens have been stored.")
    print("=" * 60)
    print()
    print("The tokens are encrypted and stored in:")
    print(f"  {config.get_tokens_path()}")
    print()
    
    # Calculate expiry
    expires_in = tokens.get("expires_in", 5184000)
    days = expires_in // 86400
    print(f"Token expires in approximately {days} days.")
    print("You will need to re-authorize before then.")
    print()
    print("You can now use the Social Radar and Event Scout agents with Facebook data.")


if __name__ == "__main__":
    main()

