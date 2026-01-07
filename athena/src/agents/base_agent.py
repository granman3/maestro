"""Base Agent class for Project Athena."""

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
    Abstract base class for all Athena agents.
    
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
        self.logger = get_logger(f"athena.agents.{self.name}")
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
            self.logger.error(f"Agent {self.name} timed out after {self.timeout}s")
            return AgentOutput.timeout(self.name, self.timeout)
            
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            self.logger.error(f"Agent {self.name} failed: {e}")
            return AgentOutput.error(
                self.name,
                str(e),
                execution_time_ms=execution_time_ms
            )
    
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
    
    def load_prompt_template(self, template_name: str) -> str:
        """
        Load a prompt template from file.
        
        Args:
            template_name: Name of the template (without .txt extension)
        
        Returns:
            Template content as string
        """
        template_path = self.config.get_prompt_path(template_name)
        
        if template_path.exists():
            return template_path.read_text(encoding="utf-8")
        
        self.logger.error(f"Prompt template not found: {template_path}")
        return ""
    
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


class ServiceAgent(BaseAgent):
    """
    Base class for agents that primarily wrap external services.
    
    Adds retry logic for service calls.
    """
    
    async def retry_operation(
        self,
        operation,
        *args,
        max_retries: Optional[int] = None,
        retry_delay: Optional[float] = None,
        **kwargs
    ) -> Any:
        """
        Execute an operation with retry logic.
        
        Args:
            operation: Async callable to execute
            *args: Positional arguments for operation
            max_retries: Maximum number of retries (default from config)
            retry_delay: Delay between retries in seconds (default from config)
            **kwargs: Keyword arguments for operation
        
        Returns:
            Result of the operation
        
        Raises:
            Last exception if all retries fail
        """
        if max_retries is None:
            max_retries = self.agent_config.retry_count
        if retry_delay is None:
            retry_delay = self.agent_config.retry_delay
        
        last_exception: Optional[Exception] = None
        
        for attempt in range(max_retries + 1):
            try:
                return await operation(*args, **kwargs)
            except Exception as e:
                last_exception = e
                if attempt < max_retries:
                    # Exponential backoff
                    delay = retry_delay * (2 ** attempt)
                    self.logger.error(
                        f"Attempt {attempt + 1} failed: {e}. "
                        f"Retrying in {delay}s..."
                    )
                    await asyncio.sleep(delay)
        
        if last_exception:
            raise last_exception
        raise RuntimeError("Retry operation failed with no exception")

