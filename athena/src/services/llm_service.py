"""LLM Service for Project Athena - DeepSeek API wrapper."""

import asyncio
import json
import re
import time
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
    - Circuit breaker for repeated failures
    """
    
    API_URL = "https://api.deepseek.com/v1/chat/completions"
    
    # Circuit breaker state (class-level for shared state across instances)
    _circuit_breaker_failures = 0
    _circuit_breaker_reset_time = 0
    _circuit_breaker_threshold = 5  # Open circuit after 5 consecutive failures
    _circuit_breaker_timeout = 60  # Reset after 60 seconds
    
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
    
    def _check_circuit_breaker(self) -> bool:
        """Check if circuit breaker should allow request."""
        current_time = time.time()
        
        # Reset circuit breaker if timeout has passed
        if current_time > self._circuit_breaker_reset_time:
            if self._circuit_breaker_failures > 0:
                logger.info(f"Circuit breaker reset after {self._circuit_breaker_failures} failures")
            self._circuit_breaker_failures = 0
        
        # Check if circuit is open
        if self._circuit_breaker_failures >= self._circuit_breaker_threshold:
            logger.warning(
                f"Circuit breaker is OPEN. {self._circuit_breaker_failures} consecutive failures. "
                f"Will reset in {int(self._circuit_breaker_reset_time - current_time)}s"
            )
            return False
        
        return True
    
    def _record_success(self):
        """Record successful request (reset circuit breaker)."""
        if self._circuit_breaker_failures > 0:
            logger.info(f"Circuit breaker reset after successful request")
        self._circuit_breaker_failures = 0
    
    def _record_failure(self):
        """Record failed request (increment circuit breaker)."""
        self._circuit_breaker_failures += 1
        self._circuit_breaker_reset_time = time.time() + self._circuit_breaker_timeout
        if self._circuit_breaker_failures >= self._circuit_breaker_threshold:
            logger.error(
                f"Circuit breaker OPENED after {self._circuit_breaker_failures} consecutive failures. "
                f"Will reset in {self._circuit_breaker_timeout}s"
            )
    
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
        
        # Check circuit breaker before making request
        if not self._check_circuit_breaker():
            raise RuntimeError(
                "Circuit breaker is OPEN. Too many consecutive failures. "
                "Please wait before retrying or check API configuration."
            )
        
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
                        # Check for API errors (rate limits, auth, etc.)
                        if response.status == 429:
                            error_text = await response.text()
                            logger.error(f"Rate limit exceeded (429): {error_text}")
                            self._record_failure()
                            raise RuntimeError(
                                f"API rate limit exceeded. Please wait before retrying. "
                                f"Response: {error_text[:200]}"
                            )
                        
                        if response.status == 401:
                            error_text = await response.text()
                            logger.error(f"Authentication failed (401): {error_text}")
                            self._record_failure()
                            raise RuntimeError(
                                "API authentication failed. Check your API key. "
                                f"Response: {error_text[:200]}"
                            )
                        
                        if response.status == 403:
                            error_text = await response.text()
                            logger.error(f"Access forbidden (403): {error_text}")
                            self._record_failure()
                            raise RuntimeError(
                                f"API access forbidden. Check your API permissions. "
                                f"Response: {error_text[:200]}"
                            )
                        
                        if response.status >= 500:
                            error_text = await response.text()
                            logger.error(f"API server error ({response.status}): {error_text}")
                            # Don't record failure for server errors - these are transient
                            raise RuntimeError(
                                f"API server error {response.status}: {error_text[:200]}"
                            )
                        
                        if response.status == 200:
                            data = await response.json()
                            
                            # Validate response structure
                            if "choices" not in data or len(data["choices"]) == 0:
                                logger.error(
                                    f"Invalid API response structure (attempt {attempt + 1}): "
                                    f"Missing 'choices' or empty choices array. "
                                    f"Response keys: {list(data.keys())}"
                                )
                                raise RuntimeError(
                                    "Invalid API response: missing or empty choices array"
                                )
                            
                            message = data["choices"][0]["message"]
                            
                            # Handle thinking model response structure
                            # Thinking models return both reasoning_content and content
                            # We extract only the content (final answer) for backward compatibility
                            has_reasoning = "reasoning_content" in message
                            reasoning_content = message.get("reasoning_content", "") if has_reasoning else ""
                            
                            if has_reasoning:
                                reasoning_length = len(reasoning_content) if reasoning_content else 0
                                content_length = len(message.get("content", ""))
                                logger.debug(
                                    f"Thinking model response: {reasoning_length} chars of reasoning, "
                                    f"{content_length} chars of content"
                                )
                            
                            # Extract content field (final answer)
                            # This works for both standard and thinking model responses
                            content = message.get("content", "")
                            
                            # Validate that we received actual content
                            if not content or content.strip() == "":
                                # For thinking models, try to extract answer from reasoning_content
                                if has_reasoning and reasoning_content and reasoning_content.strip():
                                    # Try to find JSON or structured content in reasoning
                                    # Sometimes the model puts the answer in reasoning_content
                                    reasoning_stripped = reasoning_content.strip()
                                    
                                    # Check if reasoning contains JSON (common for thinking models)
                                    json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', reasoning_stripped, re.DOTALL)
                                    if json_match:
                                        logger.warning(
                                            f"LLM returned empty content but found JSON in reasoning_content. "
                                            f"Using reasoning_content as fallback."
                                        )
                                        self._record_success()
                                        return reasoning_content
                                    
                                    # Check if reasoning looks like it contains the actual answer
                                    # (e.g., ends with structured text, contains key phrases)
                                    if len(reasoning_stripped) > 100:
                                        logger.warning(
                                            f"LLM returned empty content but has substantial reasoning_content "
                                            f"({len(reasoning_stripped)} chars). Using reasoning_content as fallback."
                                        )
                                        self._record_success()
                                        return reasoning_content
                                
                                # Log detailed response structure for debugging
                                logger.error(
                                    f"LLM returned empty response (attempt {attempt + 1}/{retry_count + 1}). "
                                    f"Response keys: {list(message.keys())}, "
                                    f"Has reasoning_content: {has_reasoning}, "
                                    f"Reasoning length: {len(reasoning_content) if has_reasoning else 0}, "
                                    f"Full message structure: {str(message)[:1000]}"
                                )
                                
                                # Log full response data for debugging (truncated)
                                logger.debug(f"Full API response structure: {str(data)[:500]}")
                                
                                # Raise an error to trigger retry logic
                                # If this is the last attempt, the error will propagate
                                raise RuntimeError(
                                    "LLM returned empty response. "
                                    "This may indicate an API issue or model configuration problem."
                                )
                            
                            # Success - reset circuit breaker
                            self._record_success()
                            return content
                        
                        # Handle other non-200 status codes
                        error_text = await response.text()
                        logger.error(f"API error {response.status}: {error_text[:500]}")
                        self._record_failure()
                        raise RuntimeError(
                            f"API error {response.status}: {error_text[:200]}"
                        )
                        
            except asyncio.TimeoutError as e:
                last_exception = e
                logger.error(
                    f"LLM request timeout (attempt {attempt + 1}/{retry_count + 1}): "
                    f"Request exceeded {self.timeout}s timeout"
                )
                # Don't record timeout as circuit breaker failure (network issue, not API issue)
                
            except aiohttp.ClientError as e:
                last_exception = e
                logger.error(
                    f"LLM request network error (attempt {attempt + 1}/{retry_count + 1}): {e}"
                )
                # Don't record network errors as circuit breaker failure
                
            except RuntimeError as e:
                # RuntimeError from our code (empty response, API errors, etc.)
                last_exception = e
                error_msg = str(e)
                
                # Only record as circuit breaker failure for certain errors
                if "empty response" in error_msg.lower():
                    # Empty response might be transient, don't count immediately
                    if attempt == retry_count:  # Only on final attempt
                        self._record_failure()
                elif any(keyword in error_msg.lower() for keyword in ["rate limit", "authentication", "forbidden"]):
                    # These are API configuration issues, count as failure
                    self._record_failure()
                
                logger.error(f"LLM error (attempt {attempt + 1}/{retry_count + 1}): {e}")
                
            except Exception as e:
                last_exception = e
                logger.error(
                    f"LLM unexpected error (attempt {attempt + 1}/{retry_count + 1}): "
                    f"{type(e).__name__}: {e}"
                )
            
            if attempt < retry_count:
                delay = retry_delay * (2 ** attempt)
                logger.debug(f"Retrying LLM request after {delay}s delay")
                await asyncio.sleep(delay)
        
        # All retries exhausted
        if isinstance(last_exception, RuntimeError) and "empty response" in str(last_exception).lower():
            self._record_failure()
        
        raise RuntimeError(f"LLM request failed after {retry_count + 1} attempts: {last_exception}")
    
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
        original_response = response
        response = response.strip()
        
        # Early check for empty response
        if not response or len(response) == 0:
            error_msg = (
                f"Could not parse JSON from response.\n"
                f"Response length: 0 characters\n"
                f"Parse attempts:\n  Empty response received from LLM\n"
                f"Response preview (first 500 chars):\n(empty)"
            )
            logger.error("Empty response received from LLM, cannot parse JSON")
            raise ValueError(error_msg)
        
        # Track parsing attempts for better error messages
        parse_attempts = []
        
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
        except json.JSONDecodeError as e:
            parse_attempts.append(f"Direct parse failed: {e.msg} at line {e.lineno}, col {e.colno}")
            # Check if error suggests incomplete JSON (common at end of response)
            if e.pos >= len(response) - 10:
                parse_attempts.append("Response may be truncated (error near end)")
        
        # Try to extract JSON from markdown code block
        json_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", response, re.DOTALL)
        if json_match:
            json_content = json_match.group(1).strip()
            try:
                parsed = json.loads(json_content)
                if isinstance(parsed, list):
                    return {"items": parsed}
                if isinstance(parsed, dict):
                    return parsed
                return {"value": parsed}
            except json.JSONDecodeError as e:
                parse_attempts.append(f"Markdown code block parse failed: {e.msg} at line {e.lineno}, col {e.colno}")
        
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
            end_idx = -1
            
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
                            end_idx = i
                            break
            
            if end_idx > start_idx:
                # Found matching bracket
                json_str = response[start_idx:end_idx+1]
                try:
                    parsed = json.loads(json_str)
                    if isinstance(parsed, list):
                        return {"items": parsed}
                    if isinstance(parsed, dict):
                        return parsed
                    return {"value": parsed}
                except json.JSONDecodeError as e:
                    parse_attempts.append(
                        f"Bracket matching parse failed ({start_char}...{end_char}): "
                        f"{e.msg} at line {e.lineno}, col {e.colno}"
                    )
                    # Log the extracted JSON for debugging
                    logger.debug(f"Extracted JSON (failed to parse): {json_str[:500]}")
            else:
                # No matching bracket found - likely incomplete/truncated
                parse_attempts.append(
                    f"Bracket matching failed: No matching {end_char} found for {start_char} at position {start_idx}. "
                    f"Response may be truncated."
                )
                # Try to parse what we have anyway (might be recoverable)
                if start_idx < len(response):
                    json_str = response[start_idx:]
                    try:
                        # Try to parse with lenient mode (won't work, but gives better error)
                        parsed = json.loads(json_str)
                    except json.JSONDecodeError as e:
                        # Check if we're close to valid JSON (e.g., just missing closing bracket)
                        if e.pos >= len(json_str) - 5:
                            # Try adding closing bracket
                            if start_char == "[":
                                try:
                                    parsed = json.loads(json_str + "]")
                                    if isinstance(parsed, list):
                                        logger.warning("Recovered incomplete JSON array by adding closing bracket")
                                        return {"items": parsed}
                                except json.JSONDecodeError:
                                    pass
                            elif start_char == "{":
                                try:
                                    parsed = json.loads(json_str + "}")
                                    if isinstance(parsed, dict):
                                        logger.warning("Recovered incomplete JSON object by adding closing bracket")
                                        return parsed
                                except json.JSONDecodeError:
                                    pass
        
        # Build comprehensive error message
        response_preview = original_response[:500] if len(original_response) > 500 else original_response
        error_details = "\n  ".join(parse_attempts) if parse_attempts else "No parsing attempts made"
        
        error_msg = (
            f"Could not parse JSON from response.\n"
            f"Response length: {len(original_response)} characters\n"
            f"Parse attempts:\n  {error_details}\n"
            f"Response preview (first 500 chars):\n{response_preview}"
        )
        
        # Log full response for debugging (truncated to avoid log spam)
        if len(original_response) > 1000:
            logger.debug(f"Full response (truncated): {original_response[:1000]}...")
        else:
            logger.debug(f"Full response: {original_response}")
        
        raise ValueError(error_msg)
    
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

