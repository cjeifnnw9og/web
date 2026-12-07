from flask import Flask, jsonify, send_from_directory, request
from flask_cors import CORS
import json
import requests
import os

app = Flask(__name__)
CORS(app)

HTML_FILE = "ritik_panel.html"

@app.route('/')
def index():
    return send_from_directory('.', HTML_FILE)

@app.route('/api/data')
def get_data():
    try:
        with open('global_devices_cache.json', 'r') as f:
            cache = json.load(f)
        online = cache.get("devices", {})
        offline = cache.get("offline_devices", {})
        return jsonify({
            "online": online,
            "offline": offline,
            "online_count": len(online),
            "offline_count": len(offline)
        })
    except Exception as e:
        return jsonify({"error": str(e), "online": {}, "offline": {}})

@app.route('/api/sms/<fb_tag>/<cid>')
def get_sms(fb_tag, cid):
    try:
        with open('global_firebases.json', 'r') as f:
            fbs = json.load(f)
        fb_url = None
        for fb in fbs:
            if fb['tag'] == fb_tag:
                fb_url = fb['url']
                break
        if not fb_url:
            return jsonify({"error": "Firebase not found"})

        url = f"{fb_url}/messages/{cid}.json?orderBy=\"$key\"&limitToLast=1"
        res = requests.get(url, timeout=5)
        
        if res.status_code == 200 and res.json():
            data = res.json()
            key = list(data.keys())[0]
            msg = data[key]
            body = msg.get("body", msg.get("message", "No text"))
            sender = msg.get("sender", msg.get("from", "Unknown"))
            return jsonify({"success": True, "body": body, "sender": sender})
        else:
            return jsonify({"success": False, "error": "No messages found"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)