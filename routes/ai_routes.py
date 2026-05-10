from flask import Blueprint, request, jsonify, g
from auth import require_auth, get_db, row_to_dict
import requests as http
import os
import json
import uuid

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL   = os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-001")
OPENROUTER_URL     = "https://openrouter.ai/api/v1/chat/completions"

def call_ai(prompt: str) -> str:
    """Call OpenRouter and return the text response."""
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:5000",
        "X-Title": "Traveloop"
    }
    payload = {
        "model": OPENROUTER_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.7
    }
    resp = http.post(OPENROUTER_URL, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


@ai_bp.before_request
def log_request():
    print(f"[{request.method}] {request.path}")

def strip_json_fences(text):
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()

@ai_bp.route("/generate-trip", methods=["POST"])
@require_auth
def generate_trip():
    data = request.get_json() or {}
    destinations = data.get("destinations")
    days = data.get("days")
    budget = data.get("budget")
    
    if not destinations or not days or budget is None:
        return jsonify({"error": "Missing required fields"}), 400
        
    prompt = f"""
You are a travel planner. Generate a day-by-day itinerary.
Trip: {', '.join(destinations)}, {days} days, budget ₹{budget}
Return ONLY valid JSON, no markdown, no extra text, in exactly this format:
{{
  "trip_name": "...",
  "total_budget": {budget},
  "days": [
    {{
      "day": 1,
      "city": "{destinations[0]}",
      "activities": [
        {{"name":"Gateway of India","time":"10AM","cost":0,"type":"sightseeing"}},
        {{"name":"Hotel stay","time":"Night","cost":2500,"type":"hotel"}}
      ]
    }}
  ]
}}
"""
    
    try:
        raw = call_ai(prompt)
        parsed = json.loads(strip_json_fences(raw))
        
        conn = get_db()
        try:
            cursor = conn.cursor()
            public_id = uuid.uuid4().hex[:10]
            cursor.execute('''
                INSERT INTO trips (user_id, name, total_budget, public_id)
                VALUES (?, ?, ?, ?)
            ''', (g.user_id, parsed.get("trip_name", "AI Generated Trip"), parsed.get("total_budget", budget), public_id))
            trip_id = cursor.lastrowid
            
            for day in parsed.get("days", []):
                cursor.execute('''
                    INSERT INTO stops (trip_id, city_name, day_number)
                    VALUES (?, ?, ?)
                ''', (trip_id, day.get("city", "Unknown"), day.get("day", 1)))
                stop_id = cursor.lastrowid
                
                for act in day.get("activities", []):
                    cursor.execute('''
                        INSERT INTO activities (stop_id, name, time_of_day, estimated_cost, activity_type)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (
                        stop_id,
                        act.get("name", "Unknown Activity"),
                        act.get("time", ""),
                        act.get("cost", 0),
                        act.get("type", "sightseeing")
                    ))
                    
            conn.commit()
            
            result = dict(parsed)
            result["trip_id"] = trip_id
            result["message"] = "Trip generated and saved!"
            return jsonify(result), 201
        finally:
            conn.close()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@ai_bp.route("/packing-list", methods=["POST"])
@require_auth
def packing_list():
    data = request.get_json() or {}
    trip_id = data.get("trip_id")
    city = data.get("city", "Unknown")
    days = data.get("days", 3)
    month = data.get("month", "Unknown")
    
    if not trip_id:
        return jsonify({"error": "trip_id is required"}), 400
        
    prompt = f"""
Generate a packing list for a {days}-day trip to {city} in {month}.
Return ONLY valid JSON, no markdown, in exactly this format:
{{
  "categories": [
    {{ "name": "Clothing", "items": ["T-shirts x3", "Shorts x2"] }},
    {{ "name": "Documents", "items": ["Passport", "Hotel printout"] }},
    {{ "name": "Electronics", "items": ["Phone charger", "Power bank"] }},
    {{ "name": "Essentials", "items": ["Sunscreen", "Medicines"] }},
    {{ "name": "Toiletries", "items": ["Toothbrush", "Shampoo"] }}
  ]
}}
"""

    try:
        raw = call_ai(prompt)
        parsed = json.loads(strip_json_fences(raw))
        
        conn = get_db()
        try:
            cursor = conn.cursor()
            
            cursor.execute("SELECT user_id FROM trips WHERE id = ?", (trip_id,))
            trip_row = cursor.fetchone()
            if not trip_row or trip_row["user_id"] != g.user_id:
                return jsonify({"error": "Trip not found or unauthorized"}), 403
                
            for category in parsed.get("categories", []):
                cat_name = category.get("name", "General")
                for item in category.get("items", []):
                    cursor.execute('''
                        INSERT INTO checklist_items (trip_id, category, item_name, is_packed)
                        VALUES (?, ?, ?, 0)
                    ''', (trip_id, cat_name, item))
                    
            conn.commit()
            
            return jsonify({
                "categories": parsed.get("categories", []),
                "message": "Packing list generated!"
            }), 200
        finally:
            conn.close()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@ai_bp.route("/status", methods=["GET"])
def status():
    return jsonify({
        "status": "ok",
        "model": OPENROUTER_MODEL,
        "provider": "OpenRouter"
    }), 200

@ai_bp.route("/chat", methods=["POST"])
@require_auth
def chat():
    """Multi-turn AI chat for the floating assistant panel."""
    data = request.get_json() or {}
    messages = data.get("messages", [])

    if not messages:
        return jsonify({"error": "messages array required"}), 400

    # Prepend a travel assistant system prompt
    system_msg = {
        "role": "system",
        "content": (
            "You are Traveloop AI, a friendly and knowledgeable travel assistant "
            "specializing in Indian destinations. Help users plan trips, suggest "
            "activities, estimate budgets, and answer travel questions. "
            "Be concise, warm, and practical. Use emojis occasionally."
        )
    }
    full_messages = [system_msg] + messages[-20:]  # keep last 20 to avoid token overflow

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:5000",
        "X-Title": "Traveloop"
    }
    payload = {
        "model": OPENROUTER_MODEL,
        "messages": full_messages,
        "temperature": 0.8,
        "max_tokens": 600
    }

    try:
        resp = http.post(OPENROUTER_URL, headers=headers, json=payload, timeout=30)
        resp.raise_for_status()
        reply = resp.json()["choices"][0]["message"]["content"]
        return jsonify({"reply": reply}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
