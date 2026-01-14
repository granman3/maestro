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
        self.cfm_data = self._load_cfm_data()
        self.scraper_service = scraper_service

    async def get_scripture_text(self, reference: str) -> str:
        """
        Get the actual text for a given scripture reference.
        Tries bible-api.com first (fast, JSON), then falls back to LDS.org scraping.
        """
        if not reference or reference == "Review and Ponder":
             return "No specific verses assigned today. Ponder on previous readings."

        # 1. Try public Bible API (Works for OT, NT)
        # Check if book is standard Bible (Genesis, Exodus, etc.)
        # Exclusion list (LDS unique books in current OT year: Moses, Abraham)
        is_lds_unique = any(x in reference for x in ["Moses", "Abraham", "Joseph Smith"])
        
        text = ""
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
                pass # Fallback to scraping

        # 2. Fallback to Scraper Service (LDS.org) works for Moses/Abraham too
        if self.scraper_service:
            # We need to map reference to a URL or use a search/lookup
            # For simplicity, if we lack a direct URL generator here, we might need to rely on the agent 
            # to pass the scraper or improve ScraperService to handle "Reference -> URL"
            # Let's try to construct a basic LDS.org URL if it's Moses/Abraham
            # Moses: https://www.churchofjesuschrist.org/study/scriptures/pgp/moses/1?lang=eng
            # Abraham: https://www.churchofjesuschrist.org/study/scriptures/pgp/abr/3?lang=eng
            
            book_map = {
                "Moses": "pgp/moses",
                "Abraham": "pgp/abr",
                "Genesis": "ot/gen" 
            }
            
            # Simple parser to get book/chapter
            parts = reference.split()
            if len(parts) >= 2:
                book = parts[0]
                chapter_part = parts[-1]
                # Handle "1 Samuel"
                if parts[0].isdigit():
                    book = f"{parts[0]} {parts[1]}"
                
                # Extract chapter number (ignore verses for URL)
                chapter = chapter_part.split(':')[0]
                
                slug = book_map.get(book)
                if not slug and not is_lds_unique: 
                     # Try generic OT mapping if needed, but Bible API should have caught it
                     pass

                if slug:
                    url = f"https://www.churchofjesuschrist.org/study/scriptures/{slug}/{chapter}?lang=eng"
                    # Use scraper to get text
                    # We might need to expose a generic "fetch text" on Scraper or use existing
                    # Since ScraperService is available, let's assume we can add/use a method there
                    # For now, let's just return a link if we can't scrape text easily without a new method
                    # But user WANTS text. 
                    # Let's add a `scrape_scripture_text(url)` to ScraperService in next step?
                    # Or use `get_lesson_full_content` style.
                    
                    try:
                         # Requires adding this method to ScraperService or accessing private
                         text = await self.scraper_service.scrape_scripture_text(url)
                         if text:
                             return text
                    except Exception:
                        pass

        return f"Read {reference} at https://www.churchofjesuschrist.org/study/scriptures"



    def _load_cfm_data(self) -> List[Dict[str, Any]]:
        """Load the Come Follow Me JSON data."""
        cfm_path = self.data_path.parent / "ComeFollowMe.json" # Assuming athena/ComeFollowMe.json
        # Handle different project structures if needed, but based on file viewing:
        # data_path is likely .../athena/data
        # ComeFollowMe.json is in .../athena/
        
        # Try both locations
        if not cfm_path.exists():
            cfm_path = self.data_path / "ComeFollowMe.json"
        
        if not cfm_path.exists():
             # Fallback to parent of data path
             cfm_path = self.data_path.parent / "ComeFollowMe.json"

        if cfm_path.exists():
            with open(cfm_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return []

    def get_assignment_for_week(self, week_num: int) -> Dict[str, Any]:
        """Get the full assignment entry for a specific week."""
        # Clean inputs - week_num is 1-based
        if not self.cfm_data:
            return {}
        
        # Determine index (week 1 is at index 0? Or is week parsing needed?)
        # The JSON has "week": "December 29-January 4" but no ID.
        # However, it seems to be in order.
        if 1 <= week_num <= len(self.cfm_data):
            return self.cfm_data[week_num - 1]
        return {}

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
        Break the week's chapters into 7 daily chunks.
        Returns a list of 7 strings (one for each day).
        """
        chapters = self.get_chapters_for_week(week_num)
        if not chapters:
            return ["No scripture assigned"] * 7

        daily_assignments = [""] * 7
        
        # Strategy: Distribute chapters as evenly as possible
        total_chapters = len(chapters)
        
        if total_chapters == 0:
             return ["No scripture assigned"] * 7

        # Base items per day
        base_per_day = total_chapters // 7
        remainder = total_chapters % 7
        
        current_idx = 0
        for day in range(7):
            # How many chapters for this day?
            # Distribute remainder over the first few days (or spread out?)
            # Let's spread out: remainder days get base+1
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
                # If we have fewer than 7 chapters, some days get "Review"
                # If total_chapters < 7, base=0, remainder=total.
                # Days 0 to remainder-1 get 1 chapter.
                # Days remainder to 6 get empty?
                # Better: "Ponder and Review"
                daily_assignments[day] = "Ponder and apply previous readings"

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
