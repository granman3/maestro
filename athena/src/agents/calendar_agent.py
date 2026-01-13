"""Calendar Agent for Project Athena."""

from datetime import datetime
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.calendar_service import CalendarService
from ..services.oauth_manager import OAuthManager
from ..services.llm_service import LLMService
from ..utils.config import Config


class CalendarAgent(BaseAgent):
    """
    Calendar Agent - Analyzes schedule, priorities, and free blocks.
    
    Features:
    - Top 3 priorities (LLM-selected)
    - Free time block detection
    - Conflict identification
    - 7-day lookahead
    - Location/travel detection
    """
    
    name = "calendar"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
        oauth_manager: Optional[OAuthManager] = None,
        calendar_service: Optional[CalendarService] = None,
    ):
        """
        Initialize Calendar Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for priority analysis
            oauth_manager: OAuth manager (created if not provided)
            calendar_service: Calendar service (created if not provided)
        """
        super().__init__(config, llm_service)
        
        if oauth_manager is None:
            oauth_manager = OAuthManager(config)
        
        self.calendar_service = calendar_service or CalendarService(config, oauth_manager)
    
    async def execute(self, **kwargs: Any) -> AgentOutput:
        """
        Execute calendar agent to analyze schedule.
        
        Returns:
            AgentOutput with calendar analysis
        """
        try:
            # Get events for the week
            events = await self.calendar_service.get_events(days_ahead=7)
            
            # Get today's events
            today = datetime.now().date()
            today_events = [e for e in events if e.start.date() == today]
            
            # Get free blocks for today
            free_blocks = await self.calendar_service.get_free_blocks()
            
            # Detect conflicts
            conflicts = await self.calendar_service.detect_conflicts(today_events)
            
            # Detect travel location
            travel_location = await self.calendar_service.detect_travel_location(events)
            
            # Get LLM-analyzed priorities
            priorities = []
            if self.llm_service and events:
                priorities = await self._analyze_priorities(events)
            else:
                # Fallback to simple priority selection
                priorities = self._simple_priorities(today_events)
            
            # Build output data
            data = {
                "today_events": [e.to_dict() for e in today_events],
                "week_events": [e.to_dict() for e in events],
                "free_blocks": [b.to_dict() for b in free_blocks],
                "conflicts": [
                    {"event1": c[0].to_dict(), "event2": c[1].to_dict()}
                    for c in conflicts
                ],
                "priorities": priorities,
                "travel_location": travel_location,
                "summary": self._build_summary(today_events, free_blocks, conflicts),
            }
            
            if conflicts:
                return AgentOutput.partial(
                    agent_name=self.name,
                    data=data,
                    error=f"Found {len(conflicts)} scheduling conflict(s)",
                )
            
            return AgentOutput.success(
                agent_name=self.name,
                data=data,
            )
            
        except Exception as e:
            self.logger.error(f"Calendar agent failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e),
            )
    
    async def _analyze_priorities(self, events: list) -> list[dict[str, Any]]:
        """Use LLM to analyze and select top 3 priorities."""
        try:
            # Build event list for LLM
            events_text = "\n".join([
                f"- {e.summary} on {e.start.strftime('%A %Y-%m-%d at %H:%M')} "
                f"({e.duration_minutes()} min)"
                f"{' [ALL DAY]' if e.is_all_day else ''}"
                f"{' - ' + e.location if e.location else ''}"
                for e in events[:20]  # Limit to avoid token overflow
            ])
            
            prompt = f"""Analyze this week's calendar events and identify the TOP 3 priorities.
Consider:
- Time sensitivity (today's events are more urgent)
- Event type (meetings with others, deadlines, personal commitments)
- Duration and complexity
- Location requirements

Events:
{events_text}

Return a JSON array of the top 3 priorities with this structure:
[
  {{
    "event": "Event name",
    "reason": "Why this is a priority",
    "urgency": "high|medium|low",
    "preparation_needed": "Any prep work needed"
  }}
]"""

            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt="You are a productivity assistant analyzing calendar priorities. Be concise and practical.",
            )
            
            # Handle both dict with 'items' key and direct list
            priorities = []
            if isinstance(result, dict) and "items" in result:
                priorities = result["items"][:3]
            elif isinstance(result, list):
                priorities = result[:3]
            
            # Match priorities back to events to get dates
            for priority in priorities:
                event_name = priority.get("event", "")
                # Find matching event (case-insensitive, partial match)
                matching_event = None
                for event in events:
                    if event_name.lower() in event.summary.lower() or event.summary.lower() in event_name.lower():
                        matching_event = event
                        break
                
                if matching_event:
                    # Add date in YYYY-MM-DD format
                    priority["date"] = matching_event.start.strftime("%Y-%m-%d")
                    priority["day_of_week"] = matching_event.start.strftime("%A")
                else:
                    # If no match found, try to extract from reason or set to None
                    priority["date"] = None
                    priority["day_of_week"] = None
            
            return priorities
                
        except Exception as e:
            self.logger.error(f"Priority analysis failed: {e}")
            return self._simple_priorities(events)
    
    def _simple_priorities(self, events: list) -> list[dict[str, Any]]:
        """Simple priority selection without LLM."""
        today = datetime.now().date()
        
        # Sort by start time, prioritize today's events
        scored_events = []
        for event in events:
            score = 0
            if event.start.date() == today:
                score += 100
            if event.attendees:
                score += 50  # Events with attendees are often more important
            if not event.is_all_day:
                score += 25  # Timed events over all-day
            scored_events.append((event, score))
        
        scored_events.sort(key=lambda x: (-x[1], x[0].start))
        
        priorities = []
        for event, _ in scored_events[:3]:
            priorities.append({
                "event": event.summary,
                "reason": "Upcoming event" if event.start.date() == today else "This week",
                "urgency": "high" if event.start.date() == today else "medium",
                "preparation_needed": "",
                "date": event.start.strftime("%Y-%m-%d"),
                "day_of_week": event.start.strftime("%A"),
            })
        
        return priorities
    
    def _build_summary(
        self,
        today_events: list,
        free_blocks: list,
        conflicts: list
    ) -> str:
        """Build a human-readable schedule summary."""
        parts = []
        
        # Event count
        event_count = len([e for e in today_events if not e.is_all_day])
        if event_count == 0:
            parts.append("No meetings scheduled today.")
        elif event_count == 1:
            parts.append("1 meeting scheduled today.")
        else:
            parts.append(f"{event_count} meetings scheduled today.")
        
        # Free time
        total_free = sum(b.duration_minutes for b in free_blocks)
        if total_free > 0:
            hours = total_free // 60
            mins = total_free % 60
            if hours > 0:
                parts.append(f"{hours}h {mins}m of free time available.")
            else:
                parts.append(f"{mins} minutes of free time available.")
        else:
            parts.append("No significant free blocks today.")
        
        # Conflicts
        if conflicts:
            parts.append(f"⚠️ {len(conflicts)} scheduling conflict(s) detected!")
        
        return " ".join(parts)

