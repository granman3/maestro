"""Spiritual Agent for Personal Assistant."""

from datetime import date
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.scraper_service import ScraperService, ComeFollowMeLesson
from ..services.scripture_service import ScriptureService
from ..services.llm_service import LLMService
from ..utils.config import Config
from ..utils.helpers import get_cfm_week, load_cfm_schedule

class SpiritualAgent(BaseAgent):
    """
    Spiritual Agent - Provides Come, Follow Me lessons and scriptures.
    
    Features:
    1. Work Mon-Fri (Sat/Sun off)
    2. Get Daily Scripture from ScriptureService
    3. Use LLM to identify topic
    4. Provide General Conference talk recommendations
    """
    
    name = "spiritual"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
        scraper_service: Optional[ScraperService] = None,
    ):
        super().__init__(config, llm_service)
        self.scraper_service = scraper_service or ScraperService(config)
        self.cfm_schedule = load_cfm_schedule(config.data_path)
        self._topic_map: dict[str, str] = {}
    
    async def execute(self, **kwargs: Any) -> AgentOutput:
        """
        Execute spiritual agent logic with Topic Grounding RAG pipeline.
        """
        try:
            # Step A: Initialization (Lazy Load Topics)
            if not self._topic_map:
                self.logger.info("Initializing Gospel Topics Index...")
                self._topic_map = await self.scraper_service.scrape_gospel_topics_index()
                self.logger.info(f"Loaded {len(self._topic_map)} topics.")

            today = date.today()
            day_of_week = today.weekday() # 0=Monday, 6=Sunday

            # 1. Get Requirements (Early load for weekend context)
            current_week = get_cfm_week()
            lesson = self._get_lesson_from_schedule(current_week)

            # 2. Weekend Check
            if day_of_week > 4: # 5=Sat, 6=Sun
                return AgentOutput.success(
                    agent_name=self.name,
                    data={
                        "output_text": "No scripture assignment for the weekend. Enjoy your Sabbath!",
                        "is_weekend": True,
                        "week": current_week,
                        "lesson": lesson.to_dict(),
                        "topic": "Sabbath",  # Context for UI
                        "daily_scripture_text": "No specific assignment. Enjoy your Sabbath!"
                    }
                )

            # 3. Daily Routine
            scripture_service = kwargs.get('scripture_service') or ScriptureService(self.config.data_path, self.scraper_service)
            
            # Get Reference
            daily_chunks = scripture_service.get_daily_chunks(current_week)
            today_chunk = daily_chunks[day_of_week] if day_of_week < len(daily_chunks) else "Review"
            
            if not today_chunk or today_chunk == "Review previous readings":
                 scripture_text = "Review this week's readings."
                 # If reviewing, maybe pick a random topic or default?
                 # Let's fallback to "Faith" or similar if we can't classify text.
                 topic_name = "Faith"
                 topic_url = self._topic_map.get("Faith")
            else:
                 # 2. Fetch Text
                 scripture_text = await scripture_service.get_scripture_text(today_chunk)
                 
                 # 3. Classify (The "Brain")
                 topic_name = await self._classify_scripture_to_topic(scripture_text, list(self._topic_map.keys()))
                 topic_url = self._topic_map.get(topic_name)

            # 4. Retrieve Talks
            talks = []
            if topic_url:
                talks = await self.scraper_service.scrape_talks_by_topic_url(topic_url, limit=3)
            else:
                # Fallback if topic not found in map (should be rare if LLM uses provided list)
                self.logger.warning(f"Topic '{topic_name}' not found in map.")
                # Try a default
                default_url = self._topic_map.get("Faith")
                if default_url:
                    talks = await self.scraper_service.scrape_talks_by_topic_url(default_url, limit=3)

            # 5. Output
            output_text = self._format_output(today_chunk, scripture_text, topic_name, talks)
            
            data = {
                "week": current_week,
                "lesson": lesson.to_dict(),
                "daily_scripture_ref": today_chunk,
                "daily_scripture_text": scripture_text,
                "topic": topic_name,
                "talks": talks,
                "output_text": output_text
            }

            return AgentOutput.success(
                agent_name=self.name,
                data=data
            )
            
        except Exception as e:
            self.logger.error(f"Spiritual agent failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e)
            )

    async def _classify_scripture_to_topic(self, text: str, topic_list: list[str]) -> str:
        """
        Uses LLM to match scripture text to a single topic from the official list.
        """
        if not self.llm_service:
            return "Faith"
            
        # Optimization: Only send a subset of topics if the list is huge?
        # The list might be 100+ items. Sending all might be fine for context window, but let's try.
        # DeepSeek has 128k context, so list of strings is negligible.
        
        topics_str = ", ".join(topic_list)
        
        # Truncate text to avoid token limits if very long
        prompt = f"""
        Read these scripture verses:
        "{text[:2000]}"

        Here is a list of valid Gospel Topics:
        [{topics_str}]

        Task: Select the SINGLE topic from the provided list that is most central to these verses.
        Return JSON {{ "topic": "Exact Topic Name From List" }}
        """
        try:
            result = await self.llm_service.complete_json(prompt, temperature=0.1, max_tokens=100)
            selected_topic = result.get("topic", "Faith").strip()
            
            # Validation: Ensure it exists in our list (fuzzy match could handle minor hallucinations)
            if selected_topic not in topic_list:
                # Try simple normalization or fallback
                for t in topic_list:
                    if t.lower() == selected_topic.lower():
                        return t
                return "Faith" # Default if LLM hallucinates a non-existent topic
                
            return selected_topic
        except Exception as e:
            self.logger.warning(f"Topic classification failed: {e}")
            return "Jesus Christ"

    def _format_output(self, reference, text, topic, talks):
        """Creates the email content block."""
        # Section 1: Daily Scripture
        section_1 = f"## \U0001F4D6 Daily Scripture: {reference}\n\n_{text}_\n"
        
        # Section 2: General Conference
        section_2 = f"## \U0001F399 General Conference Talks ({topic})\n\n"
        
        if talks:
            for t in talks:
                # Expected keys from scraper: title, url, speaker
                title = t.get('title', 'Talk')
                url = t.get('url', '#')
                speaker = t.get('speaker', 'Unknown')
                section_2 += f"- [{title}]({url}) - {speaker}\n"
        else:
            section_2 += "No talks found for this topic.\n"
            
        return f"{section_1}\n{section_2}"

    def _get_lesson_from_schedule(self, week: int) -> ComeFollowMeLesson:
        """Get lesson from static schedule."""
        if week in self.cfm_schedule:
            schedule = self.cfm_schedule[week]
            return ComeFollowMeLesson(
                week=week,
                title=schedule["title"],
                scripture_reference=schedule["reference"],
                summary=f"This week's reading: {schedule['title']} - {schedule['reference']}",
                url="https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-old-testament-2026?lang=eng",
            )
        return ComeFollowMeLesson(
            week=week,
            title=f"Week {week}",
            scripture_reference="Unknown",
            summary="Check online",
            url="https://www.churchofjesuschrist.org"
        )
