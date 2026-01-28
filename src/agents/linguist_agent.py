"""Linguist Agent for Personal Assistant."""

import json
import random
from datetime import date, timedelta
from typing import Any, Optional

from .base_agent import BaseAgent
from ..models.agent_output import AgentOutput
from ..services.llm_service import LLMService
from ..utils.config import Config


class LinguistAgent(BaseAgent):
    """
    Linguist Agent - Provides daily Italian vocabulary.
    
    Features:
    - 15 Italian vocabulary words per day:
      * 5 new words (generated today)
      * 5 words from yesterday (for review)
      * 5 words from a random day in the last 7 days (for spaced repetition)
    - Context-aware word selection based on calendar/fitness
    - Format: Italian + English + Part of speech + Example sentence
    - Loads previous vocabulary from archived daily state files
    """
    
    name = "linguist"
    
    # Vocabulary configuration constants
    TARGET_WORD_COUNT = 15
    NEW_WORDS_COUNT = 5
    YESTERDAY_WORDS_COUNT = 5
    REVIEW_WORDS_COUNT = 5
    REVIEW_WINDOW_DAYS = 7
    
    def __init__(
        self,
        config: Config,
        llm_service: Optional[LLMService] = None,
    ):
        """
        Initialize Linguist Agent.
        
        Args:
            config: Application configuration
            llm_service: LLM service for vocabulary generation
        """
        super().__init__(config, llm_service)
    
    async def execute(
        self,
        calendar_context: Optional[dict[str, Any]] = None,
        fitness_context: Optional[dict[str, Any]] = None,
        **kwargs: Any
    ) -> AgentOutput:
        """
        Execute linguist agent to generate Italian vocabulary.
        
        Vocabulary includes:
        - 5 new words (generated today)
        - 5 words from yesterday
        - 5 words from a random day in the last 7 days
        
        Args:
            calendar_context: Calendar agent output for context
            fitness_context: Fitness agent output for context
        
        Returns:
            AgentOutput with vocabulary words
        """
        try:
            # Build context from inputs
            context = self._build_context(calendar_context, fitness_context)
            
            # Load previous vocabulary
            yesterday_words = self._load_vocabulary_from_date(
                date.today() - timedelta(days=1), 
                count=self.YESTERDAY_WORDS_COUNT
            )
            random_words = self._load_vocabulary_from_random_day(count=self.REVIEW_WORDS_COUNT)
            
            # Calculate how many new words we need
            # Target: NEW_WORDS_COUNT new + YESTERDAY_WORDS_COUNT yesterday + REVIEW_WORDS_COUNT random = TARGET_WORD_COUNT total
            new_word_count = self.NEW_WORDS_COUNT
            if not yesterday_words:
                new_word_count += self.YESTERDAY_WORDS_COUNT  # Fill in for missing yesterday words
            if not random_words:
                new_word_count += self.REVIEW_WORDS_COUNT  # Fill in for missing random words
            
            # Generate new words
            # Generate new words
            new_words = []
            if self.llm_service:
                # Retry loop for LLM generation (handling JSON errors)
                for attempt in range(3):
                    try:
                        new_words = await self._generate_vocabulary_llm(context, count=new_word_count)
                        break
                    except (ValueError, json.JSONDecodeError) as e:
                        self.logger.warning(
                            f"Vocabulary generation failed (attempt {attempt + 1}/3): {e}"
                        )
                        if attempt == 2:  # Last attempt
                            self.logger.error("All vocabulary generation attempts failed, using default.")
                            default = self._default_vocabulary()
                            new_words = default[:new_word_count]
            else:
                default = self._default_vocabulary()
                new_words = default[:new_word_count]
            
            # Combine all vocabulary (new words first, then review words)
            # Limit to target count to ensure we don't exceed it
            vocabulary = (new_words + yesterday_words + random_words)[:self.TARGET_WORD_COUNT]
            
            # Build output
            data = {
                "vocabulary": vocabulary,
                "word_count": len(vocabulary),
                "new_words": len(new_words),
                "yesterday_words": len(yesterday_words),
                "review_words": len(random_words),
                "context_used": context,
                "summary": self._build_summary(vocabulary),
            }
            
            return AgentOutput.success(
                agent_name=self.name,
                data=data,
            )
            
        except Exception as e:
            self.logger.error(f"Linguist agent failed: {e}")
            return AgentOutput.error(
                agent_name=self.name,
                error=str(e),
            )
    
    def _build_context(
        self,
        calendar_context: Optional[dict[str, Any]],
        fitness_context: Optional[dict[str, Any]],
    ) -> str:
        """Build context string from agent outputs."""
        context_parts = []
        
        if calendar_context:
            # Extract key calendar info
            priorities = calendar_context.get("priorities", [])
            if priorities:
                context_parts.append(f"Today's priorities: {', '.join(p.get('event', '') for p in priorities[:3])}")
            
            events = calendar_context.get("today_events", [])
            if events:
                event_names = [e.get("summary", "") for e in events[:3]]
                context_parts.append(f"Meetings/Events: {', '.join(event_names)}")
        
        if fitness_context:
            # Extract key fitness info
            workout = fitness_context.get("workout_plan", {})
            if workout:
                context_parts.append(f"Today's workout: {workout.get('workout', 'exercise')}")
            
            recovery = fitness_context.get("recovery_score")
            if recovery:
                context_parts.append(f"Energy level: {recovery}/10")
        
        if not context_parts:
            context_parts.append("General daily vocabulary")
        
        return "; ".join(context_parts)
    
    def _load_vocabulary_from_date(self, target_date: date, count: int = 5) -> list[dict[str, Any]]:
        """
        Load vocabulary from a specific archived date.
        
        Args:
            target_date: Date to load vocabulary from
            count: Number of words to return
        
        Returns:
            List of vocabulary words (empty if not found)
        """
        archive_path = self.config.get_archive_path()
        archive_file = archive_path / f"daily_state_{target_date.isoformat()}.json"
        
        if not archive_file.exists():
            self.logger.debug(f"No archived state found for {target_date}")
            return []
        
        try:
            data = json.loads(archive_file.read_text(encoding="utf-8"))
            vocab = self._extract_vocabulary_from_data(data)
            
            if vocab and isinstance(vocab, list):
                return vocab[:count]
            
        except (json.JSONDecodeError, KeyError, OSError) as e:
            self.logger.warning(f"Error loading vocabulary from {target_date}: {e}")
        
        return []
    
    def _extract_vocabulary_from_data(self, data: dict[str, Any]) -> Optional[list[dict[str, Any]]]:
        """
        Extract vocabulary from archived state data, supporting multiple formats.
        
        Args:
            data: Parsed JSON data from archived state file
        
        Returns:
            Vocabulary list if found, None otherwise
        """
        # Primary format: outputs["linguist"]["data"]["vocabulary"]
        if "outputs" in data and isinstance(data["outputs"], dict):
            linguist_data = data["outputs"].get("linguist")
            if isinstance(linguist_data, dict):
                # Check if it's an AgentOutput dict with "data" field
                if "data" in linguist_data:
                    vocab = linguist_data["data"].get("vocabulary")
                    if isinstance(vocab, list):
                        return vocab
                # Or if vocabulary is directly in linguist_data
                if "vocabulary" in linguist_data:
                    vocab = linguist_data["vocabulary"]
                    if isinstance(vocab, list):
                        return vocab
        
        # Backward compatibility: vocabulary at root level
        if "vocabulary" in data:
            vocab = data["vocabulary"]
            if isinstance(vocab, list):
                return vocab
        
        # Backward compatibility: nested linguist structure
        if "linguist" in data and isinstance(data["linguist"], dict):
            vocab = data["linguist"].get("vocabulary")
            if isinstance(vocab, list):
                return vocab
        
        return None
    
    def _load_vocabulary_from_random_day(self, count: int = 5) -> list[dict[str, Any]]:
        """
        Load vocabulary from a random day within the review window.
        
        Args:
            count: Number of words to return
        
        Returns:
            List of vocabulary words (empty if not found)
        """
        today = date.today()
        archive_path = self.config.get_archive_path()
        
        # Get all available archive files from the review window
        # Skip today (0), check 1 to REVIEW_WINDOW_DAYS days ago
        available_dates = []
        for days_ago in range(1, self.REVIEW_WINDOW_DAYS + 1):
            check_date = today - timedelta(days=days_ago)
            archive_file = archive_path / f"daily_state_{check_date.isoformat()}.json"
            if archive_file.exists():
                available_dates.append(check_date)
        
        if not available_dates:
            self.logger.debug(f"No archived states found in the last {self.REVIEW_WINDOW_DAYS} days")
            return []
        
        # Pick a random date
        random_date = random.choice(available_dates)
        return self._load_vocabulary_from_date(random_date, count)
    
    async def _generate_vocabulary_llm(self, context: str, count: int = 5) -> list[dict[str, Any]]:
        """
        Generate vocabulary using LLM.
        
        Args:
            context: Context string for vocabulary generation
            count: Number of words to generate (default: 5)
        
        Returns:
            List of vocabulary words
        
        Raises:
            ValueError: If LLM response cannot be parsed
        """
        prompt = f"""Generate {count} Italian vocabulary words relevant to this context:
{context}

Include a mix of:
- Nouns
- Verbs
- Adjectives
- Common phrases
- Context-specific words

For each word, provide:
1. Italian word
2. English translation
3. Part of speech (noun, verb, adjective, phrase, etc.)
4. An example sentence in Italian with English translation

Return JSON array:
[
  {{
    "italian": "Italian word",
    "english": "English translation",
    "part_of_speech": "noun|verb|adjective|adverb|phrase|etc",
    "example_italian": "Example sentence in Italian",
    "example_english": "Example sentence in English"
  }},
  ...
  ...
]

CRITICAL: Return ONLY the raw JSON array. Do not wrap in markdown code blocks. Do not add any introduction or conclusion text. Just the JSON."""

        try:
            result = await self.llm_service.complete_json(
                prompt=prompt,
                system_prompt=(
                    "You are an Italian language teacher. "
                    "Provide accurate vocabulary with natural example sentences."
                ),
                max_tokens=4000,
            )
            
            # Handle response format (LLMService wraps arrays in {"items": [...]})
            if isinstance(result, dict) and "items" in result:
                items = result["items"]
                if isinstance(items, list):
                    return items[:count]
            elif isinstance(result, list):
                return result[:count]
            
            # If result is a dict but not in expected format, log and fallback
            self.logger.warning(f"Unexpected LLM response format: {type(result)}")
            default = self._default_vocabulary()
            return default[:count]
            
        except (ValueError, json.JSONDecodeError) as e:
            # Log detailed error information
            error_msg = str(e)
            if isinstance(e, ValueError):
                # ValueError from LLMService includes detailed parsing attempts
                self.logger.error(f"JSON parsing error in vocabulary generation: {error_msg}")
            else:
                # JSONDecodeError from direct parsing
                self.logger.error(
                    f"JSON parsing error in vocabulary generation: {error_msg} "
                    f"(line {e.lineno}, col {e.colno})"
                )
            # Re-raise to trigger fallback to default vocabulary
            raise
    
    def _default_vocabulary(self) -> list[dict[str, Any]]:
        """Return default vocabulary if LLM fails."""
        return [
            {
                "italian": "buongiorno",
                "english": "good morning",
                "part_of_speech": "phrase",
                "example_italian": "Buongiorno! Come stai?",
                "example_english": "Good morning! How are you?"
            },
            {
                "italian": "correre",
                "english": "to run",
                "part_of_speech": "verb",
                "example_italian": "Mi piace correre al mattino.",
                "example_english": "I like to run in the morning."
            },
            {
                "italian": "lavorare",
                "english": "to work",
                "part_of_speech": "verb",
                "example_italian": "Oggi devo lavorare fino a tardi.",
                "example_english": "Today I have to work until late."
            },
            {
                "italian": "imparare",
                "english": "to learn",
                "part_of_speech": "verb",
                "example_italian": "Voglio imparare qualcosa di nuovo.",
                "example_english": "I want to learn something new."
            },
            {
                "italian": "riunione",
                "english": "meeting",
                "part_of_speech": "noun",
                "example_italian": "Ho una riunione alle dieci.",
                "example_english": "I have a meeting at ten."
            },
            {
                "italian": "energia",
                "english": "energy",
                "part_of_speech": "noun",
                "example_italian": "Ho molta energia oggi!",
                "example_english": "I have a lot of energy today!"
            },
            {
                "italian": "obiettivo",
                "english": "goal",
                "part_of_speech": "noun",
                "example_italian": "Il mio obiettivo è finire il progetto.",
                "example_english": "My goal is to finish the project."
            },
            {
                "italian": "difficile",
                "english": "difficult",
                "part_of_speech": "adjective",
                "example_italian": "Questo problema è difficile.",
                "example_english": "This problem is difficult."
            },
            {
                "italian": "facile",
                "english": "easy",
                "part_of_speech": "adjective",
                "example_italian": "L'esercizio di oggi è facile.",
                "example_english": "Today's exercise is easy."
            },
            {
                "italian": "importante",
                "english": "important",
                "part_of_speech": "adjective",
                "example_italian": "Questa decisione è importante.",
                "example_english": "This decision is important."
            },
            {
                "italian": "pensare",
                "english": "to think",
                "part_of_speech": "verb",
                "example_italian": "Devo pensare prima di rispondere.",
                "example_english": "I need to think before answering."
            },
            {
                "italian": "tempo",
                "english": "time / weather",
                "part_of_speech": "noun",
                "example_italian": "Non ho tempo oggi.",
                "example_english": "I don't have time today."
            },
            {
                "italian": "grazie mille",
                "english": "thank you very much",
                "part_of_speech": "phrase",
                "example_italian": "Grazie mille per il tuo aiuto!",
                "example_english": "Thank you very much for your help!"
            },
            {
                "italian": "prego",
                "english": "you're welcome",
                "part_of_speech": "phrase",
                "example_italian": "Prego, è stato un piacere.",
                "example_english": "You're welcome, it was a pleasure."
            },
            {
                "italian": "a presto",
                "english": "see you soon",
                "part_of_speech": "phrase",
                "example_italian": "Arrivederci e a presto!",
                "example_english": "Goodbye and see you soon!"
            },
        ]
    
    def _build_summary(self, vocabulary: list[dict[str, Any]]) -> str:
        """
        Build a human-readable summary of the vocabulary.
        
        Args:
            vocabulary: List of vocabulary words
        
        Returns:
            Summary string
        """
        if not vocabulary:
            return "No vocabulary generated."
        
        # Count parts of speech
        pos_counts: dict[str, int] = {}
        for word in vocabulary:
            pos = word.get("part_of_speech", "unknown")
            pos_counts[pos] = pos_counts.get(pos, 0) + 1
        
        pos_summary = ", ".join(f"{count} {pos}s" for pos, count in sorted(pos_counts.items()))
        
        return f"Today's Italian vocabulary: {len(vocabulary)} words ({pos_summary})"

