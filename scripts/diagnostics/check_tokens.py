
import asyncio
import sys
from pathlib import Path

# Add project root to python path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.utils.config import Config
from src.services.oauth_manager import OAuthManager, OAuthService

async def check_tokens():
    print("Checking OAuth tokens...")
    try:
        config = Config.load()
        manager = OAuthManager(config)
    except Exception as e:
        print(f"Failed to initialize: {e}")
        return
    
    for service in OAuthService:
        try:
            # Check if token exists in cache (loaded from file)
            # Accessing private member for diagnostic purposes
            # (In a real app, we'd add a public method for this detailed status)
            tokens = manager._tokens_cache.get(service.value)
            
            if not tokens:
                print(f"❌ {service.name}: No token found.")
                continue
                
            valid = await manager.is_token_valid(service)
            status = "✅ Valid" if valid else "⚠️ Expired (Refresh available)"
            
            if tokens.is_expired() and not tokens.refresh_token:
                 status = "❌ Expired (No refresh token)"

            print(f"{service.name}: {status}")
            if tokens.expires_at:
                import datetime
                expiry = datetime.datetime.fromtimestamp(tokens.expires_at)
                print(f"  Expires: {expiry}")
            
        except Exception as e:
            print(f"{service.name}: Error - {e}")

if __name__ == "__main__":
    asyncio.run(check_tokens())
