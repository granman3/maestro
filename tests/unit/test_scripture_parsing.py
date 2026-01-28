import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parents[2]
sys.path.insert(0, str(project_root))

from src.services.scripture_service import ScriptureService

def test_parsing():
    # Use relative path to data directory
    data_path = project_root / 'data'
    service = ScriptureService(data_path)
    
    test_cases = [
        "Genesis 1-2",
        "Genesis 1-2; Moses 2",
        "Ruth; 1 Samuel 1-7",
        "Exodus 19-20; 24; 31-34",
        "Psalms 1-2; 8; 19-33; 40; 46"
    ]
    
    for ref in test_cases:
        print(f"\nParsing: '{ref}'")
        try:
            chapters = service.parse_scripture_string(ref)
            for c in chapters:
                print(f"  - {c.book} {c.chapter}")
        except Exception as e:
            print(f"  Error: {e}")

def test_distribution():
    data_path = project_root / 'data'
    service = ScriptureService(data_path)
    
    print("\n--- Distribution Test ---")
    
    # week 3: "January 12-18": "Genesis 1-2; Moses 2-3; Abraham 4-5"
    # This might depend on the actual content of ComeFollowMe.json, so results may vary if data changes.
    try:
        week_3_chunks = service.get_daily_chunks(3)
        for i, day in enumerate(week_3_chunks):
            print(f"Day {i}: {day}")
    except Exception as e:
        print(f"Error testing distribution: {e}")

if __name__ == "__main__":
    test_parsing()
    test_distribution()
