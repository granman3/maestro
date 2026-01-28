#!/usr/bin/env python3
"""
Personal Assistant - Main Entry Point

This is the entry point for the morning brief workflow.
Triggered by cron job at 7:00 AM or can be run manually.

Usage:
    python -m src.main              # Run morning brief with email
    python -m src.main --no-email   # Run without sending email
    python -m src.main --debug      # Run with debug logging
"""

import argparse
import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path

# Ensure project root is in path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.agents.orchestrator import OrchestratorAgent
from src.utils.config import Config
from src.utils.logger import configure_root_logger, get_logger


async def run_morning_brief(
    send_email: bool = True,
    debug: bool = False,
) -> bool:
    """
    Run the morning brief workflow.
    
    Args:
        send_email: Whether to send the email
        debug: Enable debug logging
    
    Returns:
        True if successful, False otherwise
    """
    # Configure logging
    log_level = logging.DEBUG if debug else logging.ERROR
    configure_root_logger(log_level)
    logger = get_logger("app.main")
    
    if debug:
        logger.info("=" * 60)
        logger.info(f"Starting Morning Brief - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info("=" * 60)
    
    try:
        # Load configuration
        config = Config.load()
        if debug:
            logger.info(f"Configuration loaded. Location: {config.location}")
        
        # Create and run orchestrator
        orchestrator = OrchestratorAgent(config)
        
        if debug:
            logger.info("Executing morning brief workflow...")
            
        result = await orchestrator.execute(send_email=send_email)
        
        # Log results
        if result.is_success:
            if debug:
                logger.info("Morning brief completed successfully!")
            
            # Minimal output for success
            print("SUCCESS")
            
            # Print minimal summary of what happened
            data = result.data
            summary = data.get("summary", {})
            failed = summary.get('failed', [])
            
            if failed:
                print(f"Warnings: {len(failed)} agents failed ({', '.join(failed)})")
            
            if data.get("email_sent"):
                print("Email sent successfully.")
            elif send_email:
                print("Email not sent (check configuration).")
            
            return True
        else:
            logger.error(f"Morning brief failed: {result.error}")
            print(f"ERROR: {result.error}")
            return False

            
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        print(f"\n❌ Fatal error: {e}\n")
        return False


def main():
    """Main entry point with CLI argument parsing."""
    parser = argparse.ArgumentParser(
        description="Personal Assistant - AI-Powered Morning Brief",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m src.main              Run morning brief and send email
  python -m src.main --no-email   Run without sending email (for testing)
  python -m src.main --debug      Run with verbose debug output
        """
    )
    
    parser.add_argument(
        "--no-email",
        action="store_true",
        help="Skip sending the email (useful for testing)",
    )
    
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging",
    )
    
    args = parser.parse_args()
    
    # Run the async workflow
    success = asyncio.run(run_morning_brief(
        send_email=not args.no_email,
        debug=args.debug,
    ))
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()

