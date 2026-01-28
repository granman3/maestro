
import asyncio
import sys
import time
import requests
import aiohttp
from datetime import datetime

# URL being accessed
URL = "https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-old-testament-2026/02?lang=eng"

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

print(f"[{datetime.now().strftime('%H:%M:%S')}] Starting diagnostic for: {URL}")

def test_requests():
    print(f"\n--- Testing 'requests' library (Sync) ---")
    start = time.time()
    try:
        response = requests.get(URL, headers=DEFAULT_HEADERS, timeout=30)
        duration = time.time() - start
        print(f"Status: {response.status_code}")
        print(f"Time: {duration:.2f}s")
        print(f"Content-Length: {len(response.text)}")
        if response.status_code == 200:
            print("Title check: " + ("Success" if "<title>" in response.text else "Failed to find title"))
    except Exception as e:
        print(f"Failed: {e}")

async def test_aiohttp():
    print(f"\n--- Testing 'aiohttp' library (Async) ---")
    start = time.time()
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(URL, headers=DEFAULT_HEADERS, timeout=30) as response:
                text = await response.text()
                duration = time.time() - start
                print(f"Status: {response.status}")
                print(f"Time: {duration:.2f}s")
                print(f"Content-Length: {len(text)}")
    except Exception as e:
        print(f"Failed: {e}")

async def main():
    test_requests()
    await test_aiohttp()

if __name__ == "__main__":
    asyncio.run(main())
