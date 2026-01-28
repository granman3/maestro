#!/usr/bin/env python3
"""
Strava OAuth Setup Script for Personal Assistant.

This script performs the one-time OAuth2 flow for Strava access.
Run this script to authorize the application and store tokens.

Usage:
    python setup_oauth_strava.py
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
STRAVA_AUTH_URL = "https://www.strava.com/oauth/authorize"
STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
REDIRECT_URI = "http://localhost:8080/callback"
SCOPES = "activity:read_all"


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
                        <h1 style="color: #FC4C02;">Strava Authorization Successful!</h1>
                        <p>You can close this window and return to the terminal.</p>
                    </body>
                    </html>
                """)
            else:
                error = query.get("error", ["Unknown error"])[0]
                self.send_response(400)
                self.send_header("Content-type", "text/html")
                self.end_headers()
                self.wfile.write(f"""
                    <html>
                    <head><title>Authorization Failed</title></head>
                    <body style="font-family: Arial, sans-serif; text-align: center; padding: 50px;">
                        <h1 style="color: #f44336;">Authorization Failed</h1>
                        <p>Error: {error}</p>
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
    """Exchange authorization code for access and refresh tokens."""
    payload = {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "authorization_code",
    }
    
    async with aiohttp.ClientSession() as session:
        async with session.post(STRAVA_TOKEN_URL, data=payload) as response:
            if response.status != 200:
                error = await response.text()
                raise RuntimeError(f"Token exchange failed: {error}")
            
            return await response.json()


def main():
    """Run the OAuth setup flow."""
    import argparse
    parser = argparse.ArgumentParser(description="Strava OAuth Setup")
    parser.add_argument("--generate-url", action="store_true", help="Print auth URL and exit")
    parser.add_argument("--code", help="Exchange this code for tokens")
    args = parser.parse_args()

    # Load environment variables
    env_path = Path(__file__).parent.parent / ".env"
    load_dotenv(env_path)
    
    client_id = os.getenv("STRAVA_CLIENT_ID")
    client_secret = os.getenv("STRAVA_CLIENT_SECRET")
    encryption_key = os.getenv("OAUTH_ENCRYPTION_KEY")
    
    if not client_id or not client_secret:
        print("Error: STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET must be set in .env")
        sys.exit(1)
    
    if not encryption_key:
        print("Error: OAUTH_ENCRYPTION_KEY must be set in .env")
        sys.exit(1)
    
    print("=" * 60)
    print("Strava OAuth Setup for Personal Assistant")
    print("=" * 60)
    print()
    
    # Build authorization URL
    params = {
        "client_id": client_id,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPES,
    }
    auth_url = f"{STRAVA_AUTH_URL}?{urllib.parse.urlencode(params)}"
    
    if args.generate_url:
        print("Please visit the following URL to authorize the application:")
        print(auth_url)
        print("\nAfter authorization, you will be redirected to localhost.")
        print("Copy the 'code' parameter from the URL and run this script again with --code <YOUR_CODE>")
        sys.exit(0)

    if args.code:
        print("Exchanging provided code for tokens...")
        code = args.code
    else:
        # Start local server for callback
        server = http.server.HTTPServer(("localhost", 8080), CallbackHandler)
        server_thread = threading.Thread(target=server.handle_request)
        server_thread.start()
        
        print("Opening browser for Strava authorization...")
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
        
        code = CallbackHandler.authorization_code
        print("Authorization code received!")

    print("Exchanging for tokens...")
    
    # Exchange code for tokens
    try:
        tokens = asyncio.run(exchange_code_for_tokens(
            code,
            client_id,
            client_secret
        ))
    except Exception as e:
        print(f"Error exchanging code for tokens: {e}")
        sys.exit(1)
    
    # Store tokens using OAuthManager
    from src.utils.config import Config
    from src.services.oauth_manager import OAuthManager, OAuthService
    
    config = Config.load()
    oauth_manager = OAuthManager(config)
    
    # Strava returns expires_at as Unix timestamp
    expires_in = None
    if "expires_at" in tokens:
        import time
        expires_in = tokens["expires_at"] - int(time.time())
    
    asyncio.run(oauth_manager.store_tokens(
        service=OAuthService.STRAVA,
        access_token=tokens["access_token"],
        refresh_token=tokens.get("refresh_token"),
        expires_in=expires_in,
        scope=SCOPES,
    ))
    
    print()
    print("=" * 60)
    print("SUCCESS! Strava tokens have been stored.")
    print("=" * 60)
    print()
    print("The tokens are encrypted and stored in:")
    print(f"  {config.get_tokens_path()}")
    print()
    
    if "athlete" in tokens:
        athlete = tokens["athlete"]
        print(f"Authorized athlete: {athlete.get('firstname', '')} {athlete.get('lastname', '')}")
    
    print()
    print("You can now use the Fitness Agent in Personal Assistant.")


if __name__ == "__main__":
    main()

