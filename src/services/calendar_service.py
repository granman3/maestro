"""Calendar Service for Personal Assistant - Google Calendar API client."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import aiohttp
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from ..utils.config import Config
from ..utils.logger import get_logger
from .oauth_manager import OAuthManager, OAuthService

logger = get_logger(__name__)


@dataclass
class CalendarEvent:
    """Calendar event data."""
    id: str
    summary: str
    start: datetime
    end: datetime
    location: Optional[str] = None
    description: Optional[str] = None
    is_all_day: bool = False
    attendees: list[str] = field(default_factory=list)
    status: str = "confirmed"
    
    def duration_minutes(self) -> int:
        """Get event duration in minutes."""
        return int((self.end - self.start).total_seconds() / 60)
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "summary": self.summary,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "location": self.location,
            "description": self.description,
            "is_all_day": self.is_all_day,
            "attendees": self.attendees,
            "status": self.status,
            "duration_minutes": self.duration_minutes(),
            "day_of_week": self.start.strftime("%A"),
        }


@dataclass
class FreeBlock:
    """Free time block between events."""
    start: datetime
    end: datetime
    duration_minutes: int
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "start_time": self.start.strftime("%H:%M"),
            "end_time": self.end.strftime("%H:%M"),
            "duration_minutes": self.duration_minutes,
        }


class CalendarService:
    """
    Google Calendar API client.
    
    Features:
    - Fetch events from Google Calendar
    - Identify free time blocks
    - Detect scheduling conflicts
    - Location detection for travel
    """
    
    def __init__(self, config: Config, oauth_manager: OAuthManager):
        """
        Initialize calendar service.
        
        Args:
            config: Application configuration
            oauth_manager: OAuth manager for token handling
        """
        self.config = config
        self.oauth_manager = oauth_manager
        self._service = None
    
    async def _get_service(self):
        """Get authenticated Google Calendar service."""
        token = await self.oauth_manager.get_access_token(OAuthService.GOOGLE_CALENDAR)
        
        credentials = Credentials(token=token)
        
        # Build service (this is synchronous, so we run in executor)
        # Disable cache to avoid deprecation warning about oauth2client<4.0.0
        loop = asyncio.get_event_loop()
        service = await loop.run_in_executor(
            None,
            lambda: build("calendar", "v3", credentials=credentials, cache_discovery=False)
        )
        return service
    
    async def get_events(
        self,
        days_ahead: int = 7,
        calendar_ids: Optional[list[str]] = None,
    ) -> list[CalendarEvent]:
        """
        Get calendar events for the specified period.
        
        Args:
            days_ahead: Number of days to look ahead
            calendar_ids: List of calendar IDs (defaults to config)
        
        Returns:
            List of CalendarEvent objects
        """
        if calendar_ids is None:
            calendar_ids = self.config.calendar_ids
        
        service = await self._get_service()
        
        # Time range
        now = datetime.now(timezone.utc)
        time_min = now.isoformat().replace('+00:00', 'Z')
        time_max = (now + timedelta(days=days_ahead)).isoformat().replace('+00:00', 'Z')
        
        all_events = []
        
        for calendar_id in calendar_ids:
            try:
                loop = asyncio.get_event_loop()
                events_result = await loop.run_in_executor(
                    None,
                    lambda cid=calendar_id: service.events().list(
                        calendarId=cid,
                        timeMin=time_min,
                        timeMax=time_max,
                        maxResults=100,
                        singleEvents=True,
                        orderBy="startTime",
                    ).execute()
                )
                
                events = events_result.get("items", [])
                
                for event in events:
                    parsed = self._parse_event(event)
                    if parsed:
                        all_events.append(parsed)
                        
            except HttpError as e:
                logger.error(f"Error fetching calendar {calendar_id}: {e}")
                continue
        
        # Sort by start time
        all_events.sort(key=lambda e: e.start)
        
        return all_events
    
    def _parse_event(self, event: dict[str, Any]) -> Optional[CalendarEvent]:
        """Parse Google Calendar event into CalendarEvent."""
        try:
            event_id = event.get("id", "")
            summary = event.get("summary", "No Title")
            
            # Handle all-day events vs timed events
            start_data = event.get("start", {})
            end_data = event.get("end", {})
            
            if "dateTime" in start_data:
                start = datetime.fromisoformat(start_data["dateTime"].replace("Z", "+00:00"))
                end = datetime.fromisoformat(end_data["dateTime"].replace("Z", "+00:00"))
                is_all_day = False
            else:
                # All-day event
                start = datetime.fromisoformat(start_data.get("date", ""))
                end = datetime.fromisoformat(end_data.get("date", ""))
                is_all_day = True
            
            # Remove timezone info for simplicity
            start = start.replace(tzinfo=None)
            end = end.replace(tzinfo=None)
            
            # Get attendees
            attendees = []
            for attendee in event.get("attendees", []):
                email = attendee.get("email", "")
                if email and not attendee.get("self", False):
                    attendees.append(email)
            
            return CalendarEvent(
                id=event_id,
                summary=summary,
                start=start,
                end=end,
                location=event.get("location"),
                description=event.get("description"),
                is_all_day=is_all_day,
                attendees=attendees,
                status=event.get("status", "confirmed"),
            )
            
        except (KeyError, ValueError, TypeError) as e:
            logger.error(f"Error parsing event - missing or invalid data: {e}")
            return None
        except Exception as e:
            logger.error(f"Error parsing event: {e}")
            return None
    
    async def get_free_blocks(
        self,
        date: Optional[datetime] = None,
        min_duration_minutes: int = 60,
        work_start_hour: int = 8,
        work_end_hour: int = 18,
    ) -> list[FreeBlock]:
        """
        Find free time blocks in the calendar.
        
        Args:
            date: Date to check (defaults to today)
            min_duration_minutes: Minimum block duration to include
            work_start_hour: Start of work day
            work_end_hour: End of work day
        
        Returns:
            List of FreeBlock objects
        """
        if date is None:
            date = datetime.now()
        
        # Get events for the day
        events = await self.get_events(days_ahead=1)
        
        # Filter to the specific date
        day_start = date.replace(hour=work_start_hour, minute=0, second=0, microsecond=0)
        day_end = date.replace(hour=work_end_hour, minute=0, second=0, microsecond=0)
        
        day_events = [
            e for e in events
            if not e.is_all_day and e.start.date() == date.date()
        ]
        
        # Sort by start time
        day_events.sort(key=lambda e: e.start)
        
        # Find free blocks
        free_blocks = []
        current_time = day_start
        
        for event in day_events:
            event_start = max(event.start, day_start)
            event_end = min(event.end, day_end)
            
            if event_start < day_start or event_start > day_end:
                continue
            
            # Check for free block before this event
            if current_time < event_start:
                duration = int((event_start - current_time).total_seconds() / 60)
                if duration >= min_duration_minutes:
                    free_blocks.append(FreeBlock(
                        start=current_time,
                        end=event_start,
                        duration_minutes=duration,
                    ))
            
            current_time = max(current_time, event_end)
        
        # Check for free block after last event
        if current_time < day_end:
            duration = int((day_end - current_time).total_seconds() / 60)
            if duration >= min_duration_minutes:
                free_blocks.append(FreeBlock(
                    start=current_time,
                    end=day_end,
                    duration_minutes=duration,
                ))
        
        return free_blocks
    
    async def detect_conflicts(
        self,
        events: Optional[list[CalendarEvent]] = None
    ) -> list[tuple[CalendarEvent, CalendarEvent]]:
        """
        Detect overlapping events (conflicts).
        
        Args:
            events: List of events to check (fetches if not provided)
        
        Returns:
            List of conflicting event pairs
        """
        if events is None:
            events = await self.get_events(days_ahead=1)
        
        # Filter out all-day events
        timed_events = [e for e in events if not e.is_all_day]
        timed_events.sort(key=lambda e: e.start)
        
        conflicts = []
        
        for i, event1 in enumerate(timed_events):
            for event2 in timed_events[i + 1:]:
                # Check if events overlap
                if event1.end > event2.start and event1.start < event2.end:
                    conflicts.append((event1, event2))
        
        return conflicts
    
    async def get_user_email(self) -> Optional[str]:
        """Get the email address of the authenticated user."""
        try:
            service = await self._get_service()
            loop = asyncio.get_event_loop()
            
            calendar = await loop.run_in_executor(
                None,
                lambda: service.calendars().get(calendarId="primary").execute()
            )
            
            return calendar.get("id")  # Primary calendar ID is the user's email
            
        except Exception as e:
            logger.error(f"Error getting user email: {e}")
            return None
    
    async def detect_travel_location(
        self,
        events: Optional[list[CalendarEvent]] = None
    ) -> Optional[str]:
        """
        Detect if user is traveling based on event locations.
        
        Args:
            events: List of events to analyze
        
        Returns:
            Detected travel location or None if at home
        """
        if events is None:
            events = await self.get_events(days_ahead=1)
        
        # Look for events with locations different from home
        home_location = self.config.location.lower()
        
        for event in events:
            if event.location:
                location_lower = event.location.lower()
                # Check if location appears to be different from home
                if home_location not in location_lower:
                    # Check for common travel indicators
                    if any(indicator in location_lower for indicator in 
                           ["airport", "hotel", "conference", "convention"]):
                        return event.location
        
        return None

