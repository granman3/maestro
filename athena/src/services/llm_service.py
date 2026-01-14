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
        response_format: Optional[dict[str, str]] = None,
    ) -> str:
        """
        Send a completion request to DeepSeek API.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt for context
            temperature: Override default temperature
            max_tokens: Override default max tokens
            retry_count: Number of retries on failure
            retry_count: Number of retries on failure
            retry_delay: Base delay between retries (exponential backoff)
            response_format: Optional dict to enforce output format (e.g. {"type": "json_object"})
        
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
        
        if response_format:
            payload["response_format"] = response_format
        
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
                                    if len(reasoning_stripped) > 20:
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
        # Add JSON instruction to prompt (user message) - often more effective than system prompt
        json_instruction = (
            "\n\nIMPORTANT: You must respond with valid JSON only. "
            "If you generate internal thought or reasoning, ensure it is completely separated from the final JSON. "
            "Do not wrap the JSON in markdown code blocks. "
            "Just return the raw JSON object as the final output."
        )
        
        full_prompt = f"{prompt}{json_instruction}"
        
        response = await self.complete(
            prompt=full_prompt,
            system_prompt=system_prompt,  # Keep original system prompt
            response_format={"type": "json_object"},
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
        
        # Remove thinking tags if present (DeepSeek/Reasoning models)
        response = re.sub(r'<think>.*?</think>', '', response, flags=re.DOTALL).strip()
        
        # Early check for empty response
        if not response:
            error_msg = (
                f"Could not parse JSON from response.\n"
                f"Response length: 0 characters (after processsing)\n"
                f"Original length: {len(original_response)}\n"
            )
            logger.error("Empty response received from LLM")
            raise ValueError(error_msg)
        
        parse_attempts = []
        
        # Method 1: Try direct parse
        try:
            parsed = json.loads(response)
            if isinstance(parsed, list):
                return {"items": parsed}
            if isinstance(parsed, dict):
                return parsed
            return {"value": parsed}
        except json.JSONDecodeError as e:
            parse_attempts.append(f"Direct parse failed: {e.msg}")
        
        # Method 2: Extract from markdown code block
        # Look for ```json ... ``` or just ``` ... ```
        code_block_pattern = r"```(?:json)?\s*(.*?)\s*```"
        matches = re.findall(code_block_pattern, response, re.DOTALL)
        
        for match in matches:
            try:
                parsed = json.loads(match.strip())
                if isinstance(parsed, list):
                    return {"items": parsed}
                if isinstance(parsed, dict):
                    return parsed
                return {"value": parsed}
            except json.JSONDecodeError:
                continue
        
        if matches:
            parse_attempts.append("Markdown code block parse failed")
            
        # Method 3: Aggressive JSON extraction
        # Find the first '{' or '[' and the last '}' or ']'
        try:
            # Find candidate start/end indices
            stack = []
            start_idx = -1
            end_idx = -1
            
            for i, char in enumerate(response):
                if char == '{' or char == '[':
                    if not stack:
                        start_idx = i
                    stack.append(char)
                elif char == '}' or char == ']':
                    if stack:
                        last = stack.pop()
                        # Check matching pair
                        if (last == '{' and char == '}') or (last == '[' and char == ']'):
                            if not stack:
                                end_idx = i
                                # We found a complete top-level object/array. 
                                # Try to parse it immediately to prioritize the first valid one.
                                candidate = response[start_idx:end_idx+1]
                                try:
                                    parsed = json.loads(candidate)
                                    if isinstance(parsed, list):
                                        return {"items": parsed}
                                    if isinstance(parsed, dict):
                                        return parsed
                                    return {"value": parsed}
                                except json.JSONDecodeError:
                                    # If this one fails, continue searching (e.g. nested structures might have confused us)
                                    pass
        except Exception as e:
            parse_attempts.append(f"Extraction parse failed: {str(e)}")
        
        # Method 3: Find first JSON object or array
        # Scans for the first { or [ and attempts to parse from there
        
        # Find start positions
        obj_start = response.find("{")
        arr_start = response.find("[")
        
        start_idx = -1
        start_char = ""
        
        if obj_start != -1 and (arr_start == -1 or obj_start <= arr_start):
            start_idx = obj_start
            start_char = "{"
        elif arr_start != -1:
            start_idx = arr_start
            start_char = "["
            
        if start_idx != -1:
            # We found a starting bracket. Now attempt to find the valid JSON structure.
            # We'll rely on the JSON decoder to tell us where the object ends essentially,
            # but standard json.loads expects eof. 
            # So we can try to find the matching closing bracket by counting nesting.
            
            stack = []
            end_idx = -1
            in_string = False
            escape = False
            
            for i in range(start_idx, len(response)):
                char = response[i]
                
                if escape:
                    escape = False
                    continue
                
                if char == "\\":
                    escape = True
                    continue
                
                if char == '"':
                    in_string = not in_string
                    continue
                
                if not in_string:
                    if char == '{' or char == '[':
                        stack.append(char)
                    elif char == '}' or char == ']':
                        if not stack:
                            # Unmatched closing bracket?
                            continue
                        
                        last = stack.pop()
                        # Verify matching pairs if we want to be strict, but mainly we just want empty stack
                        if (last == '{' and char == '}') or (last == '[' and char == ']'):
                            if not stack:
                                # Found the end of the top-level object
                                end_idx = i
                                break
            
            if end_idx != -1:
                potential_json = response[start_idx : end_idx + 1]
                try:
                    parsed = json.loads(potential_json)
                    if isinstance(parsed, list):
                        return {"items": parsed}
                    if isinstance(parsed, dict):
                        return parsed
                    return {"value": parsed}
                except json.JSONDecodeError as e:
                    parse_attempts.append(f"Extracted block parse failed: {e.msg}")
            else:
                 parse_attempts.append("Could not find matching closing bracket")

        # Method 4 (Last Resort): If we failed to find a clean block, try to parse from the first bracket to the end
        # This handles cases where there might be trailing junk but no clear closing bracket structure found above
        if start_idx != -1:
             try:
                # Try simple rawdecode which can sometimes handle trailing garbage if we are lucky? 
                # Actually json.loads doesn't like trailing garbage.
                # Let's try to parse the substring from start_idx
                # This is likely to fail if there is trailing text, but worth a shot if Method 3 failed
                pass 
             except Exception:
                 pass

        # Build comprehensive error message
        response_preview = original_response[:500] if len(original_response) > 500 else original_response
        error_details = "\n  ".join(parse_attempts) if parse_attempts else "No valid JSON structure found"
        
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

