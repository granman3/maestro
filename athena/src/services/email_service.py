"""Email Service for Project Athena - SMTP email sender."""

import asyncio
import json
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Optional

from jinja2 import Environment, DictLoader, select_autoescape

from ..utils.config import Config
from ..utils.logger import get_logger
from ..utils.templates import EMAIL_TEMPLATE

logger = get_logger(__name__)


class EmailService:
    """
    SMTP Email sender for morning brief.
    
    Features:
    - Mobile-first responsive HTML emails
    - Retry logic with exponential backoff
    - Failed email backup to disk
    - Jinja2 template rendering
    """
    
    def __init__(self, config: Config):
        """
        Initialize email service.
        
        Args:
            config: Application configuration
        """
        self.config = config
        self.smtp_host = config.email.smtp_host
        self.smtp_port = config.email.smtp_port
        self.username = config.email.username
        self.password = config.email.password
        self.recipient = config.email.recipient or config.email.username
        
        # Retry configuration
        self.max_retries = config.email.retry_count
        self.retry_delays = config.email.retry_delays
        
        # Initialize Jinja2 environment with embedded template
        self.jinja_env = Environment(
            loader=DictLoader({"email_template.html": EMAIL_TEMPLATE}),
            autoescape=select_autoescape(["html", "xml"]),
        )
    
    async def send_morning_brief(
        self,
        data: dict[str, Any],
        subject: Optional[str] = None,
    ) -> bool:
        """
        Send the morning brief email.
        
        Args:
            data: Dictionary with all agent outputs
            subject: Optional custom subject line
        
        Returns:
            True if sent successfully, False otherwise
        """
        if not subject:
            today = datetime.now().strftime("%A, %B %d")
            subject = f"☀️ Morning Brief - {today}"
        
        # Render HTML template
        try:
            html_content = self._render_template(data)
        except (KeyError, ValueError) as e:
            logger.error(f"Template rendering failed - missing data or invalid format: {e}")
            return False
        except Exception as e:
            logger.error(f"Template rendering failed: {e}")
            return False
        
        # Create email message
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.username
        msg["To"] = self.recipient
        
        # Plain text fallback
        plain_text = self._create_plain_text(data)
        msg.attach(MIMEText(plain_text, "plain"))
        
        # HTML content
        msg.attach(MIMEText(html_content, "html"))
        
        # Send with retry logic
        success = await self._send_with_retry(msg)
        
        if not success:
            # Save to failed emails directory
            self._save_failed_email(html_content, subject)
        
        return success
    
    def _render_template(self, data: dict[str, Any]) -> str:
        """Render HTML email template with data."""
        template = self.jinja_env.get_template("email_template.html")
        
        # Add helper data
        data["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        data["year"] = datetime.now().year
        
        return template.render(**data)
    
    def _create_plain_text(self, data: dict[str, Any]) -> str:
        """Create plain text version of email."""
        lines = ["MORNING BRIEF", "=" * 40, ""]
        
        # Weather
        if "weather" in data:
            weather = data["weather"].get("data", {})
            if "summary" in weather:
                lines.append("WEATHER")
                lines.append(weather["summary"])
                lines.append("")
        
        # Calendar
        if "calendar" in data:
            calendar = data["calendar"].get("data", {})
            if "summary" in calendar:
                lines.append("SCHEDULE")
                lines.append(calendar["summary"])
                lines.append("")
        
        # Fitness
        if "fitness" in data:
            fitness = data["fitness"].get("data", {})
            if "summary" in fitness:
                lines.append("FITNESS")
                lines.append(fitness["summary"])
                lines.append("")
        
        # WGU
        if "wgu" in data:
            wgu = data["wgu"].get("data", {})
            if "summary" in wgu:
                lines.append("LEARNING")
                lines.append(wgu["summary"])
                lines.append("")
        
        # Spiritual
        if "spiritual" in data:
            spiritual = data["spiritual"].get("data", {})
            lines.append("SPIRITUAL")
            if spiritual.get("lesson"):
                lesson = spiritual["lesson"]
                lines.append(f"Come, Follow Me - Week {spiritual.get('week', 'N/A')}")
                lines.append(lesson.get('title', "This week's lesson"))
                lines.append("")
            if spiritual.get("chunk_text"):
                lines.append("Today's Reading:")
                lines.append(spiritual["chunk_text"])
                lines.append("")
            elif spiritual.get("highlight_paragraph"):
                lines.append("Today's Reading:")
                lines.append(spiritual["highlight_paragraph"])
                lines.append("")
            
            # Daily Scripture Reading (New)
            if spiritual.get("daily_scripture_text"):
                lines.append(f"Daily Scripture: {spiritual.get('daily_scripture_ref', '')}")
                lines.append(spiritual["daily_scripture_text"])
                lines.append("")

            if spiritual.get("scriptures"):
                for scripture in spiritual["scriptures"][:3]:
                    lines.append(f"{scripture.get('reference', 'Scripture')}")
                    if scripture.get("text") and len(scripture["text"]) > 50:
                        lines.append(f'"{scripture["text"]}"')
                    if scripture.get("application"):
                        lines.append(scripture["application"])
                    lines.append("")
            elif spiritual.get("scripture"):
                scripture = spiritual["scripture"]
                lines.append(f"{scripture.get('reference', 'Scripture')}")
                if scripture.get("text") and len(scripture["text"]) > 50:
                    lines.append(f'"{scripture["text"]}"')
                if scripture.get("application"):
                    lines.append(scripture["application"])
                lines.append("")
            elif spiritual.get("summary"):
                lines.append(spiritual["summary"])
                lines.append("")
        
        # News
        if "news" in data:
            news = data["news"]
            top_stories = news.get("top_stories", [])
            if top_stories:
                lines.append("TOP NEWS")
                for story in top_stories[:3]:
                    lines.append(f"• {story.get('title', 'N/A')}")
                lines.append("")
        
        # Italian Words
        if "linguist" in data:
            linguist = data["linguist"].get("data", {})
            if "summary" in linguist:
                lines.append("ITALIAN VOCABULARY")
                lines.append(linguist["summary"])
                lines.append("")
        
        # LinkedIn Draft
        if "ghostwriter" in data:
            gw = data["ghostwriter"].get("data", {})
            if "draft" in gw:
                lines.append("LINKEDIN DRAFT")
                lines.append(gw["draft"])
                lines.append(f"Hashtags: {' '.join(gw.get('hashtags', []))}")
                lines.append("")
        
        return "\n".join(lines)
    
    async def _send_with_retry(self, msg: MIMEMultipart) -> bool:
        """Send email with retry logic."""
        last_error = None
        
        for attempt in range(self.max_retries + 1):
            try:
                # Run SMTP in executor (it's blocking)
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self._send_smtp, msg)
                return True
                
            except smtplib.SMTPAuthenticationError as e:
                logger.error(f"SMTP authentication failed: {e}")
                return False  # Don't retry auth errors
                
            except (smtplib.SMTPException, OSError, ConnectionError) as e:
                last_error = e
                logger.error(f"SMTP connection error (attempt {attempt + 1}): {e}")
                
            except Exception as e:
                last_error = e
                logger.error(f"Email send attempt {attempt + 1} failed: {e}")
                
                if attempt < self.max_retries:
                    delay = self.retry_delays[min(attempt, len(self.retry_delays) - 1)]
                    logger.error(f"Retrying in {delay} seconds...")
                    await asyncio.sleep(delay)
        
        logger.error(f"Email send failed after {self.max_retries} retries: {last_error}")
        return False
    
    def _send_smtp(self, msg: MIMEMultipart) -> None:
        """Send email via SMTP (blocking)."""
        with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
            server.starttls()
            server.login(self.username, self.password)
            server.send_message(msg)
    
    def _save_failed_email(self, html_content: str, subject: str) -> None:
        """Save failed email to disk for later review/resend."""
        failed_path = self.config.get_failed_emails_path()
        failed_path.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"failed_email_{timestamp}.html"
        filepath = failed_path / filename
        
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(f"<!-- Subject: {subject} -->\n")
                f.write(f"<!-- Failed at: {datetime.now().isoformat()} -->\n")
                f.write(html_content)
            
            logger.error(f"Failed email saved to: {filepath}")
            
        except IOError as e:
            logger.error(f"Could not save failed email: {e}")
    
    def is_configured(self) -> bool:
        """Check if email service is properly configured."""
        return bool(
            self.smtp_host and
            self.smtp_port and
            self.username and
            self.password
        )

