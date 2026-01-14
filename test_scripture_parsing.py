from pathlib import Path
from athena.src.services.scripture_service import ScriptureService

def test_parsing():
    # Mock data path
    service = ScriptureService(Path("c:/Users/Rock/Documents/Code/PersonalAssistant/athena/data"))
    
    test_cases = [
        "Genesis 1-2",
        "Genesis 1-2; Moses 2",
        "Ruth; 1 Samuel 1-7",
        "Exodus 19-20; 24; 31-34",
        "Psalms 1-2; 8; 19-33; 40; 46"
    ]
    
    for ref in test_cases:
        print(f"\nParsing: '{ref}'")
        chapters = service.parse_scripture_string(ref)
        for c in chapters:
            print(f"  - {c.book} {c.chapter}")

def test_distribution():
    service = ScriptureService(Path("c:/Users/Rock/Documents/Code/PersonalAssistant/athena/data"))
    # Mock return for a specific week if needed, or just test logic
    # Let's test get_daily_chunks logic with a mock list
    
    print("\n--- Distribution Test ---")
    
    # week 3: "January 12-18": "Genesis 1-2; Moses 2-3; Abraham 4-5"
    # Expected: Gen 1, Gen 2, Mos 2, Mos 3, Abr 4, Abr 5 (6 chapters)
    week_3_chunks = service.get_daily_chunks(3)
    for i, day in enumerate(week_3_chunks):
        print(f"Day {i}: {day}")

if __name__ == "__main__":
    test_parsing()
    test_distribution()
