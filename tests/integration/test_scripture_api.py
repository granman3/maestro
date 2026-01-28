
import asyncio
import aiohttp
import json
import sys

# Test URL for Genesis 1 (Old Testament is the current CFM volume for 2026)
# Based on the user's context (Jan 2026), they are likely studying the Old Testament.
# URL pattern guess: https://openscriptureapi.org/api/scriptures/v1/lds/en/volume/oldtestament/genesis/1

URL = "https://openscriptureapi.org/api/scriptures/v1/lds/en/volume/oldtestament/genesis/1"

async def test_api():
    print(f"Testing API: {URL}")
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(URL) as response:
                print(f"Status: {response.status}")
                if response.status == 200:
                    data = await response.json()
                    print("\nResponse Structure (keys):", list(data.keys()) if isinstance(data, dict) else "List")
                    print("\nSample Data:")
                    print(json.dumps(data, indent=2)[:500] + "...")
                else:
                    text = await response.text()
                    print(f"Error: {text}")
    except Exception as e:
        print(f"Exception: {e}")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(test_api())
