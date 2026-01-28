# Environment Variables Setup Guide

This guide will help you set up the required environment variables for Personal Assistant.

## Quick Start

1. Create a `.env` file in the root directory (same level as this file)
2. Copy the template below and fill in your actual values
3. Save the file as `.env` (make sure it starts with a dot)

## Required Environment Variables

### Core API Keys

```env
# DeepSeek API Key (for LLM)
# Get your API key from: https://platform.deepseek.com/
DEEPSEEK_API_KEY=your_deepseek_api_key_here

# OpenWeatherMap API Key
# Get your free API key from: https://openweathermap.org/api
# Note: After creating an account, it may take a few hours for the key to activate
WEATHER_API_KEY=your_openweathermap_api_key_here
```

### OAuth Configuration

```env
# OAuth Encryption Key
# Generate a secure random string for encrypting OAuth tokens
# Run this command to generate: python -c "import secrets; print(secrets.token_urlsafe(32))"
OAUTH_ENCRYPTION_KEY=your_encryption_key_here

# Google Calendar OAuth2 Credentials
# Create credentials at: https://console.cloud.google.com/apis/credentials
GOOGLE_CALENDAR_CLIENT_ID=your_google_client_id_here
GOOGLE_CALENDAR_CLIENT_SECRET=your_google_client_secret_here

# Strava OAuth2 Credentials
# Create app at: https://www.strava.com/settings/api
STRAVA_CLIENT_ID=your_strava_client_id_here
STRAVA_CLIENT_SECRET=your_strava_client_secret_here

```

### Email Configuration (Optional)

```env
EMAIL_SMTP_HOST=smtp.gmail.com
EMAIL_SMTP_PORT=587
EMAIL_USERNAME=your_email@gmail.com
EMAIL_PASSWORD=your_app_password_here
```

## Common Issues

### Weather API 401 Error

If you see a 401 error for the Weather API, it usually means:

1. **API key is missing**: Make sure `WEATHER_API_KEY` is set in your `.env` file
2. **API key not activated**: New OpenWeatherMap accounts may take a few hours to activate. Wait and try again later
3. **Wrong API key**: Double-check that you're using the correct key from your OpenWeatherMap account
4. **Subscription tier**: You may be trying to access a feature not available in the free tier

**Solution**: 
- Verify your API key at https://openweathermap.org/api
- Make sure the key is correctly set in your `.env` file (no extra spaces or quotes)
- Wait a few hours if you just created the account

### OAuth Token Errors

If you see "No tokens available" errors:

1. **Run the OAuth setup scripts**:
   ```bash
   python scripts/setup_oauth_google.py    # For Google Calendar
   python scripts/setup_oauth_strava.py     # For Strava
   ```

2. **Check OAuth credentials**: Make sure `GOOGLE_CALENDAR_CLIENT_ID`, `GOOGLE_CALENDAR_CLIENT_SECRET`, etc. are set in your `.env` file

3. **Check encryption key**: Make sure `OAUTH_ENCRYPTION_KEY` is set (required for token storage)

## File Location

Your `.env` file should be located at:
```
.env
```

The file should NOT be committed to git (it should be in `.gitignore`).

## Security Notes

- Never commit your `.env` file to version control
- Keep your API keys secret
- Use app-specific passwords for email (not your regular password)
- The OAuth encryption key should be a strong random string

### Vulnerability Scanning

To ensure your dependencies are secure, we recommend periodically checking for known vulnerabilities using `pip-audit`.

1. **Install pip-audit**:
   ```bash
   pip install pip-audit
   ```

2. **Run the audit**:
   ```bash
   pip-audit
   ```
   This will scan your installed packages and report any known security vulnerabilities.
