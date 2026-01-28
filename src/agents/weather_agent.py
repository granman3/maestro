"""Weather Agent for Personal Assistant."""

from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.weather_service import WeatherService
from ..services.llm_service import LLMService
from ..utils.config import Config


class WeatherAgent(BaseAgent):
    """
    Weather Agent - Provides current weather conditions and severity alerts.
    
    Features:
    - Current weather from OpenWeatherMap API (Free Plan)
    - Severity detection (snow, heat, marine alerts)
    - Location auto-detection from calendar or configurable default
    - LLM analysis for severity assessment
    
    Note: Only uses free plan endpoints:
    - Current weather (/weather)
    - Does not use hourly or daily forecast endpoints (paid only)
    """
    
    name = "weather"
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
        weather_service: Optional[WeatherService] = None,
    ):
        """
        Initialize Weather Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for severity analysis
            weather_service: Weather service (created if not provided)
        """
        super().__init__(config, llm_service)
        self.weather_service = weather_service or WeatherService(config)
    
    async def execute(
        self,
        location: Optional[str] = None,
        **kwargs: Any
    ) -> AgentOutput:
        """
        Execute weather agent to get current conditions.
        
        Args:
            location: Optional location override (defaults to config location)
        
        Returns:
            AgentOutput with weather data
        """
        try:
            # Get current weather
            conditions = await self.weather_service.get_current_weather(location)
            
            # If we have LLM and conditions might be concerning, get additional analysis
            additional_advice = ""
            if self.llm_service and (conditions.is_severe or conditions.temperature_f > 85 or conditions.temperature_f < 35):
                additional_advice = await self._get_llm_advice(conditions)
            
            # Build output data
            data = {
                "conditions": conditions.to_dict(),
                "summary": self._build_summary(conditions),
                "workout_impact": self._assess_workout_impact(conditions),
                "additional_advice": additional_advice,
            }
            
            if conditions.is_severe:
                return AgentOutput.partial(
                    agent_name=self.name,
                    data=data,
                    error=f"Severe weather: {conditions.severity_type}",
                )
            
            return AgentOutput.success(
                agent_name=self.name,
                data=data,
            )
            
        except Exception as e:
            self.logger.error(f"Weather agent failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e),
            )
    
    def _build_summary(self, conditions) -> str:
        """Build a human-readable weather summary."""
        summary = (
            f"{conditions.location}: {conditions.description}, "
            f"{conditions.temperature_f:.0f}°F "
            f"(feels like {conditions.feels_like_f:.0f}°F). "
        )
        
        summary += f"Precipitation chance: {conditions.precipitation_chance}%. "
        
        if conditions.wind_speed_mph > 10:
            summary += f"Wind: {conditions.wind_speed_mph:.0f} mph {conditions.wind_direction}. "
        
        if conditions.humidity > 70:
            summary += f"Humidity: {conditions.humidity}%. "
        
        if conditions.alerts:
            summary += "⚠️ " + " ".join(conditions.alerts)
        
        return summary.strip()
    
    def _assess_workout_impact(self, conditions) -> dict[str, Any]:
        """Assess how weather impacts outdoor workouts."""
        impact = {
            "outdoor_suitable": True,
            "recommendations": [],
            "risk_level": "low",  # low, moderate, high
        }
        
        # Temperature considerations
        if conditions.temperature_f >= 95:
            impact["outdoor_suitable"] = False
            impact["risk_level"] = "high"
            impact["recommendations"].append("Exercise indoors - extreme heat")
        elif conditions.temperature_f >= 85:
            impact["risk_level"] = "moderate"
            impact["recommendations"].append("Exercise early morning or evening")
            impact["recommendations"].append("Stay hydrated - drink extra water")
        elif conditions.temperature_f <= 20:
            impact["outdoor_suitable"] = False
            impact["risk_level"] = "high"
            impact["recommendations"].append("Exercise indoors - extreme cold")
        elif conditions.temperature_f <= 40:
            impact["risk_level"] = "moderate"
            impact["recommendations"].append("Dress in layers")
            impact["recommendations"].append("Warm up indoors first")
        
        # Wind considerations
        if conditions.wind_speed_mph >= 25:
            impact["risk_level"] = "high"
            impact["recommendations"].append("High winds - choose sheltered routes")
        elif conditions.wind_speed_mph >= 15:
            impact["recommendations"].append("Windy - plan route with wind direction")
        
        # Precipitation/severe weather
        if conditions.is_severe:
            if conditions.severity_type in ("snow", "thunderstorm", "rain"):
                impact["outdoor_suitable"] = False
                impact["risk_level"] = "high"
        
        # Humidity
        if conditions.humidity > 80 and conditions.temperature_f > 75:
            impact["recommendations"].append("High humidity - reduce intensity")
            if impact["risk_level"] == "low":
                impact["risk_level"] = "moderate"
        
        return impact
    
    async def _get_llm_advice(self, conditions) -> str:
        """Get LLM-generated advice for current conditions."""
        try:
            prompt = f"""Given these weather conditions:
- Temperature: {conditions.temperature_f}°F (feels like {conditions.feels_like_f}°F)
- Description: {conditions.description}
- Precipitation chance: {conditions.precipitation_chance}%
- Wind: {conditions.wind_speed_mph} mph from {conditions.wind_direction}
- Humidity: {conditions.humidity}%
- Alerts: {', '.join(conditions.alerts) if conditions.alerts else 'None'}

Provide a brief (1-2 sentences) practical tip for someone planning outdoor exercise today.
Focus on safety and comfort. Be specific and actionable."""

            response = await self.llm_service.complete(
                prompt=prompt,
                system_prompt="You are a fitness-aware weather advisor. Give brief, practical advice.",
                max_tokens=100,
            )
            
            return response.strip()
            
        except Exception as e:
            self.logger.error(f"LLM advice generation failed: {e}")
            return ""

