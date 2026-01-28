"""Strava Service for Personal Assistant - Strava API client."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional

import aiohttp

from .oauth_manager import OAuthManager, OAuthService
from ..utils.config import Config
from ..utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class StravaActivity:
    """Strava activity data."""
    id: int
    name: str
    type: str
    start_date: datetime
    distance_miles: float
    moving_time_minutes: int
    elapsed_time_minutes: int
    total_elevation_gain_ft: float
    average_speed_mph: float
    max_speed_mph: float
    average_heartrate: Optional[float] = None
    max_heartrate: Optional[float] = None
    suffer_score: Optional[int] = None
    calories: Optional[int] = None
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "start_date": self.start_date.isoformat(),
            "distance_miles": self.distance_miles,
            "moving_time_minutes": self.moving_time_minutes,
            "elapsed_time_minutes": self.elapsed_time_minutes,
            "total_elevation_gain_ft": self.total_elevation_gain_ft,
            "average_speed_mph": self.average_speed_mph,
            "max_speed_mph": self.max_speed_mph,
            "average_heartrate": self.average_heartrate,
            "max_heartrate": self.max_heartrate,
            "suffer_score": self.suffer_score,
            "calories": self.calories,
        }


@dataclass
class AthleteStats:
    """Athlete statistics summary."""
    total_activities: int
    total_distance_miles: float
    total_time_hours: float
    total_elevation_ft: float
    recent_activities: list[StravaActivity] = field(default_factory=list)
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "total_activities": self.total_activities,
            "total_distance_miles": self.total_distance_miles,
            "total_time_hours": self.total_time_hours,
            "total_elevation_ft": self.total_elevation_ft,
            "recent_activities": [a.to_dict() for a in self.recent_activities],
        }


class StravaService:
    """
    Strava API client.
    
    Features:
    - Fetch athlete activities
    - Calculate activity statistics
    - OAuth token management via OAuthManager
    """
    
    API_URL = "https://www.strava.com/api/v3"
    
    def __init__(self, config: Config, oauth_manager: OAuthManager):
        """
        Initialize Strava service.
        
        Args:
            config: Application configuration
            oauth_manager: OAuth manager for token handling
        """
        self.config = config
        self.oauth_manager = oauth_manager
    
    async def _get_token(self) -> str:
        """Get valid access token."""
        return await self.oauth_manager.get_access_token(OAuthService.STRAVA)
    
    async def _api_request(
        self,
        endpoint: str,
        params: Optional[dict[str, Any]] = None,
    ) -> Any:
        """Make authenticated API request."""
        token = await self._get_token()
        
        headers = {
            "Authorization": f"Bearer {token}",
        }
        
        url = f"{self.API_URL}/{endpoint}"
        
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as response:
                if response.status == 401:
                    # Try to refresh token and retry
                    await self.oauth_manager.refresh_token(OAuthService.STRAVA)
                    token = await self._get_token()
                    headers["Authorization"] = f"Bearer {token}"
                    
                    async with session.get(
                        url,
                        headers=headers,
                        params=params,
                    ) as retry_response:
                        if retry_response.status != 200:
                            error = await retry_response.text()
                            raise RuntimeError(f"Strava API error {retry_response.status}: {error}")
                        return await retry_response.json()
                
                if response.status != 200:
                    error = await response.text()
                    raise RuntimeError(f"Strava API error {response.status}: {error}")
                
                return await response.json()
    
    async def get_activities(
        self,
        days_back: int = 7,
        per_page: int = 30,
    ) -> list[StravaActivity]:
        """
        Get recent activities.
        
        Args:
            days_back: Number of days to look back
            per_page: Maximum activities per page
        
        Returns:
            List of StravaActivity objects
        """
        # Calculate time range
        after = datetime.now() - timedelta(days=days_back)
        after_timestamp = int(after.timestamp())
        
        params = {
            "after": after_timestamp,
            "per_page": per_page,
        }
        
        data = await self._api_request("athlete/activities", params=params)
        
        activities = []
        for item in data:
            activity = self._parse_activity(item)
            if activity:
                activities.append(activity)
        
        # Sort by date (newest first)
        activities.sort(key=lambda a: a.start_date, reverse=True)
        
        return activities
    
    async def get_activity(self, activity_id: int) -> Optional[StravaActivity]:
        """
        Get a specific activity by ID.
        
        Args:
            activity_id: Strava activity ID
        
        Returns:
            StravaActivity or None
        """
        try:
            data = await self._api_request(f"activities/{activity_id}")
            return self._parse_activity(data)
        except Exception as e:
            logger.error(f"Error fetching activity {activity_id}: {e}")
            return None
    
    async def get_athlete_stats(self, days_back: int = 7) -> AthleteStats:
        """
        Get athlete statistics for the time period.
        
        Args:
            days_back: Number of days to analyze
        
        Returns:
            AthleteStats with summary data
        """
        activities = await self.get_activities(days_back=days_back)
        
        total_distance = sum(a.distance_miles for a in activities)
        total_time = sum(a.moving_time_minutes for a in activities) / 60.0
        total_elevation = sum(a.total_elevation_gain_ft for a in activities)
        
        return AthleteStats(
            total_activities=len(activities),
            total_distance_miles=round(total_distance, 2),
            total_time_hours=round(total_time, 2),
            total_elevation_ft=round(total_elevation, 0),
            recent_activities=activities,
        )
    
    def _parse_activity(self, data: dict[str, Any]) -> Optional[StravaActivity]:
        """Parse Strava API activity response."""
        try:
            # Parse start date
            start_date_str = data.get("start_date_local", data.get("start_date", ""))
            start_date = datetime.fromisoformat(start_date_str.replace("Z", "+00:00"))
            
            # Convert units
            # Distance: meters to miles
            distance_m = data.get("distance", 0)
            distance_miles = distance_m / 1609.34
            
            # Time: seconds to minutes
            moving_time_s = data.get("moving_time", 0)
            elapsed_time_s = data.get("elapsed_time", 0)
            
            # Elevation: meters to feet
            elevation_m = data.get("total_elevation_gain", 0)
            elevation_ft = elevation_m * 3.28084
            
            # Speed: m/s to mph
            avg_speed_ms = data.get("average_speed", 0)
            max_speed_ms = data.get("max_speed", 0)
            avg_speed_mph = avg_speed_ms * 2.237
            max_speed_mph = max_speed_ms * 2.237
            
            return StravaActivity(
                id=data.get("id", 0),
                name=data.get("name", ""),
                type=data.get("type", ""),
                start_date=start_date,
                distance_miles=round(distance_miles, 2),
                moving_time_minutes=round(moving_time_s / 60),
                elapsed_time_minutes=round(elapsed_time_s / 60),
                total_elevation_gain_ft=round(elevation_ft, 0),
                average_speed_mph=round(avg_speed_mph, 2),
                max_speed_mph=round(max_speed_mph, 2),
                average_heartrate=data.get("average_heartrate"),
                max_heartrate=data.get("max_heartrate"),
                suffer_score=data.get("suffer_score"),
                calories=data.get("calories"),
            )
            
        except Exception as e:
            logger.error(f"Error parsing activity: {e}")
            return None
    
    async def get_athlete(self) -> dict[str, Any]:
        """Get authenticated athlete information."""
        return await self._api_request("athlete")
    
    async def is_available(self) -> bool:
        """Check if Strava service is available (has valid token)."""
        return await self.oauth_manager.is_token_valid(OAuthService.STRAVA)

