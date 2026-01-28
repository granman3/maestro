"""News Service for Personal Assistant - Drudge Report RSS client."""

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

import aiohttp
import feedparser

from ..utils.config import Config
from ..utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class NewsStory:
    """News story data."""
    title: str
    link: str
    summary: Optional[str] = None
    published: Optional[datetime] = None
    source: str = "drudge_report"
    category: Optional[str] = None
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "link": self.link,
            "summary": self.summary,
            "published": self.published.isoformat() if self.published else None,
            "source": self.source,
            "category": self.category,
        }


class NewsService:
    """
    News service for world events from Drudge Report RSS.
    
    Features:
    - RSS feed parsing using feedparser
    - Dual output:
      1. Top 3 biggest stories for email
      2. LLM-filtered stories for Ghostwriter (tech/engineering relevant)
    - Story selection based on prominence
    """
    
    # Drudge Report RSS feed URL
    DRUDGE_RSS_URL = "https://feeds.feedburner.com/DrudgeReportFeed"
    
    # Alternative/backup feeds
    BACKUP_FEEDS = [
        "https://news.google.com/rss",
        "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml",
    ]
    
    def __init__(self, config: Config, llm_service: Optional[Any] = None):
        """
        Initialize news service.
        
        Args:
            config: Application configuration
            llm_service: LLM service for filtering tech stories
        """
        self.config = config
        self.llm_service = llm_service
    
    async def fetch_news(self) -> list[NewsStory]:
        """
        Fetch news stories from RSS feeds.
        
        Returns:
            List of NewsStory objects
        """
        stories = []
        
        # Try Drudge Report first
        try:
            drudge_stories = await self._fetch_rss(self.DRUDGE_RSS_URL)
            stories.extend(drudge_stories)
        except Exception as e:
            logger.error(f"Drudge RSS fetch failed: {e}")
        
        # If no stories, try backup feeds
        if not stories:
            for feed_url in self.BACKUP_FEEDS:
                try:
                    backup_stories = await self._fetch_rss(feed_url)
                    stories.extend(backup_stories)
                    if stories:
                        break
                except Exception as e:
                    logger.error(f"Backup feed {feed_url} failed: {e}")
        
        return stories
    
    async def _fetch_rss(self, url: str) -> list[NewsStory]:
        """Fetch and parse an RSS feed."""
        # feedparser is synchronous, so run in executor
        loop = asyncio.get_event_loop()
        
        # Fetch with timeout
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as response:
                if response.status != 200:
                    raise RuntimeError(f"RSS fetch failed: HTTP {response.status}")
                content = await response.text()
        
        # Parse RSS
        feed = await loop.run_in_executor(
            None,
            lambda: feedparser.parse(content)
        )
        
        stories = []
        for entry in feed.entries[:30]:  # Limit to 30 entries
            story = self._parse_entry(entry)
            if story:
                stories.append(story)
        
        return stories
    
    def _parse_entry(self, entry: Any) -> Optional[NewsStory]:
        """Parse RSS feed entry into NewsStory."""
        try:
            title = entry.get("title", "").strip()
            if not title:
                return None
            
            # Clean up title - remove Drudge Report metadata
            title = self._clean_title(title)
            
            link = entry.get("link", "")
            summary = entry.get("summary", entry.get("description", ""))
            
            # Clean up summary (remove HTML)
            if summary:
                summary = re.sub(r"<[^>]+>", "", summary).strip()
                summary = summary[:300] + "..." if len(summary) > 300 else summary
            
            # Parse published date
            published = None
            if "published_parsed" in entry and entry.published_parsed:
                try:
                    published = datetime(*entry.published_parsed[:6])
                except Exception:
                    pass
            
            return NewsStory(
                title=title,
                link=link,
                summary=summary or None,
                published=published,
            )
            
        except Exception as e:
            logger.error(f"Error parsing RSS entry: {e}")
            return None
    
    def _clean_title(self, title: str) -> str:
        """
        Clean up RSS feed title by removing metadata.
        
        Removes patterns like:
        - "(Main headline, 1st story, link)"
        - "Related stories:..."
        - Duplicate headlines
        """
        # First, remove "Related stories:" and everything after it (case-insensitive)
        related_match = re.search(r'Related\s+stories\s*:', title, re.IGNORECASE)
        if related_match:
            title = title[:related_match.start()].strip()
        
        # Remove any parentheses containing "Main headline" or metadata patterns
        # This catches: (Main headline, 1st story, link), (Main headline, 2nd story, link), etc.
        title = re.sub(r'\([^)]*Main\s+headline[^)]*\)', '', title, flags=re.IGNORECASE)
        title = re.sub(r'\([^)]*\d+\w*\s+story[^)]*link[^)]*\)', '', title, flags=re.IGNORECASE)
        title = re.sub(r'\([^)]*link[^)]*\d+\w*\s+story[^)]*\)', '', title, flags=re.IGNORECASE)
        
        # Remove any standalone metadata text (without parentheses)
        title = re.sub(r'Main\s+headline[^,)]*,\s*\d+\w*\s+story[^,)]*,\s*link', '', title, flags=re.IGNORECASE)
        
        # Handle duplicate headlines - split by newlines or multiple spaces
        # If we find the same headline twice, keep only the first
        parts = re.split(r'\n+|\s{2,}', title)
        if len(parts) > 1:
            first_part = parts[0].strip()
            if first_part and len(first_part) > 5:  # Only process if first part is substantial
                # Clean the first part
                first_clean = re.sub(r'\([^)]*Main\s+headline[^)]*\)', '', first_part, flags=re.IGNORECASE).strip()
                first_clean = re.sub(r'\([^)]*\d+\w*\s+story[^)]*link[^)]*\)', '', first_clean, flags=re.IGNORECASE).strip()
                first_norm = re.sub(r'\s+', ' ', first_clean.upper())
                
                # Check if any subsequent part is a duplicate
                found_duplicate = False
                for part in parts[1:]:
                    part_clean = part.strip()
                    if not part_clean:
                        continue
                    # Remove metadata from part
                    part_clean = re.sub(r'\([^)]*Main\s+headline[^)]*\)', '', part_clean, flags=re.IGNORECASE).strip()
                    part_clean = re.sub(r'\([^)]*\d+\w*\s+story[^)]*link[^)]*\)', '', part_clean, flags=re.IGNORECASE).strip()
                    if not part_clean:
                        continue
                    part_norm = re.sub(r'\s+', ' ', part_clean.upper())
                    # Check if this part is a duplicate (same or starts with first)
                    if first_norm and (part_norm == first_norm or part_norm.startswith(first_norm + ' ')):
                        found_duplicate = True
                        break
                    # If part contains metadata markers, it's likely a duplicate line
                    if re.search(r'Main\s+headline|Related\s+stories', part, re.IGNORECASE):
                        found_duplicate = True
                        break
                
                if found_duplicate:
                    title = first_clean
        
        # Final cleanup - remove any remaining metadata patterns
        title = re.sub(r'\([^)]*Main\s+headline[^)]*\)', '', title, flags=re.IGNORECASE)
        title = re.sub(r'\([^)]*\d+\w*\s+story[^)]*link[^)]*\)', '', title, flags=re.IGNORECASE)
        title = re.sub(r'Main\s+headline[^,)]*,\s*\d+\w*\s+story[^,)]*,\s*link', '', title, flags=re.IGNORECASE)
        title = re.sub(r'Related\s+stories\s*:.*$', '', title, flags=re.IGNORECASE)
        
        # Clean up any extra whitespace
        title = re.sub(r'\s+', ' ', title).strip()
        
        return title
    
    async def get_top_stories(self, count: int = 3) -> list[NewsStory]:
        """
        Get top N biggest/most important stories for email.
        
        Stories are selected based on:
        - Position in feed (earlier = more prominent)
        - Title characteristics (all caps, etc.)
        
        Args:
            count: Number of top stories to return
        
        Returns:
            List of top NewsStory objects
        """
        stories = await self.fetch_news()
        
        if not stories:
            return []
        
        # Score stories for prominence
        scored = []
        for i, story in enumerate(stories):
            score = self._calculate_prominence_score(story, i)
            scored.append((story, score))
        
        # Sort by score (descending) and take top N
        scored.sort(key=lambda x: x[1], reverse=True)
        return [s[0] for s in scored[:count]]
    
    def _calculate_prominence_score(self, story: NewsStory, position: int) -> float:
        """Calculate prominence score for a story."""
        score = 100.0 - (position * 2)  # Higher position = higher score
        
        title = story.title
        
        # Boost for all caps (Drudge style for big stories)
        if title.isupper():
            score += 30
        
        # Boost for certain keywords
        important_keywords = [
            "breaking", "exclusive", "urgent", "developing",
            "president", "war", "crisis", "emergency",
        ]
        title_lower = title.lower()
        for keyword in important_keywords:
            if keyword in title_lower:
                score += 15
                break
        
        # Boost for longer titles (more detail)
        if len(title) > 80:
            score += 5
        
        return max(0, score)
    
    async def get_tech_stories(self, count: int = 5) -> list[NewsStory]:
        """
        Get stories relevant to software engineering/technology.
        
        Uses LLM to filter and select relevant stories if available.
        
        Args:
            count: Maximum number of tech stories
        
        Returns:
            List of tech-relevant NewsStory objects
        """
        stories = await self.fetch_news()
        
        if not stories:
            return []
        
        # If no LLM, use keyword filtering
        if self.llm_service is None:
            return self._keyword_filter_tech(stories, count)
        
        # Use LLM to filter
        return await self._llm_filter_tech(stories, count)
    
    def _keyword_filter_tech(
        self,
        stories: list[NewsStory],
        count: int
    ) -> list[NewsStory]:
        """Filter stories by tech keywords."""
        tech_keywords = [
            "tech", "technology", "software", "ai", "artificial intelligence",
            "google", "apple", "microsoft", "amazon", "meta", "facebook",
            "startup", "silicon", "crypto", "bitcoin", "cyber", "hack",
            "programming", "developer", "cloud", "data", "privacy",
            "robot", "automation", "algorithm", "chip", "semiconductor",
        ]
        
        tech_stories = []
        for story in stories:
            title_lower = story.title.lower()
            summary_lower = (story.summary or "").lower()
            
            for keyword in tech_keywords:
                if keyword in title_lower or keyword in summary_lower:
                    tech_stories.append(story)
                    break
        
        return tech_stories[:count]
    
    async def _llm_filter_tech(
        self,
        stories: list[NewsStory],
        count: int
    ) -> list[NewsStory]:
        """Use LLM to filter and select tech-relevant stories."""
        try:
            # Build story list for LLM
            stories_text = "\n".join([
                f"{i+1}. {s.title}"
                for i, s in enumerate(stories[:20])  # Limit input
            ])
            
            prompt = f"""Analyze the following news headlines and identify those relevant to:
- Software engineering
- Technology industry
- Startups and entrepreneurship
- AI and machine learning

Headlines:
{stories_text}

Select ONLY stories that are clearly about technology, software, or the tech industry.
Exclude general news, politics, and recipes (even if they mention 'Apple').

You must output a JSON object with a key "relevant_indices" containing a list of the 1-based indices of relevant stories.
Example: {{ "relevant_indices": [1, 5, 12] }}
"""

            # Note: complete_json appends instructions to return valid JSON
            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt="You are filtering news for a software engineer. Select only directly relevant tech stories.",
                max_tokens=500,
            )
            
            indices = result.get("relevant_indices", [])
            tech_stories = []
            
            for idx in indices[:count]:
                if 1 <= idx <= len(stories):
                    tech_stories.append(stories[idx - 1])
            
            return tech_stories
            
        except Exception as e:
            logger.warning(f"LLM tech filtering failed (falling back to keywords): {e}")
            return self._keyword_filter_tech(stories, count)
    
    async def get_dual_output(self) -> dict[str, Any]:
        """
        Get dual output: top stories for email and tech stories for Ghostwriter.
        
        Returns:
            Dictionary with 'top_stories' and 'tech_stories' lists
        """
        # Fetch once, filter twice
        all_stories = await self.fetch_news()
        
        # Get top 3 for email
        scored = []
        for i, story in enumerate(all_stories):
            score = self._calculate_prominence_score(story, i)
            scored.append((story, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        top_stories = [s[0] for s in scored[:3]]
        
        # Get tech stories for Ghostwriter
        if self.llm_service:
            tech_stories = await self._llm_filter_tech(all_stories, 5)
        else:
            tech_stories = self._keyword_filter_tech(all_stories, 5)
        
        return {
            "top_stories": [s.to_dict() for s in top_stories],
            "tech_stories": [s.to_dict() for s in tech_stories],
            "total_fetched": len(all_stories),
        }

