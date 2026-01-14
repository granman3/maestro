"""Template constants for Project Athena."""

EMAIL_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Morning Brief</title>
    <style>
        /* Reset and base styles */
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
            line-height: 1.6;
            color: #1a1a2e;
            background-color: #f5f5f7;
            padding: 20px;
        }
        
        .container {
            max-width: 600px;
            margin: 0 auto;
            background: #ffffff;
            border-radius: 16px;
            overflow: hidden;
            box-shadow: 0 4px 20px rgba(0,0,0,0.1);
        }
        
        /* Header */
        .header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px 24px;
            text-align: center;
        }
        
        .header h1 {
            font-size: 28px;
            font-weight: 700;
            margin-bottom: 8px;
        }
        
        .header .date {
            font-size: 14px;
            opacity: 0.9;
        }
        
        /* Section styles */
        .section {
            padding: 24px;
            border-bottom: 1px solid #eef0f4;
        }
        
        .section:last-child {
            border-bottom: none;
        }
        
        .section-title {
            font-size: 12px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 1.5px;
            color: #667eea;
            margin-bottom: 12px;
        }
        
        .section-content {
            font-size: 15px;
            color: #333;
        }
        
        /* Cards */
        .card {
            background: #f8f9fc;
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 12px;
        }
        
        .card:last-child {
            margin-bottom: 0;
        }
        
        .card-title {
            font-weight: 600;
            margin-bottom: 6px;
        }
        
        /* Weather */
        .weather-main {
            display: flex;
            align-items: center;
            gap: 12px;
        }
        
        .weather-temp {
            font-size: 48px;
            font-weight: 300;
        }
        
        .weather-details {
            font-size: 14px;
            color: #666;
        }
        
        .alert {
            background: #fff3cd;
            border-left: 4px solid #ffc107;
            padding: 12px;
            margin-top: 12px;
            border-radius: 0 8px 8px 0;
        }
        
        /* Stats */
        .stat-row {
            display: flex;
            justify-content: space-between;
            padding: 8px 0;
            border-bottom: 1px solid #eee;
        }
        
        .stat-row:last-child {
            border-bottom: none;
        }
        
        .stat-label {
            color: #666;
        }
        
        .stat-value {
            font-weight: 600;
        }
        
        /* Recovery score */
        .recovery-score {
            display: inline-flex;
            align-items: center;
            gap: 8px;
        }
        
        .score-badge {
            display: inline-block;
            width: 36px;
            height: 36px;
            line-height: 36px;
            text-align: center;
            border-radius: 50%;
            font-weight: 700;
            color: white;
        }
        
        .score-low { background: #ef4444; }
        .score-med { background: #f59e0b; }
        .score-high { background: #10b981; }
        
        /* Quiz */
        .quiz {
            background: #eef0ff;
            border-radius: 12px;
            padding: 16px;
        }
        
        .quiz-question {
            font-weight: 600;
            margin-bottom: 12px;
        }
        
        .quiz-choice {
            padding: 8px 12px;
            margin: 4px 0;
            background: white;
            border-radius: 8px;
        }
        
        /* News */
        .news-item {
            padding: 12px 0;
            border-bottom: 1px solid #eee;
        }
        
        .news-item:last-child {
            border-bottom: none;
        }
        
        .news-item a {
            color: #667eea;
            text-decoration: none;
            font-weight: 500;
        }
        
        .news-item a:hover {
            text-decoration: underline;
        }
        
        /* LinkedIn */
        .linkedin-draft {
            background: #f3f6f8;
            border-radius: 12px;
            padding: 20px;
            font-style: italic;
            color: #333;
        }
        
        .hashtags {
            margin-top: 12px;
            color: #667eea;
            font-style: normal;
            font-size: 13px;
        }
        
        .topic-suggestions {
            margin-top: 20px;
            padding-top: 20px;
            border-top: 2px solid #eef0f4;
        }
        
        .topic-suggestions-title {
            font-size: 13px;
            font-weight: 600;
            color: #667eea;
            text-transform: uppercase;
            letter-spacing: 1px;
            margin-bottom: 12px;
        }
        
        .topic-list {
            list-style: none;
            padding: 0;
            margin: 0;
        }
        
        .topic-item {
            padding: 10px 0;
            border-bottom: 1px solid #f0f0f0;
            font-size: 14px;
            line-height: 1.6;
            color: #444;
        }
        
        .topic-item:last-child {
            border-bottom: none;
        }
        
        .topic-bullet {
            color: #667eea;
            margin-right: 8px;
        }
        
        /* Vocabulary */
        .vocab-word {
            padding: 12px 0;
            border-bottom: 1px solid #eee;
        }
        
        .vocab-word:last-child {
            border-bottom: none;
        }
        
        .italian {
            font-weight: 700;
            font-size: 16px;
        }
        
        .english {
            color: #666;
            font-size: 14px;
        }
        
        .pos {
            display: inline-block;
            background: #e0e5f0;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 11px;
            text-transform: uppercase;
        }
        
        .example {
            margin-top: 6px;
            font-size: 13px;
            color: #666;
            font-style: italic;
        }
        
        /* Footer */
        .footer {
            text-align: center;
            padding: 20px 24px;
            background: #f8f9fc;
            font-size: 12px;
            color: #888;
        }
        
        /* Mobile optimizations */
        @media (max-width: 480px) {
            body {
                padding: 10px;
            }
            
            .header {
                padding: 24px 16px;
            }
            
            .header h1 {
                font-size: 24px;
            }
            
            .section {
                padding: 20px 16px;
            }
            
            .weather-temp {
                font-size: 36px;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <div class="header">
            <h1>☀️ Morning Brief</h1>
            <div class="date">{{ generated_at }}</div>
        </div>
        
        <!-- Schedule Section -->
        {% if calendar %}
        {% if calendar.status == 'error' %}
        <div class="section">
            <div class="section-title">📅 Schedule</div>
            <div class="alert" style="background: #fee2e2; border-left-color: #ef4444; margin-top: 0;">
                <strong>Error:</strong> Failed to load calendar data.<br>
                <span style="font-size: 12px;">{{ calendar.error }}</span>
            </div>
        </div>
        {% elif calendar.data %}
        <div class="section">
            <div class="section-title">📅 Schedule</div>
            <div class="section-content">
                <p>{{ calendar.data.summary }}</p>
                
                {% if calendar.data.travel_location %}
                <div class="alert" style="margin-top: 12px;">
                    ✈️ Travel Location: <strong>{{ calendar.data.travel_location }}</strong>
                </div>
                {% endif %}
                
                {% if calendar.data.conflicts %}
                <div class="alert" style="margin-top: 12px; background: #fee2e2; border-left-color: #ef4444;">
                    ⚠️ <strong>{{ calendar.data.conflicts|length }} Scheduling Conflict(s) Detected!</strong>
                    {% for conflict in calendar.data.conflicts %}
                    <div style="margin-top: 8px; font-size: 13px;">
                        • {{ conflict.event1.summary }} conflicts with {{ conflict.event2.summary }}
                    </div>
                    {% endfor %}
                </div>
                {% endif %}
                
                {% if calendar.data.today_events %}
                <div class="card" style="margin-top: 12px;">
                    <div class="card-title">Today's Events</div>
                    {% for event in calendar.data.today_events %}
                    <div class="stat-row">
                        <span class="stat-label">
                            {% if event.start %}
                                {{ event.start.split('T')[1][:5] if 'T' in event.start else event.start[:5] }}
                            {% endif %}
                            {{ event.summary }}
                        </span>
                        <span class="stat-value">
                            {% if event.location %}
                                📍 {{ event.location }}
                            {% endif %}
                        </span>
                    </div>
                    {% endfor %}
                </div>
                {% endif %}
                
                {% if calendar.data.free_blocks %}
                <div class="card" style="margin-top: 12px;">
                    <div class="card-title">Free Time Blocks</div>
                    {% for block in calendar.data.free_blocks %}
                    <div class="stat-row">
                        <span class="stat-label">
                            {% if block.start_time %}
                                {{ block.start_time }}
                            {% elif block.start %}
                                {{ block.start.split('T')[1][:5] if 'T' in block.start else block.start[:5] }}
                            {% endif %}
                            -
                            {% if block.end_time %}
                                {{ block.end_time }}
                            {% elif block.end %}
                                {{ block.end.split('T')[1][:5] if 'T' in block.end else block.end[:5] }}
                            {% endif %}
                        </span>
                        <span class="stat-value">
                            {% if block.duration_minutes %}
                                {{ (block.duration_minutes // 60) }}h {{ (block.duration_minutes % 60) }}m
                            {% endif %}
                        </span>
                    </div>
                    {% endfor %}
                </div>
                {% endif %}
                
                {% if calendar.data.priorities %}
                <div class="card" style="margin-top: 12px;">
                    <div class="card-title">Top Priorities</div>
                    {% for priority in calendar.data.priorities[:3] %}
                    <div style="padding: 8px 0; border-bottom: 1px solid #eee;">
                        <div style="font-weight: 600; margin-bottom: 4px;">
                            {{ priority.event }}{% if priority.date %} ({{ priority.date }}){% endif %}
                        </div>
                        <div style="font-size: 13px; color: #666;">
                            <span style="display: inline-block; background: {% if priority.urgency == 'high' %}#fee2e2{% elif priority.urgency == 'medium' %}#fef3c7{% else %}#d1fae5{% endif %}; padding: 2px 8px; border-radius: 4px; font-size: 11px; text-transform: uppercase; margin-right: 8px;">
                                {{ priority.urgency }}
                            </span>
                            {{ priority.reason }}
                        </div>
                        {% if priority.preparation_needed %}
                        <div style="font-size: 12px; color: #888; margin-top: 4px; font-style: italic;">
                            Prep: {{ priority.preparation_needed }}
                        </div>
                        {% endif %}
                    </div>
                    {% endfor %}
                </div>
                {% endif %}
            </div>
        </div>
        {% endif %}
        {% endif %}
        
        <!-- Weather Section -->
        {% if weather %}
        {% if weather.status == 'error' %}
        <div class="section">
            <div class="section-title">🌤️ Weather</div>
            <div class="alert" style="background: #fee2e2; border-left-color: #ef4444; margin-top: 0;">
                <strong>Error:</strong> Failed to load weather data.<br>
                <span style="font-size: 12px;">{{ weather.error }}</span>
            </div>
        </div>
        {% elif weather.data %}
        <div class="section">
            <div class="section-title">🌤️ Weather</div>
            <div class="section-content">
                {% set conditions = weather.data.conditions %}
                <div class="weather-main">
                    <div class="weather-temp">{{ conditions.temperature_f|int }}°</div>
                    <div class="weather-details">
                        <div><strong>{{ conditions.description }}</strong></div>
                        <div>Feels like {{ conditions.feels_like_f|int }}°</div>
                        {% if conditions.precipitation_chance is defined %}
                        <div>Precipitation: {{ conditions.precipitation_chance }}%</div>
                        {% endif %}
                        <div>{{ conditions.location }}</div>
                    </div>
                </div>
                {% if conditions.alerts %}
                <div class="alert">
                    ⚠️ {{ conditions.alerts|join('. ') }}
                </div>
                {% endif %}
            </div>
        </div>
        {% endif %}
        {% endif %}
        
        <!-- Fitness Section -->
        {% if fitness %}
        {% if fitness.status == 'error' %}
        <div class="section">
            <div class="section-title">💪 Fitness</div>
            <div class="alert" style="background: #fee2e2; border-left-color: #ef4444; margin-top: 0;">
                <strong>Error:</strong> Failed to load fitness data.<br>
                <span style="font-size: 12px;">{{ fitness.error }}</span>
            </div>
        </div>
        {% elif fitness.data %}
        <div class="section">
            <div class="section-title">💪 Fitness</div>
            <div class="section-content">
                <div class="recovery-score">
                    {% set score = fitness.data.recovery_score %}
                    <span class="score-badge {% if score <= 4 %}score-low{% elif score <= 7 %}score-med{% else %}score-high{% endif %}">
                        {{ score }}
                    </span>
                    <span>{{ fitness.data.recovery_interpretation }}</span>
                </div>
                {% if fitness.data.workout_plan %}
                <div class="card" style="margin-top: 12px;">
                    <div class="card-title">Today's Workout</div>
                    <div>{{ fitness.data.workout_plan.workout }}</div>
                    {% if fitness.data.workout_plan.notes %}
                    <div style="font-size: 13px; color: #666; margin-top: 6px;">
                        {{ fitness.data.workout_plan.notes }}
                    </div>
                    {% endif %}
                </div>
                {% endif %}
            </div>
        </div>
        {% endif %}
        {% endif %}
        
        <!-- Learning Section -->
        {% if wgu %}
        {% if wgu.status == 'error' %}
        <div class="section">
            <div class="section-title">📚 Learning</div>
            <div class="alert" style="background: #fee2e2; border-left-color: #ef4444; margin-top: 0;">
                <strong>Error:</strong> Failed to load WGU data.<br>
                <span style="font-size: 12px;">{{ wgu.error }}</span>
            </div>
        </div>
        {% elif wgu.data %}
        <div class="section">
            <div class="section-title">📚 Learning</div>
            <div class="section-content">
                <div class="stat-row">
                    <span class="stat-label">Exam</span>
                    <span class="stat-value">{{ wgu.data.exam_name }}</span>
                </div>
                {% if wgu.data.days_until_exam %}
                <div class="stat-row">
                    <span class="stat-label">Days Until Exam</span>
                    <span class="stat-value" style="{% if wgu.data.days_until_exam <= 7 %}color: #ef4444;{% endif %}">
                        {{ wgu.data.days_until_exam }}
                    </span>
                </div>
                {% endif %}
                <div class="stat-row">
                    <span class="stat-label">Today's Topic</span>
                    <span class="stat-value">{{ wgu.data.study_topic.topic }}</span>
                </div>
                {% if wgu.data.time_block %}
                <div class="stat-row">
                    <span class="stat-label">Study Time</span>
                    <span class="stat-value">{{ wgu.data.time_block }}</span>
                </div>
                {% endif %}
                
                {% if wgu.data.quiz %}
                <div class="quiz" style="margin-top: 12px;">
                    <div class="quiz-question">📝 {{ wgu.data.quiz.question }}</div>
                    {% for letter, choice in wgu.data.quiz.choices.items() %}
                    <div class="quiz-choice">{{ letter }}. {{ choice }}</div>
                    {% endfor %}
                    <details style="margin-top: 12px;">
                        <summary style="cursor: pointer; color: #667eea;">Show Answer</summary>
                        <p style="margin-top: 8px;">
                            <strong>{{ wgu.data.quiz.correct_answer }}</strong>: {{ wgu.data.quiz.explanation }}
                        </p>
                    </details>
                </div>
                {% endif %}
            </div>
        </div>
        {% endif %}
        {% endif %}
        
        <!-- Spiritual Section -->
        {% if spiritual %}
        {% if spiritual.status == 'error' %}
        <div class="section">
            <div class="section-title">✨ Spiritual</div>
            <div class="alert" style="background: #fee2e2; border-left-color: #ef4444; margin-top: 0;">
                <strong>Error:</strong> Failed to load spiritual content.<br>
                <span style="font-size: 12px;">{{ spiritual.error }}</span>
            </div>
        </div>
        {% elif spiritual.data %}
        <div class="section">
            <div class="section-title">✨ Spiritual</div>
            <div class="section-content">
                <div class="card">
                    <div class="card-title">Come, Follow Me - Week {{ spiritual.data.week }}</div>
                    <div style="margin-bottom: 8px;">{{ spiritual.data.lesson.title if spiritual.data.lesson else "This week's lesson" }}</div>
                    {% if spiritual.data.progress %}
                    <div style="font-size: 12px; color: #666;">{{ spiritual.data.progress }}</div>
                    {% endif %}
                </div>
                
                {% if spiritual.data.chunk_text %}
                <div style="margin-top: 12px; padding: 16px; background: #f8f9fc; border-radius: 8px; border-left: 4px solid #667eea;">
                    <div style="font-size: 12px; font-weight: 600; color: #667eea; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 8px;">Today's Reading</div>
                    <div style="line-height: 1.7; color: #333;">{{ spiritual.data.chunk_text }}</div>
                </div>
                {% elif spiritual.data.highlight_paragraph %}
                <div style="margin-top: 12px; padding: 16px; background: #f8f9fc; border-radius: 8px; border-left: 4px solid #667eea;">
                    <div style="font-size: 12px; font-weight: 600; color: #667eea; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 8px;">Today's Reading</div>
                    <div style="line-height: 1.7; color: #333;">{{ spiritual.data.highlight_paragraph }}</div>
                </div>
                {% endif %}
                
                {% if spiritual.data.daily_scripture_text %}
                <div style="margin-top: 12px; padding: 16px; background: #fff7ed; border-radius: 8px; border-left: 4px solid #ed8936;">
                    <div style="font-size: 12px; font-weight: 600; color: #ed8936; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 8px;">📖 Daily Scripture: {{ spiritual.data.daily_scripture_ref }}</div>
                    <div style="line-height: 1.7; color: #333; white-space: pre-wrap;">{{ spiritual.data.daily_scripture_text }}</div>
                </div>
                {% endif %}
                
                {% if spiritual.data.scriptures %}
                {% for scripture in spiritual.data.scriptures[:3] %}
                <div style="margin-top: 12px; padding: 12px; background: #f0f7ff; border-radius: 8px;">
                    <div style="font-weight: 600; color: #667eea;">{{ scripture.reference }}</div>
                    {% if scripture.text and scripture.text|length > 50 %}
                    <div style="font-style: italic; margin: 8px 0; color: #333;">"{{ scripture.text }}"</div>
                    {% endif %}
                    {% if scripture.application %}
                    <div style="font-size: 13px; color: #666; margin-top: 6px;">{{ scripture.application }}</div>
                    {% endif %}
                </div>
                {% endfor %}
                {% elif spiritual.data.scripture %}
                <div style="margin-top: 12px; padding: 12px; background: #f0f7ff; border-radius: 8px;">
                    <div style="font-weight: 600; color: #667eea;">{{ spiritual.data.scripture.reference }}</div>
                    {% if spiritual.data.scripture.text and spiritual.data.scripture.text|length > 50 %}
                    <div style="font-style: italic; margin: 8px 0; color: #333;">"{{ spiritual.data.scripture.text }}"</div>
                    {% endif %}
                    {% if spiritual.data.scripture.application %}
                    <div style="font-size: 13px; color: #666; margin-top: 6px;">{{ spiritual.data.scripture.application }}</div>
                    {% endif %}
                </div>
                {% endif %}
                
                {% if spiritual.data.scripture_chapters and not spiritual.data.scriptures and not spiritual.data.scripture %}
                <div style="margin-top: 12px; padding: 12px; background: #f0f7ff; border-radius: 8px;">
                    <div style="font-weight: 600; color: #667eea;">Scripture Reference</div>
                    <div style="margin-top: 6px; color: #333;">{{ spiritual.data.scripture_chapters }}</div>
                </div>
                {% endif %}
                
                {% if spiritual.data.talks %}
                <div class="card" style="margin-top: 12px;">
                    <div class="card-title">General Conference Talks ({{ spiritual.data.topic }})</div>
                    {% for talk in spiritual.data.talks %}
                    <div style="margin-bottom: 10px; padding-bottom: 8px; border-bottom: 1px solid #eee;">
                        <div style="font-weight: 500;">
                            <a href="{{ talk.url }}" style="color: #667eea; text-decoration: none;">{{ talk.title }}</a>
                        </div>
                        <div style="font-size: 13px; color: #666;">{{ talk.speaker }}</div>
                    </div>
                    {% endfor %}
                    <div style="font-size: 12px; text-align: center; margin-top: 8px;">
                        <a href="{{ spiritual.data.talk_search_url }}" style="color: #888; text-decoration: none;">More talks on this topic →</a>
                    </div>
                </div>
                {% endif %}
            </div>
        </div>
        {% endif %}
        {% endif %}
        
        <!-- Events Section -->
        {% if event_scout %}
        {% if event_scout.status == 'error' %}
        <div class="section">
            <div class="section-title">🎯 Events</div>
            <div class="alert" style="background: #fee2e2; border-left-color: #ef4444; margin-top: 0;">
                <strong>Error:</strong> Failed to load events.<br>
                <span style="font-size: 12px;">{{ event_scout.error }}</span>
            </div>
        </div>
        {% elif event_scout.data and event_scout.data.events %}
        <div class="section">
            <div class="section-title">🎯 Events</div>
            <div class="section-content">
                {% for event in event_scout.data.events %}
                <div class="card">
                    <div class="card-title">{{ event.title }}</div>
                    <div style="font-size: 13px; color: #666;">
                        {{ event.date[:10] if event.date else 'TBD' }} • 
                        {{ 'Online' if event.is_online else event.location or 'TBD' }}
                    </div>
                    {% if event.url %}
                    <a href="{{ event.url }}" style="font-size: 13px;">Learn more →</a>
                    {% endif %}
                </div>
                {% endfor %}
            </div>
        </div>
        {% endif %}
        {% endif %}
        
        <!-- News Section -->
        {% if news and news.top_stories %}
        <div class="section">
            <div class="section-title">📰 Top News</div>
            <div class="section-content">
                {% for story in news.top_stories[:3] %}
                <div class="news-item">
                    <a href="{{ story.link }}">{{ story.title }}</a>
                </div>
                {% endfor %}
            </div>
        </div>
        {% endif %}
        
        <!-- Italian Vocabulary Section -->
        {% if linguist %}
        {% if linguist.status == 'error' %}
        <div class="section">
            <div class="section-title">🇮🇹 Italian Vocabulary</div>
            <div class="alert" style="background: #fee2e2; border-left-color: #ef4444; margin-top: 0;">
                <strong>Error:</strong> Failed to load vocabulary.<br>
                <span style="font-size: 12px;">{{ linguist.error }}</span>
            </div>
        </div>
        {% elif linguist.data and linguist.data.vocabulary %}
        <div class="section">
            <div class="section-title">🇮🇹 Italian Vocabulary</div>
            <div class="section-content">
                {% for word in linguist.data.vocabulary[:5] %}
                <div class="vocab-word">
                    <span class="italian">{{ word.italian }}</span>
                    <span class="english">— {{ word.english }}</span>
                    <span class="pos">{{ word.part_of_speech }}</span>
                    <div class="example">{{ word.example_italian }}</div>
                </div>
                {% endfor %}
                {% if linguist.data.vocabulary|length > 5 %}
                <details style="margin-top: 12px;">
                    <summary style="cursor: pointer; color: #667eea;">
                        Show {{ linguist.data.vocabulary|length - 5 }} more words
                    </summary>
                    {% for word in linguist.data.vocabulary[5:] %}
                    <div class="vocab-word">
                        <span class="italian">{{ word.italian }}</span>
                        <span class="english">— {{ word.english }}</span>
                        <span class="pos">{{ word.part_of_speech }}</span>
                        <div class="example">{{ word.example_italian }}</div>
                    </div>
                    {% endfor %}
                </details>
                {% endif %}
            </div>
        </div>
        {% endif %}
        {% endif %}
        
        <!-- LinkedIn Draft Section -->
        {% if ghostwriter %}
        {% if ghostwriter.status == 'error' %}
        <div class="section">
            <div class="section-title">💼 LinkedIn Draft</div>
            <div class="alert" style="background: #fee2e2; border-left-color: #ef4444; margin-top: 0;">
                <strong>Error:</strong> Failed to generate draft.<br>
                <span style="font-size: 12px;">{{ ghostwriter.error }}</span>
            </div>
        </div>
        {% elif ghostwriter.data and ghostwriter.data.draft %}
        <div class="section">
            <div class="section-title">💼 LinkedIn Draft</div>
            <div class="section-content">
                <div class="linkedin-draft">
                    {{ ghostwriter.data.draft }}
                    <div class="hashtags">{{ ghostwriter.data.hashtags|join(' ') }}</div>
                </div>
                {% if ghostwriter.data.suggested_posting_time %}
                <div style="margin-top: 8px; font-size: 13px; color: #666;">
                    📍 Best time to post: {{ ghostwriter.data.suggested_posting_time }}
                </div>
                {% endif %}
                
                {% if ghostwriter.data.topic_suggestions %}
                <div class="topic-suggestions">
                    <div class="topic-suggestions-title">
                        💡 Alternative Post Topics
                    </div>
                    <ul class="topic-list">
                        {% for topic in ghostwriter.data.topic_suggestions %}
                        <li class="topic-item">
                            <span class="topic-bullet">•</span>
                            {{ topic }}
                        </li>
                        {% endfor %}
                    </ul>
                </div>
                {% endif %}
            </div>
        </div>
        {% endif %}
        {% endif %}
        
        <!-- Footer -->
        <div class="footer">
        </div>
    </div>
</body>
</html>"""

WEATHER_ANALYSIS_PROMPT = """You are analyzing weather conditions for fitness planning.

Current Weather Data:
- Location: {location}
- Temperature: {temperature}°F (feels like {feels_like}°F)
- Conditions: {description}
- Precipitation chance: {precipitation_chance}%
- Wind: {wind_speed} mph from {wind_direction}
- Humidity: {humidity}%
- Visibility: {visibility} miles
- Cloud Cover: {clouds}%
{alerts_section}

Analyze these conditions and provide:
1. A severity assessment (none, low, moderate, high)
2. Impact on outdoor activities
3. Specific recommendations for:
   - Running/Jogging
   - Cycling
   - Walking
   - Outdoor strength training

Be concise and practical. Focus on safety first, then comfort.

Respond in JSON format:
{
  "severity": "none|low|moderate|high",
  "summary": "Brief overall assessment",
  "outdoor_recommendation": "go|caution|avoid",
  "activity_advice": {
    "running": "advice",
    "cycling": "advice",
    "walking": "advice",
    "outdoor_training": "advice"
  },
  "tips": ["tip1", "tip2"]
}"""
