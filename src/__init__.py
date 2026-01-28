# Personal Assistant - AI Agent Architecture
# Personal assistant system with 10 specialized AI agents

"""
Personal Assistant is a personal assistant system with 10 specialized AI agents
orchestrated by a central Orchestrator. The system runs locally, triggered
by a cron job at 7:00 AM (Morning Brief).

Agents:
    1. Orchestrator - Coordinates all agents and compiles output
    2. Weather - Current conditions and severity alerts
    3. Calendar - Schedule priorities and free blocks
    4. Social Radar - Social event tracking (placeholder)
    5. Fitness - Recovery score and workout recommendations
    6. WGU - Network+ exam study planning
    7. Event Scout - Tech event discovery
    8. Ghostwriter - LinkedIn post generation
    9. Spiritual - Come, Follow Me lessons
    10. Linguist - Italian vocabulary

Usage:
    python -m src.main              # Run morning brief with email
    python -m src.main --no-email   # Run without sending email
    python -m src.main --debug      # Run with debug logging
"""

__version__ = "1.0.0"
__author__ = "Personal Assistant"

from .utils.config import Config
from .utils.logger import get_logger
from .utils.state_manager import StateManager
from .agents.orchestrator import OrchestratorAgent

__all__ = [
    "Config",
    "get_logger",
    "StateManager",
    "OrchestratorAgent",
]
