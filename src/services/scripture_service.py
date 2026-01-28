import re
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

@dataclass
class ScriptureChapter:
    book: str
    chapter: str

class ScriptureService:
    """Service for parsing scripture references and assigning daily chunks."""

    def __init__(self, data_path: Path, scraper_service: Optional[Any] = None):
        self.data_path = data_path
        # Use helper to load the correct 2026 schedule
        from ..utils.helpers import load_cfm_schedule
        self.cfm_data = load_cfm_schedule(data_path)
        self.scraper_service = scraper_service

    async def get_scripture_text(self, reference: str) -> str:
        """
        Get the actual text for a given scripture reference.
        Tries bible-api.com first (fast, JSON), then falls back to LDS.org scraping.
        Always returns text content (or an error message), never just a URL.
        """
        if not reference or reference == "Review and Ponder":
             return "No specific verses assigned today. Ponder on previous readings."

        # 1. Try public Bible API (Works for OT, NT)
        # Check if book is standard Bible (Genesis, Exodus, etc.)
        # Exclusion list (LDS unique books in current OT year: Moses, Abraham)
        is_lds_unique = any(x in reference for x in ["Moses", "Abraham", "Joseph Smith"])
        
        if not is_lds_unique:
            try:
                import aiohttp
                # Clean ref for API (e.g., "Genesis 1" -> "genesis+1")
                # Handle "Genesis 1:1-5" -> "genesis+1:1-5"
                api_ref = reference.lower().replace(" ", "+")
                url = f"https://bible-api.com/{api_ref}?translation=kjv"
                
                async with aiohttp.ClientSession() as session:
                    async with session.get(url) as response:
                        if response.status == 200:
                            data = await response.json()
                            # Bible API returns list of verses
                            text_blocks = []
                            for verse in data.get('verses', []):
                                text_blocks.append(f"{verse['verse']} {verse['text'].strip()}")
                            text = "\n".join(text_blocks)
                            if text:
                                return text
            except Exception as e:
                # Fallback to scraping
                pass

        # 2. Fallback to Scraper Service (LDS.org) works for Moses/Abraham too
        if self.scraper_service:
            book_map = {
                "Moses": "pgp/moses",
                "Abraham": "pgp/abr",
                "Genesis": "ot/gen",
                "Exodus": "ot/ex",
                "Leviticus": "ot/lev",
                "Numbers": "ot/num",
                "Deuteronomy": "ot/deut",
                "Joshua": "ot/josh",
                "Judges": "ot/judg",
                "Ruth": "ot/ruth",
                "1 Samuel": "ot/1-sam",
                "2 Samuel": "ot/2-sam",
                "1 Kings": "ot/1-kgs",
                "2 Kings": "ot/2-kgs",
                "1 Chronicles": "ot/1-chr",
                "2 Chronicles": "ot/2-chr",
                "Ezra": "ot/ezra",
                "Nehemiah": "ot/neh",
                "Esther": "ot/esth",
                "Job": "ot/job",
                "Psalms": "ot/ps",
                "Proverbs": "ot/prov",
                "Ecclesiastes": "ot/eccl",
                "Song of Solomon": "ot/song",
                "Isaiah": "ot/isa",
                "Jeremiah": "ot/jer",
                "Lamentations": "ot/lam",
                "Ezekiel": "ot/ezek",
                "Daniel": "ot/dan",
                "Hosea": "ot/hos",
                "Joel": "ot/joel",
                "Amos": "ot/amos",
                "Obadiah": "ot/obad",
                "Jonah": "ot/jonah",
                "Micah": "ot/mic",
                "Nahum": "ot/nah",
                "Habakkuk": "ot/hab",
                "Zephaniah": "ot/zeph",
                "Haggai": "ot/hag",
                "Zechariah": "ot/zech",
                "Malachi": "ot/mal"
            }
            
            # Simple parser to get book/chapter
            # Assuming standard format "Book Chapter(:Ver-ses)"
            parts = reference.split()
            if len(parts) >= 2:
                # Handle "1 Samuel" vs "Genesis"
                if parts[0].isdigit():
                    book = f"{parts[0]} {parts[1]}"
                    chapter_part = parts[-1] 
                else:
                    book = parts[0]
                    chapter_part = parts[-1]
                
                # Extract chapter number (ignore verses for URL construction)
                # LDS.org usually displays the whole chapter even if specific verses are requested
                chapter = chapter_part.split(':')[0]
                
                # Check for hyphen in chapter (e.g. "Genesis 1-2") -> Just take first chapter
                if '-' in chapter:
                    chapter = chapter.split('-')[0]
                
                slug = book_map.get(book)
                
                if slug:
                    url = f"https://www.churchofjesuschrist.org/study/scriptures/{slug}/{chapter}?lang=eng"
                    try:
                        text = await self.scraper_service.scrape_scripture_text(url)
                        if text:
                            return text
                    except Exception:
                        pass
        
        # Final fallback error message
        return f"Could not retrieve text for {reference}. Please read at https://www.churchofjesuschrist.org/study/scriptures"

    def get_assignment_for_week(self, week_num: int) -> Dict[str, Any]:
        """Get the full assignment entry for a specific week."""
        if not self.cfm_data:
            return {}
        
        # Access by key since it's a dict now
        return self.cfm_data.get(week_num, {})

    def get_chapters_for_week(self, week_num: int) -> List[ScriptureChapter]:
        """
        Parse the reference string for the week into a list of chapters.
        Example: "Genesis 1-2; Moses 2" -> [Gen 1, Gen 2, Moses 2]
        """
        assignment = self.get_assignment_for_week(week_num)
        if not assignment:
            return []
        
        reference = assignment.get("reference", "")
        return self.parse_scripture_string(reference)

    def get_daily_chunks(self, week_num: int) -> List[str]:
        """
        Break the week's chapters into 5 daily chunks (Mon-Fri).
        Sat/Sun (indexes 5, 6) will be empty.
        Returns a list of 7 strings (0=Mon ... 6=Sun).
        """
        chapters = self.get_chapters_for_week(week_num)
        daily_assignments = [""] * 7
        
        if not chapters:
            return daily_assignments

        # We only assign to days 0-4 (Mon-Fri)
        work_days = 5
        total_chapters = len(chapters)
        
        if total_chapters == 0:
             return daily_assignments

        # Base items per day
        base_per_day = total_chapters // work_days
        remainder = total_chapters % work_days
        
        current_idx = 0
        for day in range(work_days):
            # Distribute remainder over the first few days
            count = base_per_day + (1 if day < remainder else 0)
            
            day_chapters = []
            for _ in range(count):
                if current_idx < total_chapters:
                    c = chapters[current_idx]
                    day_chapters.append(f"{c.book} {c.chapter}")
                    current_idx += 1
            
            if day_chapters:
                daily_assignments[day] = "; ".join(day_chapters)
            else:
                 daily_assignments[day] = "Review previous readings"

        return daily_assignments

    def parse_scripture_string(self, ref_string: str) -> List[ScriptureChapter]:
        """
        Parses complex scripture strings.
        Handle:
        - "Genesis 1-2" -> Gen 1, Gen 2
        - "Genesis 1; 3" -> Gen 1, Gen 3 (Rare format in CFM?)
        - "Genesis 1:1-5" -> Genesis 1 (Treat as whole chapter for reading context?) 
          User said "break up chapters". Usually CFM assigns whole chapters.
          If it says "Genesis 1:27", usually it implies reading context of that chapter?
          Actually the `cfm_schedule_2026.json` had single verses. `ComeFollowMe.json` has ranges.
          `ComeFollowMe.json`: "Genesis 1-2; Moses 2-3"
          
        Logic:
        1. Split by ';' to get book blocks.
        2. For each block (e.g., "Genesis 1-2"):
           - Extract Book Name ("Genesis") and Range ("1-2").
           - Parse Range.
        """
        chapters: List[ScriptureChapter] = []
        
        # Clean string
        ref_string = ref_string.replace("\u2013", "-") # Handle en-dash
        
        # Split by semicolon
        blocks = ref_string.split(';')
        
        last_book = None
        
        for block in blocks:
            block = block.strip()
            if not block:
                continue
            
            # Check if this block STARTS with a book name (including numbered ones like 1 Samuel)
            # Regex to match: Optional Number + Space + Book Name + Optional Space + Chapter/Verse
            # e.g. "1 Samuel 1-7", "Genesis 1", "Ruth"
            # Be careful with "1-7" (just numbers) vs "1 Samuel 1-7"
            
            # Pattern: 
            # ^ (Optional 1-4 space) (Word chars) (space) (digits/range)
            # OR just ^ (Word chars)
            
            # Note: "Ruth" has no digits. "1 Samuel" has digits.
            
            # Explicitly look for book pattern first
            book_match = re.match(r"^((?:[1-4]\s)?[A-Za-z]+(?:\s[A-Za-z]+)?)\s+([0-9].*)$", block)
            
            if book_match:
                # detected "Book Name Number"
                book = book_match.group(1).strip()
                numbers = book_match.group(2).strip()
                last_book = book
            else:
                # No clear "Book Number" pattern.
                # Could be:
                # 1. Just numbers: "1-7", "24" (Continues last book)
                # 2. Just Book: "Ruth", "Esther" (No numbers)
                
                # Check if it starts with a number that isn't part of a book name
                if block[0].isdigit():
                    # Check if it's a numbered book "1 Samuel" without chapters? Rare.
                    # Or "1 Samuel" (implies book)
                    # Use a known list of numbered books? 
                    # Simpler: If it looks like "1 Word", it's a book. If "1-2" or "1" or "1,5", it's numbers.
                    
                    # Regex for "Digit then Letter" -> Book (e.g. "1 Samuel")
                    if re.match(r"^\d+\s+[A-Za-z]", block):
                         # likely a book name without explicit chapter numbers? Or "1 Samuel" implies "1 Samuel 1"?
                         # Or just capture it as book
                         book = block
                         numbers = "" # No chapters
                         last_book = book
                    else:
                        # Just numbers
                        if last_book:
                            book = last_book
                            numbers = block
                        else:
                            book = "Unknown"
                            numbers = block
                else:
                    # Starts with letter -> Book
                    book = block
                    numbers = ""
                    last_book = book

            if book:
                last_book = book
            
            # Parse numbers: "1-3", "1, 4", "1-2, 5"
            # Only parsing chapters here.
            # If "Genesis 1:1-5", treat as "1".
            
            # Remove verse parts (everything after :)
            # CAUTION: "Genesis 5:1-10; 6:1-5" -> "5", "6"
            # Simplify: split by comma
            segments = numbers.split(',')
            for seg in segments:
                seg = seg.strip()
                # Remove verse range ":..."
                if ':' in seg:
                    chapter_part = seg.split(':')[0]
                    # But if it's "5:1-10", chapter is 5.
                    # If "5:1-6:2"? Rare in CFM summaries.
                    # CFM usually "Gen 1-2" or "Gen 1:1-5"
                    
                    # Assume simple "Chap:Verses"
                    # Just take chapter part
                    chapter_range = chapter_part
                else:
                    chapter_range = seg
                
                # Parse range "1-3"
                if '-' in chapter_range:
                    try:
                        start, end = map(int, chapter_range.split('-'))
                        for c in range(start, end + 1):
                            chapters.append(ScriptureChapter(book, str(c)))
                    except ValueError:
                         # Fallback for weird formats
                         chapters.append(ScriptureChapter(book, chapter_range))
                else:
                    chapters.append(ScriptureChapter(book, chapter_range))

        return chapters
