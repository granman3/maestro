"""Scraper Service for Personal Assistant - Web scraping utilities."""

import asyncio
import json
import re
from dataclasses import dataclass
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Any, Optional

import aiohttp
from bs4 import BeautifulSoup

from ..utils.config import Config
from ..utils.logger import get_logger
from ..utils.helpers import get_cfm_week, load_cfm_schedule

logger = get_logger(__name__)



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
    LDS_CFM_URL = "https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-old-testament-2026?lang=eng"
    
    def __init__(self, config: Config):
        """Initialize scraper service."""
        self.config = config
        self.timeout = aiohttp.ClientTimeout(total=30)
        # PDF path for fallback
        self.cfm_pdf_path = config.base_path / "2026_come_follow_me_for_home_and_church_old_testament.pdf"
        self.cfm_schedule = load_cfm_schedule(config.data_path)
    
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
    
    async def scrape_scripture_text(self, url: str) -> Optional[str]:
        """
        Scrape scripture text from LDS.org.
        
        Args:
            url: The URL of the scripture chapter.
            
        Returns:
            Combined text of the verses or None.
        """
        html = await self._fetch_html(url)
        if not html:
            return None
            
        try:
            soup = BeautifulSoup(html, "lxml")
            
            # structure: <p class="verse" ...>
            verses = []
            
            # Try specific verse selectors first (more accurate)
            verse_paragraphs = soup.find_all("p", class_=re.compile(r"verse|para", re.I))
            
            if not verse_paragraphs:
                # Fallback to general paragraphs if specific markers not found
                verse_paragraphs = soup.find_all("p")
            
            for p in verse_paragraphs:
                text = p.get_text(separator=" ", strip=True)
                # Filter out navigation or irrelevant text (simple heuristic)
                if len(text) > 5 and not any(x in text.lower() for x in ["previous", "next", "chapter", "book"]):
                     verses.append(text)
            
            if verses:
                return "\n\n".join(verses)
                
            # Fallback for some layouts: body-block
            content_div = soup.find("div", class_="body-block")
            if content_div:
                return content_div.get_text(separator="\n\n", strip=True)

            return None
            
        except Exception as e:
            logger.error(f"Error scraping scripture text: {e}")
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
            "https://lu.ma/salt-lake-city",  # Requested Utah specific
            "https://lu.ma/tech",            # Requested Tech specific
            self.LUMA_UTAH_URL,              # Existing Utah discover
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
                    # Try JSON parsing first (more reliable)
                    parsed_events = self._parse_luma_json(html)
                    
                    # Fallback to HTML parsing if JSON failed
                    if not parsed_events:
                        parsed_events = self._parse_luma_events(html)
                    
                    events.extend(parsed_events)
                    
                    # Rate limiting
                    await asyncio.sleep(1)
            except Exception as e:
                logger.debug(f"Error fetching Luma URL {url}: {e}")
                continue
        
        # Filter by keywords if provided (client-side filtering)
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
    
    def _parse_luma_json(self, html: str) -> list[ScrapedEvent]:
        """Parse Luma events from hydration JSON."""
        events = []
        try:
            soup = BeautifulSoup(html, "lxml")
            script = soup.find("script", id="__NEXT_DATA__", type="application/json")
            if not script:
                return []
                
            data = json.loads(script.get_text())
            
            # Navigate to events: props.pageProps.initialData.data.events
            # Some pages use 'entries' instead of 'events'
            initial_data = data.get("props", {}).get("pageProps", {}).get("initialData", {}).get("data", {})
            event_list = initial_data.get("events") or initial_data.get("entries") or []
            
            for item in event_list:
                # Structure might be flat or nested under 'event' key
                event_data = item.get("event") or item
                
                # Extract basic fields
                title = event_data.get("name")
                if not title:
                    continue
                    
                # Extract date
                start_at = event_data.get("start_at")
                event_date = None
                if start_at:
                    try:
                        # ISO format: 2024-01-24T18:00:00.000Z
                        event_date = datetime.fromisoformat(start_at.replace("Z", "+00:00"))
                    except (ValueError, TypeError):
                        pass
                
                # Extract location
                geo = event_data.get("geo_address_info") or {}
                location = geo.get("full_address") or geo.get("city")
                
                if not location:
                     # Try nested location if different structure
                     location = event_data.get("location_info", {}).get("address")
                
                # Extract slug/url
                url_slug = event_data.get("url")
                url = f"{self.LUMA_BASE_URL}/{url_slug}" if url_slug else None
                
                # Online check
                is_online = event_data.get("location_type") == "online" or not location
                
                events.append(ScrapedEvent(
                    title=title,
                    date=event_date,
                    location=location,
                    description=event_data.get("description_mirror"), # Plain text description
                    url=url,
                    source="luma",
                    is_online=is_online,
                ))
                
        except Exception as e:
            logger.debug(f"Error parsing Luma JSON: {e}")
            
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
        """
        Get current Come, Follow Me week number (1-52).
        Old Testament 2026 starts December 29, 2025 (week 1).
        """
        return get_cfm_week()
    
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
            if week in self.cfm_schedule:
                expected_scripture = self.cfm_schedule[week].get("reference", "")
            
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
        # Clean the text
        text = text.strip()
        
        # 1. Try strict parsing first with existing formats (clean exact matches)
        formats = [
            "%B %d, %Y",      # January 15, 2024
            "%b %d, %Y",      # Jan 15, 2024
            "%m/%d/%Y",       # 01/15/2024
            "%Y-%m-%d",       # 2024-01-15
            "%B %d",          # January 15 (assume current year)
            "%b %d",          # Jan 15
        ]
        
        for fmt in formats:
            try:
                parsed = datetime.strptime(text, fmt)
                if parsed.year == 1900:
                    parsed = parsed.replace(year=date.today().year)
                return parsed
            except ValueError:
                continue
                
        # 2. Try regex extraction for messier strings
        # Look for: (DayName, )? Month Day(, Year)?
        # e.g. "Tue, Jan 27" or "Jan 27 · 10:00 PM"
        
        # Regex for "Month Day" (e.g. Jan 27 or January 27)
        # Matches: "Jan 27", "January 27", "Jan. 27"
        date_pattern = re.search(
             r'\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})(?:,?\s+(\d{4}))?', 
             text, 
             re.IGNORECASE
        )
        
        if date_pattern:
            try:
                # Construct clean string from groups
                month_str = date_pattern.group(1) # Jan
                day_str = date_pattern.group(2)   # 27
                year_str = date_pattern.group(3)  # 2024 or None
                
                clean_date_str = f"{month_str} {day_str}"
                clean_fmt = "%b %d"
                
                if year_str:
                    clean_date_str += f" {year_str}"
                    clean_fmt += " %Y"
                
                # Parse extracted date
                parsed = datetime.strptime(clean_date_str, clean_fmt)
                
                # Handle missing year
                if not year_str or parsed.year == 1900:
                    parsed = parsed.replace(year=date.today().year)
                    
                return parsed
            except (ValueError, IndexError):
                pass
        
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
        
        # Structure is .services-wrapper containing h3 (title) and text nodes
        cards = soup.find_all("div", class_="services-wrapper")
        
        for card in cards:
            try:
                # Title is in h3
                title_elem = card.find("h3")
                if not title_elem:
                    continue
                
                title = title_elem.get_text(strip=True)
                
                # Get all text from the card to parse date and location
                card_text = card.get_text("\n")
                
                # Parse Date: "Date: Saturday, August 16, 2025"
                event_date = None
                date_match = re.search(r"Date:\s*(.+)", card_text)
                if date_match:
                    date_text = date_match.group(1).strip()
                    event_date = self._parse_date_text(date_text)
                
                # Parse Location: "Location: Neumont College..." or similar
                # Using a loose search since layout varies
                location = None
                # Try finding "Location:" text
                loc_match = re.search(r"Location:\s*(.+)", card_text)
                if loc_match:
                     location = loc_match.group(1).strip()
                else:
                     # Fallback: Check for common locations in text
                     if "Neumont" in card_text:
                         location = "Neumont College of Computer Science"
                     elif "Online" in card_text or "Virtual" in card_text:
                         location = "Online"

                # Extract URL from title link or any link in card
                url = None
                link_elem = card.find("a", href=True)
                if link_elem:
                    href = link_elem["href"]
                    if href.startswith("http"):
                        url = href
                    elif href.startswith("/"):
                        url = f"{self.UTAH_GEEK_EVENTS_URL}{href}"
                
                # Description is everything else? Just grab the first paragraph that isn't date/loc
                description = None
                desc_elem = card.find("p")
                if desc_elem:
                    description = desc_elem.get_text(strip=True)

                is_online = bool(
                    "online" in title.lower() or
                    "virtual" in title.lower() or
                    (location and "online" in location.lower())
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
                logger.debug(f"Error parsing Utah Geek Events card: {e}")
                continue
        
        return events
    
    async def scrape_general_conference_talks(self, year: int, month: int) -> list[dict[str, str]]:
        """
        Scrape a list of General Conference talks for a specific valid session (April (04) or October (10)).
        
        Args:
            year: YYYY
            month: 4 or 10
            
        Returns:
            List of dicts with title, speaker, url, summary.
        """
        month_str = f"{month:02d}"
        url = f"https://www.churchofjesuschrist.org/study/general-conference/{year}/{month_str}?lang=eng"
        
        try:
            html = await self._fetch_html(url)
            if not html:
                return []
                
            return self._parse_conference_talks(html, url)
        except Exception as e:
            logger.error(f"Error scraping conference talks: {e}")
            return []

    def _parse_conference_talks(self, html: str, base_url: str) -> list[dict[str, str]]:
        """Parse the General Conference list page."""
        talks = []
        soup = BeautifulSoup(html, "lxml")
        
        # Find all 'a' tags that link to a talk
        links = soup.find_all("a", href=True)
        seen_urls = set()
        
        for link in links:
            href = link["href"]
            
            # Normalize URL
            if href.startswith("/"):
                full_url = f"https://www.churchofjesuschrist.org{href}"
            else:
                full_url = href
                
            # Strict Filter: Must match /study/general-conference/YYYY/MM/.+
            # Use regex for robustness
            # e.g. .../2024/10/12andersen
            import re
            if not re.search(r"/study/general-conference/\d{4}/\d{2}/.+", full_url):
                continue
            
            # Exclude session summaries
            if "session" in full_url.lower():
                continue

            if full_url in seen_urls:
                continue
                
            seen_urls.add(full_url)
            
            # Extract Title and Speaker from text
            lines = [t.strip() for t in link.stripped_strings if t.strip()]
            if not lines:
                continue
                
            speaker = "Unknown"
            title = lines[0] 
            
            if len(lines) >= 2:
                # Based on observation: Title is usually first, then Speaker.
                # e.g. lines=["The Triumph of Hope", "Neil L. Andersen"]
                title = lines[0]
                speaker = lines[1]
                
                # Sanity check: if title is short and speaker is long, maybe swapped?
                # But usually title is longer.
                # If speaker contains "Elder" or "President", it's definitely speaker.
                if any(x in title for x in ["Elder ", "President ", "Sister ", "Bishop "]) and not any(x in speaker for x in ["Elder ", "President ", "Sister ", "Bishop "]):
                    # Swap
                    title, speaker = speaker, title
            
            # If title is very long (>100 chars), truncate or ignore
            if len(title) > 150:
                continue

            talks.append({
                "title": title,
                "speaker": speaker,
                "url": full_url,
                "summary": f"{title} by {speaker}"
            })
            
        return talks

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

    async def scrape_gospel_topics_index(self) -> dict[str, str]:
        """
        Scrape the Gospel Topics index page.
        
        Returns:
            Dictionary mapping Topic Name to Full URL.
        """
        url = "https://www.churchofjesuschrist.org/study/general-conference/topics?lang=eng"
        topic_map = {}
        
        try:
            html = await self._fetch_html(url)
            if not html:
                return {}
                
            soup = BeautifulSoup(html, "lxml")
            
            # Find all links in the main content area
            # Topic links usually in a list or grid
            # They should contain "/study/general-conference/topics/"
            
            links = soup.find_all("a", href=True)
            for link in links:
                href = link["href"]
                if "/study/general-conference/topics/" in href:
                    if href.startswith("/"):
                        full_url = f"https://www.churchofjesuschrist.org{href}"
                    else:
                        full_url = href
                        
                    # Extract text as key
                    text = link.get_text(strip=True)
                    if text and len(text) < 50: # valid topic name length
                        topic_map[text] = full_url
                        
            return topic_map
            
        except Exception as e:
            logger.error(f"Error scraping gospel topics: {e}")
            return {}

    async def scrape_talks_by_topic_url(self, topic_url: str, limit: int = 3) -> list[dict]:
        """
        Scrape talks from a specific topic page.
        
        Args:
            topic_url: The full URL of the topic page.
            limit: Max number of talks to return.
            
        Returns:
            List of talk dictionaries.
        """
        try:
            html = await self._fetch_html(topic_url)
            if not html:
                return []
                
            # Reuse existing talk parser
            talks = self._parse_conference_talks(html, topic_url)
            
            # Return limited number
            return talks[:limit]
            
        except Exception as e:
            logger.error(f"Error scraping talks for topic {topic_url}: {e}")
            return []
    


