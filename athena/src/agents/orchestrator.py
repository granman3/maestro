"""Orchestrator Agent for Project Athena."""

import asyncio
from datetime import datetime
from typing import Any, Optional

from .base_agent import BaseAgent
from .weather_agent import WeatherAgent
from .calendar_agent import CalendarAgent
from .social_radar_agent import SocialRadarAgent
from .fitness_agent import FitnessAgent
from .wgu_agent import WGUAgent
from .event_scout_agent import EventScoutAgent
from .spiritual_agent import SpiritualAgent
from .linguist_agent import LinguistAgent
from .ghostwriter_agent import GhostwriterAgent
from ..models.agent_output import AgentOutput, AgentStatus
from ..services.llm_service import LLMService
from ..services.oauth_manager import OAuthManager
from ..services.news_service import NewsService
from ..services.email_service import EmailService
from ..utils.config import Config
from ..utils.state_manager import StateManager
from ..utils.logger import get_logger

logger = get_logger(__name__)


class OrchestratorAgent(BaseAgent):
    """
    Orchestrator Agent - Coordinates all agents and compiles output.
    
    Responsibilities:
    - Coordinates agent execution in dependency order
    - Manages data flow between agents
    - Compiles final HTML email output
    - Manages Daily State JSON file
    - Handles errors gracefully (continues with partial data)
    """
    
    name = "orchestrator"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
    ):
        """
        Initialize Orchestrator Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service (created if not provided)
        """
        super().__init__(config, llm_service)
        
        # Create LLM service if not provided
        if self.llm_service is None:
            self.llm_service = LLMService(config)
        
        # Initialize OAuth manager
        self.oauth_manager = OAuthManager(config)
        
        # Initialize state manager
        self.state_manager = StateManager(config)
        
        # Initialize agents (will be populated on demand)
        self._agents: dict[str, BaseAgent] = {}
        
        # Store agent outputs during execution
        self._outputs: dict[str, AgentOutput] = {}
    
    def _get_agent(self, agent_name: str) -> Optional[BaseAgent]:
        """Get or create an agent by name."""
        if agent_name in self._agents:
            return self._agents[agent_name]
        
        agent = None
        
        if agent_name == "weather":
            agent = WeatherAgent(self.config, self.llm_service)
        elif agent_name == "calendar":
            agent = CalendarAgent(
                self.config, 
                self.llm_service, 
                self.oauth_manager
            )
        elif agent_name == "social_radar":
            agent = SocialRadarAgent(
                self.config,
                self.llm_service,
                self.oauth_manager,
            )
        elif agent_name == "fitness":
            agent = FitnessAgent(
                self.config,
                self.llm_service,
                self.oauth_manager,
            )
        elif agent_name == "wgu":
            agent = WGUAgent(
                self.config,
                self.llm_service,
            )
        elif agent_name == "event_scout":
            agent = EventScoutAgent(
                self.config,
                self.llm_service,
                self.oauth_manager,
            )
        elif agent_name == "spiritual":
            agent = SpiritualAgent(
                self.config,
                self.llm_service,
            )
        elif agent_name == "linguist":
            agent = LinguistAgent(
                self.config,
                self.llm_service,
            )
        elif agent_name == "ghostwriter":
            agent = GhostwriterAgent(
                self.config,
                self.llm_service,
            )
        
        if agent:
            self._agents[agent_name] = agent
        
        return agent
    
    async def execute(self, send_email: bool = True, **kwargs: Any) -> AgentOutput:
        """
        Execute the morning brief workflow.
        
        This coordinates all agents in the proper order and compiles results.
        
        Args:
            send_email: Whether to send the email after compilation
        
        Returns:
            AgentOutput with compiled results
        """
        start_time = datetime.now()
        self._outputs = {}
        
        try:
            # Load daily state
            daily_state = self.state_manager.load()
            
            # ============================================
            # Phase 1: Independent agents (parallel)
            # ============================================
            phase1_tasks = [
                self._run_agent("weather"),
                self._run_agent("calendar"),
                self._run_agent("social_radar"),
                self._run_agent("spiritual"),
                self._run_agent("event_scout"),
            ]
            
            await asyncio.gather(*phase1_tasks, return_exceptions=True)
            
            # ============================================
            # Phase 2: Dependent agents (need phase 1 data)
            # ============================================
            
            # Get phase 1 results for dependencies
            weather_output = self._outputs.get("weather")
            weather_data = weather_output.data if weather_output and weather_output.is_success else None
            
            calendar_output = self._outputs.get("calendar")
            calendar_data = calendar_output.data if calendar_output and calendar_output.is_success else None
            free_blocks = calendar_data.get("free_blocks", []) if calendar_data else []
            
            # Run fitness (needs weather) and WGU (needs free blocks)
            phase2_tasks = [
                self._run_agent("fitness", weather_data=weather_data),
                self._run_agent("wgu", free_blocks=free_blocks),
            ]
            
            await asyncio.gather(*phase2_tasks, return_exceptions=True)
            
            # ============================================
            # Phase 3: Linguist (needs calendar + fitness context)
            # ============================================
            fitness_output = self._outputs.get("fitness")
            fitness_data = fitness_output.data if fitness_output and fitness_output.is_success else None
            
            await self._run_agent(
                "linguist",
                calendar_context=calendar_data,
                fitness_context=fitness_data,
            )
            
            # ============================================
            # Phase 4: News Service (standalone)
            # ============================================
            news_service = NewsService(self.config, self.llm_service)
            try:
                news_data = await news_service.get_dual_output()
            except Exception as e:
                logger.error(f"News service failed: {e}")
                news_data = {"top_stories": [], "tech_stories": []}
            
            # ============================================
            # Phase 5: Ghostwriter (needs multiple inputs)
            # ============================================
            wgu_output = self._outputs.get("wgu")
            wgu_data = wgu_output.data if wgu_output and wgu_output.is_success else None
            
            await self._run_agent(
                "ghostwriter",
                fitness_data=fitness_data,
                wgu_data=wgu_data,
                calendar_data=calendar_data,
                news_data=news_data,
            )
            
            # ============================================
            # Compile all results
            # ============================================
            all_outputs = {
                name: output.to_dict() if isinstance(output, AgentOutput) else output
                for name, output in self._outputs.items()
            }
            
            # Save agent outputs to daily state (for archiving and future access)
            daily_state.agent_outputs = all_outputs
            self.state_manager.save(daily_state)
            
            # Build summary
            summary = self._build_execution_summary()
            
            # Mark morning brief as complete
            self.state_manager.mark_morning_brief_sent()
            
            # Cleanup old archives
            self.state_manager.cleanup_old_archives()
            
            # ============================================
            # Send email
            # ============================================
            email_sent = False
            if send_email:
                email_sent = await self._send_email(all_outputs, news_data)
            
            # Build final output
            data = {
                "execution_time": str(datetime.now() - start_time),
                "agents_executed": list(self._outputs.keys()),
                "outputs": all_outputs,
                "news": news_data,
                "summary": summary,
                "daily_state": daily_state.to_dict(),
                "email_sent": email_sent,
            }
            
            # Check if any agents had errors
            agent_errors = [
                name for name, output in self._outputs.items()
                if isinstance(output, AgentOutput) and output.status == AgentStatus.ERROR
            ]
            
            if agent_errors:
                return AgentOutput.partial(
                    agent_name=self.name,
                    data=data,
                    error=f"Some agents failed: {', '.join(agent_errors)}",
                )
            
            return AgentOutput.success(
                agent_name=self.name,
                data=data,
            )
            
        except Exception as e:
            logger.error(f"Orchestrator failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e),
            )
    
    async def _send_email(
        self,
        outputs: dict[str, Any],
        news_data: dict[str, Any],
    ) -> bool:
        """Send the morning brief email."""
        email_service = EmailService(self.config)
        
        if not email_service.is_configured():
            logger.error("Email service not configured")
            return False
        
        # Prepare data for email template
        email_data = {
            "weather": outputs.get("weather"),
            "calendar": outputs.get("calendar"),
            "social_radar": outputs.get("social_radar"),
            "fitness": outputs.get("fitness"),
            "wgu": outputs.get("wgu"),
            "spiritual": outputs.get("spiritual"),
            "event_scout": outputs.get("event_scout"),
            "linguist": outputs.get("linguist"),
            "ghostwriter": outputs.get("ghostwriter"),
            "news": news_data,
        }
        
        return await email_service.send_morning_brief(email_data)
    
    async def _run_agent(
        self,
        agent_name: str,
        **kwargs: Any
    ) -> Optional[AgentOutput]:
        """
        Run a single agent and store its output.
        
        Args:
            agent_name: Name of the agent to run
            **kwargs: Arguments to pass to the agent
        
        Returns:
            AgentOutput or None if agent not found
        """
        agent = self._get_agent(agent_name)
        
        if agent is None:
            logger.error(f"Agent not found: {agent_name}")
            output = AgentOutput.error(agent_name, "Agent not implemented")
            self._outputs[agent_name] = output
            return output
        
        if not agent.is_enabled:
            output = AgentOutput.disabled(agent_name)
            self._outputs[agent_name] = output
            return output
        
        try:
            output = await agent.run(**kwargs)
            self._outputs[agent_name] = output
            return output
            
        except Exception as e:
            logger.error(f"Agent {agent_name} failed: {e}")
            output = AgentOutput.error(agent_name, str(e))
            self._outputs[agent_name] = output
            return output
    
    def _build_execution_summary(self) -> dict[str, Any]:
        """Build a summary of the execution."""
        successful = []
        partial = []
        failed = []
        disabled = []
        
        for name, output in self._outputs.items():
            if isinstance(output, AgentOutput):
                if output.status == AgentStatus.SUCCESS:
                    successful.append(name)
                elif output.status == AgentStatus.PARTIAL:
                    partial.append(name)
                elif output.status == AgentStatus.ERROR:
                    failed.append(name)
                elif output.status == AgentStatus.DISABLED:
                    disabled.append(name)
        
        return {
            "successful": successful,
            "partial": partial,
            "failed": failed,
            "disabled": disabled,
            "total_agents": len(self._outputs),
        }
    
    def get_output(self, agent_name: str) -> Optional[AgentOutput]:
        """Get the output of a specific agent."""
        return self._outputs.get(agent_name)
    
    def get_all_outputs(self) -> dict[str, AgentOutput]:
        """Get all agent outputs."""
        return self._outputs.copy()

