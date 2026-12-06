#!/bin/sh
# ./run.sh            -> http://localhost:8080   (set GEMINI_API_KEY or paste key in the UI;  GUARDIAN_MOCK_LLM=1 for offline demo AI)
cd "$(dirname "$0")"; [ -f ui/dist/app.js ] || ui/build.sh; exec python3 -m server.app
