"""Spiritual Agent for Project Athena."""

import json
import asyncio
from pathlib import Path
from datetime import date, timedelta
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.scraper_service import ScraperService, ComeFollowMeLesson
from ..services.scripture_service import ScriptureService
from ..services.llm_service import LLMService
# Added aiohttp for scripture API
import aiohttp
import re
from ..utils.config import Config


from ..utils.helpers import get_cfm_week, load_cfm_schedule





class SpiritualAgent(BaseAgent):
    """
    Spiritual Agent - Provides Come, Follow Me lessons and scriptures.
    
    Features:
    - Current week's Come, Follow Me lesson
    - Related scripture verse selection
    - LDS.org scraping or fallback schedule
    - LLM-enhanced scripture selection
    """
    
    name = "spiritual"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
        scraper_service: Optional[ScraperService] = None,
    ):
        """
        Initialize Spiritual Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for scripture selection
            scraper_service: Scraper service for LDS.org
        """
        super().__init__(config, llm_service)
        self.scraper_service = scraper_service or ScraperService(config)
        self._scripture_cache = {}  # Simple in-memory cache
        self.cfm_schedule = load_cfm_schedule(config.data_path)
    
    async def execute(self, **kwargs: Any) -> AgentOutput:
        """
        Execute spiritual agent to get today's scripture Chunk and relevant General Conference talks.
        """
        try:
            # Get current week
            current_week = self._get_current_week()
            today = date.today()
            day_of_week = today.weekday() # 0=Monday

            # 1. Get Daily Scripture Assignment (Simple Section)
            scripture_service = kwargs.get('scripture_service')
            if not scripture_service:
                scripture_service = ScriptureService(self.config.data_path)

            daily_assignments = scripture_service.get_daily_chunks(current_week)
            # Ensure we don't index out of bounds
            todays_assignment = daily_assignments[day_of_week] if day_of_week < len(daily_assignments) else "Review and Ponder"

            # 2. Get 3 relevant General Conference Talks
            # First, determine the topic from the scripture
            topic_data = await self._analyze_scripture_topic(todays_assignment)
            topic = topic_data.get("topic", "Faith")
            
            # Search/Filter talks
            talks = await self._get_relevant_talks(topic, limit=3)

            # 3. Get generic Come Follow Me info for context (Optional, but good for metadata)
            lesson = self._get_lesson_from_schedule(current_week)

            # Build data payload
            # Build data payload
            data = {
                "week": current_week,
                "lesson": {
                    "title": lesson.title,
                    "summary": lesson.summary
                },
                "daily_scripture_ref": todays_assignment,
                "daily_scripture_text": scripture_text,
                "topic": topic,
                "talks": talks,
                "talk_search_url": f"https://www.churchofjesuschrist.org/search?q={topic}&lang=eng&type=talk"
            }
            
            # 1.5 Get Scripture Text
            # We already have the assignment string (e.g. "Genesis 1")
            # Now fetch the text
            scripture_text = await scripture_service.get_scripture_text(todays_assignment)
            
            # Format text for daily brief (Markdown)
            # Section 1: Scripture
            scripture_section = f"**Scripture of the Day:** {todays_assignment}\n\n{scripture_text}"
            
            # Section 2: Talks
            talks_section = f"**General Conference Talks on '{topic}':**\n"
            for talk in talks:
                talks_section += f"- [{talk['title']}]({talk['url']}) by {talk['speaker']}\n"
            
            if not talks:
                talks_section += f"_No specific talks found. [Search '{topic}' on LDS.org]({data['talk_search_url']})_"

            output_text = f"{scripture_section}\n\n{talks_section}"
            
            data["output_text"] = output_text

            return AgentOutput.success(
                agent_name=self.name,
                data=data,
            )
            
        except Exception as e:
            self.logger.error(f"Spiritual agent failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e),
            )

    async def _analyze_scripture_topic(self, scripture_ref: str) -> dict:
        """Analyze scripture to find the core principle/topic."""
        if not self.llm_service:
            return {"topic": "Jesus Christ"}

        try:
            prompt = f"""Identify the single most important spiritual topic or principle in this scripture reference: "{scripture_ref}".
            Examples: Faith, Prayer, Repentance, Service, Charity.
            
            Return JSON:
            {{ "topic": "Single Word Topic" }}"""
            
            result = await self.llm_service.complete_json(prompt, temperature=0.3, max_tokens=500)
            topic = result.get("topic", "Gospel")
            return {"topic": topic}
        except Exception as e:
            self.logger.warning(f"LLM Topic extraction failed: {e}")
            return {"topic": "Gospel"}

    async def _get_relevant_talks(self, topic: str, limit: int = 3) -> list[dict[str, str]]:
        """
        Find relevant General Conference talks for the topic using a local corpus match.
        """
        # 1. Get Corpus
        talks = await self._get_talk_corpus()
        if not talks:
            return []

        # 2. Filter talks by topic (Simple Keyword Match)
        # We look for the topic in the title or summary/speaker? Title is best signal.
        relevant_talks = [t for t in talks if topic.lower() in t['title'].lower()]
        
        # If we have enough, great. If not, try a broader search or LLM selection on a subset.
        if len(relevant_talks) < limit:
            # Fallback: Just random ones? Or rely on LLM to pick "closest" from a sample?
            # Let's try LLM selection if we have few results.
            # Sample 20 random talks to check relevance if keyword failed
            import random
            sample_candidates = random.sample(talks, min(len(talks), 20))
            
            candidates_str = "\n".join([f"{i}. {t['title']} ({t['speaker']})" for i, t in enumerate(sample_candidates)])
            
            prompt = f"""Topic: "{topic}"
            Which of the following talks are most relevant to this topic?
            {candidates_str}
            
            Return the IDs (indices) of up to {limit - len(relevant_talks)} talks as a JSON list of integers.
            Example: [0, 5]
            """
            try:
                if self.llm_service:
                    result = await self.llm_service.complete_json(prompt, temperature=0.1)
                    if isinstance(result, list):
                         for idx in result:
                             if isinstance(idx, int) and 0 <= idx < len(sample_candidates):
                                 relevant_talks.append(sample_candidates[idx])
            except Exception:
                pass

        # Removes duplicates
        unique_talks = []
        seen = set()
        for t in relevant_talks:
            if t['url'] not in seen:
                unique_talks.append(t)
                seen.add(t['url'])
                
        # Scramble/Randomize if we have many, to show variety? or Sort?
        # If strict match, keep them.
        
        # If still 0, grab random ones
        if not unique_talks:
            import random
            unique_talks = random.sample(talks, min(len(talks), limit))

        return unique_talks[:limit]

    async def _get_talk_corpus(self) -> list[dict[str, str]]:
        """Get recent General Conference talks (last 2 years), caching them in memory."""
        # Simple memory cache if agent instance persists
        if hasattr(self, "_talk_cache") and self._talk_cache:
            return self._talk_cache

        # Determine recent sessions
        today = date.today()
        year = today.year
        month = today.month
        
        sessions = []
        
        # Logic: Get last 4 available conferences (2 years)
        # Iterate backwards
        check_year = year
        check_month = 10 if month >= 10 else 4
        
        # Adjust start if we are effectively before April
        if month < 4:
            check_year = year - 1
            check_month = 10
            
        count = 0
        while count < 4:
            sessions.append((check_year, check_month))
            # Move back
            if check_month == 10:
                check_month = 4
            else:
                check_month = 10
                check_year -= 1
            count += 1
            
        all_talks = []
        for y, m in sessions:
            try:
                # We assume scraper service has this method
                talks = await self.scraper_service.scrape_general_conference_talks(y, m)
                all_talks.extend(talks)
            except Exception as e:
                self.logger.warning(f"Failed to scrape talks for {y}/{m}: {e}")
                
        # Cache if successful
        if all_talks:
            self._talk_cache = all_talks
            
        return all_talks
    
    def _get_current_week(self) -> int:
        """
        Get current Come, Follow Me week number (1-52).
        Old Testament 2026 starts December 29, 2025.
        """
        return get_cfm_week()
    
    def _get_lesson_from_schedule(self, week: int) -> ComeFollowMeLesson:
        """Get lesson from static Old Testament 2026 schedule."""
        if week in self.cfm_schedule:
            schedule = self.cfm_schedule[week]
            return ComeFollowMeLesson(
                week=week,
                title=schedule["title"],
                scripture_reference=schedule["reference"],
                summary=f"This week's reading: {schedule['title']} - {schedule['reference']}",
                url="https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-old-testament-2026?lang=eng",
            )
        
        # Generic fallback
        return ComeFollowMeLesson(
            week=week,
            title=f"Come, Follow Me - Week {week}",
            scripture_reference="See churchofjesuschrist.org",
            summary="Check the official Come, Follow Me manual for this week's lesson",
            url="https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-old-testament-2026?lang=eng",
        )
    
    
    def _build_summary(
        self,
        lesson: ComeFollowMeLesson,
        scripture: dict[str, Any]
    ) -> str:
        """Build a human-readable summary."""
        scripture_ref = scripture.get('reference', lesson.scripture_reference) if scripture else lesson.scripture_reference
        return (
            f"This week (Week {lesson.week}): {lesson.title}. "
            f"Scripture focus: {scripture_ref}"
        )
