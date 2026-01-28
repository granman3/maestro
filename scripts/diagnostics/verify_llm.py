
import asyncio
import sys
import time
import logging
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.utils.config import Config
from src.services.llm_service import LLMService

logging.basicConfig(level=logging.ERROR)

async def verify_llm():
    print("Loading config...")
    config = Config.load()
    
    print("Initializing LLM Service...")
    try:
        llm_service = LLMService(config)
    except Exception as e:
        print(f"Failed to init LLM service: {e}")
        return

    print(f"Testing DeepSeek API (Model: {llm_service.model}) with max_tokens=1000...")
    start_time = time.time()
    
    try:
        # Simple prompt
        response = await llm_service.complete(
            prompt="Explain the importance of 'Hello World' in programming in one sentence.",
            max_tokens=1000
        )
        duration = time.time() - start_time
        
        print(f"\nResponse: {response}")
        print(f"Duration: {duration:.2f} seconds")
        
    except Exception as e:
        print(f"\nLLM Call Failed: {e}")

if __name__ == "__main__":
    asyncio.run(verify_llm())
