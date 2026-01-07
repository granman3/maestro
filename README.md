# Project Athena: AI Agent Architecture

## System Overview

Project Athena is a personal assistant system with 10 specialized AI agents orchestrated by a central Orchestrator. The system runs locally, triggered by a cron job at 7:00 AM (Morning Brief).

## Architecture Diagram

```mermaid
flowchart TB
    Cron[Cron Scheduler] -->|7 AM| Orchestrator[Orchestrator Agent]
    
    Orchestrator --> Weather[Weather Agent]
    Orchestrator --> Calendar[Calendar Agent]
    Orchestrator --> Social[Social Radar Agent]
    Orchestrator --> Fitness[Fitness Agent]
    Orchestrator --> WGU[WGU Agent]
    Orchestrator --> Events[Event Scout Agent]
    Orchestrator --> Ghostwriter[Ghostwriter Agent]
    Orchestrator --> Spiritual[Spiritual Agent]
    Orchestrator --> Linguist[Linguist Agent]
    Orchestrator --> NewsService[News Service]
    
    Weather -->|Weather Data| Fitness
    Calendar -->|Free Blocks| WGU
    Calendar -->|Context| Linguist
    Calendar -->|Schedule Data| Ghostwriter
    Fitness -->|Workout Data| Ghostwriter
    WGU -->|Study Goals| Ghostwriter
    NewsService -->|World Events| Ghostwriter
    NewsService -->|Top 3 Stories| Email
    Fitness -->|Goals| DailyState[(Daily State JSON)]
    WGU -->|Goals| DailyState
    
    Orchestrator -->|Compiles| Email[HTML Email Output]
    
    style Orchestrator fill:#ff6b6b
    style DailyState fill:#4ecdc4
    style Email fill:#95e1d3
```

## Project Structure

```
athena/
├── src/
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── base_agent.py          # Base class for all agents
│   │   ├── orchestrator.py        # The Orchestrator (Agent 1)
│   │   ├── weather_agent.py       # Weather Agent (Agent 2)
│   │   ├── calendar_agent.py      # Calendar Agent (Agent 3)
│   │   ├── social_radar_agent.py  # Social Radar (Agent 4)
│   │   ├── fitness_agent.py       # Fitness Agent (Agent 5)
│   │   ├── wgu_agent.py           # WGU Agent (Agent 6)
│   │   ├── event_scout_agent.py   # Event Scout (Agent 7)
│   │   ├── ghostwriter_agent.py   # Ghostwriter (Agent 8)
│   │   ├── spiritual_agent.py     # Spiritual Agent (Agent 9)
│   │   └── linguist_agent.py      # Linguist Agent (Agent 10)
│   ├── services/
│   │   ├── __init__.py
│   │   ├── oauth_manager.py       # Centralized OAuth token management
│   │   ├── llm_service.py         # LLM API wrapper (DeepSeek)
│   │   ├── weather_service.py     # OpenWeatherMap API client
│   │   ├── calendar_service.py    # Google Calendar API client
│   │   ├── strava_service.py      # Strava API client
│   │   ├── facebook_service.py     # Facebook Graph API client
│   │   ├── news_service.py        # World events/news RSS feed client
│   │   ├── email_service.py       # Email sending service
│   │   └── scraper_service.py     # Web scraping for events
│   ├── models/
│   │   ├── __init__.py
│   │   ├── daily_state.py         # Daily State data model
│   │   └── agent_output.py        # Agent output data models
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── config.py              # Configuration management
│   │   ├── state_manager.py       # Daily State JSON manager
│   │   └── logger.py              # Logging utilities
│   └── main.py                    # Entry point
├── data/
│   ├── daily_state.json           # Daily goals and state
│   ├── config.json                # User configuration
│   ├── tokens.json                # OAuth tokens (encrypted, gitignored)
│   ├── archive/                   # Archived daily state files
│   └── failed_emails/             # Failed email backups
├── templates/
│   ├── email_template.html        # HTML email template
│   └── prompts/                   # LLM prompt templates
├── requirements.txt
├── .env.example                   # Environment variables template
├── README.md
└── scripts/
    ├── setup_cron.sh              # Cron setup script (Linux/Mac)
    ├── setup_task_scheduler.ps1   # Task Scheduler setup (Windows)
    ├── setup_oauth_google.py      # Google Calendar OAuth setup script
    ├── setup_oauth_strava.py     # Strava OAuth setup script
    └── setup_oauth_facebook.py    # Facebook OAuth setup script
```

## Core Components

### 1. Base Agent Architecture

All agents inherit from `BaseAgent` which provides:
- Async execution interface
- LLM service integration
- Error handling and logging
- Standardized output format

### 2. Orchestrator Agent

**Responsibilities:**

- Triggered at 7:00 AM
- Coordinates agent execution in dependency order
- Manages data flow between agents
- Compiles final output (HTML email)
- Manages Daily State JSON file

**Execution Flow (Morning):**

1. Load Daily State (if exists)
2. Execute Weather Agent → get weather data
3. Execute Calendar Agent → get schedule and free blocks
4. Execute Social Radar → get birthday reminders
5. Execute Fitness Agent (with weather data) → get workout plan
6. Execute WGU Agent (with free blocks) → get study plan
7. Execute Event Scout → get event recommendations
8. Execute Spiritual Agent → get current week's Come, Follow Me lesson and related scripture
9. Execute Linguist Agent (with calendar/fitness context) → get 15 Italian vocabulary words
10. Execute News Service → get top 3 Drudge Report stories (for email) and filtered stories (for Ghostwriter)
11. Execute Ghostwriter (with fitness, WGU, calendar, and world events) → generate LinkedIn post
12. Compile all outputs into HTML email (including top 3 news stories)
13. Save goals to Daily State JSON

### 3. Agent-Specific Implementations

#### Weather Agent
- API: OpenWeatherMap
- Output: Current conditions, severity alerts
- Location: Configurable (Lehi or Travel)

#### Calendar Agent
- API: Google Calendar
- Output: Top 3 priorities, conflicts, free blocks
- Uses Google Calendar API v3

#### Social Radar Agent

- **Data Sources**: 
  - Google Calendar (filtered for "Birthday" events)
  - Facebook Graph API (friends' birthdays)
- **Output**: Birthdays within 3-day lookahead
- **Detection**: LLM analyzes event titles/descriptions and Facebook friend data
- **Deduplication**: Combines and deduplicates birthdays from both sources

#### Fitness Agent
- API: Strava API
- Input: Weather data from Weather Agent
- Output: Recovery score (1-10 numeric scale), today's workout plan
- Compares yesterday's performance vs. plan

#### WGU Agent

- Manages Network+ certification goal
- Calculates exam countdown
- Selects study topic for free calendar blocks
- Generates technical quiz question

#### Event Scout Agent

- **Data Sources**: 
  - Meetup (API)
  - Luma (web scraping)
  - Silicon Slopes (web scraping)
  - Facebook Events (Graph API)
- **Filters**: Tech/networking events in Lehi or Online
- **Keywords**: "Rust", "Network+", "Startups"
- **Output**: Top 1-2 relevant events (deduplicated across sources)

#### Ghostwriter Agent

- **Input Sources**:
  - Fitness Agent output (workout data, recovery score)
  - WGU Agent output (study progress, topics)
  - Calendar Agent output (schedule, priorities, activities)
  - World Events Service (current news, tech trends, global events)
- **Output**: 150-word LinkedIn draft
  - Format: Text content + Suggested hashtags + Suggested posting time
- **Style**: Uses metaphors connecting physical activities, learning, calendar context, and world events to software engineering concepts
- **Context-Aware**: Synthesizes multiple inputs for richer, more relevant content
- **Hashtags**: LLM generates 3-5 relevant hashtags
- **Posting Time**: LLM suggests optimal posting time based on engagement patterns

#### Spiritual Agent

- **Purpose**: Provides current week's "Come, Follow Me" lesson (LDS)
- **Output**: 
  - Current week's lesson topic/theme
  - One related scripture verse
- **Data Source**: Scrapes LDS.org or uses Come, Follow Me schedule
- **Weekly Focus**: Determines current week and provides that week's lesson

#### Linguist Agent

- Input: Calendar context, Fitness context
- Output: 15 Italian vocabulary words
  - Format: Italian word + English translation + Part of speech + Example sentence
- Context-aware word selection

#### News Service

- **Purpose**: Provides world events and news from Drudge Report
- **Data Source**: Drudge Report RSS feed
- **Dual Output**:
  1. **For Ghostwriter Agent**: LLM-filtered stories relevant to software engineering, technology, and industry trends
  2. **For Email**: Top 3 biggest/most important stories from Drudge Report
- **RSS Parsing**: Uses `feedparser` to parse Drudge Report RSS feed
- **Story Selection**: 
  - Top 3 stories selected by prominence (headline size, position, or LLM analysis)
  - Includes headline, link, and brief summary for each story

### 4. Data Models

#### Daily State JSON Structure

```json
{
  "date": "2024-01-15",
  "morning_brief_sent": true,
  "goals": {
    "fitness": {
      "workout": "5K easy run",
      "completed": false
    },
    "wgu": {
      "study_topic": "Subnetting",
      "time_block": "10:00-11:00",
      "completed": false
    }
  },
  "completion_history": [
    {
      "date": "2024-01-14",
      "fitness": {"completed": true},
      "wgu": {"completed": false}
    }
  ]
}
```

### 5. Configuration Management

**config.json:**

- User location (Lehi/Travel)
- API keys (stored in .env, referenced in config)
- Calendar IDs
- Exam dates
- Facebook page/group IDs for events (optional)
- Preferences
- LLM model configuration
- Agent-specific timeouts and retry counts
- Email structure preferences
- Agent enable/disable flags

**.env:**

- DEEPSEEK_API_KEY
- WEATHER_API_KEY
- GOOGLE_CALENDAR_CLIENT_ID (OAuth2)
- GOOGLE_CALENDAR_CLIENT_SECRET (OAuth2)
- STRAVA_CLIENT_ID (OAuth2)
- STRAVA_CLIENT_SECRET (OAuth2)
- FACEBOOK_APP_ID (OAuth2)
- FACEBOOK_APP_SECRET (OAuth2)
- OAUTH_ENCRYPTION_KEY (Key for encrypting tokens.json)
- EMAIL_SMTP_HOST
- EMAIL_SMTP_PORT
- EMAIL_USERNAME
- EMAIL_PASSWORD

**OAuth2 Setup Notes:**

- **Initial Setup**: Run OAuth setup scripts once for each service:
  - `python scripts/setup_oauth_google.py` (Google Calendar)
  - `python scripts/setup_oauth_strava.py` (Strava)
  - `python scripts/setup_oauth_facebook.py` (Facebook - optional)
- **Token Storage**: All tokens stored in encrypted `data/tokens.json` (not in .env)
- **Auto-Refresh**: OAuthManager automatically refreshes tokens before expiration
- **No Manual Management**: Services request tokens from OAuthManager, which handles all OAuth logic
- **Facebook Requirements**: Requires Facebook App with appropriate permissions (subject to Facebook review)

### 6. Service Layer

All external API interactions abstracted into service classes:

- `OAuthManager`: Centralized OAuth token management for all services
  - Handles token storage, refresh, and expiration
  - Provides unified interface for Google Calendar, Strava, and Facebook
  - Automatic token refresh before expiration
  - Secure token storage in encrypted JSON file
- `LLMService`: DeepSeek API wrapper with async support (same model for all agents, configurable in config.json)
- `WeatherService`: OpenWeatherMap client with retry logic
- `CalendarService`: Google Calendar API client (uses OAuthManager for tokens)
- `StravaService`: Strava API client (uses OAuthManager for tokens)
- `FacebookService`: Facebook Graph API client (uses OAuthManager for tokens)
  - Fetches friends' birthdays for Social Radar Agent
  - Fetches events from pages/groups for Event Scout Agent
- `NewsService`: World events and news RSS feed client
  - Fetches current news from Drudge Report RSS feed
  - Parses RSS feed using `feedparser` library
  - **Dual Output**:
    - Top 3 biggest stories for email (headline, link, summary)
    - LLM-filtered stories relevant to software engineering/technology for Ghostwriter Agent
  - Story selection based on prominence (headline size, position, or LLM analysis)
- `EmailService`: SMTP email sender (mobile-first HTML templates)
- `ScraperService`: Web scraping utilities (BeautifulSoup for LDS.org, hybrid API/scraping for events)

### 7. OAuth Management System

**Centralized OAuth Manager (`oauth_manager.py`):**

The OAuth Manager provides a unified interface for managing OAuth tokens across all services:

**Features:**

- **Token Storage**: Encrypted JSON file (`data/tokens.json`) stores all OAuth tokens
- **Automatic Refresh**: Proactively refreshes tokens before expiration (checks expiry time)
- **Service Abstraction**: Unified interface for Google Calendar, Strava, and Facebook
- **Error Handling**: Handles expired tokens, revoked access, and network errors
- **Thread-Safe**: Safe for concurrent access from multiple agents

**Token Storage Structure:**

```json
{
  "google_calendar": {
    "access_token": "encrypted_token",
    "refresh_token": "encrypted_token",
    "expires_at": 1234567890,
    "token_type": "Bearer",
    "scope": "https://www.googleapis.com/auth/calendar.readonly"
  },
  "strava": {
    "access_token": "encrypted_token",
    "refresh_token": "encrypted_token",
    "expires_at": 1234567890,
    "token_type": "Bearer",
    "scope": "activity:read_all"
  },
  "facebook": {
    "access_token": "encrypted_token",
    "expires_at": 1234567890,
    "token_type": "Bearer",
    "scope": "user_birthday,friends_birthday,pages_read_engagement,groups_access_member_info"
  }
}
```

**OAuth Manager Methods:**

- `get_access_token(service_name)`: Returns valid access token (refreshes if needed)
- `refresh_token(service_name)`: Manually refresh a token
- `store_tokens(service_name, tokens)`: Store new tokens after OAuth flow
- `is_token_valid(service_name)`: Check if token is still valid
- `revoke_token(service_name)`: Revoke and clear tokens

**Setup Scripts:**

- `setup_oauth_google.py`: Interactive script for Google Calendar OAuth
  - Opens browser for user authorization
  - Captures callback and stores tokens
  - One-time setup process
- `setup_oauth_strava.py`: Interactive script for Strava OAuth
  - Opens browser for user authorization
  - Captures callback and stores tokens
  - One-time setup process
- `setup_oauth_facebook.py`: Interactive script for Facebook OAuth
  - Opens browser for user authorization
  - Requests permissions:
    - `user_birthday` and `friends_birthday` (for Social Radar)
    - `pages_read_engagement` and `groups_access_member_info` (for Event Scout)
  - Captures callback and stores tokens
  - One-time setup process
  - Note: Some permissions may require Facebook App review

**Security:**

- Tokens encrypted at rest using `cryptography` library
- Encryption key stored in `.env` (separate from tokens)
- `tokens.json` in `.gitignore`
- Tokens never logged or exposed in error messages

**Integration:**

- `CalendarService` and `StravaService` use `OAuthManager.get_access_token()`
- Services don't handle OAuth directly - all managed centrally
- Automatic retry on 401 errors (token refresh and retry)

### 8. Scheduling

**Cron Jobs:**

- `0 7 * * *` → Morning Brief (7:00 AM)

**Windows Task Scheduler:**

- Equivalent PowerShell script for Windows users

## Implementation Phases

### Phase 1: Foundation

1. Project structure setup
2. Base Agent class implementation
3. LLM Service integration
4. Configuration management
5. Daily State JSON manager
6. OAuth Manager implementation (token storage, refresh logic)
7. OAuth setup scripts (Google Calendar and Strava)

### Phase 2: Core Agents

1. Orchestrator Agent
2. Weather Agent
3. Calendar Agent
4. Social Radar Agent

### Phase 3: Specialized Agents

1. Fitness Agent
2. WGU Agent
3. Event Scout Agent
4. Spiritual Agent
5. Linguist Agent

### Phase 4: Output & Integration

1. Ghostwriter Agent
2. Email service and HTML template

### Phase 5: Scheduling & Deployment

1. Cron job setup scripts
2. Error handling and retry logic
3. Logging and monitoring
4. Documentation

## Key Design Decisions

1. **Async/Await Pattern**: All agents use async execution for I/O operations
2. **Dependency Injection**: Services injected into agents for testability
3. **State Management**: JSON file for simplicity, easily upgradeable to database
4. **Modular Design**: Each agent is independent and testable
5. **Error Resilience**: Agents fail gracefully, Orchestrator continues with available data
6. **Configuration-Driven**: Location, preferences, and API keys in config files

## Dependencies

- `aiohttp`: Async HTTP client
- `deepseek` or `requests`/`aiohttp`: DeepSeek API client
- `google-api-python-client`: Google Calendar API
- `facebook-sdk` or `requests`: Facebook Graph API client
- `python-dotenv`: Environment variable management
- `jinja2`: HTML email templating
- `beautifulsoup4`: Web scraping
- `pytz`: Timezone handling
- `feedparser`: RSS feed parsing (optional, for world events)
- `cryptography`: Token encryption for OAuth tokens
- `requests-oauthlib`: OAuth2 flow handling (for setup scripts)
- `apscheduler`: Optional scheduling library (if not using cron)

## Testing Strategy

- Minimal testing, focus on functionality
- Manual testing with real API calls during development
- Error testing handled manually as needed

## Security Considerations

- API keys stored in .env (gitignored)
- OAuth tokens encrypted at rest in `data/tokens.json` (gitignored)
- Encryption key stored separately in .env
- Sensitive data not logged
- Input validation on all API responses
- OAuth tokens never exposed in error messages or logs

## Detailed Specifications

### Location Detection

- **Method**: Auto-detect from calendar events (location field)
- **Fallback**: Default to Lehi if no travel detected
- **Implementation**: Calendar Agent analyzes event locations to determine if user is traveling

### Authentication Methods

- **Google Calendar**: OAuth2 flow (one-time setup, refresh token stored)
- **Strava**: OAuth2 flow (user authorization, refresh token management)
- **Facebook**: OAuth2 flow (user authorization, long-lived tokens)
  - Requires Facebook App with multiple permissions:
    - `user_birthday` and `friends_birthday` (for Social Radar Agent)
    - `pages_read_engagement` and `groups_access_member_info` (for Event Scout Agent)
  - Some permissions may require Facebook App review
  - Tokens can be extended to 60-day long-lived tokens
- **Credentials Storage**: OAuth tokens stored securely in config with refresh logic

### Agent Failure Handling

- **Strategy**: Include partial/error messages in final output
- **Behavior**: Orchestrator continues execution even if individual agents fail
- **Error Messages**: Failed agents report error status, Orchestrator includes in email

### Calendar Agent Specifications

- **Priority Selection**: LLM analyzes all events and selects top 3 priorities
- **Free Block Detection**: LLM analyzes schedule and suggests optimal blocks (configurable minimum 1 hour)
- **Lookback Period**: Next 7 days for comprehensive context
- **Conflict Detection**: LLM identifies overlapping meetings and travel constraints

### Social Radar Agent

- **Birthday Detection**: LLM analyzes event titles and descriptions to identify birthdays
- **Lookahead**: 3-day window for birthday reminders
- **Output**: Isolated list of upcoming birthdays with gift/message suggestions

### Fitness Agent Specifications

- **Recovery Score**: LLM analyzes Strava data (last 7 days) and calculates recovery score on 1-10 numeric scale
- **Score Scale**: 1-10 numeric scale (1 = needs rest, 10 = fully recovered)
- **Data Scope**: Analyzes last 7 days of activities for trend analysis
- **Weather Integration**: Adjusts workout recommendations based on weather severity
- **Comparison**: Compares yesterday's actual performance (distance, heart rate) vs. planned workout

### WGU Agent Specifications

- **Exam Date**: Auto-detect from calendar event titled "Network+ Exam" or WGU portal
- **Study Topic Selection**: LLM selects based on exam date proximity and difficulty
- **Free Block Assignment**: Assigns selected topic to optimal free calendar block
- **Quiz Generation**: Creates one technical "Concept Quiz" question per day

### Event Scout Agent

- **Data Sources**: 
  - **Meetup**: Official API (most reliable)
  - **Luma**: Web scraping (BeautifulSoup)
  - **Silicon Slopes**: Web scraping (BeautifulSoup)
  - **Facebook Events**: Graph API (`/pages/{page-id}/events` or `/groups/{group-id}/events`)
- **Scraping Method**: Hybrid approach (API where available, web scraping otherwise)
- **Relevance Filtering**: LLM analyzes event descriptions for relevance across all sources
- **Keywords**: Pre-filter for "Rust", "Network+", "Startups" then LLM analysis
- **Location Filter**: Lehi or Online events only
- **Deduplication**: Combines events from all sources and deduplicates by title/date/location
- **Output**: Top 1-2 most relevant events for the week
- **Facebook Integration**:
  - Fetches events from configured Facebook pages/groups
  - Can search public events by location (Lehi)
  - Requires `pages_read_engagement` or `groups_access_member_info` permissions
  - Falls back to other sources if Facebook unavailable

### Ghostwriter Agent

- **Input Sources** (multi-context synthesis):
  - **Fitness Agent**: Workout data, recovery score, physical activities
  - **WGU Agent**: Study progress, topics learned, certification journey
  - **Calendar Agent**: Schedule highlights, priorities, daily activities, meeting themes
  - **World Events Service**: Current tech news, industry trends, relevant global events
- **Output**: 150-word LinkedIn draft (draft only, not auto-posted)
- **Format**: Text content + Suggested hashtags + Suggested posting time
- **Style**: 
  - Uses metaphors connecting physical activities, learning experiences, calendar context, and world events to software engineering concepts
  - Synthesizes multiple inputs for richer, more relevant content
  - Can draw parallels between daily life and tech industry trends
- **Hashtags**: LLM generates 3-5 relevant hashtags based on content
- **Posting Time**: LLM suggests optimal posting time based on engagement patterns (configurable)
- **Delivery**: Included in email, user posts manually

### Spiritual Agent

- **Purpose**: Provides current week's "Come, Follow Me" lesson (LDS)
- **Data Source**: Scrapes LDS.org or uses Come, Follow Me schedule to determine current week
- **Output**: 
  - Current week's lesson topic/theme (e.g., "Matthew 5-7: The Sermon on the Mount")
  - One related scripture verse that ties to the lesson
- **Weekly Calculation**: Determines which week of the year and matches to Come, Follow Me schedule
- **Scripture Selection**: LLM or rule-based selection of a relevant scripture verse for the lesson

### Linguist Agent

- **Context Depth**: Full agent outputs (Calendar + Fitness) passed to LLM
- **Output**: 15 Italian vocabulary words
- **Format**: Italian word + English translation + Part of speech + Example sentence
- **Example**: "correre (to run) [verb] - Example: 'Mi piace correre al mattino.' (I like to run in the morning.)"
- **Selection**: Context-aware word selection based on daily activities

### Weather Agent Specifications

- **Severity Detection**: LLM analyzes conditions and flags severity (Snow, Marine, Heat alerts)
- **API**: OpenWeatherMap
- **Location**: Auto-detected from calendar or default Lehi
- **Output**: Current conditions (temp, sky) + severity flags

### Email Specifications

- **Email Recipient**: Uses email from Google Calendar account
- **Email Format**: Mobile-first responsive HTML design
- **Organization**: Category grouping (Health/Fitness, Learning, Spiritual, News, etc.)
- **No Summary**: Jump straight into sections

### Data Management

- **Retention**: Keep last 7 days of Daily State history
- **Storage**: JSON files in `data/` directory
- **Historical Tracking**: Yes, track completion history for analytics
- **Archiving**: Move files older than 7 days to `data/archive/` folder
- **Archive Format**: `daily_state_YYYY-MM-DD.json` in archive folder

### Timezone Handling

- **Method**: Auto-detect from calendar location
- **Fallback**: System local timezone
- **Storage**: All times stored with timezone awareness

### Scheduling Behavior

- **Morning Brief**: Always runs when triggered (not time-restricted)
- **Cron Job**: `0 7 * * *` → Morning Brief
- **Flexibility**: System runs regardless of exact trigger time

### API Rate Limiting & Caching

- **Rate Limiting**: Basic retry with exponential backoff
- **Caching Strategy**: No caching (always fresh data)
- **Retry Logic**: Exponential backoff for failed API calls

### Error Handling & Notifications

- **Logging Level**: Minimal (errors only)
- **Error Notifications**: Email user on critical failures
- **Partial Outputs**: Failed agents report errors, included in final email

## Implementation Specifications

### Email Structure

- **Organization**: Category grouping (Health/Fitness, Learning, Spiritual, News, etc.)
- **No Summary**: Jump straight into sections, no executive summary
- **Categories**:
  - **Health & Fitness**: Weather, Fitness Agent output
  - **Learning**: WGU Agent, Linguist Agent (Italian words)
  - **Spiritual**: Spiritual Agent (Come, Follow Me)
  - **Schedule**: Calendar Agent, Social Radar Agent
  - **Opportunities**: Event Scout Agent
  - **News**: Top 3 Drudge Report stories
  - **Content**: Ghostwriter Agent (LinkedIn draft)

### Error Handling & Recovery

- **Email Send Failures**: Retry with exponential backoff (3 attempts max)
- **Agent Failures**: Continue with partial data and note the error in email
- **Critical Agent Failures**: Continue execution, include error message in relevant section
- **Error Display**: Failed agents show error status in their email section

### LLM Configuration

- **Model**: DeepSeek (same model for all agents, configurable in config.json)
- **API Key**: DEEPSEEK_API_KEY in .env
- **Prompt Strategy**: Hybrid approach (pre-written templates with dynamic enhancement)
- **Prompt Templates**: Stored in `templates/prompts/` directory
- **Dynamic Enhancement**: Context from other agents injected into templates

### Configuration Management

- **Philosophy**: Most things configurable (agent behavior, LLM models, timeouts, retry counts)
- **Config File**: `config.json` contains:
  - LLM model selection and parameters
  - Agent-specific timeouts and retry counts
  - Email structure preferences
  - Agent enable/disable flags
  - Customizable thresholds and limits

### Italian Vocabulary Format

- **Format**: Italian word + English translation + Part of speech + Example sentence
- **Example**: "correre (to run) [verb] - Example: 'Mi piace correre al mattino.' (I like to run in the morning.)"
- **Output**: 15 words per day in this format

### Data Management & History

- **Historical Tracking**: Yes, track completion history for analytics
- **Daily State Structure**: Includes `completion_history` array with past dates
- **Data Retention**: Keep last 7 days active, archive older files
- **Archiving**: Move files older than 7 days to `data/archive/` folder
- **Archive Format**: `daily_state_YYYY-MM-DD.json` in archive folder

### Testing Strategy

- **Approach**: Minimal testing, focus on functionality
- **Testing**: Manual testing with real API calls during development
- **No Dry Run Mode**: Not implemented
- **Error Testing**: Test error handling manually as needed

### Email Retry Logic

- **Retry Strategy**: Exponential backoff
- **Max Retries**: 3 attempts
- **Backoff Pattern**: 1 minute, 2 minutes, 4 minutes
- **Failure Handling**: After 3 failures, log error and save email to `data/failed_emails/` folder

### Fitness Agent Recovery Score

- **Scale**: 1-10 numeric scale
- **Interpretation**: 1 = needs rest, 10 = fully recovered
- **Calculation**: LLM analyzes Strava data (last 7 days) and calculates score

### Ghostwriter LinkedIn Draft Format

- **Content**: 150-word LinkedIn draft text
- **Hashtags**: LLM generates 3-5 relevant hashtags based on content
- **Posting Time**: LLM suggests optimal posting time based on engagement patterns (configurable)
- **Delivery**: Included in email, user posts manually

## Additional Implementation Notes

- **LLM Usage**: Heavy reliance on LLM for intelligent analysis (priority selection, topic selection, relevance filtering)
- **Service Abstraction**: All external APIs wrapped in service classes for easy testing and swapping
- **Modularity**: Each agent is completely independent and can be developed/tested separately

