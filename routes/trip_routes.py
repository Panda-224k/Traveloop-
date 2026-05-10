from flask import Blueprint, request, jsonify, g
from auth import require_auth, get_db, row_to_dict
import uuid
import datetime

trips_bp = Blueprint("trips", __name__, url_prefix="/api")

@trips_bp.before_request
def log_request():
    print(f"[{request.method}] {request.path}")

@trips_bp.route("/trips", methods=["GET"])
@require_auth
def get_trips():
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT trips.*, (SELECT COUNT(*) FROM stops WHERE stops.trip_id = trips.id) as stop_count
            FROM trips
            WHERE user_id = ?
            ORDER BY created_at DESC
        ''', (g.user_id,))
        trips = [row_to_dict(row) for row in cursor.fetchall()]
        return jsonify(trips), 200
    finally:
        conn.close()

@trips_bp.route("/trips", methods=["POST"])
@require_auth
def create_trip():
    data = request.get_json() or {}
    name = data.get("name")
    if not name:
        return jsonify({"error": "Name is required"}), 400
        
    description = data.get("description")
    start_date = data.get("start_date")
    end_date = data.get("end_date")
    total_budget = data.get("total_budget", 0)
    public_id = uuid.uuid4().hex[:10]
    
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO trips (user_id, name, description, start_date, end_date, total_budget, public_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (g.user_id, name, description, start_date, end_date, total_budget, public_id))
        trip_id = cursor.lastrowid
        conn.commit()
        
        cursor.execute("SELECT * FROM trips WHERE id = ?", (trip_id,))
        return jsonify(row_to_dict(cursor.fetchone())), 201
    finally:
        conn.close()

@trips_bp.route("/trips/<int:trip_id>", methods=["GET"])
@require_auth
def get_trip(trip_id):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM trips WHERE id = ?", (trip_id,))
        trip_row = cursor.fetchone()
        
        if not trip_row:
            return jsonify({"error": "Trip not found"}), 404
            
        if trip_row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        trip = row_to_dict(trip_row)
        
        cursor.execute("SELECT * FROM stops WHERE trip_id = ? ORDER BY order_index, day_number", (trip_id,))
        stops = [row_to_dict(row) for row in cursor.fetchall()]
        
        total_activities = 0
        total_estimated_cost = 0
        
        for stop in stops:
            cursor.execute("SELECT * FROM activities WHERE stop_id = ?", (stop["id"],))
            activities = [row_to_dict(row) for row in cursor.fetchall()]
            stop["activities"] = activities
            total_activities += len(activities)
            total_estimated_cost += sum(a["estimated_cost"] or 0 for a in activities)
            
        trip["stops"] = stops
        
        cursor.execute("SELECT COUNT(*) FROM checklist_items WHERE trip_id = ?", (trip_id,))
        checklist_count = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM trip_notes WHERE trip_id = ?", (trip_id,))
        notes_count = cursor.fetchone()[0]
        
        trip["stats"] = {
            "total_activities": total_activities,
            "total_estimated_cost": total_estimated_cost,
            "checklist_count": checklist_count,
            "notes_count": notes_count
        }
        
        return jsonify(trip), 200
    finally:
        conn.close()

@trips_bp.route("/trips/<int:trip_id>", methods=["PUT"])
@require_auth
def update_trip(trip_id):
    data = request.get_json() or {}
    
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM trips WHERE id = ?", (trip_id,))
        trip_row = cursor.fetchone()
        if not trip_row:
            return jsonify({"error": "Trip not found"}), 404
        if trip_row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        updates = []
        params = []
        for field in ["name", "description", "start_date", "end_date", "total_budget", "cover_photo"]:
            if field in data:
                updates.append(f"{field} = ?")
                params.append(data[field])
                
        if not updates:
            return jsonify({"error": "No fields to update"}), 400
            
        params.append(trip_id)
        cursor.execute(f"UPDATE trips SET {', '.join(updates)} WHERE id = ?", tuple(params))
        conn.commit()
        
        cursor.execute("SELECT * FROM trips WHERE id = ?", (trip_id,))
        return jsonify(row_to_dict(cursor.fetchone())), 200
    finally:
        conn.close()

@trips_bp.route("/trips/<int:trip_id>", methods=["DELETE"])
@require_auth
def delete_trip(trip_id):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM trips WHERE id = ?", (trip_id,))
        trip_row = cursor.fetchone()
        if not trip_row:
            return jsonify({"error": "Trip not found"}), 404
        if trip_row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute("DELETE FROM trips WHERE id = ?", (trip_id,))
        conn.commit()
        return jsonify({"message": "Trip deleted"}), 200
    finally:
        conn.close()

@trips_bp.route("/trips/<int:trip_id>/share", methods=["PUT"])
@require_auth
def share_trip(trip_id):
    data = request.get_json() or {}
    is_public = 1 if data.get("is_public") else 0
    
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, public_id FROM trips WHERE id = ?", (trip_id,))
        trip_row = cursor.fetchone()
        if not trip_row:
            return jsonify({"error": "Trip not found"}), 404
        if trip_row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute("UPDATE trips SET is_public = ? WHERE id = ?", (is_public, trip_id))
        conn.commit()
        
        return jsonify({
            "is_public": bool(is_public),
            "public_url": f"http://localhost:5173/shared/{trip_row['public_id']}"
        }), 200
    finally:
        conn.close()

@trips_bp.route("/shared/<string:public_id>", methods=["GET"])
def get_shared_trip(public_id):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM trips WHERE public_id = ? AND is_public = 1", (public_id,))
        trip_row = cursor.fetchone()
        
        if not trip_row:
            return jsonify({"error": "Trip not found or not public"}), 404
            
        trip = row_to_dict(trip_row)
        trip_id = trip["id"]
        
        cursor.execute("SELECT * FROM stops WHERE trip_id = ? ORDER BY order_index, day_number", (trip_id,))
        stops = [row_to_dict(row) for row in cursor.fetchall()]
        
        total_activities = 0
        total_estimated_cost = 0
        
        for stop in stops:
            cursor.execute("SELECT * FROM activities WHERE stop_id = ?", (stop["id"],))
            activities = [row_to_dict(row) for row in cursor.fetchall()]
            stop["activities"] = activities
            total_activities += len(activities)
            total_estimated_cost += sum(a["estimated_cost"] or 0 for a in activities)
            
        trip["stops"] = stops
        
        cursor.execute("SELECT COUNT(*) FROM checklist_items WHERE trip_id = ?", (trip_id,))
        checklist_count = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM trip_notes WHERE trip_id = ?", (trip_id,))
        notes_count = cursor.fetchone()[0]
        
        trip["stats"] = {
            "total_activities": total_activities,
            "total_estimated_cost": total_estimated_cost,
            "checklist_count": checklist_count,
            "notes_count": notes_count
        }
        
        return jsonify(trip), 200
    finally:
        conn.close()

@trips_bp.route("/trips/<int:trip_id>/stops", methods=["POST"])
@require_auth
def create_stop(trip_id):
    data = request.get_json() or {}
    city_name = data.get("city_name")
    if not city_name:
        return jsonify({"error": "city_name is required"}), 400
        
    day_number = data.get("day_number", 1)
    arrival_date = data.get("arrival_date")
    departure_date = data.get("departure_date")
    
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM trips WHERE id = ?", (trip_id,))
        trip_row = cursor.fetchone()
        if not trip_row:
            return jsonify({"error": "Trip not found"}), 404
        if trip_row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute("SELECT id FROM cities WHERE LOWER(name) = LOWER(?) LIMIT 1", (city_name,))
        city_row = cursor.fetchone()
        city_id = city_row["id"] if city_row else None
        
        cursor.execute("SELECT MAX(order_index) FROM stops WHERE trip_id = ?", (trip_id,))
        max_order = cursor.fetchone()[0]
        order_index = (max_order or 0) + 1
        
        cursor.execute('''
            INSERT INTO stops (trip_id, city_id, city_name, day_number, arrival_date, departure_date, order_index)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (trip_id, city_id, city_name, day_number, arrival_date, departure_date, order_index))
        stop_id = cursor.lastrowid
        conn.commit()
        
        cursor.execute("SELECT * FROM stops WHERE id = ?", (stop_id,))
        return jsonify(row_to_dict(cursor.fetchone())), 201
    finally:
        conn.close()

@trips_bp.route("/stops/<int:stop_id>", methods=["PUT"])
@require_auth
def update_stop(stop_id):
    data = request.get_json() or {}
    
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT trips.user_id FROM stops 
            JOIN trips ON trips.id = stops.trip_id 
            WHERE stops.id = ?
        ''', (stop_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Stop not found"}), 404
        if row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        updates = []
        params = []
        for field in ["city_name", "arrival_date", "departure_date", "day_number", "order_index"]:
            if field in data:
                updates.append(f"{field} = ?")
                params.append(data[field])
                
        if not updates:
            return jsonify({"error": "No fields to update"}), 400
            
        params.append(stop_id)
        cursor.execute(f"UPDATE stops SET {', '.join(updates)} WHERE id = ?", tuple(params))
        conn.commit()
        
        cursor.execute("SELECT * FROM stops WHERE id = ?", (stop_id,))
        return jsonify(row_to_dict(cursor.fetchone())), 200
    finally:
        conn.close()

@trips_bp.route("/stops/<int:stop_id>", methods=["DELETE"])
@require_auth
def delete_stop(stop_id):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT trips.user_id FROM stops 
            JOIN trips ON trips.id = stops.trip_id 
            WHERE stops.id = ?
        ''', (stop_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Stop not found"}), 404
        if row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute("DELETE FROM stops WHERE id = ?", (stop_id,))
        conn.commit()
        return jsonify({"message": "Stop deleted"}), 200
    finally:
        conn.close()

@trips_bp.route("/stops/<int:stop_id>/activities", methods=["POST"])
@require_auth
def create_activity(stop_id):
    data = request.get_json() or {}
    name = data.get("name")
    if not name:
        return jsonify({"error": "name is required"}), 400
        
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT trips.user_id FROM stops 
            JOIN trips ON trips.id = stops.trip_id 
            WHERE stops.id = ?
        ''', (stop_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Stop not found"}), 404
        if row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute('''
            INSERT INTO activities (stop_id, name, time_of_day, estimated_cost, activity_type, description)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            stop_id, 
            name, 
            data.get("time_of_day"), 
            data.get("estimated_cost", 0), 
            data.get("activity_type", "sightseeing"), 
            data.get("description")
        ))
        activity_id = cursor.lastrowid
        conn.commit()
        
        cursor.execute("SELECT * FROM activities WHERE id = ?", (activity_id,))
        return jsonify(row_to_dict(cursor.fetchone())), 201
    finally:
        conn.close()

@trips_bp.route("/activities/<int:activity_id>", methods=["DELETE"])
@require_auth
def delete_activity(activity_id):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT trips.user_id FROM activities
            JOIN stops ON stops.id = activities.stop_id
            JOIN trips ON trips.id = stops.trip_id 
            WHERE activities.id = ?
        ''', (activity_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Activity not found"}), 404
        if row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute("DELETE FROM activities WHERE id = ?", (activity_id,))
        conn.commit()
        return jsonify({"message": "Activity deleted"}), 200
    finally:
        conn.close()

@trips_bp.route("/trips/<int:trip_id>/budget", methods=["GET"])
@require_auth
def get_budget(trip_id):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM trips WHERE id = ?", (trip_id,))
        trip_row = cursor.fetchone()
        if not trip_row:
            return jsonify({"error": "Trip not found"}), 404
        if trip_row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute('''
            SELECT activity_type, SUM(estimated_cost) as total
            FROM activities 
            JOIN stops ON stops.id = activities.stop_id
            WHERE stops.trip_id = ?
            GROUP BY activity_type
        ''', (trip_id,))
        breakdown_rows = cursor.fetchall()
        
        breakdown = {row["activity_type"]: row["total"] for row in breakdown_rows}
        total_estimated = sum(breakdown.values())
        
        days = 0
        if trip_row["start_date"] and trip_row["end_date"]:
            try:
                start = datetime.datetime.strptime(trip_row["start_date"], "%Y-%m-%d")
                end = datetime.datetime.strptime(trip_row["end_date"], "%Y-%m-%d")
                days = (end - start).days + 1
            except ValueError:
                pass
                
        cursor.execute('''
            SELECT stops.day_number, stops.city_name, SUM(activities.estimated_cost) as total
            FROM stops
            LEFT JOIN activities ON activities.stop_id = stops.id
            WHERE stops.trip_id = ?
            GROUP BY stops.id
            ORDER BY stops.day_number
        ''', (trip_id,))
        
        by_day = []
        for row in cursor.fetchall():
            by_day.append({
                "day": row["day_number"],
                "city": row["city_name"],
                "total": row["total"] or 0
            })
            
        total_budget = trip_row["total_budget"] or 0
        
        return jsonify({
            "total_estimated": total_estimated,
            "trip_budget": total_budget,
            "remaining": total_budget - total_estimated,
            "over_budget": total_estimated > total_budget,
            "avg_per_day": total_estimated / days if days > 0 else 0,
            "breakdown": breakdown,
            "by_day": by_day
        }), 200
    finally:
        conn.close()

@trips_bp.route("/trips/<int:trip_id>/checklist", methods=["GET"])
@require_auth
def get_checklist(trip_id):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM trips WHERE id = ?", (trip_id,))
        trip_row = cursor.fetchone()
        if not trip_row:
            return jsonify({"error": "Trip not found"}), 404
        if trip_row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute("SELECT * FROM checklist_items WHERE trip_id = ?", (trip_id,))
        items = [row_to_dict(row) for row in cursor.fetchall()]
        
        categories = {}
        for item in items:
            cat = item["category"]
            if cat not in categories:
                categories[cat] = []
            categories[cat].append({
                "id": item["id"],
                "item_name": item["item_name"],
                "is_packed": item["is_packed"]
            })
            
        return jsonify({"categories": categories}), 200
    finally:
        conn.close()

@trips_bp.route("/trips/<int:trip_id>/checklist", methods=["POST"])
@require_auth
def create_checklist_item(trip_id):
    data = request.get_json() or {}
    item_name = data.get("item_name")
    if not item_name:
        return jsonify({"error": "item_name is required"}), 400
        
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM trips WHERE id = ?", (trip_id,))
        trip_row = cursor.fetchone()
        if not trip_row:
            return jsonify({"error": "Trip not found"}), 404
        if trip_row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute('''
            INSERT INTO checklist_items (trip_id, category, item_name)
            VALUES (?, ?, ?)
        ''', (trip_id, data.get("category", "General"), item_name))
        item_id = cursor.lastrowid
        conn.commit()
        
        cursor.execute("SELECT * FROM checklist_items WHERE id = ?", (item_id,))
        return jsonify(row_to_dict(cursor.fetchone())), 201
    finally:
        conn.close()

@trips_bp.route("/checklist/<int:item_id>", methods=["PUT"])
@require_auth
def update_checklist_item(item_id):
    data = request.get_json() or {}
    
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT trips.user_id FROM checklist_items
            JOIN trips ON trips.id = checklist_items.trip_id
            WHERE checklist_items.id = ?
        ''', (item_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Item not found"}), 404
        if row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        updates = []
        params = []
        for field in ["is_packed", "item_name", "category"]:
            if field in data:
                updates.append(f"{field} = ?")
                params.append(data[field])
                
        if not updates:
            return jsonify({"error": "No fields to update"}), 400
            
        params.append(item_id)
        cursor.execute(f"UPDATE checklist_items SET {', '.join(updates)} WHERE id = ?", tuple(params))
        conn.commit()
        
        cursor.execute("SELECT * FROM checklist_items WHERE id = ?", (item_id,))
        return jsonify(row_to_dict(cursor.fetchone())), 200
    finally:
        conn.close()

@trips_bp.route("/checklist/<int:item_id>", methods=["DELETE"])
@require_auth
def delete_checklist_item(item_id):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT trips.user_id FROM checklist_items
            JOIN trips ON trips.id = checklist_items.trip_id
            WHERE checklist_items.id = ?
        ''', (item_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Item not found"}), 404
        if row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute("DELETE FROM checklist_items WHERE id = ?", (item_id,))
        conn.commit()
        return jsonify({"message": "Item deleted"}), 200
    finally:
        conn.close()

@trips_bp.route("/trips/<int:trip_id>/notes", methods=["GET"])
@require_auth
def get_notes(trip_id):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM trips WHERE id = ?", (trip_id,))
        trip_row = cursor.fetchone()
        if not trip_row:
            return jsonify({"error": "Trip not found"}), 404
        if trip_row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute("SELECT * FROM trip_notes WHERE trip_id = ? ORDER BY created_at DESC", (trip_id,))
        notes = [row_to_dict(row) for row in cursor.fetchall()]
        return jsonify(notes), 200
    finally:
        conn.close()

@trips_bp.route("/trips/<int:trip_id>/notes", methods=["POST"])
@require_auth
def create_note(trip_id):
    data = request.get_json() or {}
    content = data.get("content")
    if not content:
        return jsonify({"error": "content is required"}), 400
        
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM trips WHERE id = ?", (trip_id,))
        trip_row = cursor.fetchone()
        if not trip_row:
            return jsonify({"error": "Trip not found"}), 404
        if trip_row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute('''
            INSERT INTO trip_notes (trip_id, stop_id, content)
            VALUES (?, ?, ?)
        ''', (trip_id, data.get("stop_id"), content))
        note_id = cursor.lastrowid
        conn.commit()
        
        cursor.execute("SELECT * FROM trip_notes WHERE id = ?", (note_id,))
        return jsonify(row_to_dict(cursor.fetchone())), 201
    finally:
        conn.close()

@trips_bp.route("/notes/<int:note_id>", methods=["DELETE"])
@require_auth
def delete_note(note_id):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT trips.user_id FROM trip_notes
            JOIN trips ON trips.id = trip_notes.trip_id
            WHERE trip_notes.id = ?
        ''', (note_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Note not found"}), 404
        if row["user_id"] != g.user_id:
            return jsonify({"error": "Forbidden"}), 403
            
        cursor.execute("DELETE FROM trip_notes WHERE id = ?", (note_id,))
        conn.commit()
        return jsonify({"message": "Note deleted"}), 200
    finally:
        conn.close()

@trips_bp.route("/cities", methods=["GET"])
def get_cities():
    """Return all cities — used by the frontend SPA city grid."""
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM cities ORDER BY popularity_score DESC LIMIT 50")
        cities = [row_to_dict(row) for row in cursor.fetchall()]
        return jsonify(cities), 200
    finally:
        conn.close()

@trips_bp.route("/cities/search", methods=["GET"])
def search_cities():
    q = request.args.get("q", "")
    region = request.args.get("region")
    
    conn = get_db()
    try:
        cursor = conn.cursor()
        query = "SELECT * FROM cities WHERE (name LIKE ? OR country LIKE ?)"
        params = [f"%{q}%", f"%{q}%"]
        
        if region:
            query += " AND region = ?"
            params.append(region)
            
        query += " LIMIT 20"
        cursor.execute(query, tuple(params))
        
        cities = [row_to_dict(row) for row in cursor.fetchall()]
        return jsonify(cities), 200
    finally:
        conn.close()

@trips_bp.route("/cities/popular", methods=["GET"])
def popular_cities():
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT city_name, COUNT(*) as trip_count 
            FROM stops 
            GROUP BY city_name 
            ORDER BY trip_count DESC 
            LIMIT 10
        ''')
        popular = [row_to_dict(row) for row in cursor.fetchall()]
        
        if not popular:
            cursor.execute("SELECT name as city_name, popularity_score as trip_count FROM cities ORDER BY popularity_score DESC LIMIT 10")
            popular = [row_to_dict(row) for row in cursor.fetchall()]
            
        return jsonify(popular), 200
    finally:
        conn.close()

@trips_bp.route("/activities/search", methods=["GET"])
def search_activities():
    city = request.args.get("city")
    act_type = request.args.get("type")
    
    conn = get_db()
    try:
        cursor = conn.cursor()
        query = '''
            SELECT activities.* 
            FROM activities
            JOIN stops ON stops.id = activities.stop_id
            WHERE 1=1
        '''
        params = []
        
        if city:
            query += " AND stops.city_name = ?"
            params.append(city)
            
        if act_type:
            query += " AND activities.activity_type = ?"
            params.append(act_type)
            
        query += " LIMIT 30"
        cursor.execute(query, tuple(params))
        
        activities = [row_to_dict(row) for row in cursor.fetchall()]
        return jsonify(activities), 200
    finally:
        conn.close()

@trips_bp.route("/dashboard", methods=["GET"])
@require_auth
def get_dashboard():
    conn = get_db()
    try:
        cursor = conn.cursor()
        
        cursor.execute("SELECT name, email FROM users WHERE id = ?", (g.user_id,))
        user_info = row_to_dict(cursor.fetchone())
        
        cursor.execute("SELECT COUNT(*) FROM trips WHERE user_id = ?", (g.user_id,))
        total_trips = cursor.fetchone()[0]
        
        today = datetime.datetime.now().strftime("%Y-%m-%d")
        cursor.execute('''
            SELECT * FROM trips 
            WHERE user_id = ? AND start_date >= ?
            ORDER BY start_date ASC
            LIMIT 3
        ''', (g.user_id, today))
        upcoming_trips = [row_to_dict(row) for row in cursor.fetchall()]
        
        cursor.execute('''
            SELECT * FROM trips 
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 2
        ''', (g.user_id,))
        recent_trips = [row_to_dict(row) for row in cursor.fetchall()]
        
        cursor.execute("SELECT SUM(total_budget) FROM trips WHERE user_id = ?", (g.user_id,))
        total_budget_planned = cursor.fetchone()[0] or 0
        
        cursor.execute('''
            SELECT COUNT(DISTINCT city_name) 
            FROM stops 
            JOIN trips ON trips.id = stops.trip_id 
            WHERE trips.user_id = ?
        ''', (g.user_id,))
        cities_in_plans = cursor.fetchone()[0]
        
        return jsonify({
            "user": user_info,
            "total_trips": total_trips,
            "upcoming_trips": upcoming_trips,
            "recent_trips": recent_trips,
            "total_budget_planned": total_budget_planned,
            "cities_in_plans": cities_in_plans
        }), 200
    finally:
        conn.close()
