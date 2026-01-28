"""Shared utility functions for Personal Assistant."""

import json
from datetime import date
from pathlib import Path


def get_cfm_week(start_date: date = date(2025, 12, 29)) -> int:
    """
    Get current Come, Follow Me week number (1-52).
    
    Args:
        start_date: Start date of the CFM year. 
                   For Old Testament 2026, it is Dec 29, 2025.
    
    Returns:
        Current week number (1-52).
    """
    today = date.today()
    
    # Calculate weeks since CFM start
    days_diff = (today - start_date).days
    
    if days_diff < 0:
        # Before CFM starts, return week 1
        return 1
    
    # Calculate week number (1-52)
    week_number = (days_diff // 7) + 1
    
    # Cap at 52 weeks
    return min(week_number, 52)


def load_cfm_schedule(data_dir: Path) -> dict[int, dict[str, str]]:
    """
    Load Come, Follow Me schedule from JSON.
    
    Args:
        data_dir: Directory containing the data files.
        
    Returns:
        Dictionary mapping week number to lesson info.
    """
    schedule_path = data_dir / "cfm_schedule_2026.json"
    if not schedule_path.exists():
        return {}
    
    with open(schedule_path, "r", encoding="utf-8") as f:
        data = json.load(f)
        # Convert string keys to integers
        return {int(k): v for k, v in data.items()}
