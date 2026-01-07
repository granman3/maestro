"""Spiritual Agent for Project Athena."""

import json
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.scraper_service import ScraperService, ComeFollowMeLesson
from ..services.llm_service import LLMService
from ..utils.config import Config


# Fallback Come, Follow Me schedule (2026 - Old Testament)
# Old Testament 2026 starts December 29, 2025
CFM_SCHEDULE_2026 = {
    1: {"title": "Introduction to the Old Testament", "reference": "Introductory Materials"},
    2: {"title": "Moses 1; Abraham 3", "reference": "Moses 1:39"},
    3: {"title": "Genesis 1–2; Moses 2–3; Abraham 4–5", "reference": "Genesis 1:27"},
    4: {"title": "Genesis 3–4; Moses 4–5", "reference": "Genesis 3:15"},
    5: {"title": "Genesis 5; Moses 6", "reference": "Moses 6:59"},
    6: {"title": "Moses 7", "reference": "Moses 7:18"},
    7: {"title": "Genesis 6–11; Moses 8", "reference": "Genesis 6:22"},
    8: {"title": "Genesis 12–17; Abraham 1–2", "reference": "Genesis 12:2"},
    9: {"title": "Genesis 18–23", "reference": "Genesis 18:14"},
    10: {"title": "Genesis 24–33", "reference": "Genesis 28:15"},
    11: {"title": "Genesis 37–41", "reference": "Genesis 39:2"},
    12: {"title": "Genesis 42–50", "reference": "Genesis 45:5"},
    13: {"title": "Exodus 1–6", "reference": "Exodus 3:14"},
    14: {"title": "Easter", "reference": "Isaiah 53:5"},
    15: {"title": "Exodus 7–13", "reference": "Exodus 12:13"},
    16: {"title": "Exodus 14–18", "reference": "Exodus 14:13"},
    17: {"title": "Exodus 19–20; 24; 31–34", "reference": "Exodus 20:3"},
    18: {"title": "Exodus 35–40; Leviticus 1; 4; 16; 19", "reference": "Leviticus 19:2"},
    19: {"title": "Numbers 11–14; 20–24; 27", "reference": "Numbers 14:8"},
    20: {"title": "Deuteronomy 6–8; 15; 18; 29–30; 34", "reference": "Deuteronomy 6:5"},
    21: {"title": "Joshua 1–8; 23–24", "reference": "Joshua 1:9"},
    22: {"title": "Judges 2–4; 6–8; 13–16", "reference": "Judges 6:12"},
    23: {"title": "Ruth; 1 Samuel 1–7", "reference": "Ruth 1:16"},
    24: {"title": "1 Samuel 8–10; 13; 15–16", "reference": "1 Samuel 16:7"},
    25: {"title": "1 Samuel 17–18; 24–26; 2 Samuel 5–7", "reference": "1 Samuel 17:45"},
    26: {"title": "2 Samuel 11–12; 1 Kings 3; 6–9; 11", "reference": "1 Kings 8:27"},
    27: {"title": "1 Kings 12–13; 17–22", "reference": "1 Kings 18:39"},
    28: {"title": "2 Kings 2–7", "reference": "2 Kings 5:14"},
    29: {"title": "2 Kings 16–25", "reference": "2 Kings 23:25"},
    30: {"title": "2 Chronicles 14–20; 26; 30", "reference": "2 Chronicles 20:15"},
    31: {"title": "Ezra 1; 3–7; Nehemiah 2; 4–6; 8", "reference": "Nehemiah 8:8"},
    32: {"title": "Esther", "reference": "Esther 4:14"},
    33: {"title": "Job 1–3; 12–14; 19; 21–24; 38–40; 42", "reference": "Job 19:25"},
    34: {"title": "Psalms 1–2; 8; 19–33; 40; 46", "reference": "Psalms 23:1"},
    35: {"title": "Psalms 49–51; 61–66; 69–72; 77–78; 85–86", "reference": "Psalms 51:10"},
    36: {"title": "Psalms 102–3; 110; 116–19; 127–28; 135–39; 146–50", "reference": "Psalms 119:105"},
    37: {"title": "Proverbs 1–4; 15–16; 22; 31; Ecclesiastes 1–3; 11–12", "reference": "Proverbs 3:5"},
    38: {"title": "Isaiah 1–12", "reference": "Isaiah 1:18"},
    39: {"title": "Isaiah 13–14; 22; 24–30; 35", "reference": "Isaiah 29:14"},
    40: {"title": "Isaiah 40–49", "reference": "Isaiah 40:31"},
    41: {"title": "Isaiah 50–57", "reference": "Isaiah 53:5"},
    42: {"title": "Isaiah 58–66", "reference": "Isaiah 58:6"},
    43: {"title": "Jeremiah 1–3; 7; 16–18; 20", "reference": "Jeremiah 1:5"},
    44: {"title": "Jeremiah 31–33; 36–38; Lamentations 1; 3", "reference": "Jeremiah 31:33"},
    45: {"title": "Ezekiel 1–3; 33–34; 36–37; 47", "reference": "Ezekiel 36:26"},
    46: {"title": "Daniel 1–7", "reference": "Daniel 2:44"},
    47: {"title": "Hosea 1–6; 10–14; Joel", "reference": "Hosea 6:6"},
    48: {"title": "Amos; Obadiah; Jonah", "reference": "Jonah 4:11"},
    49: {"title": "Micah; Nahum; Habakkuk; Zephaniah", "reference": "Micah 6:8"},
    50: {"title": "Haggai 1–2; Zechariah 1–4; 7–14", "reference": "Zechariah 4:6"},
    51: {"title": "Malachi", "reference": "Malachi 3:10"},
    52: {"title": "Christmas", "reference": "Isaiah 9:6"},
}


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
    
    async def execute(self, **kwargs: Any) -> AgentOutput:
        """
        Execute spiritual agent to get this week's Come, Follow Me lesson.
        
        Returns:
            AgentOutput with lesson and scripture
        """
        try:
            # Get current week
            current_week = self._get_current_week()
            
            # Try to scrape lesson from LDS.org using week-based URL
            lesson = await self.scraper_service.scrape_come_follow_me(week=current_week)
            
            # Fall back to schedule if scraping fails
            if lesson is None or lesson.title == f"Come, Follow Me - Week {current_week}":
                lesson = self._get_lesson_from_schedule(current_week)
            
            # Get a related scripture verse
            scripture = await self._get_scripture(lesson)
            
            # Get highlight paragraph from lesson content
            highlight_paragraph = None
            if lesson:
                try:
                    # Fetch full lesson content
                    lesson_content = await self.scraper_service.get_lesson_full_content(lesson)
                    
                    if lesson_content:
                        # Get previous day's paragraph
                        previous_paragraph = self._get_previous_paragraph()
                        
                        # Use LLM to select interesting paragraph
                        highlight_paragraph = await self._get_interesting_paragraph(
                            lesson_content,
                            previous_paragraph
                        )
                    else:
                        self.logger.debug("Could not fetch full lesson content for highlight paragraph")
                except Exception as e:
                    self.logger.warning(f"Error getting highlight paragraph: {e}")
                    # Continue without highlight paragraph - not critical
            
            # Build output with scripture chapters
            data = {
                "week": current_week,
                "lesson": lesson.to_dict() if lesson else None,
                "scripture": scripture,
                "scripture_chapters": lesson.scripture_reference if lesson else None,  # Explicit chapter reference
                "summary": self._build_summary(lesson, scripture),
                "highlight_paragraph": highlight_paragraph,  # Add highlight paragraph
            }
            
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
    
    def _get_current_week(self) -> int:
        """
        Get current Come, Follow Me week number (1-52).
        Old Testament 2026 starts December 29, 2025.
        """
        today = date.today()
        
        # Old Testament 2026 starts December 29, 2025
        cfm_start = date(2025, 12, 29)
        
        # Calculate weeks since CFM start
        days_diff = (today - cfm_start).days
        
        if days_diff < 0:
            # Before CFM 2026 started, return week 1
            return 1
        
        # Calculate week number (1-52)
        week_number = (days_diff // 7) + 1
        
        # Cap at 52 weeks
        return min(week_number, 52)
    
    def _get_lesson_from_schedule(self, week: int) -> ComeFollowMeLesson:
        """Get lesson from static Old Testament 2026 schedule."""
        if week in CFM_SCHEDULE_2026:
            schedule = CFM_SCHEDULE_2026[week]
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
    
    async def _get_scripture(self, lesson: ComeFollowMeLesson) -> dict[str, Any]:
        """Get a scripture verse related to the lesson."""
        if not self.llm_service:
            return self._default_scripture(lesson)
        
        try:
            prompt = f"""Based on this Come, Follow Me lesson:
Title: {lesson.title}
Scripture Reference: {lesson.scripture_reference}

Provide ONE meaningful scripture verse that captures the essence of this lesson.
Include the verse reference and the full text.

Return JSON:
{{
  "reference": "Book Chapter:Verse (e.g., 'John 3:16')",
  "text": "The full verse text",
  "application": "A brief thought on how to apply this verse today (1-2 sentences)"
}}"""

            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt="You are a scripture study assistant. Provide accurate scripture quotes and practical applications.",
                max_tokens=300,
            )
            
            return result
            
        except Exception as e:
            self.logger.error(f"Scripture selection failed: {e}")
            return self._default_scripture(lesson)
    
    def _default_scripture(self, lesson: ComeFollowMeLesson) -> dict[str, Any]:
        """Return default scripture when LLM fails."""
        # Extract scripture chapters from the lesson reference
        scripture_chapters = lesson.scripture_reference
        
        return {
            "reference": scripture_chapters,
            "text": f"Study {scripture_chapters} from the Old Testament this week.",
            "application": f"Read and ponder {scripture_chapters}. Consider how these scriptures apply to your life today.",
            "chapters": scripture_chapters,  # Include the full chapter reference
        }
    
    def _build_summary(
        self,
        lesson: ComeFollowMeLesson,
        scripture: dict[str, Any]
    ) -> str:
        """Build a human-readable summary."""
        return (
            f"This week (Week {lesson.week}): {lesson.title}. "
            f"Scripture focus: {scripture.get('reference', lesson.scripture_reference)}"
        )
    
    def _get_previous_paragraph(self) -> Optional[str]:
        """
        Get previous day's highlight paragraph from archived state.
        
        Returns:
            Previous paragraph text if found, None otherwise
        """
        try:
            yesterday = date.today() - timedelta(days=1)
            archive_path = self.config.get_archive_path()
            archive_file = archive_path / f"daily_state_{yesterday.isoformat()}.json"
            
            if not archive_file.exists():
                self.logger.debug(f"No archived state found for {yesterday}")
                return None
            
            with open(archive_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # Extract highlight_paragraph from spiritual agent output
            spiritual_output = data.get("outputs", {}).get("spiritual", {})
            if spiritual_output:
                spiritual_data = spiritual_output.get("data", {})
                previous_paragraph = spiritual_data.get("highlight_paragraph")
                if previous_paragraph:
                    return previous_paragraph
            
            return None
            
        except Exception as e:
            self.logger.debug(f"Error loading previous paragraph: {e}")
            return None
    
    async def _get_interesting_paragraph(
        self,
        lesson_content: str,
        previous_paragraph: Optional[str]
    ) -> Optional[str]:
        """
        Use LLM to select the most interesting paragraph from lesson content.
        
        Args:
            lesson_content: Full lesson text content
            previous_paragraph: Previous day's paragraph to avoid (if any)
        
        Returns:
            Selected paragraph text, or None if LLM fails
        """
        if not self.llm_service:
            self.logger.warning("LLM service not available, cannot select interesting paragraph")
            return None
        
        try:
            # Build prompt
            prompt_parts = [
                "Read the following Come, Follow Me lesson content and select the ONE most interesting, insightful, or thought-provoking paragraph.",
                "",
                "Lesson Content:",
                lesson_content,
                "",
                "Instructions:",
                "1. Select exactly ONE complete paragraph from the lesson content above.",
                "2. Choose the paragraph that is most interesting, insightful, or thought-provoking.",
                "3. Return ONLY the paragraph text itself - do not add any commentary, explanation, or formatting.",
                "4. The paragraph should be complete and meaningful on its own.",
            ]
            
            if previous_paragraph:
                prompt_parts.extend([
                    "",
                    "IMPORTANT: The paragraph you select must be DIFFERENT from this previous paragraph:",
                    f'"{previous_paragraph}"',
                    "Make sure to select a different paragraph that has not been used before.",
                ])
            
            prompt = "\n".join(prompt_parts)
            
            system_prompt = (
                "You are a scripture study assistant. Your task is to identify the most "
                "interesting and insightful paragraph from Come, Follow Me lesson content. "
                "Return only the paragraph text, nothing else."
            )
            
            result = await self.llm_service.complete(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=500,
                temperature=0.7,
            )
            
            # Clean up the result - remove quotes, extra whitespace, etc.
            paragraph = result.strip()
            
            # Remove surrounding quotes if present
            if paragraph.startswith('"') and paragraph.endswith('"'):
                paragraph = paragraph[1:-1]
            elif paragraph.startswith("'") and paragraph.endswith("'"):
                paragraph = paragraph[1:-1]
            
            # Verify it's different from previous if provided
            if previous_paragraph:
                # Simple similarity check - if too similar, try to get a different one
                if paragraph.lower().strip() == previous_paragraph.lower().strip():
                    self.logger.warning("LLM returned same paragraph as previous, will skip")
                    return None
            
            return paragraph if paragraph else None
            
        except Exception as e:
            self.logger.error(f"Error selecting interesting paragraph: {e}")
            return None

