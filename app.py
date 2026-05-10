import os
from dotenv import load_dotenv

# Load environment variables FIRST, before importing routes
load_dotenv()

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from db import init_db, seed_cities, seed_activities
from routes.auth_routes import auth_bp
from routes.trip_routes import trips_bp
from routes.ai_routes import ai_bp
from routes.weather_routes import weather_bp

app = Flask(__name__, static_folder=None)
CORS(app, resources={r"/api/*": {"origins": "*"}})

app.register_blueprint(auth_bp)
app.register_blueprint(trips_bp)
app.register_blueprint(ai_bp)
app.register_blueprint(weather_bp)

with app.app_context():
    init_db()
    seed_cities()
    seed_activities()

@app.before_request
def log_app_request():
    if request.path.startswith("/api/"):
        print(f"[{request.method}] {request.path}")

# Serve index1.html (SPA) for all non-API routes
@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def spa(path):
    # Don't intercept /api/* routes
    if path.startswith("api/"):
        return jsonify({"error": "Not found"}), 404
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return send_from_directory(base_dir, "index1.html")

@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "db": "connected", "version": "2.0"})

@app.errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not found"}), 404
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return send_from_directory(base_dir, "index1.html")

@app.errorhandler(500)
def server_error(e):
    return jsonify({"error": "Server error"}), 500

if __name__ == "__main__":
    app.run(debug=True, port=5000)
