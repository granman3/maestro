"""Weather Service for Personal Assistant - OpenWeatherMap API client."""

import asyncio
from dataclasses import dataclass
from typing import Any, Optional

import aiohttp

from ..utils.config import Config
from ..utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class WeatherConditions:
    """Weather conditions data."""
    temperature_f: float
    feels_like_f: float
    humidity: int
    description: str
    icon: str
    wind_speed_mph: float
    wind_direction: str
    visibility_miles: float
    clouds_percent: int
    location: str
    precipitation_chance: int = 0  # Percent chance of precipitation (0-100)
    
    # Severity flags
    is_severe: bool = False
    severity_type: Optional[str] = None
    alerts: list[str] = None
    
    def __post_init__(self):
        if self.alerts is None:
            self.alerts = []
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "temperature_f": self.temperature_f,
            "feels_like_f": self.feels_like_f,
            "humidity": self.humidity,
            "description": self.description,
            "icon": self.icon,
            "wind_speed_mph": self.wind_speed_mph,
            "wind_direction": self.wind_direction,
            "visibility_miles": self.visibility_miles,
            "clouds_percent": self.clouds_percent,
            "location": self.location,
            "precipitation_chance": self.precipitation_chance,
            "is_severe": self.is_severe,
            "severity_type": self.severity_type,
            "alerts": self.alerts,
        }


class WeatherService:
    """
    OpenWeatherMap API client (Free Plan Compatible).
    
    Features:
    - Current weather conditions (free plan)
    - 3-hour forecast for up to 5 days (free plan)
    - Severity detection (snow, heat, marine alerts)
    - Retry logic with exponential backoff
    - Location-based weather fetching
    
    Note: This service only uses free plan endpoints:
    - /weather - Current weather (free plan)
    - /forecast - 3-hour forecast for 5 days (free plan)
    
    Does NOT use paid endpoints:
    - /forecast/hourly - Hourly forecast (paid only)
    - /forecast/daily - Daily forecast (paid only)
    """
    
    BASE_URL = "https://api.openweathermap.org/data/2.5"
    
    def __init__(self, config: Config):
        """
        Initialize weather service.
        
        Args:
            config: Application configuration
        """
        self.config = config
        self.api_key = config.weather_api_key
        
        if not self.api_key:
            error_msg = (
                "OpenWeatherMap API key not configured.\n"
                "Please set WEATHER_API_KEY in your .env file.\n"
                "Get your free API key from: https://openweathermap.org/api"
            )
            logger.error(error_msg)
    
    async def get_current_weather(
        self,
        location: Optional[str] = None,
        retry_count: int = 3,
        retry_delay: float = 1.0,
    ) -> WeatherConditions:
        """
        Get current weather conditions for a location (Free Plan).
        
        Uses the /weather endpoint which is available in the free plan.
        Also fetches forecast to get precipitation chance.
        
        Args:
            location: Location string (city, state or city, country)
                     Defaults to configured location
            retry_count: Number of retries on failure
            retry_delay: Base delay between retries
        
        Returns:
            WeatherConditions with current weather data
        
        Raises:
            RuntimeError: If weather fetch fails
        """
        if not self.api_key:
            raise RuntimeError(
                "OpenWeatherMap API key not configured.\n"
                "Please set WEATHER_API_KEY in your .env file.\n"
                "Get your free API key from: https://openweathermap.org/api"
            )
        
        if location is None:
            location = self.config.location
        
        # Try different location formats if the first one fails
        location_formats = [location]
        
        # If location contains a comma, try variations
        if "," in location:
            parts = [p.strip() for p in location.split(",")]
            # Try: "City, State, US"
            if len(parts) == 2:
                location_formats.append(f"{parts[0]}, {parts[1]}, US")
                location_formats.append(parts[0])  # Just city name
            # Try: "City, State"
            elif len(parts) >= 2:
                location_formats.append(f"{parts[0]}, {parts[1]}")
                location_formats.append(parts[0])
        else:
            # If no comma, try adding state/country
            location_formats.append(f"{location}, US")
        
        last_exception: Optional[Exception] = None
        
        for attempt in range(retry_count + 1):
            # Try each location format
            for loc_format in location_formats:
                try:
                    params = {
                        "q": loc_format,
                        "appid": self.api_key,
                        "units": "imperial",  # Use Fahrenheit
                    }
                    
                    async with aiohttp.ClientSession() as session:
                        async with session.get(
                            f"{self.BASE_URL}/weather",  # Current weather (free plan)
                            params=params,
                            timeout=aiohttp.ClientTimeout(total=30),
                        ) as response:
                            if response.status == 200:
                                data = await response.json()
                                conditions = self._parse_weather_response(data, loc_format)
                                
                                # Get precipitation chance from forecast (next 3 hours)
                                try:
                                    precipitation_chance = await self._get_precipitation_chance(loc_format)
                                    conditions.precipitation_chance = precipitation_chance
                                except Exception as e:
                                    logger.debug(f"Could not fetch precipitation chance: {e}")
                                    # Continue without precipitation chance if forecast fails
                                
                                return conditions
                            
                            error_text = await response.text()
                            
                            # If 404, try next location format
                            if response.status == 404:
                                logger.debug(f"Location '{loc_format}' not found, trying next format...")
                                continue
                            
                            # Provide helpful error messages for common issues
                            if response.status == 401:
                                error_msg = (
                                    f"Weather API error 401 (Unauthorized): {error_text}\n"
                                    "This usually means:\n"
                                    "  1. Your API key is missing or incorrect\n"
                                    "  2. Your API key is not activated yet (wait a few hours after signup)\n"
                                    "  3. You're using the wrong API key\n"
                                    "  4. You're trying to access a feature not available in your subscription tier\n"
                                    "Please check your WEATHER_API_KEY in the .env file and verify it at https://openweathermap.org/api"
                                )
                                raise RuntimeError(error_msg)
                            
                            # For other errors, raise immediately
                            raise RuntimeError(
                                f"Weather API error {response.status}: {error_text}"
                            )
                            
                except RuntimeError:
                    # Re-raise RuntimeError (401, etc.) immediately
                    raise
                except asyncio.TimeoutError as e:
                    last_exception = e
                    logger.error(f"Weather request timeout for '{loc_format}' (attempt {attempt + 1})")
                    # Continue to next format or retry
                    continue
                except aiohttp.ClientError as e:
                    last_exception = e
                    logger.error(f"Weather request failed for '{loc_format}' (attempt {attempt + 1}): {e}")
                    # Continue to next format or retry
                    continue
                except Exception as e:
                    last_exception = e
                    logger.error(f"Weather error for '{loc_format}' (attempt {attempt + 1}): {e}")
                    # Continue to next format or retry
                    continue
            
            # If we get here, all location formats failed for this attempt
            if attempt < retry_count:
                logger.warning(f"All location formats failed (attempt {attempt + 1}), retrying...")
                delay = retry_delay * (2 ** attempt)
                await asyncio.sleep(delay)
        
        raise RuntimeError(
            f"Weather fetch failed after {retry_count + 1} attempts with all location formats. "
            f"Last error: {last_exception}"
        )
    
    def _parse_weather_response(
        self,
        data: dict[str, Any],
        location: str
    ) -> WeatherConditions:
        """Parse OpenWeatherMap API response into WeatherConditions."""
        main = data.get("main", {})
        weather = data.get("weather", [{}])[0]
        wind = data.get("wind", {})
        clouds = data.get("clouds", {})
        
        # Convert wind direction from degrees to compass
        wind_deg = wind.get("deg", 0)
        wind_direction = self._degrees_to_compass(wind_deg)
        
        # Convert visibility from meters to miles
        visibility_m = data.get("visibility", 10000)
        visibility_miles = round(visibility_m / 1609.34, 1)
        
        # Create base conditions (precipitation_chance will be set separately from forecast)
        conditions = WeatherConditions(
            temperature_f=main.get("temp", 0),
            feels_like_f=main.get("feels_like", 0),
            humidity=main.get("humidity", 0),
            description=weather.get("description", "").title(),
            icon=weather.get("icon", ""),
            wind_speed_mph=wind.get("speed", 0),
            wind_direction=wind_direction,
            visibility_miles=visibility_miles,
            clouds_percent=clouds.get("all", 0),
            location=data.get("name", location),
            precipitation_chance=0,  # Will be set from forecast
        )
        
        # Check for severe conditions
        self._check_severity(conditions, weather)
        
        return conditions
    
    async def _get_precipitation_chance(self, location: str) -> int:
        """
        Get precipitation chance from forecast (next 3 hours).
        
        Args:
            location: Location string
            
        Returns:
            Precipitation chance as percentage (0-100)
        """
        try:
            params = {
                "q": location,
                "appid": self.api_key,
                "units": "imperial",
                "cnt": 1,  # Just get the first forecast (next 3 hours)
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.BASE_URL}/forecast",
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        forecast_list = data.get("list", [])
                        if forecast_list:
                            # Get precipitation probability from first forecast item
                            pop = forecast_list[0].get("pop", 0)  # Probability of precipitation (0-1)
                            return int(pop * 100)  # Convert to percentage
        except Exception as e:
            logger.debug(f"Error fetching precipitation chance: {e}")
        
        return 0  # Default to 0% if we can't fetch it
    
    def _degrees_to_compass(self, degrees: float) -> str:
        """Convert wind direction from degrees to compass direction."""
        directions = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
                     "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
        index = round(degrees / 22.5) % 16
        return directions[index]
    
    def _check_severity(
        self,
        conditions: WeatherConditions,
        weather: dict[str, Any]
    ) -> None:
        """Check for severe weather conditions and set flags."""
        weather_id = weather.get("id", 0)
        main = weather.get("main", "").lower()
        
        alerts = []
        severity_type = None
        
        # Snow conditions (600-699)
        if 600 <= weather_id < 700:
            alerts.append("Snow conditions - consider indoor workout")
            severity_type = "snow"
        
        # Thunderstorm (200-299)
        elif 200 <= weather_id < 300:
            alerts.append("Thunderstorm - stay indoors")
            severity_type = "thunderstorm"
        
        # Heavy rain (502, 503, 504)
        elif weather_id in (502, 503, 504):
            alerts.append("Heavy rain - consider indoor activities")
            severity_type = "rain"
        
        # Extreme conditions (700-799 atmospheric, 900+ extreme)
        elif 700 <= weather_id < 800 or weather_id >= 900:
            alerts.append("Unusual atmospheric conditions")
            severity_type = "atmospheric"
        
        # Temperature-based alerts
        if conditions.temperature_f >= 95:
            alerts.append("Heat advisory - stay hydrated, avoid midday exercise")
            severity_type = severity_type or "heat"
        elif conditions.temperature_f <= 20:
            alerts.append("Cold advisory - dress in layers, limit exposure")
            severity_type = severity_type or "cold"
        
        # Wind alerts
        if conditions.wind_speed_mph >= 25:
            alerts.append(f"High winds ({conditions.wind_speed_mph} mph) - exercise caution outdoors")
            severity_type = severity_type or "wind"
        
        # Set severity flags
        if alerts:
            conditions.is_severe = True
            conditions.severity_type = severity_type
            conditions.alerts = alerts
    
    async def get_forecast(
        self,
        location: Optional[str] = None,
        days: int = 3,
    ) -> list[dict[str, Any]]:
        """
        Get 3-hour weather forecast for a location (Free Plan - max 5 days).
        
        Uses the /forecast endpoint which provides 3-hour intervals for up to 5 days.
        This is the only forecast endpoint available in the free plan.
        
        Args:
            location: Location string
            days: Number of days to forecast (max 5 for free plan)
        
        Returns:
            List of forecast data for each day
        
        Raises:
            ValueError: If days exceeds free plan limit of 5
        """
        if not self.api_key:
            raise RuntimeError(
                "OpenWeatherMap API key not configured.\n"
                "Please set WEATHER_API_KEY in your .env file.\n"
                "Get your free API key from: https://openweathermap.org/api"
            )
        
        # Enforce free plan limit of 5 days
        if days > 5:
            logger.warning(f"Forecast days ({days}) exceeds free plan limit of 5. Limiting to 5 days.")
            days = 5
        
        if location is None:
            location = self.config.location
        
        # Free plan: 3-hour forecast endpoint (not hourly or daily)
        # Each day has 8 forecasts (3-hour intervals), max 40 total (5 days * 8)
        params = {
            "q": location,
            "appid": self.api_key,
            "units": "imperial",
            "cnt": min(days * 8, 40),  # 8 forecasts per day, max 40 (5 days)
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{self.BASE_URL}/forecast",  # 3-hour forecast (free plan compatible)
                params=params,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    return self._parse_forecast_response(data)
                
                error_text = await response.text()
                raise RuntimeError(f"Forecast API error {response.status}: {error_text}")
    
    def _parse_forecast_response(self, data: dict[str, Any]) -> list[dict[str, Any]]:
        """Parse forecast response into daily summaries."""
        forecasts = []
        daily_data = {}
        
        for item in data.get("list", []):
            dt_txt = item.get("dt_txt", "")
            date = dt_txt.split(" ")[0] if dt_txt else ""
            
            if date not in daily_data:
                daily_data[date] = {
                    "date": date,
                    "temps": [],
                    "conditions": [],
                    "precipitation_chance": 0,
                }
            
            main = item.get("main", {})
            weather = item.get("weather", [{}])[0]
            pop = item.get("pop", 0)  # Probability of precipitation
            
            daily_data[date]["temps"].append(main.get("temp", 0))
            daily_data[date]["conditions"].append(weather.get("description", ""))
            daily_data[date]["precipitation_chance"] = max(
                daily_data[date]["precipitation_chance"],
                int(pop * 100)
            )
        
        # Summarize each day
        for date, day in daily_data.items():
            temps = day["temps"]
            forecasts.append({
                "date": date,
                "high_f": max(temps) if temps else 0,
                "low_f": min(temps) if temps else 0,
                "conditions": max(set(day["conditions"]), key=day["conditions"].count),
                "precipitation_chance": day["precipitation_chance"],
            })
        
        return forecasts

