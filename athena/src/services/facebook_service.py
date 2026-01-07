"""Facebook Service for Project Athena - Facebook Graph API client."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Any, Optional

import aiohttp

from .oauth_manager import OAuthManager, OAuthService
from ..utils.config import Config
from ..utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class FacebookBirthday:
    """Facebook friend birthday data."""
    name: str
    birthday: str  # MM/DD format
    birthday_date: Optional[date] = None
    user_id: Optional[str] = None
    
    def __post_init__(self):
        """Parse birthday string into date if possible."""
        if self.birthday and not self.birthday_date:
            try:
                parts = self.birthday.split("/")
                if len(parts) >= 2:
                    month = int(parts[0])
                    day = int(parts[1])
                    year = datetime.now().year
                    self.birthday_date = date(year, month, day)
            except (ValueError, IndexError):
                pass
    
    def days_until(self) -> Optional[int]:
        """Calculate days until this birthday."""
        if not self.birthday_date:
            return None
        
        today = date.today()
        birthday_this_year = self.birthday_date.replace(year=today.year)
        
        # If birthday has passed this year, look at next year
        if birthday_this_year < today:
            birthday_this_year = birthday_this_year.replace(year=today.year + 1)
        
        return (birthday_this_year - today).days
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "birthday": self.birthday,
            "birthday_date": self.birthday_date.isoformat() if self.birthday_date else None,
            "user_id": self.user_id,
            "days_until": self.days_until(),
        }


@dataclass
class FacebookEvent:
    """Facebook event data."""
    id: str
    name: str
    start_time: datetime
    end_time: Optional[datetime] = None
    description: Optional[str] = None
    location: Optional[str] = None
    place_name: Optional[str] = None
    is_online: bool = False
    attending_count: int = 0
    interested_count: int = 0
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "description": self.description,
            "location": self.location,
            "place_name": self.place_name,
            "is_online": self.is_online,
            "attending_count": self.attending_count,
            "interested_count": self.interested_count,
        }


class FacebookService:
    """
    Facebook Graph API client.
    
    Features:
    - Fetch friends' birthdays (requires user_friends permission)
    - Fetch events from pages/groups
    - Note: Some features require Facebook App review
    """
    
    GRAPH_API_URL = "https://graph.facebook.com/v18.0"
    
    def __init__(self, config: Config, oauth_manager: OAuthManager):
        """
        Initialize Facebook service.
        
        Args:
            config: Application configuration
            oauth_manager: OAuth manager for token handling
        """
        self.config = config
        self.oauth_manager = oauth_manager
    
    async def _get_token(self) -> str:
        """Get valid access token."""
        return await self.oauth_manager.get_access_token(OAuthService.FACEBOOK)
    
    async def _api_request(
        self,
        endpoint: str,
        params: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Make authenticated API request."""
        token = await self._get_token()
        
        if params is None:
            params = {}
        params["access_token"] = token
        
        url = f"{self.GRAPH_API_URL}/{endpoint}"
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as response:
                if response.status != 200:
                    error = await response.text()
                    raise RuntimeError(f"Facebook API error {response.status}: {error}")
                
                return await response.json()
    
    async def get_friends_birthdays(self) -> list[FacebookBirthday]:
        """
        Get birthdays of Facebook friends.
        
        Note: This requires user_friends and user_birthday permissions,
        which may need Facebook App review.
        
        Returns:
            List of FacebookBirthday objects
        """
        try:
            # Try to get friends with birthdays
            result = await self._api_request(
                "me/friends",
                params={"fields": "id,name,birthday"},
            )
            
            birthdays = []
            for friend in result.get("data", []):
                if "birthday" in friend:
                    birthdays.append(FacebookBirthday(
                        name=friend.get("name", "Unknown"),
                        birthday=friend.get("birthday", ""),
                        user_id=friend.get("id"),
                    ))
            
            return birthdays
            
        except Exception as e:
            logger.error(f"Error fetching Facebook birthdays: {e}")
            return []
    
    async def get_upcoming_birthdays(
        self,
        days_ahead: int = 3
    ) -> list[FacebookBirthday]:
        """
        Get friends with birthdays in the next N days.
        
        Args:
            days_ahead: Number of days to look ahead
        
        Returns:
            List of upcoming birthdays
        """
        all_birthdays = await self.get_friends_birthdays()
        
        upcoming = []
        for birthday in all_birthdays:
            days = birthday.days_until()
            if days is not None and 0 <= days <= days_ahead:
                upcoming.append(birthday)
        
        # Sort by days until birthday
        upcoming.sort(key=lambda b: b.days_until() or 999)
        
        return upcoming
    
    async def get_page_events(
        self,
        page_id: str,
        days_ahead: int = 14,
    ) -> list[FacebookEvent]:
        """
        Get events from a Facebook page.
        
        Args:
            page_id: Facebook page ID
            days_ahead: Number of days to look ahead
        
        Returns:
            List of FacebookEvent objects
        """
        try:
            result = await self._api_request(
                f"{page_id}/events",
                params={
                    "fields": "id,name,description,start_time,end_time,place,attending_count,interested_count",
                    "time_filter": "upcoming",
                },
            )
            
            events = []
            for event_data in result.get("data", []):
                event = self._parse_event(event_data)
                if event:
                    events.append(event)
            
            return events
            
        except Exception as e:
            logger.error(f"Error fetching page events for {page_id}: {e}")
            return []
    
    async def get_group_events(
        self,
        group_id: str,
    ) -> list[FacebookEvent]:
        """
        Get events from a Facebook group.
        
        Note: Requires groups_access_member_info permission.
        
        Args:
            group_id: Facebook group ID
        
        Returns:
            List of FacebookEvent objects
        """
        try:
            result = await self._api_request(
                f"{group_id}/events",
                params={
                    "fields": "id,name,description,start_time,end_time,place",
                },
            )
            
            events = []
            for event_data in result.get("data", []):
                event = self._parse_event(event_data)
                if event:
                    events.append(event)
            
            return events
            
        except Exception as e:
            logger.error(f"Error fetching group events for {group_id}: {e}")
            return []
    
    async def search_events(
        self,
        query: str,
        location: Optional[str] = None,
    ) -> list[FacebookEvent]:
        """
        Search for public events.
        
        Note: Event search API may have limited availability.
        
        Args:
            query: Search query
            location: Optional location filter
        
        Returns:
            List of matching events
        """
        try:
            params = {
                "q": query,
                "type": "event",
                "fields": "id,name,description,start_time,end_time,place",
            }
            
            result = await self._api_request("search", params=params)
            
            events = []
            for event_data in result.get("data", []):
                event = self._parse_event(event_data)
                if event:
                    # Filter by location if provided
                    if location:
                        event_location = (event.location or "").lower()
                        if location.lower() not in event_location:
                            continue
                    events.append(event)
            
            return events
            
        except Exception as e:
            logger.error(f"Error searching events: {e}")
            return []
    
    def _parse_event(self, data: dict[str, Any]) -> Optional[FacebookEvent]:
        """Parse Facebook event data."""
        try:
            # Parse start time
            start_str = data.get("start_time", "")
            start_time = datetime.fromisoformat(start_str.replace("Z", "+00:00"))
            
            # Parse end time if present
            end_time = None
            if "end_time" in data:
                end_str = data["end_time"]
                end_time = datetime.fromisoformat(end_str.replace("Z", "+00:00"))
            
            # Parse location
            place = data.get("place", {})
            location = place.get("location", {})
            location_str = None
            if location:
                parts = []
                if location.get("city"):
                    parts.append(location["city"])
                if location.get("state"):
                    parts.append(location["state"])
                location_str = ", ".join(parts) if parts else None
            
            # Check if online event
            is_online = "online" in data.get("name", "").lower() or \
                       "virtual" in data.get("name", "").lower() or \
                       "online" in (data.get("description") or "").lower()[:200]
            
            return FacebookEvent(
                id=data.get("id", ""),
                name=data.get("name", ""),
                start_time=start_time,
                end_time=end_time,
                description=data.get("description"),
                location=location_str,
                place_name=place.get("name"),
                is_online=is_online,
                attending_count=data.get("attending_count", 0),
                interested_count=data.get("interested_count", 0),
            )
            
        except Exception as e:
            logger.error(f"Error parsing event: {e}")
            return None
    
    async def is_available(self) -> bool:
        """Check if Facebook service is available (has valid token)."""
        return await self.oauth_manager.is_token_valid(OAuthService.FACEBOOK)

