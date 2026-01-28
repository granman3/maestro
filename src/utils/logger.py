"""Logging utilities for Personal Assistant."""

import logging
import sys
from typing import Optional


def get_logger(name: str, level: int = logging.ERROR) -> logging.Logger:
    """
    Get a logger instance with minimal configuration (errors only by default).
    
    Args:
        name: Logger name (typically __name__ of the calling module)
        level: Logging level (default: ERROR for minimal logging)
    
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    
    # Only configure if not already configured
    if not logger.handlers:
        logger.setLevel(level)
        
        # Console handler
        handler = logging.StreamHandler(sys.stderr)
        handler.setLevel(level)
        
        # Format: timestamp - name - level - message
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    
    return logger


def configure_root_logger(level: int = logging.ERROR) -> None:
    """
    Configure the root logger for the application.
    
    Args:
        level: Logging level for the root logger
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stderr,
    )


class LogContext:
    """Context manager for temporary log level changes."""
    
    def __init__(self, logger: logging.Logger, level: int):
        self.logger = logger
        self.new_level = level
        self.old_level: Optional[int] = None
    
    def __enter__(self) -> logging.Logger:
        self.old_level = self.logger.level
        self.logger.setLevel(self.new_level)
        return self.logger
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self.old_level is not None:
            self.logger.setLevel(self.old_level)

