"""Daily State JSON manager for Personal Assistant."""

import json
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from ..models.daily_state import DailyState, CompletionRecord
from .config import Config
from .logger import get_logger

logger = get_logger(__name__)


class StateManager:
    """Manages Daily State JSON file with archival and history tracking."""
    
    def __init__(self, config: Config):
        self.config = config
        self.state_path = config.get_daily_state_path()
        self.archive_path = config.get_archive_path()
        
        # Ensure directories exist
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.archive_path.mkdir(parents=True, exist_ok=True)
    
    def load(self) -> DailyState:
        """
        Load current daily state or create new one for today.
        
        Returns:
            DailyState instance for today
        """
        today = date.today()
        
        if self.state_path.exists():
            try:
                with open(self.state_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                state = DailyState.from_dict(data)
                
                # Check if state is from a previous day
                if state.date != today:
                    # Archive old state and create new one
                    self._archive_state(state)
                    state = self._create_new_state(today, state)
                
                return state
                
            except (json.JSONDecodeError, KeyError, ValueError) as e:
                logger.error(f"Error loading daily state: {e}")
                return DailyState(date=today)
        
        return DailyState(date=today)
    
    def save(self, state: DailyState) -> None:
        """
        Save daily state to JSON file.
        
        Args:
            state: DailyState instance to save
        """
        try:
            with open(self.state_path, "w", encoding="utf-8") as f:
                json.dump(state.to_dict(), f, indent=2, default=str)
        except IOError as e:
            logger.error(f"Error saving daily state: {e}")
            raise
    
    def _archive_state(self, state: DailyState) -> None:
        """
        Archive a daily state file.
        
        Args:
            state: DailyState to archive
        """
        archive_filename = f"daily_state_{state.date.isoformat()}.json"
        archive_file = self.archive_path / archive_filename
        
        try:
            with open(archive_file, "w", encoding="utf-8") as f:
                json.dump(state.to_dict(), f, indent=2, default=str)
        except IOError as e:
            logger.error(f"Error archiving state: {e}")
    
    def _create_new_state(self, today: date, previous_state: DailyState) -> DailyState:
        """
        Create a new daily state, preserving completion history.
        
        Args:
            today: Today's date
            previous_state: Previous day's state
        
        Returns:
            New DailyState for today
        """
        # Create completion record from previous state
        completion_record = CompletionRecord(
            date=previous_state.date,
            fitness_completed=previous_state.goals.fitness.completed,
            wgu_completed=previous_state.goals.wgu.completed,
        )
        
        # Build new completion history (keep last N days based on retention)
        new_history = previous_state.completion_history.copy()
        new_history.append(completion_record)
        
        # Trim to retention period
        retention_days = self.config.state_retention_days
        if len(new_history) > retention_days:
            new_history = new_history[-retention_days:]
        
        return DailyState(
            date=today,
            morning_brief_sent=False,
            completion_history=new_history,
        )
    
    def cleanup_old_archives(self) -> int:
        """
        Remove archived state files older than retention period.
        
        Returns:
            Number of files removed
        """
        cutoff_date = date.today() - timedelta(days=self.config.state_retention_days)
        removed_count = 0
        
        for archive_file in self.archive_path.glob("daily_state_*.json"):
            try:
                # Extract date from filename
                date_str = archive_file.stem.replace("daily_state_", "")
                file_date = date.fromisoformat(date_str)
                
                if file_date < cutoff_date:
                    archive_file.unlink()
                    removed_count += 1
                    
            except (ValueError, OSError) as e:
                logger.error(f"Error processing archive file {archive_file}: {e}")
        
        return removed_count
    
    def update_fitness_goal(self, workout: str, completed: bool = False) -> None:
        """Update the fitness goal in current state."""
        state = self.load()
        state.goals.fitness.workout = workout
        state.goals.fitness.completed = completed
        self.save(state)
    
    def update_wgu_goal(
        self, 
        study_topic: str, 
        time_block: str, 
        completed: bool = False
    ) -> None:
        """Update the WGU goal in current state."""
        state = self.load()
        state.goals.wgu.study_topic = study_topic
        state.goals.wgu.time_block = time_block
        state.goals.wgu.completed = completed
        self.save(state)
    
    def mark_fitness_completed(self, completed: bool = True) -> None:
        """Mark fitness goal as completed."""
        state = self.load()
        state.goals.fitness.completed = completed
        self.save(state)
    
    def mark_wgu_completed(self, completed: bool = True) -> None:
        """Mark WGU goal as completed."""
        state = self.load()
        state.goals.wgu.completed = completed
        self.save(state)
    
    def mark_morning_brief_sent(self) -> None:
        """Mark that morning brief email was sent."""
        state = self.load()
        state.morning_brief_sent = True
        self.save(state)
    
    def get_completion_stats(self) -> dict:
        """
        Get completion statistics from history.
        
        Returns:
            Dictionary with completion stats
        """
        state = self.load()
        history = state.completion_history
        
        if not history:
            return {
                "total_days": 0,
                "fitness_completed": 0,
                "wgu_completed": 0,
                "fitness_rate": 0.0,
                "wgu_rate": 0.0,
            }
        
        total = len(history)
        fitness_completed = sum(1 for r in history if r.fitness_completed)
        wgu_completed = sum(1 for r in history if r.wgu_completed)
        
        return {
            "total_days": total,
            "fitness_completed": fitness_completed,
            "wgu_completed": wgu_completed,
            "fitness_rate": fitness_completed / total if total > 0 else 0.0,
            "wgu_rate": wgu_completed / total if total > 0 else 0.0,
        }

