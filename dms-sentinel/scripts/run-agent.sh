#!/bin/bash

# Navigate to the agent directory
cd "$(dirname "$0")/../agent" || exit 1

# Run the agent using uv (dotenv loaded in main.py from project root)
uv run python main.py
