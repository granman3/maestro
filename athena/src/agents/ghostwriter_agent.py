"""Ghostwriter Agent for Project Athena."""

from datetime import datetime
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.llm_service import LLMService
from ..utils.config import Config


class GhostwriterAgent(BaseAgent):
    """
    Ghostwriter Agent - Generates LinkedIn posts from daily context.
    
    Features:
    - Multi-context synthesis (fitness, WGU, calendar, news)
    - Detailed LinkedIn draft generation
    - Metaphor style connecting activities to software engineering
    - Suggested hashtags (3-5)
    - Optimal posting time recommendation
    """
    
    name = "ghostwriter"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
    ):
        """
        Initialize Ghostwriter Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for content generation
        """
        super().__init__(config, llm_service)
    
    async def execute(
        self,
        fitness_data: Optional[dict[str, Any]] = None,
        wgu_data: Optional[dict[str, Any]] = None,
        calendar_data: Optional[dict[str, Any]] = None,
        news_data: Optional[dict[str, Any]] = None,
        **kwargs: Any
    ) -> AgentOutput:
        """
        Execute ghostwriter to generate LinkedIn post.
        
        Args:
            fitness_data: Fitness agent output
            wgu_data: WGU agent output
            calendar_data: Calendar agent output
            news_data: News service output (tech-filtered stories)
        
        Returns:
            AgentOutput with LinkedIn draft
        """
        try:
            # Build context from inputs
            context = self._build_context(
                fitness_data,
                wgu_data,
                calendar_data,
                news_data,
            )
            
            # Generate LinkedIn post
            if self.llm_service:
                draft = await self._generate_post_llm(
                    context, 
                    fitness_data, 
                    wgu_data, 
                    calendar_data, 
                    news_data
                )
            else:
                draft = self._default_draft(context)
            
            # Generate hashtags
            hashtags = await self._generate_hashtags(draft, context)
            
            # Generate alternative topic suggestions
            topic_suggestions = await self._generate_topic_suggestions(context, fitness_data, wgu_data, calendar_data, news_data)
            
            # Suggest posting time
            posting_time = self._suggest_posting_time()
            
            # Build output
            data = {
                "draft": draft,
                "hashtags": hashtags,
                "topic_suggestions": topic_suggestions,
                "suggested_posting_time": posting_time,
                "word_count": len(draft.split()),
                "context_sources": list(context.keys()),
                "summary": f"LinkedIn draft ready ({len(draft.split())} words, {len(hashtags)} hashtags)",
            }
            
            return AgentOutput.success(
                agent_name=self.name,
                data=data,
            )
            
        except Exception as e:
            self.logger.error(f"Ghostwriter agent failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e),
            )
    
    def _build_context(
        self,
        fitness_data: Optional[dict[str, Any]],
        wgu_data: Optional[dict[str, Any]],
        calendar_data: Optional[dict[str, Any]],
        news_data: Optional[dict[str, Any]],
    ) -> dict[str, Any]:
        """Build context dictionary from agent outputs."""
        context = {}
        
        if fitness_data:
            context["fitness"] = {
                "recovery_score": fitness_data.get("recovery_score"),
                "workout": fitness_data.get("workout_plan", {}).get("workout"),
                "intensity": fitness_data.get("workout_plan", {}).get("intensity"),
            }
        
        if wgu_data:
            context["learning"] = {
                "topic": wgu_data.get("study_topic", {}).get("topic"),
                "focus": wgu_data.get("study_topic", {}).get("focus"),
                "days_until_exam": wgu_data.get("days_until_exam"),
            }
        
        if calendar_data:
            priorities = calendar_data.get("priorities", [])
            context["schedule"] = {
                "top_priority": priorities[0].get("event") if priorities else None,
                "meeting_count": len(calendar_data.get("today_events", [])),
            }
        
        if news_data:
            tech_stories = news_data.get("tech_stories", [])
            context["news"] = {
                "stories": [s.get("title") for s in tech_stories[:3]],
            }
        
        return context
    
    async def _generate_post_llm(
        self, 
        context: dict[str, Any],
        fitness_data: Optional[dict[str, Any]] = None,
        wgu_data: Optional[dict[str, Any]] = None,
        calendar_data: Optional[dict[str, Any]] = None,
        news_data: Optional[dict[str, Any]] = None,
    ) -> str:
        """Generate LinkedIn post using LLM."""
        # Build detailed context description with full input data
        context_parts = []
        detailed_context = []
        
        if fitness_data:
            f = context.get("fitness", {})
            context_parts.append(f"Today's workout: {f.get('workout', 'N/A')} (recovery: {f.get('recovery_score', '?')}/10, intensity: {f.get('intensity', 'N/A')})")
            detailed_context.append(f"FITNESS DATA: {fitness_data}")
        
        if wgu_data:
            l = context.get("learning", {})
            context_parts.append(f"Studying: {l.get('topic', 'N/A')} - {l.get('focus', 'N/A')}")
            if l.get("days_until_exam"):
                context_parts.append(f"Exam in {l['days_until_exam']} days")
            detailed_context.append(f"WGU/LEARNING DATA: {wgu_data}")
        
        if calendar_data:
            s = context.get("schedule", {})
            if s.get("top_priority"):
                context_parts.append(f"Top priority: {s['top_priority']}")
            if s.get("meeting_count"):
                context_parts.append(f"{s['meeting_count']} meetings today")
            detailed_context.append(f"CALENDAR DATA: {calendar_data}")
        
        if news_data:
            n = context.get("news", {})
            if n.get("stories"):
                context_parts.append(f"Tech news: {', '.join(n['stories'][:2])}")
            detailed_context.append(f"NEWS DATA: {news_data}")
        
        context_text = "\n".join(f"- {p}" for p in context_parts) if context_parts else "General day"
        full_input_data = "\n\n".join(detailed_context) if detailed_context else "No additional input data available"
        
        prompt = f"""You are a master of metaphorical storytelling for a tech audience. Your goal: Write a high-energy, dynamic LinkedIn post that fuses Current Events, Daily Life, and AI/Tech concepts into a powerful insight.

CONTEXT:
{context_text}

FULL DATA:
{full_input_data}

STYLE GUIDE:
1. **The Vibe**: Dynamic, Urgent, Insightful. Not "corporate safe," but "thought leader."
2. **The Formula**:
   - **The Chaos (Current Events/News)**: Start with the "noise" of the world. Treat the news stream like a DDOS attack, an unsecured network, or unfiltered training data.
   - **The Order (Tech/AI + Life)**: Contrast the chaos with something you are doing TODAY (Workout, Study, Church, Coding). Frame this activity as the "Firewall," "Alignment Function," "Clean Architecture," or "Optimizer."
   - **The Synthesis**: Conclude that the discipline we apply to [AI/Code] is the same discipline we need in life.

3. **Key Themes to Weave In**:
   - **AI & Systems**: Use terms like: Neural weights, training run, inference, context window, latency, firewall, encryption, signal-to-noise, alignment.
   - **Daily Life**: Use the specific details from the context (e.g. running 5k, studying HTTP, attending Church).

EXAMPLE STRUCTURE (Do not copy, use as inspiration):
"The news cycle today is a hallucinating LLM—unreliable and noisy. [Current Event Reference]. Meanwhile, I'm [Activity: e.g., deep in SQL optimization]. It hit me: we need 'referential integrity' for our minds just as much as our databases. [Insight]. How are you prompting your own brain today?"

Requirements:
- Length: Minimum 250 words. Do not be concise. Expand on your thoughts.
- Tone: Professional but edgy/modern.
- NO hashtags in the output (handled separately).
- NO "I hope you have a great day" fluff.
"""

        response = await self.llm_service.complete(
            prompt=prompt,
            system_prompt="You are a skilled software engineer building a personal brand. You write punchy, high-impact posts that look at life through the lens of code and AI systems.",
            max_tokens=1000,
        )
        
        # Clean up response
        draft = response.strip()
        
        # Ensure reasonable length
        words = draft.split()
        # if len(words) > 180:
        #     draft = " ".join(words[:175]) + "..."
        
        return draft
    
    async def _generate_topic_suggestions(
        self,
        context: dict[str, Any],
        fitness_data: Optional[dict[str, Any]] = None,
        wgu_data: Optional[dict[str, Any]] = None,
        calendar_data: Optional[dict[str, Any]] = None,
        news_data: Optional[dict[str, Any]] = None,
    ) -> list[str]:
        """Generate alternative topic suggestions as bullet points."""
        if not self.llm_service:
            return self._default_topic_suggestions(context)
        
        try:
            # Build detailed input data summary
            input_summary = []
            
            if fitness_data:
                workout = fitness_data.get("workout_plan", {}).get("workout", "N/A")
                recovery = fitness_data.get("recovery_score", "N/A")
                intensity = fitness_data.get("workout_plan", {}).get("intensity", "N/A")
                input_summary.append(f"Fitness: {workout} workout, recovery score {recovery}/10, intensity {intensity}")
            
            if wgu_data:
                topic = wgu_data.get("study_topic", {}).get("topic", "N/A")
                focus = wgu_data.get("study_topic", {}).get("focus", "N/A")
                days = wgu_data.get("days_until_exam", "N/A")
                input_summary.append(f"Learning: Studying {topic} - {focus}, exam in {days} days")
            
            if calendar_data:
                priorities = calendar_data.get("priorities", [])
                events = calendar_data.get("today_events", [])
                top_priority = priorities[0].get("event") if priorities else "None"
                input_summary.append(f"Calendar: Top priority '{top_priority}', {len(events)} events today")
            
            if news_data:
                stories = news_data.get("tech_stories", [])
                story_titles = [s.get("title", "") for s in stories[:3]]
                input_summary.append(f"News: {len(stories)} tech stories - {', '.join(story_titles[:2])}")
            
            input_text = "\n".join(input_summary) if input_summary else "General day with no specific context"
            
            prompt = f"""Based on this input data, generate 5-7 alternative LinkedIn post topic suggestions as bullet points. Each should be:
- A specific, engaging topic idea (not generic)
- Connectable to software engineering through metaphors or insights
- Based on the actual input data provided
- Different angles/perspectives on the same data

Input Data:
{input_text}

Return a JSON object with a "topics" array containing 5-7 topic suggestions as strings. Each topic should be 1-2 sentences describing what could be written about.

Example format:
{{"topics": [
  "The connection between workout recovery scores and code refactoring - when to push vs. when to rest",
  "How studying Network+ protocols revealed gaps in my understanding of distributed systems",
  "Time management lessons from a packed calendar: applying load balancing to personal productivity"
]}}

Return JSON:
CRITICAL: Return ONLY valid JSON. No conversational text."""

            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt="Generate creative, specific LinkedIn post topic suggestions based on the provided input data. Each topic should offer a unique angle that would be engaging for software engineers.",
                max_tokens=300,
            )
            
            topics = result.get("topics", [])
            return topics if isinstance(topics, list) else []
            
        except Exception as e:
            self.logger.error(f"Topic suggestion generation failed: {e}")
            return self._default_topic_suggestions(context)
    
    def _default_topic_suggestions(self, context: dict[str, Any]) -> list[str]:
        """Generate default topic suggestions based on context."""
        topics = []
        
        if "fitness" in context:
            topics.append(f"Connecting {context['fitness'].get('workout', 'fitness')} to software engineering principles")
            topics.append("The relationship between physical recovery and mental clarity in coding")
        
        if "learning" in context:
            topic = context["learning"].get("topic", "learning")
            topics.append(f"Lessons from studying {topic} that apply to software development")
            topics.append("How continuous learning shapes better engineering decisions")
        
        if "schedule" in context:
            topics.append("Time management strategies for software engineers")
            topics.append("Balancing priorities: lessons from a busy calendar")
        
        if "news" in context:
            topics.append("Connecting current tech news to daily engineering practices")
            topics.append("Industry trends and their impact on personal development")
        
        if not topics:
            topics = [
                "Daily reflections on software engineering growth",
                "Connecting personal development to professional skills",
                "Lessons learned from balancing multiple priorities"
            ]
        
        return topics[:7]
    
    def _default_draft(self, context: dict[str, Any]) -> str:
        """Generate a default draft without LLM."""
        parts = ["Reflecting on today's balance of growth and execution."]
        
        if "fitness" in context and context["fitness"].get("workout"):
            parts.append(f"Starting with {context['fitness']['workout']}.")
        
        if "learning" in context and context["learning"].get("topic"):
            parts.append(f"Continuing to study {context['learning']['topic']}.")
        
        parts.append("Every day is an opportunity to compound small improvements.")
        parts.append("What's one thing you're working to improve today?")
        
        return " ".join(parts)
    
    async def _generate_hashtags(
        self,
        draft: str,
        context: dict[str, Any]
    ) -> list[str]:
        """Generate relevant hashtags for the post."""
        if not self.llm_service:
            return self._default_hashtags(context)
        
        try:
            prompt = f"""Given this LinkedIn post:

"{draft}"

Generate 3-5 relevant hashtags. Include:
- 1-2 broad tech hashtags (#SoftwareEngineering, #Tech)
- 1-2 specific topic hashtags based on content
- 1 personal growth hashtag

Return JSON:
{{"hashtags": ["#Hashtag1", "#Hashtag2", ...]}}

CRITICAL: Return ONLY valid JSON. No conversational text."""

            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt="Generate relevant, professional LinkedIn hashtags.",
                max_tokens=100,
            )
            
            hashtags = result.get("hashtags", [])
            
            # Ensure hashtags have # prefix
            return [h if h.startswith("#") else f"#{h}" for h in hashtags[:5]]
            
        except Exception as e:
            self.logger.error(f"Hashtag generation failed: {e}")
            return self._default_hashtags(context)
    
    def _default_hashtags(self, context: dict[str, Any]) -> list[str]:
        """Generate default hashtags based on context."""
        hashtags = ["#SoftwareEngineering", "#Tech"]
        
        if "fitness" in context:
            hashtags.append("#HealthyHabits")
        
        if "learning" in context:
            hashtags.append("#ContinuousLearning")
            if "Network" in str(context.get("learning", {}).get("topic", "")):
                hashtags.append("#Networking")
        
        if "news" in context:
            hashtags.append("#TechNews")
        
        return hashtags[:5]
    
    def _suggest_posting_time(self) -> str:
        """Suggest optimal posting time for LinkedIn engagement."""
        # Best LinkedIn posting times (general guidance):
        # Tuesdays-Thursdays: 7-8am, 12pm, 5-6pm
        
        now = datetime.now()
        day_of_week = now.weekday()  # 0=Monday
        
        # Suggest time based on current time
        current_hour = now.hour
        
        if current_hour < 7:
            return "7:00 AM - Early morning when professionals check LinkedIn"
        elif current_hour < 12:
            return "12:00 PM - Lunchtime peak engagement"
        elif current_hour < 17:
            return "5:00 PM - End of work day scroll"
        else:
            return "Tomorrow 7:00 AM - Fresh start engagement"

