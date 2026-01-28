#!/usr/bin/env python3
"""
Agent Runner Script
Allows running individual agents with real LLM integration for testing and fine-tuning.

Usage:
    python -m src.run_agent <agent_name> [options]
    
Examples:
    python -m src.run_agent wgu                         # Run WGU agent with default input
    python -m src.run_agent spiritual --dry-run         # Run Spiritual agent in dry-run mode
    python -m src.run_agent wgu --input '{"free_blocks": []}'  # Run with custom input
"""

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, Type

# Ensure project root is in path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.utils.config import Config
from src.utils.logger import configure_root_logger
from src.services.llm_service import LLMService

# Import Agents
from src.agents.base_agent import BaseAgent
from src.agents.wgu_agent import WGUAgent
from src.agents.spiritual_agent import SpiritualAgent
from src.agents.weather_agent import WeatherAgent
from src.agents.calendar_agent import CalendarAgent
from src.agents.fitness_agent import FitnessAgent
from src.agents.ghostwriter_agent import GhostwriterAgent
from src.agents.linguist_agent import LinguistAgent
from src.agents.event_scout_agent import EventScoutAgent
# Add other agents here as needed

# Map agent names to classes
# Map agent names to classes
AGENT_MAP: Dict[str, Type[BaseAgent]] = {
    "wgu": WGUAgent,
    "spiritual": SpiritualAgent,
    "weather": WeatherAgent,
    "calendar": CalendarAgent,
    "fitness": FitnessAgent,
    "ghostwriter": GhostwriterAgent,
    "linguist": LinguistAgent,
    "events": EventScoutAgent,
}

def parse_args():
    parser = argparse.ArgumentParser(description="Run an individual agent for testing/fine-tuning.")
    parser.add_argument("agent", choices=AGENT_MAP.keys(), help="Name of the agent to run")
    parser.add_argument("--dry-run", action="store_true", help="Run in dry-run mode (if supported)")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    parser.add_argument("--input", type=str, help="JSON string of input arguments for the agent")
    return parser.parse_args()

async def run_agent(agent_name: str, input_data: Dict[str, Any], debug: bool = False):
    # Configure logging
    log_level = logging.DEBUG if debug else logging.INFO
    configure_root_logger(log_level)
    
    # Load Config
    config = Config.load()
    
    # Initialize Services
    llm_service = LLMService(config)
    
    # Get Agent Class
    agent_class = AGENT_MAP[agent_name]
    
    # Instantiate Agent
    # Note: Some agents might require specific extra args. 
    # For now, we assume standard init (config, llm_service).
    # We might need to make StateManager optional or handle it if the agent requires it.
    try:
        agent = agent_class(config=config, llm_service=llm_service)
    except TypeError:
        # Fallback for agents that might strictly require state_manager or other args not yet handled
        # We can improve this as we encounter specific agents
        print(f"⚠️  Warning: determining init signature for {agent_name}...")
        # For WGU agent specifically, it takes state_manager optional, so init above works.
        # If others fail, we'll need to handle them here.
        raise

    print(f"\n🤖 Running Agent: {agent_name}")
    print(f"📝 Input Data: {json.dumps(input_data, indent=2)}")
    print("-" * 50)

    try:
        # Run Agent
        result = await agent.run(**input_data)
        
        print("-" * 50)
        if result.is_success:
            print("✅ SUCCESS")
            print("📊 Result Data:")
            print(json.dumps(result.data, indent=2, default=str)) # default=str to handle dates etc
        else:
            print("❌ FAILED")
            print(f"Error: {result.error}")
            
    except Exception as e:
        print(f"\n❌ CRITICAL ERROR: {e}")
        import traceback
        traceback.print_exc()

def main():
    args = parse_args()
    
    # Parse input JSON if provided
    input_data = {}
    if args.input:
        try:
            input_data = json.loads(args.input)
        except json.JSONDecodeError as e:
            print(f"Error parsing input JSON: {e}")
            sys.exit(1)
            
    # Add dry_run to input if specified (some agents might look for it in kwargs)
    if args.dry_run:
        input_data["dry_run"] = True

    asyncio.run(run_agent(args.agent, input_data, args.debug))

if __name__ == "__main__":
    main()
