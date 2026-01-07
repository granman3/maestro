"""Scraper Service for Project Athena - Web scraping utilities."""

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Any, Optional

import aiohttp
from bs4 import BeautifulSoup

from ..utils.config import Config
from ..utils.logger import get_logger

logger = get_logger(__name__)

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

# Try to import pypdf, but make it optional
try:
    from pypdf import PdfReader
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False
    logger.warning("pypdf not available. PDF fallback will be disabled.")


@dataclass
class ScrapedEvent:
    """Scraped event data."""
    title: str
    date: Optional[datetime]
    location: Optional[str]
    description: Optional[str]
    url: Optional[str]
    source: str
    is_online: bool = False
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "date": self.date.isoformat() if self.date else None,
            "location": self.location,
            "description": self.description,
            "url": self.url,
            "source": self.source,
            "is_online": self.is_online,
        }


@dataclass
class ComeFollowMeLesson:
    """Come, Follow Me lesson data."""
    week: int
    title: str
    scripture_reference: str
    summary: Optional[str] = None
    url: Optional[str] = None
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "week": self.week,
            "title": self.title,
            "scripture_reference": self.scripture_reference,
            "summary": self.summary,
            "url": self.url,
        }


class ScraperService:
    """
    Web scraping utilities.
    
    Features:
    - Meetup event scraping
    - LinkedIn Events scraping
    - Luma event scraping (including Utah-specific discover page)
    - Silicon Slopes event scraping
    - Utah Geek Events scraping
    - LDS.org Come, Follow Me scraping
    """
    
    # URLs
    LUMA_BASE_URL = "https://lu.ma"
    LUMA_UTAH_URL = "https://lu.ma/discover/utah"
    SILICON_SLOPES_URL = "https://www.siliconslopes.com/events"
    UTAH_GEEK_EVENTS_URL = "https://www.utahgeekevents.com"
    MEETUP_BASE_URL = "https://www.meetup.com"
    LINKEDIN_EVENTS_BASE_URL = "https://www.linkedin.com/events"
    LDS_CFM_URL = "https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-old-testament-2026?lang=eng"
    
    def __init__(self, config: Config):
        """Initialize scraper service."""
        self.config = config
        self.timeout = aiohttp.ClientTimeout(total=30)
        # PDF path for fallback
        self.cfm_pdf_path = config.base_path / "2026_come_follow_me_for_home_and_church_old_testament.pdf"
    
    async def _fetch_html(self, url: str) -> Optional[str]:
        """Fetch HTML content from URL."""
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            }
            
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.get(url, headers=headers) as response:
                    if response.status == 200:
                        return await response.text()
                    else:
                        logger.error(f"HTTP {response.status} fetching {url}")
                        return None
                        
        except Exception as e:
            logger.error(f"Error fetching {url}: {e}")
            return None
    
    async def scrape_luma_events(
        self,
        location: Optional[str] = None,
        keywords: Optional[list[str]] = None,
    ) -> list[ScrapedEvent]:
        """
        Scrape events from Luma.
        
        Args:
            location: Filter by location
            keywords: Filter by keywords
        
        Returns:
            List of ScrapedEvent objects
        """
        events = []
        
        # Try Luma discover/search pages, prioritizing Utah-specific URL
        search_urls = [
            self.LUMA_UTAH_URL,  # Utah-specific discover page
            f"{self.LUMA_BASE_URL}/discover",
            f"{self.LUMA_BASE_URL}/discover/events",
        ]
        
        # If keywords provided, try searching
        if keywords:
            query = "+".join(keywords[:2])
            search_urls.append(f"{self.LUMA_BASE_URL}/discover?q={query}")
        
        for url in search_urls:
            try:
                html = await self._fetch_html(url)
                if html:
                    parsed_events = self._parse_luma_events(html)
                    events.extend(parsed_events)
                    await asyncio.sleep(1)  # Rate limiting
                    if parsed_events:  # If we got results, don't try other URLs
                        break
            except Exception as e:
                logger.debug(f"Error fetching Luma URL {url}: {e}")
                continue
        
        # Filter by keywords if provided
        if keywords and events:
            keywords_lower = [k.lower() for k in keywords]
            events = [
                e for e in events
                if any(
                    kw in e.title.lower() or kw in (e.description or "").lower()
                    for kw in keywords_lower
                )
            ]
        
        return events
    
    def _parse_luma_events(self, html: str) -> list[ScrapedEvent]:
        """Parse Luma events from HTML."""
        events = []
        soup = BeautifulSoup(html, "lxml")
        
        # Luma event selectors - try multiple patterns
        event_selectors = [
            soup.find_all("div", class_=re.compile(r"event|card|listing", re.I)),
            soup.find_all("a", href=re.compile(r"/events/|/e/", re.I)),
        ]
        
        seen_urls = set()
        
        for selector_results in event_selectors:
            for element in selector_results[:15]:  # Limit to 15 events
                try:
                    # Find container
                    if element.name == "a":
                        container = element.find_parent(["div", "article"])
                        if not container:
                            container = element
                    else:
                        container = element
                    
                    # Extract title
                    title_elem = container.find(["h2", "h3", "h4", "a", "span"])
                    if not title_elem:
                        continue
                    
                    title = title_elem.get_text(strip=True)
                    if not title or len(title) < 5:
                        continue
                    
                    # Extract URL
                    url = None
                    link_elem = container.find("a", href=True)
                    if link_elem:
                        href = link_elem["href"]
                        if href.startswith("http"):
                            url = href
                        elif href.startswith("/"):
                            url = f"{self.LUMA_BASE_URL}{href}"
                    
                    # Skip duplicates
                    if url and url in seen_urls:
                        continue
                    if url:
                        seen_urls.add(url)
                    
                    # Extract date
                    date_elem = container.find(class_=re.compile(r"date|time|when", re.I))
                    event_date = None
                    if date_elem:
                        date_text = date_elem.get_text(strip=True)
                        event_date = self._parse_date_text(date_text)
                    
                    # Extract location
                    location_elem = container.find(class_=re.compile(r"location|venue|place", re.I))
                    location = location_elem.get_text(strip=True) if location_elem else None
                    
                    # Extract description
                    desc_elem = container.find(class_=re.compile(r"description|summary", re.I))
                    description = desc_elem.get_text(strip=True)[:500] if desc_elem else None
                    
                    # Check if online
                    is_online = bool(
                        "online" in title.lower() or
                        "virtual" in title.lower() or
                        (location and "online" in location.lower()) or
                        (description and ("zoom" in description.lower() or "webinar" in description.lower()))
                    )
                    
                    events.append(ScrapedEvent(
                        title=title,
                        date=event_date,
                        location=location,
                        description=description,
                        url=url,
                        source="luma",
                        is_online=is_online,
                    ))
                    
                except Exception as e:
                    logger.debug(f"Error parsing Luma event element: {e}")
                    continue
        
        return events
    
    async def scrape_silicon_slopes_events(
        self,
        keywords: Optional[list[str]] = None,
    ) -> list[ScrapedEvent]:
        """
        Scrape events from Silicon Slopes.
        
        Args:
            keywords: Filter by keywords
        
        Returns:
            List of ScrapedEvent objects
        """
        html = await self._fetch_html(self.SILICON_SLOPES_URL)
        
        if not html:
            return []
        
        events = self._parse_silicon_slopes_events(html)
        
        # Filter by keywords if provided
        if keywords:
            keywords_lower = [k.lower() for k in keywords]
            events = [
                e for e in events
                if any(
                    kw in e.title.lower() or kw in (e.description or "").lower()
                    for kw in keywords_lower
                )
            ]
        
        return events
    
    def _parse_silicon_slopes_events(self, html: str) -> list[ScrapedEvent]:
        """Parse Silicon Slopes events page."""
        events = []
        soup = BeautifulSoup(html, "lxml")
        
        # Look for event cards/items (structure may vary)
        event_elements = soup.find_all("div", class_=re.compile(r"event|card", re.I))
        
        for element in event_elements[:10]:  # Limit to 10 events
            try:
                # Try to extract title
                title_elem = element.find(["h2", "h3", "h4", "a"])
                if not title_elem:
                    continue
                
                title = title_elem.get_text(strip=True)
                
                # Try to extract date
                date_elem = element.find(class_=re.compile(r"date|time", re.I))
                event_date = None
                if date_elem:
                    date_text = date_elem.get_text(strip=True)
                    event_date = self._parse_date_text(date_text)
                
                # Try to extract location
                location_elem = element.find(class_=re.compile(r"location|venue", re.I))
                location = location_elem.get_text(strip=True) if location_elem else None
                
                # Try to extract URL
                url = None
                link_elem = element.find("a", href=True)
                if link_elem:
                    href = link_elem["href"]
                    if href.startswith("http"):
                        url = href
                    elif href.startswith("/"):
                        url = f"https://www.siliconslopes.com{href}"
                
                # Check if online
                is_online = bool(
                    "online" in title.lower() or
                    "virtual" in title.lower() or
                    (location and "online" in location.lower())
                )
                
                events.append(ScrapedEvent(
                    title=title,
                    date=event_date,
                    location=location,
                    description=None,
                    url=url,
                    source="silicon_slopes",
                    is_online=is_online,
                ))
                
            except Exception as e:
                logger.error(f"Error parsing event element: {e}")
                continue
        
        return events
    
    async def scrape_come_follow_me(self, week: Optional[int] = None) -> Optional[ComeFollowMeLesson]:
        """
        Scrape current week's Come, Follow Me lesson from LDS.org.
        
        Args:
            week: Week number (1-52). If None, calculates current week.
        
        Returns:
            ComeFollowMeLesson for specified week or None
        """
        # Calculate current week if not provided
        if week is None:
            week = self._get_current_cfm_week()
        
        # Construct URL with week number (e.g., /02 for week 2)
        week_str = f"{week:02d}"  # Format as 01, 02, 03, etc.
        cfm_url = f"https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-old-testament-2026/{week_str}?lang=eng"
        
        # Try to fetch the lesson page
        html = await self._fetch_html(cfm_url)
        
        if not html:
            logger.warning(f"Failed to fetch CFM lesson for week {week}, trying PDF fallback")
            # Try PDF fallback
            pdf_lesson = self._get_lesson_from_pdf(week)
            if pdf_lesson:
                return pdf_lesson
            return self._get_fallback_lesson(week)
        
        parsed_lesson = self._parse_cfm_lesson(html, week, cfm_url)
        
        # If parsing failed, try PDF fallback
        if parsed_lesson is None or parsed_lesson.title == f"Come, Follow Me - Week {week}":
            logger.info(f"Web parsing incomplete for week {week}, trying PDF fallback")
            pdf_lesson = self._get_lesson_from_pdf(week)
            if pdf_lesson:
                return pdf_lesson
        
        return parsed_lesson
    
    def _get_current_cfm_week(self) -> int:
        """
        Get current Come, Follow Me week number (1-52).
        Old Testament 2026 starts December 29, 2025 (week 1).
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
    
    def _parse_cfm_lesson(self, html: str, week: int, url: str) -> Optional[ComeFollowMeLesson]:
        """
        Parse Come, Follow Me lesson from Old Testament 2026 HTML.
        
        The page structure typically has:
        - A main heading with the lesson title (often includes scripture reference)
        - Date range in the heading or nearby
        - Scripture references in the content
        """
        soup = BeautifulSoup(html, "lxml")
        
        # Try to find the main lesson title/heading
        # Look for h1 or h2 with the lesson title
        title = None
        scripture_ref = None
        
        # Check for h1 tags (main page title)
        h1 = soup.find("h1")
        if h1:
            title_text = h1.get_text(strip=True)
            # Extract scripture reference from title if present
            scripture_pattern = r"([A-Za-z]+\s+\d+(?:[–-]\d+)?(?:\s*;\s*[A-Za-z]+\s+\d+(?:[–-]\d+)?)*)"
            scripture_match = re.search(scripture_pattern, title_text)
            if scripture_match:
                scripture_ref = scripture_match.group(1)
                title = title_text
            else:
                title = title_text
        
        # If no h1, try h2
        if not title:
            h2 = soup.find("h2")
            if h2:
                title = h2.get_text(strip=True)
                scripture_pattern = r"([A-Za-z]+\s+\d+(?:[–-]\d+)?(?:\s*;\s*[A-Za-z]+\s+\d+(?:[–-]\d+)?)*)"
                scripture_match = re.search(scripture_pattern, title)
                if scripture_match:
                    scripture_ref = scripture_match.group(1)
        
        # Look for scripture references in the page content if not found in title
        if not scripture_ref:
            # Search for common scripture patterns in the page
            page_text = soup.get_text()
            scripture_pattern = r"([A-Za-z]+\s+\d+(?:[–-]\d+)?(?:\s*;\s*[A-Za-z]+\s+\d+(?:[–-]\d+)?)*)"
            scripture_matches = re.findall(scripture_pattern, page_text)
            if scripture_matches:
                # Take the first substantial match (not just "1" or "2")
                for match in scripture_matches:
                    if len(match.split()) >= 2:  # At least "Book Chapter"
                        scripture_ref = match
                        break
        
        # Look for date range in the page (e.g., "January 5–11")
        date_pattern = r"([A-Za-z]+)\s+(\d{1,2})[–-](\d{1,2})|([A-Za-z]+)\s+(\d{1,2})[–-]([A-Za-z]+)\s+(\d{1,2})"
        date_match = re.search(date_pattern, soup.get_text())
        
        # Extract summary from page content
        summary = None
        # Look for the first paragraph or intro text
        intro_para = soup.find("p")
        if intro_para:
            summary_text = intro_para.get_text(strip=True)
            # Limit summary length
            if len(summary_text) > 200:
                summary_text = summary_text[:200] + "..."
            summary = summary_text
        
        # If we found title and scripture, create lesson
        if title or scripture_ref:
            # Use scripture reference as title if no title found
            if not title and scripture_ref:
                title = scripture_ref
            elif not title:
                title = f"Come, Follow Me - Week {week}"
            
            # Use scripture reference from title if not found separately
            if not scripture_ref and title:
                scripture_pattern = r"([A-Za-z]+\s+\d+(?:[–-]\d+)?(?:\s*;\s*[A-Za-z]+\s+\d+(?:[–-]\d+)?)*)"
                scripture_match = re.search(scripture_pattern, title)
                if scripture_match:
                    scripture_ref = scripture_match.group(1)
            
            # Default scripture reference if still not found
            if not scripture_ref:
                scripture_ref = f"See week {week} lesson"
            
            return ComeFollowMeLesson(
                week=week,
                title=title,
                scripture_reference=scripture_ref,
                summary=summary or f"This week's reading: {scripture_ref}",
                url=url,
            )
        
        # Fallback if parsing fails
        return self._get_fallback_lesson(week)
    
    def _get_lesson_from_pdf(self, week: int) -> Optional[ComeFollowMeLesson]:
        """
        Extract lesson content from the PDF manual as a fallback.
        
        Args:
            week: Week number (1-52)
        
        Returns:
            ComeFollowMeLesson if found, None otherwise
        """
        if not PDF_AVAILABLE:
            logger.debug("PDF parsing not available (pypdf not installed)")
            return None
        
        if not self.cfm_pdf_path.exists():
            logger.debug(f"PDF file not found at {self.cfm_pdf_path}")
            return None
        
        try:
            reader = PdfReader(str(self.cfm_pdf_path))
            
            # Calculate date range for this week
            cfm_start = date(2025, 12, 29)
            week_start_date = cfm_start + timedelta(days=(week - 1) * 7)
            week_end_date = week_start_date + timedelta(days=6)
            
            # Format dates for searching (e.g., "January 5–11" or "December 29–January 4")
            start_month = week_start_date.strftime("%B")
            start_day = week_start_date.day
            end_month = week_end_date.strftime("%B")
            end_day = week_end_date.day
            
            # Create search patterns
            if start_month == end_month:
                date_pattern = f"{start_month} {start_day}[–-]{end_day}"
            else:
                date_pattern = f"{start_month} {start_day}[–-]{end_month} {end_day}"
            
            # Get expected scripture reference from schedule as backup search
            expected_scripture = None
            if week in CFM_SCHEDULE_2026:
                expected_scripture = CFM_SCHEDULE_2026[week].get("reference", "")
            
            title = None
            scripture_ref = None
            summary = None
            found_week = False
            
            # Search through pages
            for page_num, page in enumerate(reader.pages):
                try:
                    text = page.extract_text()
                    if not text:
                        continue
                    
                    # Check if this page contains the date range for our week
                    date_match = re.search(date_pattern, text, re.IGNORECASE)
                    
                    # Also check for expected scripture reference if date doesn't match
                    scripture_match = False
                    if expected_scripture and not date_match:
                        # Search for the scripture reference (e.g., "Moses 1; Abraham 3")
                        scripture_match = re.search(re.escape(expected_scripture), text, re.IGNORECASE)
                    
                    if date_match or scripture_match:
                        found_week = True
                        
                        # Extract title (usually in first few lines or after date)
                        lines = text.split('\n')
                        for i, line in enumerate(lines):
                            line = line.strip()
                            if not line:
                                continue
                            
                            # Look for scripture references (e.g., "Moses 1; Abraham 3")
                            scripture_pattern = r"([A-Za-z]+\s+\d+(?:[–-]\d+)?(?:\s*;\s*[A-Za-z]+\s+\d+(?:[–-]\d+)?)*)"
                            scripture_match = re.search(scripture_pattern, line)
                            if scripture_match and not scripture_ref:
                                scripture_ref = scripture_match.group(1)
                                # If line looks like a title, use it
                                if len(line) < 100 and not re.match(r"^\d+$", line):
                                    title = line
                            
                            # Look for descriptive title (often has quotes or is in all caps)
                            if not title and len(line) > 10 and len(line) < 150:
                                # Check if it's likely a title (has quotes, or is a heading)
                                if '"' in line or line.isupper() or (line[0].isupper() and len(line.split()) < 15):
                                    title = line
                        
                        # Extract summary from first paragraph after finding the week
                        # Look for the first substantial paragraph
                        paragraphs = re.split(r'\n\s*\n', text)
                        for para in paragraphs:
                            para = para.strip()
                            if len(para) > 100 and len(para) < 500:
                                summary = para[:300] + "..." if len(para) > 300 else para
                                break
                        
                        # If we found the week, we can stop searching
                        if found_week and (title or scripture_ref):
                            break
                
                except Exception as e:
                    logger.debug(f"Error extracting text from PDF page {page_num}: {e}")
                    continue
            
            # If we found content, return lesson
            if found_week and (title or scripture_ref):
                # Use scripture reference as title if no title found
                if not title and scripture_ref:
                    title = scripture_ref
                elif not title:
                    title = f"Come, Follow Me - Week {week}"
                
                # Extract scripture reference from title if not found separately
                if not scripture_ref and title:
                    scripture_pattern = r"([A-Za-z]+\s+\d+(?:[–-]\d+)?(?:\s*;\s*[A-Za-z]+\s+\d+(?:[–-]\d+)?)*)"
                    scripture_match = re.search(scripture_pattern, title)
                    if scripture_match:
                        scripture_ref = scripture_match.group(1)
                
                if not scripture_ref:
                    scripture_ref = f"See week {week} lesson"
                
                week_str = f"{week:02d}"
                url = f"https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-old-testament-2026/{week_str}?lang=eng"
                
                return ComeFollowMeLesson(
                    week=week,
                    title=title,
                    scripture_reference=scripture_ref,
                    summary=summary or f"This week's reading: {scripture_ref}",
                    url=url,
                )
            
            logger.debug(f"Could not find week {week} content in PDF")
            return None
            
        except Exception as e:
            logger.error(f"Error reading PDF: {e}")
            return None
    
    def _get_fallback_lesson(self, week: int) -> ComeFollowMeLesson:
        """Get a fallback lesson when scraping fails."""
        # Generic lesson structure when specific data unavailable
        week_str = f"{week:02d}"
        return ComeFollowMeLesson(
            week=week,
            title=f"Come, Follow Me - Week {week}",
            scripture_reference="See churchofjesuschrist.org for this week's reading",
            summary="Check the official Come, Follow Me manual for this week's lesson",
            url=f"https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-old-testament-2026/{week_str}?lang=eng",
        )
    
    def _parse_date_text(self, text: str) -> Optional[datetime]:
        """Attempt to parse various date formats from text."""
        # Common formats to try
        formats = [
            "%B %d, %Y",      # January 15, 2024
            "%b %d, %Y",      # Jan 15, 2024
            "%m/%d/%Y",       # 01/15/2024
            "%Y-%m-%d",       # 2024-01-15
            "%B %d",          # January 15 (assume current year)
            "%b %d",          # Jan 15
        ]
        
        # Clean the text
        text = text.strip()
        
        for fmt in formats:
            try:
                parsed = datetime.strptime(text, fmt)
                # If no year, assume current year
                if parsed.year == 1900:
                    parsed = parsed.replace(year=date.today().year)
                return parsed
            except ValueError:
                continue
        
        return None
    
    async def scrape_meetup_events(
        self,
        location: str,
        keywords: Optional[list[str]] = None,
    ) -> list[ScrapedEvent]:
        """
        Scrape events from Meetup.
        
        Args:
            location: Location to search
            keywords: Filter by keywords
        
        Returns:
            List of ScrapedEvent objects
        """
        events = []
        
        if not keywords:
            keywords = ["tech", "software", "networking"]
        
        # Build search query from keywords
        query = "+".join(keywords[:3])  # Limit to 3 keywords
        location_encoded = location.replace(" ", "+")
        
        # Try multiple search approaches
        search_urls = [
            f"{self.MEETUP_BASE_URL}/find/?keywords={query}&location={location_encoded}",
            f"{self.MEETUP_BASE_URL}/find/?location={location_encoded}",
        ]
        
        for url in search_urls:
            try:
                html = await self._fetch_html(url)
                if html:
                    parsed_events = self._parse_meetup_events(html)
                    events.extend(parsed_events)
                    # Add delay to avoid rate limiting
                    await asyncio.sleep(1)
                    break  # If we got results, don't try other URLs
            except Exception as e:
                logger.error(f"Error fetching Meetup URL {url}: {e}")
                continue
        
        # Filter by keywords if provided
        if keywords and events:
            keywords_lower = [k.lower() for k in keywords]
            events = [
                e for e in events
                if any(
                    kw in e.title.lower() or kw in (e.description or "").lower()
                    for kw in keywords_lower
                )
            ]
        
        return events
    
    def _parse_meetup_events(self, html: str) -> list[ScrapedEvent]:
        """Parse Meetup events from HTML."""
        events = []
        soup = BeautifulSoup(html, "lxml")
        
        # Meetup uses various class names for event cards
        # Try multiple selectors to find event listings
        event_selectors = [
            soup.find_all("div", class_=re.compile(r"eventCard|event-card|eventItem", re.I)),
            soup.find_all("a", href=re.compile(r"/events/", re.I)),
            soup.find_all("div", {"data-testid": re.compile(r"event", re.I)}),
        ]
        
        seen_urls = set()
        
        for selector_results in event_selectors:
            for element in selector_results[:20]:  # Limit to 20 events per selector
                try:
                    # Find the parent container if this is a link
                    if element.name == "a":
                        container = element.find_parent(["div", "article", "li"])
                        if not container:
                            container = element
                    else:
                        container = element
                    
                    # Extract title
                    title_elem = container.find(["h2", "h3", "h4", "a"])
                    if not title_elem:
                        continue
                    
                    title = title_elem.get_text(strip=True)
                    if not title:
                        continue
                    
                    # Extract URL
                    url = None
                    link_elem = container.find("a", href=True)
                    if link_elem:
                        href = link_elem["href"]
                        if href.startswith("http"):
                            url = href
                        elif href.startswith("/"):
                            url = f"{self.MEETUP_BASE_URL}{href}"
                    
                    # Skip if we've seen this URL
                    if url and url in seen_urls:
                        continue
                    if url:
                        seen_urls.add(url)
                    
                    # Extract date
                    date_elem = container.find(class_=re.compile(r"date|time|when", re.I))
                    event_date = None
                    if date_elem:
                        date_text = date_elem.get_text(strip=True)
                        event_date = self._parse_date_text(date_text)
                    
                    # Extract location
                    location_elem = container.find(class_=re.compile(r"location|venue|where", re.I))
                    location = location_elem.get_text(strip=True) if location_elem else None
                    
                    # Extract description
                    desc_elem = container.find(class_=re.compile(r"description|summary|details", re.I))
                    description = desc_elem.get_text(strip=True)[:500] if desc_elem else None
                    
                    # Check if online
                    is_online = bool(
                        "online" in title.lower() or
                        "virtual" in title.lower() or
                        (location and "online" in location.lower()) or
                        (description and ("zoom" in description.lower() or "webinar" in description.lower()))
                    )
                    
                    events.append(ScrapedEvent(
                        title=title,
                        date=event_date,
                        location=location,
                        description=description,
                        url=url,
                        source="meetup",
                        is_online=is_online,
                    ))
                    
                except Exception as e:
                    logger.debug(f"Error parsing Meetup event element: {e}")
                    continue
        
        return events
    
    async def scrape_utah_geek_events(
        self,
        keywords: Optional[list[str]] = None,
    ) -> list[ScrapedEvent]:
        """
        Scrape events from Utah Geek Events.
        
        Args:
            keywords: Filter by keywords
        
        Returns:
            List of ScrapedEvent objects
        """
        events = []
        
        # Utah Geek Events events page
        events_url = f"{self.UTAH_GEEK_EVENTS_URL}/events"
        
        try:
            html = await self._fetch_html(events_url)
            if html:
                events = self._parse_utah_geek_events(html)
        except Exception as e:
            logger.error(f"Error fetching Utah Geek Events: {e}")
        
        # Filter by keywords if provided
        if keywords and events:
            keywords_lower = [k.lower() for k in keywords]
            events = [
                e for e in events
                if any(
                    kw in e.title.lower() or kw in (e.description or "").lower()
                    for kw in keywords_lower
                )
            ]
        
        return events
    
    def _parse_utah_geek_events(self, html: str) -> list[ScrapedEvent]:
        """Parse Utah Geek Events from HTML."""
        events = []
        soup = BeautifulSoup(html, "lxml")
        
        # Utah Geek Events uses various structures - try multiple selectors
        event_selectors = [
            soup.find_all("div", class_=re.compile(r"event|card|listing|item", re.I)),
            soup.find_all("article", class_=re.compile(r"event|card", re.I)),
            soup.find_all("a", href=re.compile(r"/events/|event", re.I)),
            soup.find_all("li", class_=re.compile(r"event|item", re.I)),
        ]
        
        seen_urls = set()
        
        for selector_results in event_selectors:
            for element in selector_results[:20]:  # Limit to 20 events
                try:
                    # Find container
                    if element.name == "a":
                        container = element.find_parent(["div", "article", "li"])
                        if not container:
                            container = element
                    else:
                        container = element
                    
                    # Extract title
                    title_elem = container.find(["h2", "h3", "h4", "h5", "a", "span", "div"])
                    if not title_elem:
                        continue
                    
                    title = title_elem.get_text(strip=True)
                    if not title or len(title) < 5:
                        continue
                    
                    # Skip if it's a navigation item or header
                    if any(skip in title.lower() for skip in ["home", "events", "login", "register", "donate"]):
                        continue
                    
                    # Extract URL
                    url = None
                    link_elem = container.find("a", href=True)
                    if link_elem:
                        href = link_elem["href"]
                        if href.startswith("http"):
                            url = href
                        elif href.startswith("/"):
                            url = f"{self.UTAH_GEEK_EVENTS_URL}{href}"
                    
                    # Skip duplicates
                    if url and url in seen_urls:
                        continue
                    if url:
                        seen_urls.add(url)
                    
                    # Extract date
                    date_elem = container.find(class_=re.compile(r"date|time|when", re.I))
                    event_date = None
                    if date_elem:
                        date_text = date_elem.get_text(strip=True)
                        event_date = self._parse_date_text(date_text)
                    
                    # Extract location
                    location_elem = container.find(class_=re.compile(r"location|venue|place", re.I))
                    location = location_elem.get_text(strip=True) if location_elem else None
                    
                    # Extract description
                    desc_elem = container.find(class_=re.compile(r"description|summary|details|excerpt", re.I))
                    description = desc_elem.get_text(strip=True)[:500] if desc_elem else None
                    
                    # Check if online
                    is_online = bool(
                        "online" in title.lower() or
                        "virtual" in title.lower() or
                        (location and "online" in location.lower()) or
                        (description and ("zoom" in description.lower() or "webinar" in description.lower() or "virtual" in description.lower()))
                    )
                    
                    events.append(ScrapedEvent(
                        title=title,
                        date=event_date,
                        location=location,
                        description=description,
                        url=url,
                        source="utah_geek_events",
                        is_online=is_online,
                    ))
                    
                except Exception as e:
                    logger.debug(f"Error parsing Utah Geek Events element: {e}")
                    continue
        
        return events
    
    async def get_lesson_full_content(self, lesson: ComeFollowMeLesson) -> Optional[str]:
        """
        Extract full lesson content from HTML.
        
        Args:
            lesson: ComeFollowMeLesson with URL to fetch
        
        Returns:
            Full lesson text content with all paragraphs, or None if fetch fails
        """
        if not lesson.url:
            logger.warning("Lesson has no URL, cannot fetch full content")
            return None
        
        try:
            html = await self._fetch_html(lesson.url)
            if not html:
                logger.warning(f"Failed to fetch HTML from {lesson.url}")
                return None
            
            soup = BeautifulSoup(html, "lxml")
            
            # Remove script and style elements
            for script in soup(["script", "style", "nav", "header", "footer"]):
                script.decompose()
            
            # Extract all paragraph text
            paragraphs = []
            for p in soup.find_all("p"):
                text = p.get_text(strip=True)
                if text and len(text) > 20:  # Filter out very short paragraphs
                    paragraphs.append(text)
            
            # Also try to get text from divs that might contain content
            content_divs = soup.find_all("div", class_=re.compile(r"content|body|text|lesson", re.I))
            for div in content_divs:
                text = div.get_text(strip=True)
                if text and len(text) > 50:  # Only substantial content
                    # Split by double newlines to get paragraphs
                    div_paragraphs = [p.strip() for p in text.split('\n\n') if p.strip() and len(p.strip()) > 20]
                    paragraphs.extend(div_paragraphs)
            
            if not paragraphs:
                # Fallback: get all text and split into paragraphs
                all_text = soup.get_text()
                paragraphs = [p.strip() for p in all_text.split('\n\n') if p.strip() and len(p.strip()) > 20]
            
            # Join paragraphs with double newlines
            full_content = '\n\n'.join(paragraphs)
            
            # Limit content length to avoid token limits (keep first 8000 chars)
            if len(full_content) > 8000:
                full_content = full_content[:8000] + "..."
                logger.debug(f"Truncated lesson content to 8000 characters")
            
            return full_content if full_content else None
            
        except Exception as e:
            logger.error(f"Error extracting full lesson content: {e}")
            return None
    
    async def scrape_linkedin_events(
        self,
        location: Optional[str] = None,
        keywords: Optional[list[str]] = None,
    ) -> list[ScrapedEvent]:
        """
        Scrape events from LinkedIn Events.
        
        Args:
            location: Filter by location
            keywords: Filter by keywords
        
        Returns:
            List of ScrapedEvent objects
        """
        events = []
        
        if not keywords:
            keywords = ["tech", "software", "networking"]
        
        # Build search query
        query = "+".join(keywords[:3])
        location_encoded = location.replace(" ", "+") if location else ""
        
        # LinkedIn Events search URL
        search_url = f"{self.LINKEDIN_EVENTS_BASE_URL}/search/"
        if query:
            search_url += f"?keywords={query}"
        if location_encoded:
            search_url += f"&location={location_encoded}" if "?" in search_url else f"?location={location_encoded}"
        
        try:
            html = await self._fetch_html(search_url)
            if html:
                events = self._parse_linkedin_events(html)
        except Exception as e:
            logger.error(f"Error fetching LinkedIn Events: {e}")
        
        # Filter by keywords if provided
        if keywords and events:
            keywords_lower = [k.lower() for k in keywords]
            events = [
                e for e in events
                if any(
                    kw in e.title.lower() or kw in (e.description or "").lower()
                    for kw in keywords_lower
                )
            ]
        
        return events
    
    def _parse_linkedin_events(self, html: str) -> list[ScrapedEvent]:
        """Parse LinkedIn Events from HTML."""
        events = []
        soup = BeautifulSoup(html, "lxml")
        
        # LinkedIn uses various class names - try multiple selectors
        event_selectors = [
            soup.find_all("div", class_=re.compile(r"event|card|result", re.I)),
            soup.find_all("a", href=re.compile(r"/events/", re.I)),
            soup.find_all("li", class_=re.compile(r"event|result", re.I)),
        ]
        
        seen_urls = set()
        
        for selector_results in event_selectors:
            for element in selector_results[:15]:  # Limit to 15 events
                try:
                    # Find container
                    if element.name == "a":
                        container = element.find_parent(["div", "li", "article"])
                        if not container:
                            container = element
                    else:
                        container = element
                    
                    # Extract title
                    title_elem = container.find(["h3", "h4", "a", "span", "div"])
                    if not title_elem:
                        continue
                    
                    title = title_elem.get_text(strip=True)
                    if not title or len(title) < 5:
                        continue
                    
                    # Extract URL
                    url = None
                    link_elem = container.find("a", href=True)
                    if link_elem:
                        href = link_elem["href"]
                        if href.startswith("http"):
                            url = href
                        elif href.startswith("/"):
                            url = f"https://www.linkedin.com{href}"
                    
                    # Skip duplicates
                    if url and url in seen_urls:
                        continue
                    if url:
                        seen_urls.add(url)
                    
                    # Extract date
                    date_elem = container.find(class_=re.compile(r"date|time|when", re.I))
                    event_date = None
                    if date_elem:
                        date_text = date_elem.get_text(strip=True)
                        event_date = self._parse_date_text(date_text)
                    
                    # Extract location
                    location_elem = container.find(class_=re.compile(r"location|venue|place", re.I))
                    location = location_elem.get_text(strip=True) if location_elem else None
                    
                    # Extract description
                    desc_elem = container.find(class_=re.compile(r"description|summary|details", re.I))
                    description = desc_elem.get_text(strip=True)[:500] if desc_elem else None
                    
                    # Check if online
                    is_online = bool(
                        "online" in title.lower() or
                        "virtual" in title.lower() or
                        (location and "online" in location.lower()) or
                        (description and ("zoom" in description.lower() or "webinar" in description.lower() or "virtual" in description.lower()))
                    )
                    
                    events.append(ScrapedEvent(
                        title=title,
                        date=event_date,
                        location=location,
                        description=description,
                        url=url,
                        source="linkedin",
                        is_online=is_online,
                    ))
                    
                except Exception as e:
                    logger.debug(f"Error parsing LinkedIn event element: {e}")
                    continue
        
        return events

