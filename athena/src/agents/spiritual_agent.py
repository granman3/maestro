"""Spiritual Agent for Project Athena."""

import json
import asyncio
from pathlib import Path
from datetime import date, timedelta
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.scraper_service import ScraperService, ComeFollowMeLesson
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
        Execute spiritual agent to get this week's Come, Follow Me lesson chunk.
        
        Returns:
            AgentOutput with lesson chunk and relevant scriptures
        """
        try:
            # Get current week
            current_week = self._get_current_week()
            
            # Try to scrape lesson from LDS.org using week-based URL
            lesson = await self.scraper_service.scrape_come_follow_me(week=current_week)
            
            # Fall back to schedule if scraping fails
            if lesson is None or lesson.title == f"Come, Follow Me - Week {current_week}":
                lesson = self._get_lesson_from_schedule(current_week)
            
            # Get or generate chunks for this week
            chunks = await self._get_chunks_for_week(current_week, lesson)
            
            # Get day of week (0=Monday, 6=Sunday)
            today = date.today()
            day_of_week = today.weekday()
            
            # Get chunk for today
            chunk_data = self._get_chunk_for_day(current_week, day_of_week, chunks)
            
            # Get scriptures for this chunk
            scriptures = await self._get_scriptures_for_chunk(chunk_data, lesson)
            
            # --- NEW: Daily Scripture Reading ---
            daily_scripture_ref = "No scripture assigned"
            daily_scripture_text = ""
            
            if lesson and lesson.scripture_reference:
                try:
                    # 1. Parse all chapters for the week
                    all_chapters = self._parse_scripture_chapters(lesson.scripture_reference)
                    
                    # 2. Get today's assigned chapter(s)
                    todays_chapters = self._get_daily_scripture_assignment(all_chapters, day_of_week)
                    
                    if todays_chapters:
                        daily_scripture_ref = "; ".join([f"{c['book']} {c['chapter']}" for c in todays_chapters])
                        
                        # 3. Fetch text for these chapters (Parallel)
                        tasks = [self._fetch_scripture_text(c['book'], c['chapter']) for c in todays_chapters]
                        results = await asyncio.gather(*tasks, return_exceptions=True)
                        
                        texts = []
                        for i, result in enumerate(results):
                            chap = todays_chapters[i]
                            if isinstance(result, Exception):
                                self.logger.error(f"Error fetching {chap['book']} {chap['chapter']}: {result}")
                                continue
                                
                            if result:
                                texts.append(f"**{chap['book']} {chap['chapter']}**\n{result}")
                                
                        daily_scripture_text = "\n\n".join(texts)
                        
                        # Fallback if text is empty but we have chapters
                        if not daily_scripture_text and todays_chapters:
                            daily_scripture_text = "Please read the assigned chapters in your scriptures."

                except Exception as e:
                    self.logger.error(f"Error fetching daily scripture: {e}")
                    daily_scripture_text = "Could not fetch scripture text."

            # Build output with chunk data
            data = {
                "week": current_week,
                "lesson": lesson.to_dict() if lesson else None,
                "chunk_index": chunk_data.get("index", 0),
                "chunk_text": chunk_data.get("text", ""),
                "scriptures": scriptures,
                "total_chunks": len(chunks),
                "progress": f"Chunk {chunk_data.get('index', 0) + 1} of {len(chunks)}",
                "scripture_chapters": lesson.scripture_reference if lesson else None,
                "summary": self._build_summary(lesson, scriptures[0] if scriptures else {}),
                # New fields for daily scripture reading
                "daily_scripture_ref": daily_scripture_ref,
                "daily_scripture_text": daily_scripture_text,
                # Keep backward compatibility
                "highlight_paragraph": chunk_data.get("text", ""),
                "scripture": scriptures[0] if scriptures else {},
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
    
    async def _get_chunks_for_week(
        self,
        week: int,
        lesson: ComeFollowMeLesson
    ) -> list[dict[str, Any]]:
        """
        Get chunks for the week, using cache if available.
        
        Args:
            week: Week number
            lesson: ComeFollowMeLesson object
            
        Returns:
            List of chunk dictionaries
        """
        # Try to load cached chunks
        cached_chunks = self._load_cached_chunks(week)
        if cached_chunks:
            self.logger.debug(f"Using cached chunks for week {week}")
            return cached_chunks
        
        # Generate chunks if not cached
        try:
            # Fetch full lesson content
            lesson_content = await self.scraper_service.get_lesson_full_content(lesson)
            
            if not lesson_content:
                self.logger.warning("Could not fetch lesson content, using fallback")
                # Fallback to meaningful chunks from lesson info
                # Create 5-7 chunks based on the lesson title and scripture reference
                chunks = self._create_fallback_chunks(lesson)
                return chunks
            
            # Break lesson into chunks using LLM
            chunks = await self._break_lesson_into_chunks(lesson_content, lesson)
            
            # Cache the chunks
            self._save_cached_chunks(week, chunks)
            
            return chunks
            
        except Exception as e:
            self.logger.error(f"Error generating chunks: {e}")
            # Fallback to meaningful chunks
            return self._create_fallback_chunks(lesson)
    
    async def _break_lesson_into_chunks(
        self,
        lesson_content: str,
        lesson: ComeFollowMeLesson
    ) -> list[dict[str, Any]]:
        """
        Break lesson content into 5-7 meaningful chunks using LLM.
        
        Args:
            lesson_content: Full lesson text content
            lesson: ComeFollowMeLesson object for context
            
        Returns:
            List of chunk dictionaries with text and suggested scripture references
        """
        if not self.llm_service:
            self.logger.warning("LLM service not available, using simple paragraph splitting")
            return self._simple_paragraph_split(lesson_content, lesson)
        
        try:
            prompt = f"""Break the following Come, Follow Me lesson into 5-7 meaningful chunks.
Each chunk should be 1-3 paragraphs that form a complete thought or concept.

Lesson Title: {lesson.title}
Scripture Reference: {lesson.scripture_reference}

Lesson Content:
{lesson_content}

Instructions:
1. Break the lesson into 5-7 chunks based on natural content divisions
2. Each chunk should be 1-3 paragraphs that form a complete thought
3. Ensure chunks are roughly equal in substance
4. Each chunk should be meaningful and standalone

Return JSON array:
[
  {{
    "index": 0,
    "text": "First chunk text (1-3 paragraphs)",
    "scripture_reference": "Suggested scripture reference for this chunk (optional)"
  }},
  {{
    "index": 1,
    "text": "Second chunk text...",
    "scripture_reference": "..."
  }}
]

Return ONLY the JSON array, no other text."""

            system_prompt = (
                "You are a scripture study assistant. Your task is to break Come, Follow Me "
                "lessons into digestible daily chunks. Each chunk should be meaningful and "
                "complete on its own."
            )
            
            # Use retry_count=1 for fast failure and early fallback
            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=4000,
                temperature=0.3,
                retry_count=1,  # Reduced retries for faster fallback
            )
            
            # Handle both list and dict with 'chunks' key
            if isinstance(result, list):
                chunks = result
            elif isinstance(result, dict) and "chunks" in result:
                chunks = result["chunks"]
            else:
                self.logger.warning("Unexpected LLM response format, using fallback")
                return self._simple_paragraph_split(lesson_content, lesson)
            
            # Validate and clean chunks
            validated_chunks = []
            for i, chunk in enumerate(chunks):
                if isinstance(chunk, dict) and "text" in chunk:
                    validated_chunks.append({
                        "index": chunk.get("index", i),
                        "text": chunk["text"].strip(),
                        "scripture_reference": chunk.get("scripture_reference", lesson.scripture_reference),
                    })
            
            if not validated_chunks:
                self.logger.warning("No valid chunks generated, using fallback")
                return self._simple_paragraph_split(lesson_content, lesson)
            
            # Ensure we have at least 5 chunks, but not more than 7
            if len(validated_chunks) < 5:
                # Split larger chunks if needed
                validated_chunks = self._expand_chunks(validated_chunks, target_count=5)
            elif len(validated_chunks) > 7:
                # Merge smaller chunks if needed
                validated_chunks = self._merge_chunks(validated_chunks, target_count=7)
            
            return validated_chunks
            
        except (ValueError, RuntimeError) as e:
            error_msg = str(e)
            if "empty response" in error_msg.lower() or "Response length: 0" in error_msg:
                self.logger.warning(
                    f"Error breaking lesson into chunks: LLM returned empty response. "
                    f"Using fallback paragraph splitting."
                )
            elif "circuit breaker" in error_msg.lower():
                self.logger.warning(
                    f"Error breaking lesson into chunks: Circuit breaker is open. "
                    f"Using fallback paragraph splitting."
                )
            else:
                self.logger.warning(
                    f"Error breaking lesson into chunks: {type(e).__name__}: {error_msg[:200]}. "
                    f"Using fallback paragraph splitting."
                )
            return self._simple_paragraph_split(lesson_content, lesson)
        except Exception as e:
            self.logger.warning(f"Error breaking lesson into chunks: {type(e).__name__}: {e}. Using fallback.")
            return self._simple_paragraph_split(lesson_content, lesson)
    
    def _simple_paragraph_split(
        self,
        lesson_content: str,
        lesson: ComeFollowMeLesson
    ) -> list[dict[str, Any]]:
        """
        Fallback: Simple paragraph splitting when LLM fails.
        
        Args:
            lesson_content: Full lesson text
            lesson: ComeFollowMeLesson object
            
        Returns:
            List of chunk dictionaries
        """
        # Split by double newlines to get paragraphs
        paragraphs = [p.strip() for p in lesson_content.split('\n\n') if p.strip() and len(p.strip()) > 50]
        
        if not paragraphs:
            # Fallback to single chunk
            return [{
                "index": 0,
                "text": lesson_content[:1000] if len(lesson_content) > 1000 else lesson_content,
                "scripture_reference": lesson.scripture_reference,
            }]
        
        # Group paragraphs into 5-7 chunks
        target_chunks = min(max(5, len(paragraphs) // 3), 7)
        chunk_size = len(paragraphs) // target_chunks
        if chunk_size == 0:
            chunk_size = 1
        
        chunks = []
        for i in range(target_chunks):
            start_idx = i * chunk_size
            end_idx = start_idx + chunk_size if i < target_chunks - 1 else len(paragraphs)
            chunk_paragraphs = paragraphs[start_idx:end_idx]
            chunk_text = '\n\n'.join(chunk_paragraphs)
            
            chunks.append({
                "index": i,
                "text": chunk_text,
                "scripture_reference": lesson.scripture_reference,
            })
        
        return chunks
    
    def _expand_chunks(
        self,
        chunks: list[dict[str, Any]],
        target_count: int
    ) -> list[dict[str, Any]]:
        """Expand chunks by splitting larger ones to reach target count."""
        if len(chunks) >= target_count:
            return chunks
        
        expanded = []
        for chunk in chunks:
            text = chunk.get("text", "")
            # Split by paragraphs
            paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
            
            if len(paragraphs) > 1 and len(expanded) < target_count - 1:
                # Split this chunk
                mid = len(paragraphs) // 2
                expanded.append({
                    "index": len(expanded),
                    "text": '\n\n'.join(paragraphs[:mid]),
                    "scripture_reference": chunk.get("scripture_reference", ""),
                })
                expanded.append({
                    "index": len(expanded),
                    "text": '\n\n'.join(paragraphs[mid:]),
                    "scripture_reference": chunk.get("scripture_reference", ""),
                })
            else:
                expanded.append({
                    "index": len(expanded),
                    "text": text,
                    "scripture_reference": chunk.get("scripture_reference", ""),
                })
            
            if len(expanded) >= target_count:
                break
        
        # Update indices
        for i, chunk in enumerate(expanded):
            chunk["index"] = i
        
        return expanded[:target_count]
    
    def _merge_chunks(
        self,
        chunks: list[dict[str, Any]],
        target_count: int
    ) -> list[dict[str, Any]]:
        """Merge smaller chunks to reach target count."""
        if len(chunks) <= target_count:
            return chunks
        
        # Merge adjacent chunks
        merged = []
        chunk_size = len(chunks) // target_count
        
        for i in range(target_count):
            start_idx = i * chunk_size
            end_idx = start_idx + chunk_size if i < target_count - 1 else len(chunks)
            chunk_group = chunks[start_idx:end_idx]
            
            merged_text = '\n\n'.join([c.get("text", "") for c in chunk_group])
            merged.append({
                "index": i,
                "text": merged_text,
                "scripture_reference": chunk_group[0].get("scripture_reference", "") if chunk_group else "",
            })
        
        return merged
    
    def _get_chunk_for_day(
        self,
        week: int,
        day_of_week: int,
        chunks: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """
        Get the chunk for a specific day of the week.
        
        Args:
            week: Week number
            day_of_week: Day of week (0=Monday, 6=Sunday)
            chunks: List of available chunks
            
        Returns:
            Chunk dictionary for the day
        """
        if not chunks:
            return {
                "index": 0,
                "text": "No lesson content available.",
                "scripture_reference": "",
            }
        
        # Map day of week to chunk index (wrap if fewer chunks than days)
        chunk_index = day_of_week % len(chunks)
        
        # Get the chunk
        chunk = chunks[chunk_index].copy()
        chunk["index"] = chunk_index
        
        return chunk
    
    async def _get_scriptures_for_chunk(
        self,
        chunk: dict[str, Any],
        lesson: ComeFollowMeLesson
    ) -> list[dict[str, Any]]:
        """
        Get 1-3 relevant scripture verses for a chunk.
        
        Args:
            chunk: Chunk dictionary with text
            lesson: ComeFollowMeLesson object for context
            
        Returns:
            List of scripture dictionaries
        """
        if not self.llm_service:
            # Fallback to default scripture
            return []
        
        try:
            chunk_text = chunk.get("text", "")
            suggested_ref = chunk.get("scripture_reference", lesson.scripture_reference)
            
            prompt = f"""Based on this Come, Follow Me lesson chunk:

Lesson Title: {lesson.title}
Scripture Reference: {lesson.scripture_reference}

Chunk Content:
{chunk_text}

Select 1-3 relevant scripture verses that directly relate to this chunk's content.
Each verse should illuminate or support the concepts in the chunk.

Return JSON array:
[
  {{
    "reference": "Book Chapter:Verse (e.g., 'John 3:16')",
    "text": "The full verse text",
    "application": "A brief thought on how this verse applies to the chunk (1-2 sentences)"
  }}
]

Return ONLY the JSON array, no other text."""

            system_prompt = (
                "You are a scripture study assistant. Select relevant scripture verses that "
                "directly relate to and illuminate the lesson content. Provide accurate "
                "scripture quotes and practical applications."
            )
            
            # Use retry_count=1 for fast failure and early fallback
            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=800,
                temperature=0.5,
                retry_count=1,  # Reduced retries for faster fallback
            )
            
            # Handle both list and dict with 'scriptures' key
            if isinstance(result, list):
                scriptures = result
            elif isinstance(result, dict) and "scriptures" in result:
                scriptures = result["scriptures"]
            elif isinstance(result, dict) and "reference" in result:
                # Single scripture returned as dict
                scriptures = [result]
            else:
                self.logger.warning("Unexpected LLM response format for scriptures, using fallback")
                return []
            
            # Validate scriptures
            validated_scriptures = []
            for scripture in scriptures[:3]:  # Limit to 3
                if isinstance(scripture, dict) and "reference" in scripture:
                    validated_scriptures.append({
                        "reference": scripture.get("reference", ""),
                        "text": scripture.get("text", ""),
                        "application": scripture.get("application", ""),
                    })
            
            if not validated_scriptures:
                self.logger.warning("No valid scriptures generated, using fallback")
                return []
            
            return validated_scriptures
            
        except (ValueError, RuntimeError) as e:
            error_msg = str(e)
            if "empty response" in error_msg.lower() or "Response length: 0" in error_msg:
                self.logger.warning(
                    f"Error getting scriptures for chunk: LLM returned empty response. "
                    f"Using fallback default scripture."
                )
            elif "circuit breaker" in error_msg.lower():
                self.logger.warning(
                    f"Error getting scriptures for chunk: Circuit breaker is open. "
                    f"Using fallback default scripture."
                )
            else:
                self.logger.warning(
                    f"Error getting scriptures for chunk: {type(e).__name__}: {error_msg[:200]}. "
                    f"Using fallback default scripture."
                )
            return []
        except Exception as e:
            self.logger.warning(f"Error getting scriptures for chunk: {type(e).__name__}: {e}. Using fallback.")
            return []
    
    def _load_cached_chunks(self, week: int) -> Optional[list[dict[str, Any]]]:
        """
        Load cached chunks for a week from daily state.
        
        Args:
            week: Week number
            
        Returns:
            List of chunks if found, None otherwise
        """
        try:
            # Try current daily state first
            state_path = self.config.get_daily_state_path()
            if state_path.exists():
                with open(state_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                spiritual_output = data.get("outputs", {}).get("spiritual", {})
                if spiritual_output:
                    spiritual_data = spiritual_output.get("data", {})
                    cached_week = spiritual_data.get("cached_week")
                    cached_chunks = spiritual_data.get("cached_chunks")
                    
                    if cached_week == week and cached_chunks:
                        return cached_chunks
            
            # Try archived states from this week
            archive_path = self.config.get_archive_path()
            today = date.today()
            cfm_start = date(2025, 12, 29)
            week_start_date = cfm_start + timedelta(days=(week - 1) * 7)
            
            # Check a few days from this week
            for day_offset in range(7):
                check_date = week_start_date + timedelta(days=day_offset)
                if check_date > today:
                    break
                
                archive_file = archive_path / f"daily_state_{check_date.isoformat()}.json"
                if archive_file.exists():
                    with open(archive_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    
                    spiritual_output = data.get("outputs", {}).get("spiritual", {})
                    if spiritual_output:
                        spiritual_data = spiritual_output.get("data", {})
                        cached_week = spiritual_data.get("cached_week")
                        cached_chunks = spiritual_data.get("cached_chunks")
                        
                        if cached_week == week and cached_chunks:
                            return cached_chunks
            
            return None
            
        except Exception as e:
            self.logger.debug(f"Error loading cached chunks: {e}")
            return None
    
    def _create_fallback_chunks(self, lesson: ComeFollowMeLesson) -> list[dict[str, Any]]:
        """
        Create meaningful fallback chunks when lesson content isn't available.
        
        Args:
            lesson: ComeFollowMeLesson object
            
        Returns:
            List of chunk dictionaries with meaningful content
        """
        chunks = []
        
        # Create 5-7 chunks with meaningful prompts for study
        study_prompts = [
            f"Read {lesson.scripture_reference} and identify the main themes and principles taught.",
            f"Consider how the events and teachings in {lesson.scripture_reference} relate to your life today.",
            f"Look for examples of faith, obedience, and God's love in {lesson.scripture_reference}.",
            f"Reflect on how you can apply the principles from {lesson.scripture_reference} in your daily actions.",
            f"Study {lesson.scripture_reference} and identify questions you have or insights you gain.",
            f"Consider how the teachings in {lesson.scripture_reference} strengthen your testimony.",
            f"Look for ways to share what you learn from {lesson.scripture_reference} with others.",
        ]
        
        # Use lesson summary if available, otherwise use title
        intro_text = lesson.summary or f"This week we study {lesson.title} ({lesson.scripture_reference})."
        
        # First chunk: Introduction
        chunks.append({
            "index": 0,
            "text": f"{intro_text}\n\nThis week's focus: {lesson.scripture_reference}",
            "scripture_reference": lesson.scripture_reference,
        })
        
        # Add 4-6 more chunks with study prompts
        for i, prompt in enumerate(study_prompts[:6], start=1):
            chunks.append({
                "index": i,
                "text": prompt,
                "scripture_reference": lesson.scripture_reference,
            })
        
        return chunks[:7]  # Limit to 7 chunks
    
    def _save_cached_chunks(self, week: int, chunks: list[dict[str, Any]]) -> None:
        """
        Save chunks to daily state for caching.
        
        Args:
            week: Week number
            chunks: List of chunk dictionaries
        """
        try:
            state_path = self.config.get_daily_state_path()
            
            # Load existing state or create new
            if state_path.exists():
                with open(state_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            else:
                data = {
                    "date": date.today().isoformat(),
                    "outputs": {},
                }
            
            # Update spiritual agent output with cached chunks
            if "outputs" not in data:
                data["outputs"] = {}
            
            if "spiritual" not in data["outputs"]:
                data["outputs"]["spiritual"] = {"data": {}}
            
            spiritual_data["cached_week"] = week
            spiritual_data["cached_chunks"] = chunks
            
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            self.logger.warning(f"Failed to save chunks to cache: {e}")

    def _parse_scripture_chapters(self, reference_string: str) -> list[dict[str, Any]]:
        """
        Parse a scripture reference string into a list of chapters.
        Example: "Genesis 1-2; Moses 2; Abraham 4-5" -> 
        [
          {'book': 'Genesis', 'chapter': '1'}, 
          {'book': 'Genesis', 'chapter': '2'},
          {'book': 'Moses', 'chapter': '2'},
          ...
        ]
        """
        chapters = []
        # Split by semicolon to separate different book blocks
        if not reference_string:
            return []

        # e.g. "Genesis 1-2; Moses 2" -> ["Genesis 1-2", " Moses 2"]
        blocks = reference_string.split(';')
        
        for block in blocks:
            block = block.strip()
            if not block:
                continue
                
            # Regex to separate Book Name from Chapter Range
            # Pattern: (Book Name) (Range)
            # Handles "1 Nephi", "Genesis", etc.
            match = re.search(r"^((?:[1-4]\s)?[A-Za-z\s]+)\s+([0-9\-\u2013, :]+)$", block)
            if not match:
                # Could be single book/chapter like "Jacob 5"
                # Or parsing failed. Simple fallback for common format.
                parts = block.rsplit(' ', 1)
                if len(parts) == 2:
                    current_book = parts[0].strip()
                    ranges = parts[1].strip()
                else:
                    continue
            else:
                current_book = match.group(1).strip()
                ranges = match.group(2).strip()
            
            # Parse ranges: "1-2" or "1, 3" or "1–2"
            # Normalize dashes
            ranges = ranges.replace('\u2013', '-')
            
            range_parts = ranges.split(',')
            for part in range_parts:
                part = part.strip()
                if '-' in part:
                    try:
                        # Handle basic range "1-5"
                        if ':' not in part:
                            start, end = map(int, part.split('-'))
                            for i in range(start, end + 1):
                                chapters.append({'book': current_book, 'chapter': str(i)})
                        else:
                             # Handle "1:1-5" -> just chapter 1
                             chap = part.split(':')[0]
                             chapters.append({'book': current_book, 'chapter': chap})
                    except ValueError:
                         pass
                else:
                    chap = part
                    if ':' in chap:
                        chap = chap.split(':')[0]
                    chapters.append({'book': current_book, 'chapter': chap})
                    
        return chapters

    def _get_daily_scripture_assignment(self, all_chapters: list[dict], day_index: int) -> list[dict]:
        """
        Distribute chapters across the week and return today's assignment.
        day_index: 0=Monday, ... 6=Sunday
        """
        if not all_chapters:
            return []
            
        total_chapters = len(all_chapters)
        
        # Determine number of chapters for this day
        # Spread strategy:
        # Create a schedule list of length 7
        schedule = [[] for _ in range(7)]
        
        days_per_chap = 7 / total_chapters
        for i, chap in enumerate(all_chapters):
            start_day = int(i * days_per_chap)
            end_day = int((i + 1) * days_per_chap)
            
            # Ensure last chapter covers the rest of the week
            if i == total_chapters - 1:
                end_day = 7
            
            for day in range(start_day, end_day):
                if day < 7:
                    schedule[day].append(chap)
            
        return schedule[day_index]

    async def _fetch_scripture_text(self, book: str, chapter: str) -> Optional[str]:
        """
        Fetch scripture text from Open Scripture API.
        """
        volume_id = "oldtestament" # Default for 2026
        
        # normalize book id
        book_id = self._normalize_book_id(book)
        if not book_id:
            return None
            
        # Refine volume ID based on book
        if book_id in ["moses", "abraham", "josephsmith-history", "josephsmith-matthew", "articlesoffaith"]:
             volume_id = "pearl" # Pearl of Great Price
        elif book_id in ["1nephi", "2nephi", "jacob", "enos", "jarom", "omni", "wordsofmormon", "mosiah", "alma", "helaman", "3nephi", "4nephi", "mormon", "ether", "moroni"]:
             volume_id = "bookofmormon"
        elif book_id in ["matthew", "mark", "luke", "john", "acts", "romans", "1corinthians", "2corinthians", "galatians", "ephesians", "philippians", "colossians", "1thessalonians", "2thessalonians", "1timothy", "2timothy", "titus", "philemon", "hebrews", "james", "1peter", "2peter", "1john", "2john", "3john", "jude", "revelation"]:
             volume_id = "newtestament"
        elif book_id.startswith("dc") or book_id == "doctrineandcovenants":
             volume_id = "dc-testament" 
             
        # Check cache
        cache_key = f"{volume_id}:{book_id}:{chapter}"
        if cache_key in self._scripture_cache:
            return self._scripture_cache[cache_key]

        url = f"https://openscriptureapi.org/api/scriptures/v1/lds/en/volume/{volume_id}/{book_id}/{chapter}"
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=10) as response:
                    if response.status == 200:
                        data = await response.json()
                        # Extract text. API structure: chapter -> verses -> [list]
                        if "chapter" in data and "verses" in data["chapter"]:
                            verses = data["chapter"]["verses"]
                            
                            # Limit to 30 verses to avoid excessive output
                            limit = 30
                            original_count = len(verses)
                            if len(verses) > limit:
                                verses = verses[:limit]
                            
                            text_blocks = []
                            # API might not return verse numbers, so use index
                            for i, v in enumerate(verses, 1):
                                text_blocks.append(f"{i}. {v.get('text')}")
                            
                            result = "\n".join(text_blocks)
                            
                            if original_count > limit:
                                result += "\n\n... (reading truncated, see full chapter for more)"
                            
                            # Cache result
                            self._scripture_cache[cache_key] = result
                            return result
                        return None
                    else:
                        self.logger.warning(f"Failed to fetch scripture (Status {response.status}): {url}")
                        return None
        except Exception as e:
            self.logger.warning(f"Exception fetching scripture {book} {chapter}: {e}")
            return None

    def _normalize_book_id(self, book_name: str) -> str:
        """Convert '1 Nephi' to '1nephi', 'Genesis' to 'genesis'."""
        if not book_name:
            return ""
        
        # Remove spaces, lowercase
        normalized = book_name.lower().replace(" ", "")
        
        # Specific overrides/checks
        if "psalm" in normalized:
            normalized = "psalms"
            
        return normalized

