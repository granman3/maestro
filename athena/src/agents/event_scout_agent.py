"""Event Scout Agent for Project Athena."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.scraper_service import ScraperService, ScrapedEvent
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
    Event Scout Agent - Discovers relevant and interesting tech/networking events.
    
    Features:
    - Multi-source event discovery (Meetup, Luma, LinkedIn Events, Silicon Slopes, Utah Geek Events)
    - Keyword filtering (Rust, Network+, Startups)
    - Location filtering (Utah area or Online)
    - LLM-based relevance and interest analysis (combined scoring)
    - Cross-source deduplication
    - Returns top 5 most relevant and interesting events
    """
    
    name = "event_scout"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
        scraper_service: Optional[ScraperService] = None,
    ):
        """
        Initialize Event Scout Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for relevance analysis
            scraper_service: Scraper service (created if not provided)
        """
        super().__init__(config, llm_service)
        self.scraper_service = scraper_service or ScraperService(config)
        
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
            
            # Scrape Meetup events
            try:
                meetup_events = await self.scraper_service.scrape_meetup_events(
                    location=self.location,
                    keywords=self.keywords,
                )
                all_events.extend([
                    self._convert_scraped_event(e) for e in meetup_events
                ])
            except Exception as e:
                errors.append(f"Meetup: {e}")
                self.logger.error(f"Meetup scrape failed: {e}")
            
            # Scrape LinkedIn Events
            try:
                linkedin_events = await self.scraper_service.scrape_linkedin_events(
                    location=self.location,
                    keywords=self.keywords,
                )
                all_events.extend([
                    self._convert_scraped_event(e) for e in linkedin_events
                ])
            except Exception as e:
                errors.append(f"LinkedIn: {e}")
                self.logger.error(f"LinkedIn Events scrape failed: {e}")
            
            # Scrape Utah Geek Events
            try:
                utah_geek_events = await self.scraper_service.scrape_utah_geek_events(
                    keywords=self.keywords,
                )
                all_events.extend([
                    self._convert_scraped_event(e) for e in utah_geek_events
                ])
            except Exception as e:
                errors.append(f"Utah Geek Events: {e}")
                self.logger.error(f"Utah Geek Events scrape failed: {e}")
            
            # Deduplicate events
            all_events = self._deduplicate_events(all_events)
            
            # Filter by location (Lehi or Online)
            filtered_events = self._filter_by_location(all_events)
            
            # Score relevance using LLM
            if self.llm_service and filtered_events:
                filtered_events = await self._score_relevance(filtered_events)
            
            # Sort by relevance and take top 5
            filtered_events.sort(key=lambda e: e.relevance_score, reverse=True)
            top_events = filtered_events[:5]
            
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
        """Filter events by location (Utah area or Online)."""
        filtered = []
        location_lower = self.location.lower()
        
        # Expanded Utah locations to accept
        utah_locations = [
            "lehi", "utah", "salt lake", "provo", "draper", "orem", "sandy",
            "american fork", "lindon", "pleasant grove", "alpine", "highland",
            "spanish fork", "springville", "mapleton", "saratoga springs",
            "eagle mountain", "cedar hills", "bluffdale", "riverton", "herriman",
            "south jordan", "west jordan", "midvale", "murray", "taylorsville",
            "west valley", "kearns", "magna", "bountiful", "layton", "ogden",
            "logan", "st. george", "park city", "heber", "utah county",
            "salt lake county", "utah valley", "wasatch front"
        ]
        
        # Online event keywords
        online_keywords = ["online", "virtual", "zoom", "webinar", "remote", "livestream", "streaming"]
        
        for event in events:
            # Check if online event
            event_title = (event.title or "").lower()
            event_location = (event.location or "").lower()
            event_description = (event.description or "").lower()
            
            is_online_event = (
                event.is_online or
                any(kw in event_title for kw in online_keywords) or
                any(kw in event_location for kw in online_keywords) or
                any(kw in event_description for kw in online_keywords)
            )
            
            # Always include online events
            if is_online_event:
                # Update is_online flag if we detected it
                if not event.is_online:
                    event.is_online = True
                filtered.append(event)
                continue
            
            # Check location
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
        """Use LLM to score event relevance and interest."""
        if not events:
            return events
        
        # Limit to top 30 events for LLM processing
        events_to_score = events[:30]
        
        # Build event list for LLM
        events_text = ""
        for i, event in enumerate(events_to_score):
            events_text += f"\n{i+1}. {event.title}"
            if event.description:
                events_text += f"\n   Description: {event.description[:200]}..."
            if event.location:
                events_text += f"\n   Location: {event.location}"
            events_text += f"\n   Online: {'Yes' if event.is_online else 'No'}"
            events_text += f"\n   Source: {event.source}"
        
        # Try LLM scoring with reduced retries for faster fallback
        try:
            prompt = f"""Rate these events for a software engineer interested in:
- Keywords: {', '.join(self.keywords)}
- Location: {self.location} or Online

For each event, provide TWO scores (0-10 each):
1. RELEVANCE: How well does it match keywords, location, and professional interests?
2. INTERESTING: How novel, engaging, unique, or valuable is this event? Consider networking potential, learning opportunities, format, and uniqueness.

Events:
{events_text}

Return JSON:
{{
  "ratings": [
    {{
      "index": 1,
      "relevance_score": <0-10>,
      "interesting_score": <0-10>,
      "reason": "brief explanation combining both factors"
    }},
    ...
  ]
}}"""

            # Use retry_count=1 for fast failure and early fallback
            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt="You are helping a software engineer find both relevant AND interesting tech and networking events. Balance keyword matching with novelty and engagement.",
                max_tokens=800,
                retry_count=1,  # Reduced retries for faster fallback
            )
            
            # Apply scores with combined weighting
            ratings = result.get("ratings", [])
            for rating in ratings:
                idx = rating.get("index", 0) - 1  # Convert to 0-based
                if 0 <= idx < len(events_to_score):
                    relevance = float(rating.get("relevance_score", 0))
                    interesting = float(rating.get("interesting_score", 0))
                    
                    # Combined score: 60% relevance + 40% interesting
                    combined_score = (relevance * 0.6) + (interesting * 0.4)
                    
                    events_to_score[idx].relevance_score = combined_score
                    events_to_score[idx].relevance_reason = rating.get("reason", "")
            
        except (ValueError, RuntimeError) as e:
            # ValueError from LLMService indicates JSON parsing failure
            # RuntimeError indicates LLM service failure (empty response, API errors, etc.)
            error_msg = str(e)
            if "empty response" in error_msg.lower() or "Response length: 0" in error_msg:
                self.logger.warning(
                    f"Relevance scoring failed: LLM returned empty response. "
                    f"Falling back to keyword-based scoring immediately."
                )
            elif "circuit breaker" in error_msg.lower():
                self.logger.warning(
                    f"Relevance scoring skipped: Circuit breaker is open. "
                    f"Falling back to keyword-based scoring."
                )
            else:
                self.logger.warning(
                    f"Relevance scoring failed: {type(e).__name__}: {error_msg[:200]}. "
                    f"Falling back to keyword-based scoring."
                )
            # Apply basic keyword scoring as fallback
        except Exception as e:
            self.logger.warning(
                f"Relevance scoring failed: {type(e).__name__}: {e}. "
                f"Falling back to keyword-based scoring."
            )
            # Apply basic keyword scoring as fallback
        
        # Apply fallback scoring if LLM failed (check if any events still have default score)
        for event in events_to_score:
            if event.relevance_score == 0.0:  # Default score indicates fallback needed
                relevance_score = 5.0  # Base relevance
                interesting_score = 5.0  # Base interesting
                
                title_lower = event.title.lower()
                desc_lower = (event.description or "").lower()
                
                # Relevance scoring
                for keyword in self.keywords:
                    kw_lower = keyword.lower()
                    if kw_lower in title_lower:
                        relevance_score += 2.0
                    elif kw_lower in desc_lower:
                        relevance_score += 1.0
                
                # Interesting scoring (heuristics)
                if any(word in title_lower for word in ["workshop", "hackathon", "networking", "conference", "summit"]):
                    interesting_score += 1.5
                if event.is_online:
                    relevance_score += 0.5
                    interesting_score += 0.5  # Online events can be more accessible
                
                # Combined score
                combined_score = (relevance_score * 0.6) + (interesting_score * 0.4)
                event.relevance_score = min(10.0, combined_score)
                event.relevance_reason = f"Relevance: {relevance_score:.1f}, Interesting: {interesting_score:.1f} (fallback scoring)"
        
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

