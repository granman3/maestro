#!/usr/bin/env python3
"""
Project Athena - Main Entry Point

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
    log_level = logging.DEBUG if debug else logging.INFO
    configure_root_logger(log_level)
    logger = get_logger("athena.main")
    
    logger.info("=" * 60)
    logger.info(f"Starting Morning Brief - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)
    
    try:
        # Load configuration
        config = Config.load()
        logger.info(f"Configuration loaded. Location: {config.location}")
        
        # Create and run orchestrator
        orchestrator = OrchestratorAgent(config)
        
        logger.info("Executing morning brief workflow...")
        result = await orchestrator.execute(send_email=send_email)
        
        # Log results
        if result.is_success:
            logger.info("Morning brief completed successfully!")
            data = result.data
            
            # Print summary
            print("\n" + "=" * 60)
            print("MORNING BRIEF COMPLETE")
            print("=" * 60)
            print(f"Execution time: {data.get('execution_time', 'N/A')}")
            print(f"Agents executed: {len(data.get('agents_executed', []))}")
            
            summary = data.get("summary", {})
            successful = summary.get('successful', [])
            partial = summary.get('partial', [])
            failed = summary.get('failed', [])
            disabled = summary.get('disabled', [])
            
            print(f"  - Successful: {len(successful)}")
            if successful:
                print(f"    {', '.join(successful)}")
            
            if partial:
                print(f"  - Partial: {len(partial)}")
                print(f"    {', '.join(partial)}")
                # Show error messages for partial agents
                for agent_name in partial:
                    agent_output = data.get('outputs', {}).get(agent_name, {})
                    if isinstance(agent_output, dict) and agent_output.get('error'):
                        print(f"      {agent_name}: {agent_output['error']}")
            
            if failed:
                print(f"  - Failed: {len(failed)}")
                print(f"    {', '.join(failed)}")
                # Show error messages for failed agents
                for agent_name in failed:
                    agent_output = data.get('outputs', {}).get(agent_name, {})
                    if isinstance(agent_output, dict) and agent_output.get('error'):
                        print(f"      {agent_name}: {agent_output['error']}")
            
            if disabled:
                print(f"  - Disabled: {len(disabled)}")
                print(f"    {', '.join(disabled)}")
            
            if data.get("email_sent"):
                print("\n✅ Email sent successfully!")
            elif send_email:
                print("\n⚠️ Email not sent (check configuration)")
            else:
                print("\n📧 Email skipped (--no-email flag)")
            
            print("=" * 60 + "\n")
            
            return True
        else:
            logger.error(f"Morning brief failed: {result.error}")
            print(f"\n❌ Morning brief failed: {result.error}\n")
            return False
            
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        print(f"\n❌ Fatal error: {e}\n")
        return False


def main():
    """Main entry point with CLI argument parsing."""
    parser = argparse.ArgumentParser(
        description="Project Athena - AI-Powered Morning Brief",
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

