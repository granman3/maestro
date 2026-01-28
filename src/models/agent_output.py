"""Agent output data models for Personal Assistant."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class AgentStatus(Enum):
    """Status of agent execution."""
    SUCCESS = "success"
    PARTIAL = "partial"  # Some data retrieved but with issues
    ERROR = "error"
    DISABLED = "disabled"
    TIMEOUT = "timeout"


@dataclass
class AgentOutput:
    """
    Standardized output format for all agents.
    
    All agents return this format to ensure consistent handling
    by the Orchestrator.
    """
    agent_name: str
    status: AgentStatus
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    timestamp: datetime = field(default_factory=datetime.now)
    execution_time_ms: int = 0
    
    @property
    def is_success(self) -> bool:
        """Check if agent executed successfully."""
        return self.status in (AgentStatus.SUCCESS, AgentStatus.PARTIAL)
    
    @property
    def has_data(self) -> bool:
        """Check if agent has any data."""
        return bool(self.data)
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get a value from the data dictionary."""
        return self.data.get(key, default)
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "agent_name": self.agent_name,
            "status": self.status.value,
            "data": self.data,
            "error": self.error,
            "timestamp": self.timestamp.isoformat(),
            "execution_time_ms": self.execution_time_ms,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AgentOutput":
        """Create AgentOutput from dictionary."""
        return cls(
            agent_name=data["agent_name"],
            status=AgentStatus(data["status"]),
            data=data.get("data", {}),
            error=data.get("error"),
            timestamp=datetime.fromisoformat(data["timestamp"]),
            execution_time_ms=data.get("execution_time_ms", 0),
        )
    
    @classmethod
    def success(
        cls, 
        agent_name: str, 
        data: dict[str, Any],
        execution_time_ms: int = 0
    ) -> "AgentOutput":
        """Create a successful agent output."""
        return cls(
            agent_name=agent_name,
            status=AgentStatus.SUCCESS,
            data=data,
            execution_time_ms=execution_time_ms,
        )
    
    @classmethod
    def partial(
        cls,
        agent_name: str,
        data: dict[str, Any],
        error: str,
        execution_time_ms: int = 0
    ) -> "AgentOutput":
        """Create a partial success agent output."""
        return cls(
            agent_name=agent_name,
            status=AgentStatus.PARTIAL,
            data=data,
            error=error,
            execution_time_ms=execution_time_ms,
        )
    
    @classmethod
    def error(
        cls,
        agent_name: str,
        error: str,
        execution_time_ms: int = 0
    ) -> "AgentOutput":
        """Create an error agent output."""
        return cls(
            agent_name=agent_name,
            status=AgentStatus.ERROR,
            error=error,
            execution_time_ms=execution_time_ms,
        )
    
    @classmethod
    def disabled(cls, agent_name: str) -> "AgentOutput":
        """Create a disabled agent output."""
        return cls(
            agent_name=agent_name,
            status=AgentStatus.DISABLED,
            error="Agent is disabled in configuration",
        )
    
    @classmethod
    def timeout(cls, agent_name: str, timeout_seconds: int) -> "AgentOutput":
        """Create a timeout agent output."""
        return cls(
            agent_name=agent_name,
            status=AgentStatus.TIMEOUT,
            error=f"Agent timed out after {timeout_seconds} seconds",
        )


# Type aliases for common agent data structures
WeatherData = dict[str, Any]
CalendarData = dict[str, Any]
FitnessData = dict[str, Any]
WGUData = dict[str, Any]
NewsData = dict[str, Any]
LinkedInDraft = dict[str, Any]

