"""WGU Agent for Personal Assistant."""

from datetime import datetime, date, timedelta
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.llm_service import LLMService
from ..utils.config import Config
from ..utils.state_manager import StateManager


# Network+ exam topics for study rotation
NETWORK_PLUS_TOPICS = [
    {"topic": "Network Fundamentals", "subtopics": ["OSI Model", "TCP/IP", "Network Topologies"]},
    {"topic": "Network Implementation", "subtopics": ["Routing", "Switching", "Wireless"]},
    {"topic": "Network Operations", "subtopics": ["Monitoring", "Documentation", "SLAs"]},
    {"topic": "Network Security", "subtopics": ["Security Concepts", "Attacks", "Hardening"]},
    {"topic": "Network Troubleshooting", "subtopics": ["Methodology", "Tools", "Common Issues"]},
    {"topic": "Subnetting", "subtopics": ["IPv4", "IPv6", "CIDR Notation"]},
    {"topic": "Ports and Protocols", "subtopics": ["Common Ports", "Protocol Functions"]},
    {"topic": "Network Services", "subtopics": ["DHCP", "DNS", "NTP"]},
    {"topic": "VPNs and Remote Access", "subtopics": ["VPN Types", "Remote Desktop", "SSH"]},
    {"topic": "Cloud Networking", "subtopics": ["IaaS", "PaaS", "SaaS", "Hybrid Cloud"]},
]


class WGUAgent(BaseAgent):
    """
    WGU Agent - Manages Network+ certification study plan.
    
    Features:
    - Exam countdown calculation
    - Study topic selection based on exam proximity
    - Free block assignment for study time
    - Technical quiz question generation
    - Goal tracking via Daily State
    """
    
    name = "wgu"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
        state_manager: Optional[StateManager] = None,
    ):
        """
        Initialize WGU Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for quiz generation
            state_manager: State manager for goal tracking
        """
        super().__init__(config, llm_service)
        self.state_manager = state_manager or StateManager(config)
        self.exam_name = config.exam_name
    
    async def execute(
        self,
        free_blocks: Optional[list[dict[str, Any]]] = None,
        **kwargs: Any
    ) -> AgentOutput:
        """
        Execute WGU agent to generate study plan.
        
        Args:
            free_blocks: Available free time blocks from Calendar Agent
        
        Returns:
            AgentOutput with study plan
        """
        try:
            # Get exam date
            exam_date = self._get_exam_date()
            days_until_exam = self._calculate_days_until_exam(exam_date)
            
            # Select today's study topic
            topic = await self._select_study_topic(days_until_exam)
            
            # Assign to optimal free block
            time_block = self._assign_time_block(free_blocks)
            
            # Generate quiz question
            quiz = await self._generate_quiz(topic)
            
            # Update daily state
            self.state_manager.update_wgu_goal(
                study_topic=f"{topic['topic']}: {topic.get('focus', '')}",
                time_block=time_block or "No block assigned",
                completed=False,
            )
            
            # Build output
            data = {
                "exam_name": self.exam_name,
                "exam_date": exam_date.isoformat() if exam_date else None,
                "days_until_exam": days_until_exam,
                "urgency": self._calculate_urgency(days_until_exam),
                "study_topic": topic,
                "time_block": time_block,
                "quiz": quiz,
                "summary": self._build_summary(topic, time_block, days_until_exam),
            }
            
            return AgentOutput.success(
                agent_name=self.name,
                data=data,
            )
            
        except Exception as e:
            self.logger.error(f"WGU agent failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e),
            )
    
    def _get_exam_date(self) -> Optional[date]:
        """Get exam date from config or estimate."""
        if self.config.exam_date:
            try:
                return date.fromisoformat(self.config.exam_date)
            except ValueError:
                pass
        
        # Default to 30 days from now if not set
        return date.today() + timedelta(days=30)
    
    def _calculate_days_until_exam(self, exam_date: Optional[date]) -> Optional[int]:
        """Calculate days until exam."""
        if exam_date is None:
            return None
        
        delta = exam_date - date.today()
        return max(0, delta.days)
    
    def _calculate_urgency(self, days_until: Optional[int]) -> str:
        """Calculate study urgency level."""
        if days_until is None:
            return "unknown"
        elif days_until <= 7:
            return "critical"
        elif days_until <= 14:
            return "high"
        elif days_until <= 30:
            return "moderate"
        else:
            return "low"
    
    async def _select_study_topic(
        self,
        days_until_exam: Optional[int]
    ) -> dict[str, Any]:
        """Select today's study topic based on exam proximity."""
        # Get day of year for rotation
        day_of_year = datetime.now().timetuple().tm_yday
        
        # Select base topic using rotation
        topic_index = day_of_year % len(NETWORK_PLUS_TOPICS)
        base_topic = NETWORK_PLUS_TOPICS[topic_index]
        
        # Select subtopic
        subtopic_index = day_of_year % len(base_topic["subtopics"])
        subtopic = base_topic["subtopics"][subtopic_index]
        
        topic = {
            "topic": base_topic["topic"],
            "focus": subtopic,
            "subtopics": base_topic["subtopics"],
        }
        
        # If exam is close, use LLM to prioritize weak areas
        if self.llm_service and days_until_exam and days_until_exam <= 14:
            try:
                enhanced = await self._enhance_topic_selection(topic, days_until_exam)
                return enhanced
            except Exception as e:
                self.logger.error(f"Topic enhancement failed: {e}")
        
        return topic
    
    async def _enhance_topic_selection(
        self,
        default_topic: dict[str, Any],
        days_until_exam: int
    ) -> dict[str, Any]:
        """Use LLM to enhance topic selection for exam crunch time."""
        topics_list = "\n".join([
            f"- {t['topic']}: {', '.join(t['subtopics'])}"
            for t in NETWORK_PLUS_TOPICS
        ])
        
        prompt = f"""I have {days_until_exam} days until my Network+ exam.

Available topics:
{topics_list}

Today's default topic: {default_topic['topic']} - {default_topic['focus']}

Given the time pressure, should I:
1. Stick with this topic
2. Focus on a higher-weighted exam topic
3. Review fundamentals

Return JSON:
{{
  "topic": "Topic name",
  "focus": "Specific subtopic to focus on",
  "reason": "Why this topic is important now",
  "study_tips": ["tip1", "tip2"]
}}"""

        result = await self.llm_service.complete_json(
            prompt=prompt,
            system_prompt="You are a Network+ exam preparation coach. Prioritize high-weight topics near exam time.",
            max_tokens=300,
        )
        
        # Add subtopics from our data
        for t in NETWORK_PLUS_TOPICS:
            if t["topic"].lower() in result.get("topic", "").lower():
                result["subtopics"] = t["subtopics"]
                break
        
        return result
    
    def _assign_time_block(
        self,
        free_blocks: Optional[list[dict[str, Any]]]
    ) -> Optional[str]:
        """Assign study session to an optimal free block."""
        if not free_blocks:
            return None
        
        # Find blocks that are at least 60 minutes
        suitable_blocks = [
            b for b in free_blocks
            if b.get("duration_minutes", 0) >= 60
        ]
        
        if not suitable_blocks:
            # Take the largest available block
            suitable_blocks = sorted(
                free_blocks,
                key=lambda b: b.get("duration_minutes", 0),
                reverse=True
            )
        
        if suitable_blocks:
            block = suitable_blocks[0]
            return f"{block.get('start_time', '?')} - {block.get('end_time', '?')}"
        
        return None
    
    async def _generate_quiz(
        self,
        topic: dict[str, Any]
    ) -> dict[str, Any]:
        """Generate a technical quiz question for the topic."""
        if not self.llm_service:
            return self._default_quiz(topic)
        
        try:
            prompt = f"""Generate a Network+ exam-style multiple choice question about:
Topic: {topic['topic']}
Focus: {topic.get('focus', 'General')}

The question should:
- Be similar to actual CompTIA Network+ exam questions
- Test practical knowledge, not just definitions
- Have 4 answer choices (A, B, C, D)
- Have only one correct answer

Return JSON:
{{
  "question": "The question text",
  "choices": {{
    "A": "Choice A",
    "B": "Choice B",
    "C": "Choice C",
    "D": "Choice D"
  }},
  "correct_answer": "A|B|C|D",
  "explanation": "Brief explanation of why the answer is correct"
}}"""

            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt="You are a Network+ exam question writer. Create challenging but fair questions.",
                max_tokens=2000,
            )
            
            return result
            
        except Exception as e:
            self.logger.error(f"Quiz generation failed: {e}")
            return self._default_quiz(topic)
    
    def _default_quiz(self, topic: dict[str, Any]) -> dict[str, Any]:
        """Return a default quiz question if LLM fails."""
        return {
            "question": f"What is the primary function of {topic.get('focus', topic['topic'])} in networking?",
            "choices": {
                "A": "Answer option A",
                "B": "Answer option B",
                "C": "Answer option C",
                "D": "Answer option D",
            },
            "correct_answer": "A",
            "explanation": "Review this topic in your study materials.",
            "error": "Default question - LLM generation unavailable",
        }
    
    def _build_summary(
        self,
        topic: dict[str, Any],
        time_block: Optional[str],
        days_until: Optional[int]
    ) -> str:
        """Build a human-readable study summary."""
        parts = []
        
        if days_until is not None:
            if days_until == 0:
                parts.append("🎯 EXAM DAY!")
            elif days_until <= 7:
                parts.append(f"⚠️ {days_until} days until exam!")
            else:
                parts.append(f"{days_until} days until exam.")
        
        parts.append(f"Today's focus: {topic['topic']} - {topic.get('focus', '')}")
        
        if time_block:
            parts.append(f"Study time: {time_block}")
        
        return " ".join(parts)

