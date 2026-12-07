#!/bin/bash

echo "⚙️ Installing Requirements..."
pip install -r requirements.txt

echo "🚀 Starting Bot in background..."
python3 bot.py > bot.log 2>&1 &

echo "🌐 Starting Web Server in background..."
python3 server.py > server.log 2>&1 &

echo "✅ Done! Bot and Website are running."
echo "📌 To stop them, run: pkill -f python3"