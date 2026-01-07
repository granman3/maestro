"""Centralized OAuth token management for Project Athena."""

import asyncio
import base64
import json
import os
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

import aiohttp
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from ..utils.config import Config
from ..utils.logger import get_logger

logger = get_logger(__name__)


class OAuthService(Enum):
    """Supported OAuth services."""
    GOOGLE_CALENDAR = "google_calendar"
    STRAVA = "strava"
    FACEBOOK = "facebook"


@dataclass
class OAuthTokens:
    """OAuth token data."""
    access_token: str
    refresh_token: str | None = None
    expires_at: int | None = None
    token_type: str = "Bearer"
    scope: str | None = None
    
    def is_expired(self, buffer_seconds: int = 300) -> bool:
        """Check if token is expired or will expire soon."""
        if self.expires_at is None:
            return False
        return time.time() >= (self.expires_at - buffer_seconds)
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
            "token_type": self.token_type,
            "scope": self.scope,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OAuthTokens":
        return cls(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token"),
            expires_at=data.get("expires_at"),
            token_type=data.get("token_type", "Bearer"),
            scope=data.get("scope"),
        )


class OAuthManager:
    """
    Centralized OAuth token management.
    
    Features:
    - Encrypted token storage
    - Automatic token refresh
    - Support for Google Calendar, Strava, Facebook
    - Thread-safe token access
    """
    
    # OAuth endpoints
    GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
    GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
    STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
    STRAVA_REVOKE_URL = "https://www.strava.com/oauth/deauthorize"
    FACEBOOK_TOKEN_URL = "https://graph.facebook.com/v18.0/oauth/access_token"
    
    def __init__(self, config: Config):
        """
        Initialize OAuth manager.
        
        Args:
            config: Application configuration
        """
        self.config = config
        self.tokens_path = config.get_tokens_path()
        self._lock = asyncio.Lock()
        self._fernet: Fernet | None = None
        self._tokens_cache: dict[str, OAuthTokens] = {}
        
        # Initialize encryption
        self._init_encryption()
        
        # Load existing tokens
        self._load_tokens()
    
    def _init_encryption(self) -> None:
        """Initialize Fernet encryption with the configured key."""
        encryption_key = self.config.oauth_encryption_key
        
        if not encryption_key:
            logger.error("OAuth encryption key not configured")
            return
        
        # Derive a proper key from the password
        salt = b"athena_oauth_salt_v1"  # Static salt for consistency
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(encryption_key.encode()))
        self._fernet = Fernet(key)
    
    def _encrypt(self, data: str) -> str:
        """Encrypt a string."""
        if self._fernet is None:
            return data
        return self._fernet.encrypt(data.encode()).decode()
    
    def _decrypt(self, data: str) -> str:
        """Decrypt a string."""
        if self._fernet is None:
            return data
        return self._fernet.decrypt(data.encode()).decode()
    
    def _load_tokens(self) -> None:
        """Load tokens from encrypted storage."""
        if not self.tokens_path.exists():
            return
        
        try:
            with open(self.tokens_path, "r", encoding="utf-8") as f:
                encrypted_data = json.load(f)
            
            for service_name, token_data in encrypted_data.items():
                try:
                    # Decrypt token values
                    decrypted = {
                        "access_token": self._decrypt(token_data["access_token"]),
                        "refresh_token": self._decrypt(token_data["refresh_token"]) if token_data.get("refresh_token") else None,
                        "expires_at": token_data.get("expires_at"),
                        "token_type": token_data.get("token_type", "Bearer"),
                        "scope": token_data.get("scope"),
                    }
                    self._tokens_cache[service_name] = OAuthTokens.from_dict(decrypted)
                except Exception as e:
                    logger.error(f"Failed to decrypt tokens for {service_name}: {e}")
                    
        except (json.JSONDecodeError, IOError) as e:
            logger.error(f"Failed to load tokens: {e}")
    
    def _save_tokens(self) -> None:
        """Save tokens to encrypted storage."""
        encrypted_data = {}
        
        for service_name, tokens in self._tokens_cache.items():
            encrypted_data[service_name] = {
                "access_token": self._encrypt(tokens.access_token),
                "refresh_token": self._encrypt(tokens.refresh_token) if tokens.refresh_token else None,
                "expires_at": tokens.expires_at,
                "token_type": tokens.token_type,
                "scope": tokens.scope,
            }
        
        try:
            self.tokens_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.tokens_path, "w", encoding="utf-8") as f:
                json.dump(encrypted_data, f, indent=2)
        except IOError as e:
            logger.error(f"Failed to save tokens: {e}")
    
    async def store_tokens(
        self,
        service: OAuthService,
        access_token: str,
        refresh_token: str | None = None,
        expires_in: int | None = None,
        scope: str | None = None,
    ) -> None:
        """
        Store OAuth tokens for a service.
        
        Args:
            service: OAuth service identifier
            access_token: Access token
            refresh_token: Refresh token (optional)
            expires_in: Token expiry in seconds from now
            scope: Token scope
        """
        expires_at = None
        if expires_in:
            expires_at = int(time.time()) + expires_in
        
        tokens = OAuthTokens(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
            scope=scope,
        )
        
        async with self._lock:
            self._tokens_cache[service.value] = tokens
            self._save_tokens()
    
    async def get_access_token(self, service: OAuthService) -> str:
        """
        Get a valid access token for a service.
        
        Automatically refreshes the token if expired.
        
        Args:
            service: OAuth service identifier
        
        Returns:
            Valid access token
        
        Raises:
            RuntimeError: If tokens not available or refresh fails
        """
        with self._lock:
            tokens = self._tokens_cache.get(service.value)
        
        if tokens is None:
            service_name = service.value
            error_msg = (
                f"No tokens available for {service_name}.\n"
                f"To fix this, you need to run the OAuth setup script:\n"
            )
            if service == OAuthService.STRAVA:
                error_msg += (
                    "  1. Make sure STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET are set in your .env file\n"
                    "  2. Run: python scripts/setup_oauth_strava.py\n"
                    "  3. Follow the prompts to authorize the application\n"
                    "Get your Strava API credentials at: https://www.strava.com/settings/api"
                )
            elif service == OAuthService.GOOGLE_CALENDAR:
                error_msg += (
                    "  1. Make sure GOOGLE_CALENDAR_CLIENT_ID and GOOGLE_CALENDAR_CLIENT_SECRET are set in your .env file\n"
                    "  2. Run: python scripts/setup_oauth_google.py\n"
                    "  3. Follow the prompts to authorize the application\n"
                    "Get your Google credentials at: https://console.cloud.google.com/apis/credentials"
                )
            elif service == OAuthService.FACEBOOK:
                error_msg += (
                    "  1. Make sure FACEBOOK_APP_ID and FACEBOOK_APP_SECRET are set in your .env file\n"
                    "  2. Run: python scripts/setup_oauth_facebook.py\n"
                    "  3. Follow the prompts to authorize the application\n"
                    "Get your Facebook credentials at: https://developers.facebook.com/apps/"
                )
            else:
                error_msg += f"Run the appropriate OAuth setup script for {service_name}"
            raise RuntimeError(error_msg)
        
        # Check if refresh needed
        if tokens.is_expired() and tokens.refresh_token:
            tokens = await self.refresh_token(service)
        
        return tokens.access_token
    
    async def refresh_token(self, service: OAuthService) -> OAuthTokens:
        """
        Refresh an OAuth token.
        
        Args:
            service: OAuth service identifier
        
        Returns:
            Updated OAuthTokens
        
        Raises:
            RuntimeError: If refresh fails
        """
        async with self._lock:
            tokens = self._tokens_cache.get(service.value)
        
        if tokens is None or tokens.refresh_token is None:
            raise RuntimeError(f"No refresh token available for {service.value}")
        
        if service == OAuthService.GOOGLE_CALENDAR:
            new_tokens = await self._refresh_google_token(tokens)
        elif service == OAuthService.STRAVA:
            new_tokens = await self._refresh_strava_token(tokens)
        elif service == OAuthService.FACEBOOK:
            new_tokens = await self._refresh_facebook_token(tokens)
        else:
            raise RuntimeError(f"Unknown service: {service}")
        
        async with self._lock:
            self._tokens_cache[service.value] = new_tokens
            self._save_tokens()
        
        return new_tokens
    
    async def _refresh_google_token(self, tokens: OAuthTokens) -> OAuthTokens:
        """Refresh Google OAuth token."""
        payload = {
            "client_id": self.config.google_client_id,
            "client_secret": self.config.google_client_secret,
            "refresh_token": tokens.refresh_token,
            "grant_type": "refresh_token",
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(self.GOOGLE_TOKEN_URL, data=payload) as response:
                if response.status != 200:
                    error = await response.text()
                    raise RuntimeError(f"Google token refresh failed: {error}")
                
                data = await response.json()
                
                return OAuthTokens(
                    access_token=data["access_token"],
                    refresh_token=tokens.refresh_token,  # Google doesn't always return new refresh token
                    expires_at=int(time.time()) + data.get("expires_in", 3600),
                    scope=data.get("scope", tokens.scope),
                )
    
    async def _refresh_strava_token(self, tokens: OAuthTokens) -> OAuthTokens:
        """Refresh Strava OAuth token."""
        payload = {
            "client_id": self.config.strava_client_id,
            "client_secret": self.config.strava_client_secret,
            "refresh_token": tokens.refresh_token,
            "grant_type": "refresh_token",
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(self.STRAVA_TOKEN_URL, data=payload) as response:
                if response.status != 200:
                    error = await response.text()
                    raise RuntimeError(f"Strava token refresh failed: {error}")
                
                data = await response.json()
                
                return OAuthTokens(
                    access_token=data["access_token"],
                    refresh_token=data.get("refresh_token", tokens.refresh_token),
                    expires_at=data.get("expires_at"),
                    scope=tokens.scope,
                )
    
    async def _refresh_facebook_token(self, tokens: OAuthTokens) -> OAuthTokens:
        """Refresh Facebook OAuth token (exchange for long-lived token)."""
        params = {
            "grant_type": "fb_exchange_token",
            "client_id": self.config.facebook_app_id,
            "client_secret": self.config.facebook_app_secret,
            "fb_exchange_token": tokens.access_token,
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(self.FACEBOOK_TOKEN_URL, params=params) as response:
                if response.status != 200:
                    error = await response.text()
                    raise RuntimeError(f"Facebook token refresh failed: {error}")
                
                data = await response.json()
                
                return OAuthTokens(
                    access_token=data["access_token"],
                    refresh_token=None,  # Facebook uses long-lived tokens instead
                    expires_at=int(time.time()) + data.get("expires_in", 5184000),  # ~60 days
                    scope=tokens.scope,
                )
    
    async def is_token_valid(self, service: OAuthService) -> bool:
        """
        Check if a token is available and valid.
        
        Args:
            service: OAuth service identifier
        
        Returns:
            True if token is valid
        """
        async with self._lock:
            tokens = self._tokens_cache.get(service.value)
        
        if tokens is None:
            return False
        
        # If expired but has refresh token, consider it potentially valid
        if tokens.is_expired():
            return tokens.refresh_token is not None
        
        return True
    
    async def revoke_token(self, service: OAuthService) -> bool:
        """
        Revoke OAuth tokens for a service.
        
        Args:
            service: OAuth service identifier
        
        Returns:
            True if revocation succeeded
        """
        async with self._lock:
            tokens = self._tokens_cache.get(service.value)
        
        if tokens is None:
            return True
        
        success = False
        
        try:
            if service == OAuthService.GOOGLE_CALENDAR:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        self.GOOGLE_REVOKE_URL,
                        params={"token": tokens.access_token}
                    ) as response:
                        success = response.status == 200
                        
            elif service == OAuthService.STRAVA:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        self.STRAVA_REVOKE_URL,
                        headers={"Authorization": f"Bearer {tokens.access_token}"}
                    ) as response:
                        success = response.status == 200
                        
            elif service == OAuthService.FACEBOOK:
                # Facebook doesn't have a standard revoke endpoint
                success = True
                
        except Exception as e:
            logger.error(f"Token revocation failed for {service.value}: {e}")
        
        # Clear local tokens regardless of revocation result
        async with self._lock:
            if service.value in self._tokens_cache:
                del self._tokens_cache[service.value]
            self._save_tokens()
        
        return success
    
    async def clear_all_tokens(self) -> None:
        """Clear all stored tokens."""
        async with self._lock:
            self._tokens_cache.clear()
            self._save_tokens()

