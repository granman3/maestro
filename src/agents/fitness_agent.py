"""Fitness Agent for Personal Assistant."""

from datetime import datetime, date
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.strava_service import StravaService, AthleteStats
from ..services.oauth_manager import OAuthManager
from ..services.llm_service import LLMService
from ..utils.config import Config
from ..utils.state_manager import StateManager


class FitnessAgent(BaseAgent):
    """
    Fitness Agent - Analyzes fitness data and provides workout recommendations.
    
    Features:
    - Recovery score calculation (1-10 scale)
    - Today's workout plan
    - Weather-aware recommendations
    - Comparison with yesterday's performance
    - Goal tracking via Daily State
    """
    
    name = "fitness"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
        oauth_manager: Optional[OAuthManager] = None,
        strava_service: Optional[StravaService] = None,
        state_manager: Optional[StateManager] = None,
    ):
        """
        Initialize Fitness Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for analysis
            oauth_manager: OAuth manager (created if not provided)
            strava_service: Strava service (created if not provided)
            state_manager: State manager for goal tracking
        """
        super().__init__(config, llm_service)
        
        if oauth_manager is None:
            oauth_manager = OAuthManager(config)
        
        self.strava_service = strava_service or StravaService(config, oauth_manager)
        self.state_manager = state_manager or StateManager(config)
    
    async def execute(
        self,
        weather_data: Optional[dict[str, Any]] = None,
        **kwargs: Any
    ) -> AgentOutput:
        """
        Execute fitness agent to analyze activity and generate workout plan.
        
        Args:
            weather_data: Weather data from Weather Agent (optional)
        
        Returns:
            AgentOutput with fitness analysis
        """
        try:
            # Get Strava statistics for last 7 days
            stats = await self.strava_service.get_athlete_stats(days_back=7)
            
            # Calculate recovery score
            recovery_score = await self._calculate_recovery_score(stats)
            
            # Get yesterday's planned vs actual
            yesterday_comparison = self._compare_yesterday(stats)
            
            # Generate today's workout plan
            workout_plan = await self._generate_workout_plan(
                stats=stats,
                recovery_score=recovery_score,
                weather_data=weather_data,
            )
            
            # Update daily state with today's goal
            if workout_plan:
                self.state_manager.update_fitness_goal(
                    workout=workout_plan.get("workout", ""),
                    completed=False,
                )
            
            # Build output
            data = {
                "recovery_score": recovery_score,
                "recovery_interpretation": self._interpret_recovery_score(recovery_score),
                "stats": stats.to_dict(),
                "yesterday_comparison": yesterday_comparison,
                "workout_plan": workout_plan,
                "weather_adjusted": weather_data is not None,
                "summary": self._build_summary(recovery_score, workout_plan),
            }
            
            return AgentOutput.success(
                agent_name=self.name,
                data=data,
            )
            
        except Exception as e:
            self.logger.error(f"Fitness agent failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e),
            )
    
    async def _calculate_recovery_score(self, stats: AthleteStats) -> int:
        """
        Calculate recovery score (1-10) based on recent activity.
        
        Uses LLM to analyze activity patterns and determine recovery status.
        """
        if not self.llm_service:
            return self._simple_recovery_score(stats)
        
        try:
            # Build activity summary for LLM
            activities_text = ""
            for activity in stats.recent_activities[:7]:
                activities_text += (
                    f"- {activity.start_date.strftime('%Y-%m-%d')}: "
                    f"{activity.type} - {activity.name}, "
                    f"{activity.distance_miles} miles, "
                    f"{activity.moving_time_minutes} min"
                )
                if activity.average_heartrate:
                    activities_text += f", avg HR: {activity.average_heartrate}"
                if activity.suffer_score:
                    activities_text += f", effort: {activity.suffer_score}"
                activities_text += "\n"
            
            prompt = f"""Analyze this athlete's last 7 days of activity and calculate a recovery score from 1-10.

Recent Activities:
{activities_text if activities_text else "No activities recorded"}

Total Stats (7 days):
- Activities: {stats.total_activities}
- Distance: {stats.total_distance_miles} miles
- Time: {stats.total_time_hours} hours
- Elevation: {stats.total_elevation_ft} ft

Recovery Score Guide:
1-3: Overtrained, needs rest
4-5: Moderate fatigue, light activity recommended
6-7: Good recovery, normal training
8-9: Well rested, can push harder
10: Fully recovered, peak performance ready

Consider:
- Recent training load (volume and intensity)
- Rest days taken
- Heart rate data (if available)
- Activity patterns (back-to-back hard days, etc.)

Return ONLY a JSON object:
{{"score": <number 1-10>, "reasoning": "<brief explanation>"}}"""

            # Use retry_count=1 for fast failure and early fallback
            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt="You are a sports science expert analyzing training data. Be conservative with high scores.",
                max_tokens=200,
                retry_count=1,  # Reduced retries for faster fallback
            )
            
            return int(result.get("score", 5))
            
        except (ValueError, RuntimeError) as e:
            error_msg = str(e)
            if "empty response" in error_msg.lower() or "Response length: 0" in error_msg:
                self.logger.warning(
                    f"LLM recovery calculation failed: LLM returned empty response. "
                    f"Using fallback simple recovery score."
                )
            elif "circuit breaker" in error_msg.lower():
                self.logger.warning(
                    f"LLM recovery calculation skipped: Circuit breaker is open. "
                    f"Using fallback simple recovery score."
                )
            else:
                self.logger.warning(
                    f"LLM recovery calculation failed: {type(e).__name__}: {error_msg[:200]}. "
                    f"Using fallback simple recovery score."
                )
            return self._simple_recovery_score(stats)
        except Exception as e:
            self.logger.warning(f"LLM recovery calculation failed: {type(e).__name__}: {e}. Using fallback.")
            return self._simple_recovery_score(stats)
    
    def _simple_recovery_score(self, stats: AthleteStats) -> int:
        """Calculate a simple recovery score without LLM."""
        # Base score
        score = 7
        
        # Adjust based on activity count
        if stats.total_activities >= 6:
            score -= 2  # High volume, likely tired
        elif stats.total_activities >= 4:
            score -= 1
        elif stats.total_activities <= 1:
            score += 1  # Well rested
        
        # Adjust based on total time
        if stats.total_time_hours > 10:
            score -= 1
        elif stats.total_time_hours > 15:
            score -= 2
        
        # Check for recent intense activities
        for activity in stats.recent_activities[:3]:
            if activity.suffer_score and activity.suffer_score > 100:
                score -= 1
                break
        
        # Clamp to 1-10 range
        return max(1, min(10, score))
    
    def _interpret_recovery_score(self, score: int) -> str:
        """Get interpretation text for recovery score."""
        if score <= 3:
            return "Low - Consider rest or very light activity"
        elif score <= 5:
            return "Moderate - Light to moderate activity recommended"
        elif score <= 7:
            return "Good - Normal training intensity OK"
        elif score <= 9:
            return "High - Ready for harder efforts"
        else:
            return "Peak - Fully recovered, go for it!"
    
    def _compare_yesterday(self, stats: AthleteStats) -> dict[str, Any]:
        """Compare yesterday's planned workout with actual activity."""
        yesterday = date.today().replace(day=date.today().day - 1)
        
        # Get yesterday's activities
        yesterday_activities = [
            a for a in stats.recent_activities
            if a.start_date.date() == yesterday
        ]
        
        # Get planned workout from state
        daily_state = self.state_manager.load()
        planned = daily_state.goals.fitness.workout
        completed = daily_state.goals.fitness.completed
        
        return {
            "planned": planned,
            "planned_completed": completed,
            "actual_activities": [a.to_dict() for a in yesterday_activities],
            "actual_count": len(yesterday_activities),
        }
    
    async def _generate_workout_plan(
        self,
        stats: AthleteStats,
        recovery_score: int,
        weather_data: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Generate today's workout plan based on recovery and conditions."""
        if not self.llm_service:
            return self._simple_workout_plan(recovery_score, weather_data)
        
        try:
            # Build context
            weather_context = ""
            if weather_data and "conditions" in weather_data:
                conditions = weather_data["conditions"]
                precipitation_chance = conditions.get('precipitation_chance', 0)
                weather_context = f"""
Weather Conditions:
- Temperature: {conditions.get('temperature_f', 'N/A')}°F
- Conditions: {conditions.get('description', 'N/A')}
- Precipitation chance: {precipitation_chance}%
- Wind: {conditions.get('wind_speed_mph', 0)} mph
- Alerts: {', '.join(conditions.get('alerts', [])) or 'None'}
"""
                if weather_data.get("workout_impact", {}).get("outdoor_suitable") is False:
                    weather_context += "⚠️ Outdoor exercise NOT recommended due to conditions.\n"
            
            recent_types = {}
            for activity in stats.recent_activities[:5]:
                recent_types[activity.type] = recent_types.get(activity.type, 0) + 1
            
            prompt = f"""Create a workout plan for today based on this data:

Recovery Score: {recovery_score}/10 ({self._interpret_recovery_score(recovery_score)})

Recent Activity (7 days):
- Total activities: {stats.total_activities}
- Total distance: {stats.total_distance_miles} miles
- Total time: {stats.total_time_hours} hours
- Activity types: {recent_types}
{weather_context}

Create a balanced workout appropriate for the recovery level and conditions.
Consider variety if recent activities are one-dimensional.

Return JSON:
{{
  "workout": "Brief workout description (e.g., '5K easy run' or 'Rest day')",
  "type": "run|bike|swim|strength|yoga|rest|cross-train",
  "duration_minutes": <number>,
  "intensity": "easy|moderate|hard",
  "notes": "Any specific instructions or considerations",
  "alternative": "Indoor alternative if weather is bad"
}}"""

            # Use retry_count=1 for fast failure and early fallback
            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt="You are a personal fitness coach. Prioritize recovery and injury prevention.",
                max_tokens=300,
                retry_count=1,  # Reduced retries for faster fallback
            )
            
            return result
            
        except (ValueError, RuntimeError) as e:
            error_msg = str(e)
            if "empty response" in error_msg.lower() or "Response length: 0" in error_msg:
                self.logger.warning(
                    f"LLM workout plan failed: LLM returned empty response. "
                    f"Using fallback simple workout plan."
                )
            elif "circuit breaker" in error_msg.lower():
                self.logger.warning(
                    f"LLM workout plan skipped: Circuit breaker is open. "
                    f"Using fallback simple workout plan."
                )
            else:
                self.logger.warning(
                    f"LLM workout plan failed: {type(e).__name__}: {error_msg[:200]}. "
                    f"Using fallback simple workout plan."
                )
            return self._simple_workout_plan(recovery_score, weather_data)
        except Exception as e:
            self.logger.warning(f"LLM workout plan failed: {type(e).__name__}: {e}. Using fallback.")
            return self._simple_workout_plan(recovery_score, weather_data)
    
    def _simple_workout_plan(
        self,
        recovery_score: int,
        weather_data: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Generate a simple workout plan without LLM."""
        # Check weather suitability
        outdoor_ok = True
        if weather_data and "workout_impact" in weather_data:
            outdoor_ok = weather_data["workout_impact"].get("outdoor_suitable", True)
        
        if recovery_score <= 3:
            return {
                "workout": "Rest day - active recovery only",
                "type": "rest",
                "duration_minutes": 0,
                "intensity": "easy",
                "notes": "Focus on sleep and nutrition",
                "alternative": "Light stretching or yoga",
            }
        elif recovery_score <= 5:
            workout = "30 min easy walk" if outdoor_ok else "30 min yoga"
            return {
                "workout": workout,
                "type": "cross-train" if not outdoor_ok else "walk",
                "duration_minutes": 30,
                "intensity": "easy",
                "notes": "Keep heart rate low",
                "alternative": "Stretching routine",
            }
        elif recovery_score <= 7:
            workout = "45 min easy run" if outdoor_ok else "45 min strength training"
            return {
                "workout": workout,
                "type": "run" if outdoor_ok else "strength",
                "duration_minutes": 45,
                "intensity": "moderate",
                "notes": "Listen to your body",
                "alternative": "Treadmill or indoor bike",
            }
        else:
            workout = "5K tempo run" if outdoor_ok else "HIIT workout"
            return {
                "workout": workout,
                "type": "run" if outdoor_ok else "strength",
                "duration_minutes": 45,
                "intensity": "hard",
                "notes": "Good day for quality work",
                "alternative": "Indoor interval training",
            }
    
    def _build_summary(
        self,
        recovery_score: int,
        workout_plan: dict[str, Any]
    ) -> str:
        """Build a human-readable fitness summary."""
        workout = workout_plan.get("workout", "No workout planned")
        intensity = workout_plan.get("intensity", "")
        
        return (
            f"Recovery: {recovery_score}/10. "
            f"Today's plan: {workout} ({intensity})."
        )

