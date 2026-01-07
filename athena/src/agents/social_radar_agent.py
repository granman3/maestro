"""Social Radar Agent for Project Athena."""

from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..utils.config import Config


class SocialRadarAgent(BaseAgent):
    """
    Social Radar Agent - Placeholder for future social tracking features.
    
    Note: Birthday tracking has been removed as the data is not available.
    """
    
    name = "social_radar"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[Any] = None,
        oauth_manager: Optional[Any] = None,
        calendar_service: Optional[Any] = None,
    ):
        """
        Initialize Social Radar Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service (unused)
            oauth_manager: OAuth manager (unused)
            calendar_service: Calendar service (unused)
        """
        super().__init__(config, llm_service)
    
    async def execute(
        self,
        days_ahead: int = 3,
        **kwargs: Any
    ) -> AgentOutput:
        """
        Execute social radar (currently returns empty data).
        
        Args:
            days_ahead: Number of days to look ahead (unused)
        
        Returns:
            AgentOutput with empty data
        """
        # Return empty success response
        data = {
            "birthdays": [],
            "count": 0,
            "lookahead_days": days_ahead,
            "summary": "No social events to track.",
        }
        
        return AgentOutput.success(
            agent_name=self.name,
            data=data,
        )

