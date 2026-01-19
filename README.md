# Project Athena: AI Agent Architecture

Athena is a sophisticated personal assistant system composed of specialized AI agents orchestrated to provide a daily morning briefing. The system runs locally or on a server, aggregating data from weather, calendar, fitness, learning, spiritual, and news sources to generate a comprehensive HTML email and a drafted LinkedIn post.

## System Overview

- **Core Function**: Aggregates personal and world data to prepare the user for the day.
- **Trigger**: Runs automatically at 7:00 AM via Cron or Windows Task Scheduler.
- **Architecture**: Hub-and-spoke model with a central Orchestrator managing dependency-based execution of 8 specialized agents.
- **Deployment**: Automatic deployment via GitHub Actions using SSH.

## Architecture Diagram

```mermaid
flowchart TB
    subgraph Trigger
        Cron[Cron / Task Scheduler] -->|7 AM| Orchestrator
    end

    subgraph Core System
        Orchestrator[Orchestrator Agent]
        DailyState[(Daily State JSON)]
        Email[HTML Email Output]
    end

    subgraph Independent Agents
        Weather[Weather Agent]
        Calendar[Calendar Agent]
        Spiritual[Spiritual Agent]
        Events[Event Scout Agent]
    end

    subgraph Dependent Agents
        Fitness[Fitness Agent]
        WGU[WGU Agent]
        Linguist[Linguist Agent]
        Ghostwriter[Ghostwriter Agent]
    end

    subgraph Services
        NewsService[News Service]
        OAuth[OAuth Manager]
    end

    %% Flow
    Orchestrator --> Weather
    Orchestrator --> Calendar
    Orchestrator --> Spiritual
    Orchestrator --> Events
    
    %% Data Dependencies
    Weather -->|Weather Data| Fitness
    Calendar -->|Free Blocks| WGU
    Calendar -->|Schedule & Context| Linguist
    Calendar -->|Priorities & Schedule| Ghostwriter
    Fitness -->|Workout Context| Linguist
    Fitness -->|Recovery & Plan| Ghostwriter
    WGU -->|Study Progress| Ghostwriter
    
    %% News Flow
    Orchestrator --> NewsService
    NewsService -->|Filter: Tech Stories| Ghostwriter
    NewsService -->|Filter: Top 3 Stories| Email

    %% Persistence
    Fitness -.->|Save Goals| DailyState
    WGU -.->|Save Goals| DailyState
    Orchestrator -.->|Load/Save| DailyState

    %% Output
    Orchestrator -->|Compiles| Email
    
    style Orchestrator fill:#ff6b6b,color:#fff
    style DailyState fill:#4ecdc4,color:#000
    style Email fill:#95e1d3,color:#000
    style OAuth fill:#f9d5e5,color:#000
```

## Deployment Workflow

The project is configured for continuous deployment using GitHub Actions.

### automatic-deployment
Every push to the `main` branch triggers the **Deploy to Server** workflow (`.github/workflows/deploy.yml`).

1.  **Trigger**: Push to `main`.
2.  **Action**: Uses `appleboy/ssh-action` to connect to the server.
3.  **Steps**:
    *   SSH into the server.
    *   Navigate to the project directory (`$PROJECT_PATH`).
    *   `git pull origin main` to fetch the latest code.
    *   `pip install -r requirements.txt` to update dependencies.

### Secrets Configuration
To enable the deployment, the following secrets must be set in the GitHub Repository:

| Secret Name | Description |
| :--- | :--- |
| `SERVER_HOST` | Server IP address or hostname. |
| `SERVER_USERNAME` | SSH username. |
| `SERVER_SSH_KEY` | Private SSH key for authentication. |
| `PROJECT_PATH` | Absolute path to the project directory on the server. |

---

## Core Components & Agents

### 1. Orchestrator Agent
The central coordinator that manages the execution flow.
- **Phased Execution**: Runs independent agents first, then resolves dependencies.
- **Error Handling**: Continues execution even if individual agents fail (partial success).
- **State Management**: Persists daily goals and completion status to `data/daily_state.json`.

### 2. Weather Agent
- **Source**: OpenWeatherMap API.
- **Output**: Current conditions, forecast, and severe weather alerts.
- **Role**: Provides context for the Fitness Agent to adjust workout plans.

### 3. Calendar Agent
- **Source**: Google Calendar API (via OAuth).
- **Features**:
    - **Priority Analysis**: Uses LLM to identify the "Top 3 Priorities" for the day, including the day of the week.
    - **Free Block Detection**: Finds optimal gaps for study (WGU).
    - **Conflict Detection**: Flags overlapping events.
    - **Travel Detection**: Analyzes event locations to determine if the user is away from home.

### 4. Spiritual Agent
- **Source**: LDS.org (scraped) and `ComeFollowMe.json`.
- **Schedule**: Runs Monday-Friday.
- **Weekend Mode**: Returns a simple "Enjoy your Sabbath!" message on Sat/Sun.
- **Features**:
    - **Daily Scripture**: Chunks the weekly lesson into daily readings.
    - **Topic Extraction**: Uses LLM to determine the core spiritual topic of the day's reading.
    - **Conference Talks**: Scrapes and suggests relevant General Conference talks based on the extracted topic.

### 5. Event Scout Agent
- **Sources**: Meetup, Luma, Silicon Slopes, Utah Geek Events.
- **Features**:
    - **Relevance Scoring**: Uses LLM to score events (0-10) based on relevance (Keywords: Rust, Network+, Startups).
    - **Interest Scoring**: Uses LLM to score events (0-10) based on novelty and networking potential.
    - **Combined Score**: Weighted 60% Relevance / 40% Interest.
    - **Locations**: Filters for Utah area (Lehi, SLC, Provo, etc.) AND Online events.
    - **Output**: Top 5 relevant events.

### 6. Fitness Agent
- **Source**: Strava API (via OAuth).
- **Features**:
    - **Recovery Score**: Calculates a 1-10 recovery score based on the last 7 days of activity.
    - **Plan Adaptation**: Adjusts daily workout recommendations based on weather and recovery status.

### 7. WGU Agent
- **Purpose**: Manages study goals for Network+ certification.
- **Features**:
    - **Countdown**: Tracks days remaining until exam.
    - **Study Planning**: Assigns study topics to free calendar blocks.
    - **Quiz Generation**: Generates a daily technical concept quiz.

### 8. Linguist Agent
- **Purpose**: Italian vocabulary retention.
- **Features**:
    - **Context-Aware**: Generates 15 vocabulary words based on the day's Calendar and Fitness activities.
    - **Format**: Word + Translation + Part of Speech + Example Sentence.

### 9. Ghostwriter Agent
- **Purpose**: Personal brand building on LinkedIn.
- **Inputs**: Synthesizes data from Fitness, WGU, Calendar, and News.
- **Output**: A drafted 150-word LinkedIn post that metaphorically connects daily activities to software engineering principles.
- **Metadata**: Suggests relevant hashtags and optimal posting times.

### 10. News Service
- **Source**: Drudge Report RSS (with fallbacks).
- **Dual Output**:
    1.  **Email**: Top 3 "biggest" stories based on prominence/headlines.
    2.  **Ghostwriter**: LLM-filtered list of stories specifically relevant to Tech, AI, and Startups.

---

## Project Structure

```
athena/
├── src/
│   ├── agents/            # Individual agent implementations
│   │   ├── orchestrator.py
│   │   ├── weather_agent.py
│   │   ├── calendar_agent.py
│   │   ├── ...
│   ├── services/          # External API wrappers
│   │   ├── oauth_manager.py
│   │   ├── llm_service.py
│   │   ├── news_service.py
│   │   ├── scraper_service.py
│   │   ├── email_service.py
│   │   └── ...
│   ├── models/            # Data classes (AgentOutput, DailyState)
│   ├── utils/
│   │   ├── config.py      # Env and JSON config loader
│   │   ├── state_manager.py
│   │   └── templates.py   # Prompts and HTML templates
│   └── main.py            # Entry point
├── data/                  # Local state (gitignored)
│   ├── config.json        # User preferences
│   ├── daily_state.json   # Current state
│   ├── tokens.json        # Encrypted OAuth tokens
│   └── archive/           # Historical states
├── scripts/               # Setup and utility scripts
├── .env                   # API Keys and Secrets
└── requirements.txt
```

## Setup & Configuration

### Prerequisites
- Python 3.11+
- Git

### Installation
1.  Clone the repository:
    ```bash
    git clone <repo-url>
    cd PersonalAssistant
    ```
2.  Install dependencies:
    ```bash
    pip install -r athena/requirements.txt
    ```
3.  Configure Environment:
    - Copy `.env.example` to `.env` and fill in API keys (DeepSeek, OpenWeatherMap, etc.).
4.  Setup OAuth:
    - Run `python athena/scripts/setup_oauth_google.py`
    - Run `python athena/scripts/setup_oauth_strava.py`

### Configuration (`data/config.json`)
Manage agent behavior without changing code:
- Enable/Disable specific agents.
- Set location and timezone.
- Configure keywords for Event Scout.
- Adjust email recipients.

---

## Security

- **Token Encryption**: OAuth tokens in `data/tokens.json` are encrypted at rest using `cryptography`.
- **Secret Management**: API keys are loaded from `.env` and never committed.
- **Ignored Files**: `data/` directory (except structure) is `.gitignore`d to prevent accidental leakage of personal data.
