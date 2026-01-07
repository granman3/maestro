"""Social Radar Agent for Project Athena."""

from dataclasses import dataclass
from datetime import datetime, date, timedelta
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.calendar_service import CalendarService, CalendarEvent
from ..services.facebook_service import FacebookService, FacebookBirthday
from ..services.oauth_manager import OAuthManager
from ..services.llm_service import LLMService
from ..utils.config import Config


@dataclass
class Birthday:
    """Unified birthday record from any source."""
    name: str
    date: date
    source: str  # "calendar" or "facebook"
    days_until: int
    suggestions: Optional[dict[str, Any]] = None
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "date": self.date.isoformat(),
            "source": self.source,
            "days_until": self.days_until,
            "suggestions": self.suggestions,
        }


class SocialRadarAgent(BaseAgent):
    """
    Social Radar Agent - Tracks birthdays and social occasions.
    
    Features:
    - Birthday detection from Google Calendar
    - Birthday detection from Facebook (if available)
    - 3-day lookahead for birthdays
    - Deduplication across sources
    - Gift/message suggestions via LLM
    """
    
    name = "social_radar"
    
    BIRTHDAY_KEYWORDS = ["birthday", "bday", "b-day", "🎂", "🎉"]
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
        oauth_manager: Optional[OAuthManager] = None,
        calendar_service: Optional[CalendarService] = None,
        facebook_service: Optional[FacebookService] = None,
    ):
        """
        Initialize Social Radar Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for suggestions
            oauth_manager: OAuth manager (created if not provided)
            calendar_service: Calendar service (created if not provided)
            facebook_service: Facebook service (created if not provided)
        """
        super().__init__(config, llm_service)
        
        if oauth_manager is None:
            oauth_manager = OAuthManager(config)
        
        self.oauth_manager = oauth_manager
        self.calendar_service = calendar_service or CalendarService(config, oauth_manager)
        self.facebook_service = facebook_service or FacebookService(config, oauth_manager)
    
    async def execute(
        self,
        days_ahead: int = 3,
        **kwargs: Any
    ) -> AgentOutput:
        """
        Execute social radar to find upcoming birthdays.
        
        Args:
            days_ahead: Number of days to look ahead (default: 3)
        
        Returns:
            AgentOutput with birthday data
        """
        try:
            birthdays = []
            errors = []
            
            # Get birthdays from calendar
            try:
                calendar_birthdays = await self._get_calendar_birthdays(days_ahead)
                birthdays.extend(calendar_birthdays)
            except Exception as e:
                errors.append(f"Calendar: {e}")
                self.logger.error(f"Calendar birthday fetch failed: {e}")
            
            # Get birthdays from Facebook (if available)
            if await self.facebook_service.is_available():
                try:
                    facebook_birthdays = await self._get_facebook_birthdays(days_ahead)
                    birthdays.extend(facebook_birthdays)
                except Exception as e:
                    errors.append(f"Facebook: {e}")
                    self.logger.error(f"Facebook birthday fetch failed: {e}")
            
            # Deduplicate birthdays
            birthdays = self._deduplicate_birthdays(birthdays)
            
            # Sort by days until
            birthdays.sort(key=lambda b: b.days_until)
            
            # Generate suggestions via LLM
            if self.llm_service and birthdays:
                birthdays = await self._add_suggestions(birthdays)
            
            # Build output
            data = {
                "birthdays": [b.to_dict() for b in birthdays],
                "count": len(birthdays),
                "lookahead_days": days_ahead,
                "summary": self._build_summary(birthdays),
            }
            
            if errors:
                return AgentOutput.partial(
                    agent_name=self.name,
                    data=data,
                    error="; ".join(errors),
                )
            
            return AgentOutput.success(
                agent_name=self.name,
                data=data,
            )
            
        except Exception as e:
            self.logger.error(f"Social radar agent failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e),
            )
    
    async def _get_calendar_birthdays(self, days_ahead: int) -> list[Birthday]:
        """Extract birthdays from calendar events."""
        events = await self.calendar_service.get_events(days_ahead=days_ahead)
        birthdays = []
        today = date.today()
        
        for event in events:
            # Check if event looks like a birthday
            if self._is_birthday_event(event):
                # Extract name from event
                name = self._extract_name_from_event(event)
                event_date = event.start.date()
                days_until = (event_date - today).days
                
                if 0 <= days_until <= days_ahead:
                    birthdays.append(Birthday(
                        name=name,
                        date=event_date,
                        source="calendar",
                        days_until=days_until,
                    ))
        
        return birthdays
    
    async def _get_facebook_birthdays(self, days_ahead: int) -> list[Birthday]:
        """Get birthdays from Facebook."""
        fb_birthdays = await self.facebook_service.get_upcoming_birthdays(days_ahead)
        birthdays = []
        today = date.today()
        
        for fb_bday in fb_birthdays:
            if fb_bday.birthday_date:
                # Adjust year to current/next year
                bday_date = fb_bday.birthday_date.replace(year=today.year)
                if bday_date < today:
                    bday_date = bday_date.replace(year=today.year + 1)
                
                days_until = (bday_date - today).days
                
                if 0 <= days_until <= days_ahead:
                    birthdays.append(Birthday(
                        name=fb_bday.name,
                        date=bday_date,
                        source="facebook",
                        days_until=days_until,
                    ))
        
        return birthdays
    
    def _is_birthday_event(self, event: CalendarEvent) -> bool:
        """Check if a calendar event represents a birthday."""
        # Check summary
        summary_lower = event.summary.lower()
        for keyword in self.BIRTHDAY_KEYWORDS:
            if keyword in summary_lower:
                return True
        
        # Check description
        if event.description:
            desc_lower = event.description.lower()
            for keyword in self.BIRTHDAY_KEYWORDS:
                if keyword in desc_lower:
                    return True
        
        return False
    
    def _extract_name_from_event(self, event: CalendarEvent) -> str:
        """Extract person's name from birthday event."""
        summary = event.summary
        
        # Common patterns: "John's Birthday", "Birthday - John", "John Birthday"
        for keyword in ["birthday", "bday", "b-day"]:
            summary_lower = summary.lower()
            keyword_pos = summary_lower.find(keyword)
            
            if keyword_pos != -1:
                # Try to extract name before or after the keyword
                before = summary[:keyword_pos].strip()
                after = summary[keyword_pos + len(keyword):].strip()
                
                # Clean up common separators
                before = before.rstrip("'s").rstrip("'").rstrip("-").rstrip(":").strip()
                after = after.lstrip("-").lstrip(":").strip()
                
                if before and before[0].isupper():
                    return before
                if after and after[0].isupper():
                    return after
        
        # Fallback to full summary
        return summary
    
    def _deduplicate_birthdays(self, birthdays: list[Birthday]) -> list[Birthday]:
        """Remove duplicate birthdays (same person from multiple sources)."""
        seen = {}  # name_lower -> Birthday
        
        for bday in birthdays:
            key = bday.name.lower()
            
            if key not in seen:
                seen[key] = bday
            else:
                # Prefer calendar over Facebook (more reliable date)
                existing = seen[key]
                if bday.source == "calendar" and existing.source == "facebook":
                    seen[key] = bday
        
        return list(seen.values())
    
    async def _add_suggestions(self, birthdays: list[Birthday]) -> list[Birthday]:
        """Add gift/message suggestions via LLM."""
        for birthday in birthdays:
            try:
                prompt = f"""Someone named {birthday.name} has a birthday in {birthday.days_until} days.
Generate a brief suggestion for acknowledging their birthday.

Return JSON with:
{{
  "message_idea": "A short, warm birthday message idea",
  "gift_ideas": ["idea1", "idea2"],
  "action": "What to do (e.g., 'Send a text', 'Call them', 'Post on social media')"
}}

Keep it simple and genuine."""

                result = await self.llm_service.complete_json(
                    prompt=prompt,
                    system_prompt="You are a thoughtful assistant helping with birthday wishes. Be warm but not over-the-top.",
                    max_tokens=200,
                )
                
                birthday.suggestions = result
                
            except Exception as e:
                self.logger.error(f"Failed to generate suggestions for {birthday.name}: {e}")
        
        return birthdays
    
    def _build_summary(self, birthdays: list[Birthday]) -> str:
        """Build a human-readable summary."""
        if not birthdays:
            return "No birthdays in the next few days."
        
        parts = []
        today_bdays = [b for b in birthdays if b.days_until == 0]
        tomorrow_bdays = [b for b in birthdays if b.days_until == 1]
        later_bdays = [b for b in birthdays if b.days_until > 1]
        
        if today_bdays:
            names = ", ".join(b.name for b in today_bdays)
            parts.append(f"🎂 TODAY: {names}")
        
        if tomorrow_bdays:
            names = ", ".join(b.name for b in tomorrow_bdays)
            parts.append(f"Tomorrow: {names}")
        
        if later_bdays:
            for b in later_bdays:
                parts.append(f"In {b.days_until} days: {b.name}")
        
        return " | ".join(parts)

