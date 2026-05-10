from flask import Blueprint, request, jsonify, g
import bcrypt
from auth import require_auth, get_db, row_to_dict, generate_token
import re

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

@auth_bp.before_request
def log_request():
    print(f"[{request.method}] {request.path}")

@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json() or {}
    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    
    if not name or not email or not password:
        return jsonify({"error": "Missing required fields"}), 400
        
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400
        
    if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
        return jsonify({"error": "Invalid email format"}), 400
        
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
        if cursor.fetchone():
            return jsonify({"error": "Email already registered"}), 409
            
        password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        
        cursor.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, password_hash)
        )
        user_id = cursor.lastrowid
        conn.commit()
        
        token = generate_token(user_id, email)
        
        cursor.execute("SELECT id, name, email, avatar_url, language FROM users WHERE id = ?", (user_id,))
        user_row = cursor.fetchone()
        
        return jsonify({
            "token": token,
            "user": row_to_dict(user_row)
        }), 201
    finally:
        conn.close()

@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")
    
    if not email or not password:
        return jsonify({"error": "Missing required fields"}), 400
        
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
        user_row = cursor.fetchone()
        
        if not user_row:
            return jsonify({"error": "Invalid email or password"}), 404
            
        if not bcrypt.checkpw(password.encode('utf-8'), user_row['password_hash'].encode('utf-8')):
            return jsonify({"error": "Invalid email or password"}), 401
            
        token = generate_token(user_row['id'], user_row['email'])
        
        user_dict = row_to_dict(user_row)
        del user_dict['password_hash']
        del user_dict['created_at']
        
        return jsonify({
            "token": token,
            "user": user_dict
        }), 200
    finally:
        conn.close()

@auth_bp.route("/me", methods=["GET"])
@require_auth
def get_me():
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, email, avatar_url, language, created_at FROM users WHERE id = ?", (g.user_id,))
        user_row = cursor.fetchone()
        if not user_row:
            return jsonify({"error": "User not found"}), 404
            
        return jsonify(row_to_dict(user_row)), 200
    finally:
        conn.close()

@auth_bp.route("/me", methods=["PUT"])
@require_auth
def update_me():
    data = request.get_json() or {}
    name = data.get("name")
    avatar_url = data.get("avatar_url")
    language = data.get("language")
    
    updates = []
    params = []
    if name is not None:
        updates.append("name = ?")
        params.append(name)
    if avatar_url is not None:
        updates.append("avatar_url = ?")
        params.append(avatar_url)
    if language is not None:
        updates.append("language = ?")
        params.append(language)
        
    if not updates:
        return jsonify({"error": "No fields to update"}), 400
        
    params.append(g.user_id)
    query = f"UPDATE users SET {', '.join(updates)} WHERE id = ?"
    
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute(query, tuple(params))
        conn.commit()
        
        cursor.execute("SELECT id, name, email, avatar_url, language, created_at FROM users WHERE id = ?", (g.user_id,))
        user_row = cursor.fetchone()
        return jsonify(row_to_dict(user_row)), 200
    finally:
        conn.close()
