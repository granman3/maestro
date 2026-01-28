"""Base Agent class for Personal Assistant."""

import asyncio
import time
from abc import ABC, abstractmethod
from typing import Any, Optional, TYPE_CHECKING

from ..models.agent_output import AgentOutput, AgentStatus
from ..utils.config import Config, AgentConfig
from ..utils.logger import get_logger

if TYPE_CHECKING:
    from ..services.llm_service import LLMService


class BaseAgent(ABC):
    """
    Abstract base class for all Personal Assistant agents.
    
    Provides:
    - Async execution interface
    - LLM service integration
    - Error handling and logging
    - Standardized output format
    """
    
    # Agent name - override in subclasses
    name: str = "base_agent"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional["LLMService"] = None,
    ):
        """
        Initialize the agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for AI-powered analysis
        """
        self.config = config
        self.llm_service = llm_service
        self.logger = get_logger(f"app.agents.{self.name}")
        self._agent_config: Optional[AgentConfig] = None
    
    @property
    def agent_config(self) -> AgentConfig:
        """Get agent-specific configuration."""
        if self._agent_config is None:
            self._agent_config = self.config.get_agent_config(self.name)
        return self._agent_config
    
    @property
    def is_enabled(self) -> bool:
        """Check if this agent is enabled."""
        return self.agent_config.enabled
    
    @property
    def timeout(self) -> int:
        """Get timeout for this agent."""
        return self.agent_config.timeout
    
    async def run(self, **kwargs: Any) -> AgentOutput:
        """
        Execute the agent with error handling and timeout.
        
        Args:
            **kwargs: Agent-specific input parameters
        
        Returns:
            AgentOutput with results or error information
        """
        # Check if agent is enabled
        if not self.is_enabled:
            return AgentOutput.disabled(self.name)
        
        start_time = time.time()
        
        # Retry loop
        retry_count = self.agent_config.retry_count
        retry_delay = self.agent_config.retry_delay
        
        for attempt in range(retry_count + 1):
            try:
                # Execute with timeout
                result = await asyncio.wait_for(
                    self.execute(**kwargs),
                    timeout=self.timeout
                )
                
                execution_time_ms = int((time.time() - start_time) * 1000)
                result.execution_time_ms = execution_time_ms
                
                return result
                
            except asyncio.TimeoutError:
                # On timeout, we might want to retry or just fail immediately depending on preference.
                # Here we treat timeout as a failure that uses up a retry attempt.
                self.logger.warning(f"Agent {self.name} timed out (attempt {attempt + 1}/{retry_count + 1})")
                if attempt < retry_count:
                    await asyncio.sleep(retry_delay)
                    continue
                
                return AgentOutput.timeout(self.name, self.timeout)
                
            except Exception as e:
                self.logger.warning(f"Agent {self.name} failed (attempt {attempt + 1}/{retry_count + 1}): {e}")
                
                if attempt < retry_count:
                    await asyncio.sleep(retry_delay)
                    continue
                
                execution_time_ms = int((time.time() - start_time) * 1000)
                return AgentOutput.error(
                    self.name,
                    str(e),
                    execution_time_ms=execution_time_ms
                )
        
        # Should not be reached given the returns above, but safe fallback
        execution_time_ms = int((time.time() - start_time) * 1000)
        return AgentOutput.error(self.name, "Max retries exceeded", execution_time_ms)
    
    @abstractmethod
    async def execute(self, **kwargs: Any) -> AgentOutput:
        """
        Execute the agent's main logic.
        
        Override this method in subclasses to implement agent functionality.
        
        Args:
            **kwargs: Agent-specific input parameters
        
        Returns:
            AgentOutput with results
        """
        pass
    
    async def llm_analyze(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        **kwargs: Any
    ) -> str:
        """
        Use LLM service for analysis.
        
        Args:
            prompt: User prompt to send to LLM
            system_prompt: Optional system prompt
            **kwargs: Additional LLM parameters
        
        Returns:
            LLM response text
        
        Raises:
            RuntimeError: If LLM service is not available
        """
        if self.llm_service is None:
            raise RuntimeError(f"LLM service not available for agent {self.name}")
        
        return await self.llm_service.complete(
            prompt=prompt,
            system_prompt=system_prompt,
            **kwargs
        )
    
    async def llm_analyze_json(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        **kwargs: Any
    ) -> dict[str, Any]:
        """
        Use LLM service for analysis and parse JSON response.
        
        Args:
            prompt: User prompt to send to LLM
            system_prompt: Optional system prompt
            **kwargs: Additional LLM parameters
        
        Returns:
            Parsed JSON response as dictionary
        
        Raises:
            RuntimeError: If LLM service is not available
            ValueError: If response is not valid JSON
        """
        if self.llm_service is None:
            raise RuntimeError(f"LLM service not available for agent {self.name}")
        
        return await self.llm_service.complete_json(
            prompt=prompt,
            system_prompt=system_prompt,
            **kwargs
        )
    
    def format_prompt(self, template: str, **kwargs: Any) -> str:
        """
        Format a prompt template with variables.
        
        Args:
            template: Template string with {variable} placeholders
            **kwargs: Variables to substitute
        
        Returns:
            Formatted prompt string
        """
        try:
            return template.format(**kwargs)
        except KeyError as e:
            self.logger.error(f"Missing template variable: {e}")
            return template


