from flask import Blueprint, request, jsonify
import requests
import os
import datetime

weather_bp = Blueprint("weather", __name__, url_prefix="/api/weather")

weather_cache = {}

OWM_KEY = os.getenv("OWM_API_KEY", "")

@weather_bp.before_request
def log_request():
    print(f"[{request.method}] {request.path}")

def get_weather_for_city(city):
    key = city.lower().strip()
    now = datetime.datetime.now()
    if key in weather_cache:
        cached = weather_cache[key]
        if (now - cached["timestamp"]).seconds < 600:
            return cached["data"]
            
    url = f"https://api.openweathermap.org/data/2.5/weather?q={city}&appid={OWM_KEY}&units=metric"
    try:
        r = requests.get(url, timeout=5)
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            return None
            
        d = r.json()
        result = {
            "city": d["name"],
            "country": d["sys"]["country"],
            "temperature": round(d["main"]["temp"]),
            "feels_like": round(d["main"]["feels_like"]),
            "condition": d["weather"][0]["main"],
            "description": d["weather"][0]["description"],
            "humidity": d["main"]["humidity"],
            "icon_url": f"https://openweathermap.org/img/wn/{d['weather'][0]['icon']}@2x.png"
        }
        weather_cache[key] = {"data": result, "timestamp": now}
        return result
    except requests.exceptions.RequestException:
        return None

@weather_bp.route("/", methods=["GET"])
def get_weather():
    city = request.args.get("city")
    if not city:
        return jsonify({"error": "city is required"}), 400
        
    result = get_weather_for_city(city)
    if result is None:
        return jsonify({"error": "City not found"}), 404
        
    return jsonify(result), 200

@weather_bp.route("/bulk", methods=["POST"])
def get_weather_bulk():
    data = request.get_json() or {}
    cities = data.get("cities", [])
    
    results = []
    for city in cities:
        res = get_weather_for_city(city)
        if res:
            results.append(res)
            
    return jsonify(results), 200

@weather_bp.route("/test", methods=["GET"])
def test_weather():
    result = get_weather_for_city("Mumbai")
    if result is None:
        return jsonify({"error": "Could not fetch weather for Mumbai"}), 404
    return jsonify(result), 200
