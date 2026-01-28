"""Daily State data models for Personal Assistant."""

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional


@dataclass
class FitnessGoal:
    """Fitness goal for the day."""
    workout: str = ""
    completed: bool = False
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "workout": self.workout,
            "completed": self.completed,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FitnessGoal":
        return cls(
            workout=data.get("workout", ""),
            completed=data.get("completed", False),
        )


@dataclass
class WGUGoal:
    """WGU study goal for the day."""
    study_topic: str = ""
    time_block: str = ""
    completed: bool = False
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "study_topic": self.study_topic,
            "time_block": self.time_block,
            "completed": self.completed,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WGUGoal":
        return cls(
            study_topic=data.get("study_topic", ""),
            time_block=data.get("time_block", ""),
            completed=data.get("completed", False),
        )


@dataclass
class Goals:
    """Container for all daily goals."""
    fitness: FitnessGoal = field(default_factory=FitnessGoal)
    wgu: WGUGoal = field(default_factory=WGUGoal)
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "fitness": self.fitness.to_dict(),
            "wgu": self.wgu.to_dict(),
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Goals":
        return cls(
            fitness=FitnessGoal.from_dict(data.get("fitness", {})),
            wgu=WGUGoal.from_dict(data.get("wgu", {})),
        )


@dataclass
class CompletionRecord:
    """Historical completion record for a single day."""
    date: date
    fitness_completed: bool = False
    wgu_completed: bool = False
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date.isoformat(),
            "fitness": {"completed": self.fitness_completed},
            "wgu": {"completed": self.wgu_completed},
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CompletionRecord":
        date_value = data.get("date", "")
        if isinstance(date_value, str):
            record_date = date.fromisoformat(date_value)
        else:
            record_date = date_value
        
        return cls(
            date=record_date,
            fitness_completed=data.get("fitness", {}).get("completed", False),
            wgu_completed=data.get("wgu", {}).get("completed", False),
        )


@dataclass
class DailyState:
    """
    Daily state tracking for Personal Assistant.
    
    Tracks goals, completion status, historical data, and agent outputs for the day.
    """
    date: date
    morning_brief_sent: bool = False
    goals: Goals = field(default_factory=Goals)
    completion_history: list[CompletionRecord] = field(default_factory=list)
    agent_outputs: dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date.isoformat(),
            "morning_brief_sent": self.morning_brief_sent,
            "goals": self.goals.to_dict(),
            "completion_history": [r.to_dict() for r in self.completion_history],
            "outputs": self.agent_outputs,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DailyState":
        date_value = data.get("date", "")
        if isinstance(date_value, str):
            state_date = date.fromisoformat(date_value)
        else:
            state_date = date_value
        
        history_data = data.get("completion_history", [])
        history = [CompletionRecord.from_dict(r) for r in history_data]
        
        # Support both "outputs" and "agent_outputs" for backward compatibility
        agent_outputs = data.get("outputs", data.get("agent_outputs", {}))
        
        return cls(
            date=state_date,
            morning_brief_sent=data.get("morning_brief_sent", False),
            goals=Goals.from_dict(data.get("goals", {})),
            completion_history=history,
            agent_outputs=agent_outputs,
        )

