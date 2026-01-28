#!/bin/bash
# Personal Assistant - Cron Setup Script
# 
# This script sets up the cron job for the morning brief on Linux/Mac.
# Run this script once to configure automatic daily execution at 7:00 AM.
#
# Usage:
#   chmod +x scripts/setup_cron.sh
#   ./scripts/setup_cron.sh

set -e

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Detect Python path
if [ -f "$PROJECT_DIR/venv/bin/python" ]; then
    PYTHON_PATH="$PROJECT_DIR/venv/bin/python"
elif command -v python3 &> /dev/null; then
    PYTHON_PATH=$(which python3)
elif command -v python &> /dev/null; then
    PYTHON_PATH=$(which python)
else
    echo "Error: Python not found. Please install Python 3.11+"
    exit 1
fi

echo "=============================================="
echo "Personal Assistant - Cron Setup"
echo "=============================================="
echo ""
echo "Project Directory: $PROJECT_DIR"
echo "Python Path: $PYTHON_PATH"
echo ""

# Create the cron command
CRON_CMD="0 7 * * * cd $PROJECT_DIR && $PYTHON_PATH -m src.main >> $PROJECT_DIR/data/morning_brief.log 2>&1"

# Check if cron job already exists
EXISTING_CRON=$(crontab -l 2>/dev/null | grep "Personal Assistant" || true)

if [ -n "$EXISTING_CRON" ]; then
    echo "⚠️  An existing Personal Assistant cron job was found:"
    echo "    $EXISTING_CRON"
    echo ""
    read -p "Do you want to replace it? (y/n): " -n 1 -r
    echo ""
    
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "Cancelled. No changes made."
        exit 0
    fi
    
    # Remove existing cron job
    crontab -l 2>/dev/null | grep -v "Personal Assistant" | crontab -
fi

# Add new cron job
(crontab -l 2>/dev/null || true; echo "# Personal Assistant Morning Brief"; echo "$CRON_CMD") | crontab -

echo ""
echo "✅ Cron job installed successfully!"
echo ""
echo "The morning brief will run at 7:00 AM every day."
echo "Logs will be saved to: $PROJECT_DIR/data/morning_brief.log"
echo ""
echo "To view your cron jobs:  crontab -l"
echo "To remove this job:      crontab -e  (and delete the lines)"
echo ""
echo "=============================================="

# Create log file
mkdir -p "$PROJECT_DIR/data"
touch "$PROJECT_DIR/data/morning_brief.log"

echo "Setup complete!"

