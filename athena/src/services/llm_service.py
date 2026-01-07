"""LLM Service for Project Athena - DeepSeek API wrapper."""

import asyncio
import json
import re
from typing import Any, Optional

import aiohttp

from ..utils.config import Config
from ..utils.logger import get_logger

logger = get_logger(__name__)


class LLMService:
    """
    DeepSeek API wrapper with async support.
    
    Features:
    - Async HTTP requests
    - Retry logic with exponential backoff
    - Prompt template loading
    - JSON response parsing
    """
    
    API_URL = "https://api.deepseek.com/v1/chat/completions"
    
    def __init__(self, config: Config):
        """
        Initialize LLM service.
        
        Args:
            config: Application configuration
        """
        self.config = config
        self.api_key = config.deepseek_api_key
        self.model = config.llm.model
        self.temperature = config.llm.temperature
        self.max_tokens = config.llm.max_tokens
        self.timeout = config.llm.timeout
        
        if not self.api_key:
            logger.error("DeepSeek API key not configured")
    
    async def complete(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        retry_count: int = 3,
        retry_delay: float = 1.0,
    ) -> str:
        """
        Send a completion request to DeepSeek API.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt for context
            temperature: Override default temperature
            max_tokens: Override default max tokens
            retry_count: Number of retries on failure
            retry_delay: Base delay between retries (exponential backoff)
        
        Returns:
            LLM response text
        
        Raises:
            RuntimeError: If all retries fail
        """
        if not self.api_key:
            raise RuntimeError("DeepSeek API key not configured")
        
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature or self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        last_exception: Optional[Exception] = None
        
        for attempt in range(retry_count + 1):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        self.API_URL,
                        json=payload,
                        headers=headers,
                        timeout=aiohttp.ClientTimeout(total=self.timeout),
                    ) as response:
                        if response.status == 200:
                            data = await response.json()
                            return data["choices"][0]["message"]["content"]
                        
                        error_text = await response.text()
                        raise RuntimeError(
                            f"API error {response.status}: {error_text}"
                        )
                        
            except asyncio.TimeoutError as e:
                last_exception = e
                logger.error(f"LLM request timeout (attempt {attempt + 1})")
                
            except aiohttp.ClientError as e:
                last_exception = e
                logger.error(f"LLM request failed (attempt {attempt + 1}): {e}")
                
            except Exception as e:
                last_exception = e
                logger.error(f"LLM error (attempt {attempt + 1}): {e}")
            
            if attempt < retry_count:
                delay = retry_delay * (2 ** attempt)
                await asyncio.sleep(delay)
        
        raise RuntimeError(f"LLM request failed after {retry_count} retries: {last_exception}")
    
    async def complete_json(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Send a completion request and parse JSON response.
        
        Automatically adds JSON formatting instruction to the prompt.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            **kwargs: Additional arguments for complete()
        
        Returns:
            Parsed JSON response as dictionary
        
        Raises:
            ValueError: If response is not valid JSON
        """
        # Add JSON instruction to system prompt
        json_instruction = (
            "You must respond with valid JSON only. "
            "Do not include any text before or after the JSON. "
            "Do not use markdown code blocks."
        )
        
        if system_prompt:
            full_system_prompt = f"{system_prompt}\n\n{json_instruction}"
        else:
            full_system_prompt = json_instruction
        
        response = await self.complete(
            prompt=prompt,
            system_prompt=full_system_prompt,
            **kwargs,
        )
        
        # Try to extract JSON from response
        return self._parse_json_response(response)
    
    def _parse_json_response(self, response: str) -> dict[str, Any]:
        """
        Parse JSON from LLM response, handling common formatting issues.
        
        Args:
            response: Raw LLM response
        
        Returns:
            Parsed JSON dictionary (arrays are wrapped in {"items": [...]})
        
        Raises:
            ValueError: If response cannot be parsed as JSON
        """
        # Strip whitespace first
        response = response.strip()
        
        # Try direct parse first
        try:
            parsed = json.loads(response)
            # If it's a list, wrap it in a dict to maintain return type
            if isinstance(parsed, list):
                return {"items": parsed}
            # If it's already a dict, return it
            if isinstance(parsed, dict):
                return parsed
            # For other types, wrap in a dict
            return {"value": parsed}
        except json.JSONDecodeError:
            pass
        
        # Try to extract JSON from markdown code block
        json_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", response, re.DOTALL)
        if json_match:
            try:
                parsed = json.loads(json_match.group(1).strip())
                if isinstance(parsed, list):
                    return {"items": parsed}
                if isinstance(parsed, dict):
                    return parsed
                return {"value": parsed}
            except json.JSONDecodeError:
                pass
        
        # Try to find JSON by looking for the first { or [ and matching brackets
        # This handles nested structures better than simple regex
        # Find which bracket appears first
        obj_start = response.find("{")
        arr_start = response.find("[")
        
        # Determine which to try first (whichever appears first, or object if both at same position)
        bracket_pairs = []
        if obj_start != -1 and (arr_start == -1 or obj_start <= arr_start):
            bracket_pairs.append(("{", "}", obj_start))
        if arr_start != -1 and (obj_start == -1 or arr_start < obj_start):
            bracket_pairs.append(("[", "]", arr_start))
        
        for start_char, end_char, start_idx in bracket_pairs:
            # Find matching closing bracket
            depth = 0
            in_string = False
            escape_next = False
            
            for i in range(start_idx, len(response)):
                char = response[i]
                
                if escape_next:
                    escape_next = False
                    continue
                
                if char == "\\":
                    escape_next = True
                    continue
                
                if char == '"':
                    in_string = not in_string
                    continue
                
                if not in_string:
                    if char == start_char:
                        depth += 1
                    elif char == end_char:
                        depth -= 1
                        if depth == 0:
                            # Found matching bracket
                            json_str = response[start_idx:i+1]
                            try:
                                parsed = json.loads(json_str)
                                if isinstance(parsed, list):
                                    return {"items": parsed}
                                if isinstance(parsed, dict):
                                    return parsed
                                return {"value": parsed}
                            except json.JSONDecodeError:
                                break
                            break
        
        raise ValueError(f"Could not parse JSON from response: {response[:200]}...")
    
    def load_prompt_template(self, template_name: str) -> str:
        """
        Load a prompt template from file.
        
        Args:
            template_name: Name of the template (without .txt extension)
        
        Returns:
            Template content as string
        """
        template_path = self.config.get_prompt_path(template_name)
        
        if template_path.exists():
            return template_path.read_text(encoding="utf-8")
        
        logger.error(f"Prompt template not found: {template_path}")
        return ""
    
    @staticmethod
    def format_prompt(template: str, **kwargs: Any) -> str:
        """
        Format a prompt template with variables.
        
        Args:
            template: Template string with {variable} placeholders
            **kwargs: Variables to substitute
        
        Returns:
            Formatted prompt string
        """
        try:
            return template.format(**kwargs)
        except KeyError as e:
            logger.error(f"Missing template variable: {e}")
            return template

