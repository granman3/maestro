
import sys
import os
from pathlib import Path

# Add project root to python path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.utils.config import Config

def check_env():
    print("Checking environment configuration...")
    try:
        config = Config.load()
    except Exception as e:
        print(f"Failed to load config: {e}")
        return

    required_vars = {
        "DeepSeek API Key": config.deepseek_api_key,
        "Weather API Key": config.weather_api_key,
        "OAuth Encryption Key": config.oauth_encryption_key,
        "Google Client ID": config.google_client_id,
        "Google Client Secret": config.google_client_secret,
        "Strava Client ID": config.strava_client_id,
        "Strava Client Secret": config.strava_client_secret,
        "Email SMTP Host": config.email.smtp_host,
        "Email Username": config.email.username,
        "Email Password": config.email.password,
    }

    all_present = True
    for name, value in required_vars.items():
        if not value:
            print(f"❌ {name} is MISSING or empty.")
            all_present = False
        else:
            # Print first 4 chars to verify it's not just whitespace, then mask
            masked = value[:4] + "*" * (len(value) - 4) if len(value) > 4 else "****"
            print(f"✅ {name} is set ({masked})")

    if all_present:
        print("\nAll required environment variables appear to be set.")
    else:
        print("\nSome environment variables are missing.")

if __name__ == "__main__":
    check_env()
