"""Event Scout Agent for Project Athena."""

from dataclasses import dataclass
from datetime import datetime, date
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.scraper_service import ScraperService, ScrapedEvent
from ..services.facebook_service import FacebookService, FacebookEvent
from ..services.oauth_manager import OAuthManager
from ..services.llm_service import LLMService
from ..utils.config import Config


@dataclass
class RelevantEvent:
    """Event with relevance scoring."""
    title: str
    date: Optional[datetime]
    location: Optional[str]
    description: Optional[str]
    url: Optional[str]
    source: str
    is_online: bool
    relevance_score: float = 0.0
    relevance_reason: Optional[str] = None
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "date": self.date.isoformat() if self.date else None,
            "location": self.location,
            "description": self.description,
            "url": self.url,
            "source": self.source,
            "is_online": self.is_online,
            "relevance_score": self.relevance_score,
            "relevance_reason": self.relevance_reason,
        }


class EventScoutAgent(BaseAgent):
    """
    Event Scout Agent - Discovers relevant tech/networking events.
    
    Features:
    - Multi-source event discovery (Meetup, Luma, Silicon Slopes, Facebook)
    - Keyword filtering (Rust, Network+, Startups)
    - Location filtering (Lehi or Online)
    - LLM-based relevance analysis
    - Cross-source deduplication
    """
    
    name = "event_scout"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
        oauth_manager: Optional[OAuthManager] = None,
        scraper_service: Optional[ScraperService] = None,
        facebook_service: Optional[FacebookService] = None,
    ):
        """
        Initialize Event Scout Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for relevance analysis
            oauth_manager: OAuth manager (created if not provided)
            scraper_service: Scraper service (created if not provided)
            facebook_service: Facebook service (created if not provided)
        """
        super().__init__(config, llm_service)
        
        if oauth_manager is None:
            oauth_manager = OAuthManager(config)
        
        self.oauth_manager = oauth_manager
        self.scraper_service = scraper_service or ScraperService(config)
        self.facebook_service = facebook_service or FacebookService(config, oauth_manager)
        
        # Keywords from config
        self.keywords = config.event_keywords
        self.location = config.location
    
    async def execute(self, **kwargs: Any) -> AgentOutput:
        """
        Execute event scout to discover relevant events.
        
        Returns:
            AgentOutput with event recommendations
        """
        try:
            all_events = []
            errors = []
            
            # Scrape Silicon Slopes events
            try:
                ss_events = await self.scraper_service.scrape_silicon_slopes_events(
                    keywords=self.keywords
                )
                all_events.extend([
                    self._convert_scraped_event(e) for e in ss_events
                ])
            except Exception as e:
                errors.append(f"Silicon Slopes: {e}")
                self.logger.error(f"Silicon Slopes scrape failed: {e}")
            
            # Scrape Luma events
            try:
                luma_events = await self.scraper_service.scrape_luma_events(
                    location=self.location,
                    keywords=self.keywords,
                )
                all_events.extend([
                    self._convert_scraped_event(e) for e in luma_events
                ])
            except Exception as e:
                errors.append(f"Luma: {e}")
                self.logger.error(f"Luma scrape failed: {e}")
            
            # Get Facebook events (if available)
            if await self.facebook_service.is_available():
                try:
                    fb_events = await self._get_facebook_events()
                    all_events.extend(fb_events)
                except Exception as e:
                    errors.append(f"Facebook: {e}")
                    self.logger.error(f"Facebook events failed: {e}")
            
            # Deduplicate events
            all_events = self._deduplicate_events(all_events)
            
            # Filter by location (Lehi or Online)
            filtered_events = self._filter_by_location(all_events)
            
            # Score relevance using LLM
            if self.llm_service and filtered_events:
                filtered_events = await self._score_relevance(filtered_events)
            
            # Sort by relevance and take top 2
            filtered_events.sort(key=lambda e: e.relevance_score, reverse=True)
            top_events = filtered_events[:2]
            
            # Build output
            data = {
                "events": [e.to_dict() for e in top_events],
                "total_found": len(all_events),
                "after_filtering": len(filtered_events),
                "keywords": self.keywords,
                "location_filter": self.location,
                "summary": self._build_summary(top_events),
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
            self.logger.error(f"Event scout agent failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e),
            )
    
    def _convert_scraped_event(self, event: ScrapedEvent) -> RelevantEvent:
        """Convert ScrapedEvent to RelevantEvent."""
        return RelevantEvent(
            title=event.title,
            date=event.date,
            location=event.location,
            description=event.description,
            url=event.url,
            source=event.source,
            is_online=event.is_online,
        )
    
    async def _get_facebook_events(self) -> list[RelevantEvent]:
        """Get events from Facebook."""
        events = []
        
        # Search for tech events
        for keyword in self.keywords[:3]:  # Limit API calls
            try:
                fb_events = await self.facebook_service.search_events(
                    query=keyword,
                    location=self.location,
                )
                
                for fb_event in fb_events:
                    events.append(RelevantEvent(
                        title=fb_event.name,
                        date=fb_event.start_time,
                        location=fb_event.location or fb_event.place_name,
                        description=fb_event.description,
                        url=f"https://facebook.com/events/{fb_event.id}",
                        source="facebook",
                        is_online=fb_event.is_online,
                    ))
                    
            except Exception as e:
                self.logger.error(f"Facebook event search failed for '{keyword}': {e}")
        
        return events
    
    def _deduplicate_events(self, events: list[RelevantEvent]) -> list[RelevantEvent]:
        """Remove duplicate events across sources."""
        seen = {}
        unique = []
        
        for event in events:
            # Create a key from title (normalized) and approximate date
            title_key = event.title.lower().strip()
            date_key = event.date.strftime("%Y-%m-%d") if event.date else "no_date"
            key = f"{title_key}:{date_key}"
            
            if key not in seen:
                seen[key] = event
                unique.append(event)
            else:
                # If duplicate, prefer source with more info
                existing = seen[key]
                if event.description and not existing.description:
                    seen[key] = event
                    unique = [e if e != existing else event for e in unique]
        
        return unique
    
    def _filter_by_location(self, events: list[RelevantEvent]) -> list[RelevantEvent]:
        """Filter events by location (Lehi area or Online)."""
        filtered = []
        location_lower = self.location.lower()
        
        # Utah locations to accept
        utah_locations = ["lehi", "utah", "salt lake", "provo", "draper", "orem", "sandy"]
        
        for event in events:
            # Always include online events
            if event.is_online:
                filtered.append(event)
                continue
            
            # Check location
            event_location = (event.location or "").lower()
            
            # Check if location matches Utah area
            if any(loc in event_location for loc in utah_locations):
                filtered.append(event)
                continue
            
            # If no location specified, include it (might be local)
            if not event.location:
                filtered.append(event)
        
        return filtered
    
    async def _score_relevance(
        self,
        events: list[RelevantEvent]
    ) -> list[RelevantEvent]:
        """Use LLM to score event relevance."""
        if not events:
            return events
        
        # Build event list for LLM
        events_text = ""
        for i, event in enumerate(events[:10]):  # Limit to 10
            events_text += f"\n{i+1}. {event.title}"
            if event.description:
                events_text += f"\n   Description: {event.description[:200]}..."
            if event.location:
                events_text += f"\n   Location: {event.location}"
            events_text += f"\n   Online: {'Yes' if event.is_online else 'No'}"
        
        try:
            prompt = f"""Rate the relevance of these events for a software engineer interested in:
- Keywords: {', '.join(self.keywords)}
- Location: {self.location} or Online

Events:
{events_text}

Rate each event's relevance from 0-10 and explain briefly why.

Return JSON:
{{
  "ratings": [
    {{"index": 1, "score": <0-10>, "reason": "brief reason"}},
    ...
  ]
}}"""

            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt="You are helping a software engineer find relevant tech and networking events.",
                max_tokens=500,
            )
            
            # Apply scores
            ratings = result.get("ratings", [])
            for rating in ratings:
                idx = rating.get("index", 0) - 1  # Convert to 0-based
                if 0 <= idx < len(events):
                    events[idx].relevance_score = float(rating.get("score", 0))
                    events[idx].relevance_reason = rating.get("reason", "")
            
        except Exception as e:
            self.logger.error(f"Relevance scoring failed: {e}")
            # Apply basic keyword scoring as fallback
            for event in events:
                score = 5.0  # Base score
                title_lower = event.title.lower()
                desc_lower = (event.description or "").lower()
                
                for keyword in self.keywords:
                    kw_lower = keyword.lower()
                    if kw_lower in title_lower:
                        score += 2.0
                    elif kw_lower in desc_lower:
                        score += 1.0
                
                if event.is_online:
                    score += 0.5
                
                event.relevance_score = min(10.0, score)
        
        return events
    
    def _build_summary(self, events: list[RelevantEvent]) -> str:
        """Build a human-readable event summary."""
        if not events:
            return "No relevant events found this week."
        
        parts = [f"Found {len(events)} relevant event(s):"]
        
        for event in events:
            date_str = event.date.strftime("%b %d") if event.date else "TBD"
            location_str = "Online" if event.is_online else (event.location or "TBD")
            parts.append(f"• {event.title} ({date_str}, {location_str})")
        
        return " ".join(parts)

