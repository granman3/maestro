"""Configuration management for Project Athena."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


@dataclass
class LLMConfig:
    """LLM configuration settings."""
    model: str = "deepseek-chat"
    temperature: float = 0.7
    max_tokens: int = 2000
    timeout: int = 60


@dataclass
class AgentConfig:
    """Per-agent configuration settings."""
    enabled: bool = True
    timeout: int = 30
    retry_count: int = 3
    retry_delay: float = 1.0


@dataclass
class EmailConfig:
    """Email configuration settings."""
    smtp_host: str = ""
    smtp_port: int = 587
    username: str = ""
    password: str = ""
    recipient: str = ""
    retry_count: int = 3
    retry_delays: list[int] = field(default_factory=lambda: [60, 120, 240])


@dataclass
class Config:
    """Main configuration class for Project Athena."""
    
    # Paths
    base_path: Path = field(default_factory=lambda: Path(__file__).parent.parent.parent)
    data_path: Path = field(default_factory=lambda: Path(__file__).parent.parent.parent / "data")
    templates_path: Path = field(default_factory=lambda: Path(__file__).parent.parent.parent / "templates")
    
    # User settings
    location: str = "Lehi, UT"
    timezone: str = "America/Denver"
    
    # API Keys (loaded from environment)
    deepseek_api_key: str = ""
    weather_api_key: str = ""
    oauth_encryption_key: str = ""
    
    # OAuth Client credentials
    google_client_id: str = ""
    google_client_secret: str = ""
    strava_client_id: str = ""
    strava_client_secret: str = ""
    facebook_app_id: str = ""
    facebook_app_secret: str = ""
    
    # Calendar settings
    calendar_ids: list[str] = field(default_factory=lambda: ["primary"])
    
    # WGU settings
    exam_date: str | None = None
    exam_name: str = "Network+"
    
    # Event Scout keywords
    event_keywords: list[str] = field(default_factory=lambda: ["Rust", "Network+", "Startups"])
    
    # LLM configuration
    llm: LLMConfig = field(default_factory=LLMConfig)
    
    # Email configuration
    email: EmailConfig = field(default_factory=EmailConfig)
    
    # Agent configurations
    agents: dict[str, AgentConfig] = field(default_factory=dict)
    
    # Data retention
    state_retention_days: int = 7
    
    @classmethod
    def load(cls, config_path: Path | None = None, env_path: Path | None = None) -> "Config":
        """Load configuration from files and environment variables."""
        # Determine base path
        base_path = Path(__file__).parent.parent.parent
        
        # Load .env file
        if env_path is None:
            env_path = base_path / ".env"
        if env_path.exists():
            load_dotenv(env_path)
        
        # Load config.json
        if config_path is None:
            config_path = base_path / "data" / "config.json"
        
        config_data: dict[str, Any] = {}
        if config_path.exists():
            with open(config_path, "r", encoding="utf-8") as f:
                config_data = json.load(f)
        
        # Create config instance
        config = cls(
            base_path=base_path,
            data_path=base_path / "data",
            templates_path=base_path / "templates",
        )
        
        # Load from environment
        config.deepseek_api_key = os.getenv("DEEPSEEK_API_KEY", "")
        config.weather_api_key = os.getenv("WEATHER_API_KEY", "")
        config.oauth_encryption_key = os.getenv("OAUTH_ENCRYPTION_KEY", "")
        config.google_client_id = os.getenv("GOOGLE_CALENDAR_CLIENT_ID", "")
        config.google_client_secret = os.getenv("GOOGLE_CALENDAR_CLIENT_SECRET", "")
        config.strava_client_id = os.getenv("STRAVA_CLIENT_ID", "")
        config.strava_client_secret = os.getenv("STRAVA_CLIENT_SECRET", "")
        config.facebook_app_id = os.getenv("FACEBOOK_APP_ID", "")
        config.facebook_app_secret = os.getenv("FACEBOOK_APP_SECRET", "")
        
        # Email from environment
        config.email.smtp_host = os.getenv("EMAIL_SMTP_HOST", "")
        config.email.smtp_port = int(os.getenv("EMAIL_SMTP_PORT", "587"))
        config.email.username = os.getenv("EMAIL_USERNAME", "")
        config.email.password = os.getenv("EMAIL_PASSWORD", "")
        
        # Override with config.json values
        if "location" in config_data:
            config.location = config_data["location"]
        if "timezone" in config_data:
            config.timezone = config_data["timezone"]
        if "calendar_ids" in config_data:
            config.calendar_ids = config_data["calendar_ids"]
        if "exam_date" in config_data:
            config.exam_date = config_data["exam_date"]
        if "exam_name" in config_data:
            config.exam_name = config_data["exam_name"]
        if "event_keywords" in config_data:
            config.event_keywords = config_data["event_keywords"]
        if "state_retention_days" in config_data:
            config.state_retention_days = config_data["state_retention_days"]
        if "email_recipient" in config_data:
            config.email.recipient = config_data["email_recipient"]
        
        # LLM configuration
        if "llm" in config_data:
            llm_data = config_data["llm"]
            config.llm = LLMConfig(
                model=llm_data.get("model", "deepseek-chat"),
                temperature=llm_data.get("temperature", 0.7),
                max_tokens=llm_data.get("max_tokens", 2000),
                timeout=llm_data.get("timeout", 60),
            )
        
        # Agent configurations
        if "agents" in config_data:
            for agent_name, agent_data in config_data["agents"].items():
                config.agents[agent_name] = AgentConfig(
                    enabled=agent_data.get("enabled", True),
                    timeout=agent_data.get("timeout", 30),
                    retry_count=agent_data.get("retry_count", 3),
                    retry_delay=agent_data.get("retry_delay", 1.0),
                )
        
        # Validate configuration and log warnings
        config._validate()
        
        return config
    
    def get_agent_config(self, agent_name: str) -> AgentConfig:
        """Get configuration for a specific agent."""
        return self.agents.get(agent_name, AgentConfig())
    
    def is_agent_enabled(self, agent_name: str) -> bool:
        """Check if an agent is enabled."""
        return self.get_agent_config(agent_name).enabled
    
    def get_tokens_path(self) -> Path:
        """Get path to OAuth tokens file."""
        return self.data_path / "tokens.json"
    
    def get_daily_state_path(self) -> Path:
        """Get path to daily state file."""
        return self.data_path / "daily_state.json"
    
    def get_archive_path(self) -> Path:
        """Get path to archive directory."""
        return self.data_path / "archive"
    
    def get_failed_emails_path(self) -> Path:
        """Get path to failed emails directory."""
        return self.data_path / "failed_emails"
    
    def get_prompt_path(self, prompt_name: str) -> Path:
        """Get path to a prompt template file."""
        return self.templates_path / "prompts" / f"{prompt_name}.txt"
    
    def _validate(self) -> None:
        """Validate configuration and log warnings for missing required values."""
        import logging
        logger = logging.getLogger(__name__)
        
        # Check for .env file
        env_path = self.base_path / ".env"
        if not env_path.exists():
            logger.warning(
                f".env file not found at {env_path}\n"
                "Please create a .env file with your API keys and credentials.\n"
                "See README.md for required environment variables."
            )
        
        # Check critical API keys
        if not self.weather_api_key:
            logger.warning(
                "WEATHER_API_KEY is not set in .env file.\n"
                "Weather agent will fail. Get your free API key from: https://openweathermap.org/api"
            )
        
        if not self.deepseek_api_key:
            logger.warning(
                "DEEPSEEK_API_KEY is not set in .env file.\n"
                "LLM service will not work without this key."
            )
        
        # Check OAuth credentials (warnings only, as they're optional for some agents)
        if not self.oauth_encryption_key:
            logger.warning(
                "OAUTH_ENCRYPTION_KEY is not set in .env file.\n"
                "OAuth token encryption will not work. Generate a key with: "
                "python -c \"import secrets; print(secrets.token_urlsafe(32))\""
            )
        
        if not self.google_client_id or not self.google_client_secret:
            logger.warning(
                "Google Calendar OAuth credentials not set.\n"
                "Calendar agent will not work. Set GOOGLE_CALENDAR_CLIENT_ID and "
                "GOOGLE_CALENDAR_CLIENT_SECRET in .env file."
            )
        
        if not self.strava_client_id or not self.strava_client_secret:
            logger.warning(
                "Strava OAuth credentials not set.\n"
                "Fitness agent will not work. Set STRAVA_CLIENT_ID and "
                "STRAVA_CLIENT_SECRET in .env file."
            )

