import sqlite3

def get_db_connection():
    conn = sqlite3.connect("traveloop.db")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                avatar_url TEXT,
                language TEXT DEFAULT 'en',
                created_at TEXT DEFAULT (datetime('now'))
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS trips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                description TEXT,
                cover_photo TEXT,
                start_date TEXT,
                end_date TEXT,
                total_budget REAL DEFAULT 0,
                is_public INTEGER DEFAULT 0,
                public_id TEXT UNIQUE,
                created_at TEXT DEFAULT (datetime('now'))
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS cities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                country TEXT NOT NULL,
                region TEXT,
                cost_index REAL DEFAULT 2000,
                popularity_score INTEGER DEFAULT 0,
                image_url TEXT
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS stops (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                city_id INTEGER REFERENCES cities(id),
                city_name TEXT NOT NULL,
                day_number INTEGER DEFAULT 1,
                arrival_date TEXT,
                departure_date TEXT,
                order_index INTEGER DEFAULT 0
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stop_id INTEGER NOT NULL REFERENCES stops(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                time_of_day TEXT,
                estimated_cost REAL DEFAULT 0,
                activity_type TEXT DEFAULT 'sightseeing',
                description TEXT
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS checklist_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                category TEXT DEFAULT 'General',
                item_name TEXT NOT NULL,
                is_packed INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now'))
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS trip_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                stop_id INTEGER REFERENCES stops(id),
                content TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
        ''')
        
        conn.commit()
    finally:
        conn.close()

def seed_cities():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM cities")
        count = cursor.fetchone()[0]
        
        if count == 0:
            cities_data = [
                ("Mumbai", "India", "West India", 4000, 95),
                ("Delhi", "India", "North India", 3500, 93),
                ("Goa", "India", "West India", 3100, 98),
                ("Jaipur", "India", "Rajasthan", 2800, 90),
                ("Agra", "India", "North India", 2200, 88),
                ("Varanasi", "India", "North India", 1800, 85),
                ("Udaipur", "India", "Rajasthan", 2600, 87),
                ("Kochi", "India", "South India", 2400, 82),
                ("Mysuru", "India", "South India", 2000, 80),
                ("Rishikesh", "India", "North India", 1500, 84),
                ("Darjeeling", "India", "East India", 2000, 78),
                ("Amritsar", "India", "North India", 1800, 82),
                ("Hyderabad", "India", "South India", 2800, 83),
                ("Chennai", "India", "South India", 2600, 80),
                ("Kolkata", "India", "East India", 2200, 79),
                ("Manali", "India", "North India", 2200, 91),
                ("Leh", "India", "North India", 3000, 89),
                ("Coorg", "India", "South India", 2400, 81),
                ("Ooty", "India", "South India", 1900, 77),
                ("Pushkar", "India", "Rajasthan", 1600, 76)
            ]
            
            cursor.executemany("""
                INSERT INTO cities (name, country, region, cost_index, popularity_score)
                VALUES (?, ?, ?, ?, ?)
            """, cities_data)
            conn.commit()
    finally:
        conn.close()

def seed_activities():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM activities")
        count = cursor.fetchone()[0]
        
        if count == 0:
            # Create a dummy user and trip to attach stops and activities
            cursor.execute("INSERT OR IGNORE INTO users (id, name, email, password_hash) VALUES (1, 'System', 'system@traveloop.com', 'none')")
            cursor.execute("INSERT OR IGNORE INTO trips (id, user_id, name) VALUES (1, 1, 'System Seed Trip')")
            
            cursor.execute("SELECT id, name FROM cities")
            cities = cursor.fetchall()
            
            for city in cities:
                city_id = city['id']
                city_name = city['name']
                
                # Create a stop for this city
                cursor.execute("INSERT INTO stops (trip_id, city_id, city_name) VALUES (1, ?, ?)", (city_id, city_name))
                stop_id = cursor.lastrowid
                
                # Add 3 activities based on city
                if city_name == 'Goa':
                    acts = [("Baga Beach sunset", "sightseeing", 0), ("Water sports at Calangute", "adventure", 1200), ("Old Goa churches tour", "culture", 200)]
                elif city_name == 'Mumbai':
                    acts = [("Gateway of India", "sightseeing", 0), ("Marine Drive walk", "sightseeing", 0), ("Street food at Juhu", "food", 500)]
                elif city_name == 'Delhi':
                    acts = [("Red Fort tour", "culture", 500), ("India Gate at night", "sightseeing", 0), ("Chandni Chowk food walk", "food", 800)]
                elif city_name == 'Jaipur':
                    acts = [("Amer Fort elephant ride", "adventure", 1000), ("Hawa Mahal visit", "culture", 200), ("Chokhi Dhani dinner", "food", 1500)]
                else:
                    acts = [(f"{city_name} City Tour", "sightseeing", 500), (f"Local cuisine tasting in {city_name}", "food", 800), (f"{city_name} Museum visit", "culture", 300)]
                
                for act in acts:
                    cursor.execute("INSERT INTO activities (stop_id, name, activity_type, estimated_cost) VALUES (?, ?, ?, ?)", (stop_id, act[0], act[1], act[2]))
            
            conn.commit()
    finally:
        conn.close()
