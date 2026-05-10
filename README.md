# Traveloop Backend

## Local Setup

1. Create a virtual environment and activate it
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows use `venv\Scripts\activate`
   ```

2. Install dependencies
   ```bash
   pip install -r requirements.txt
   ```

3. Setup environment variables
   ```bash
   cp .env.example .env
   # Add your real API keys in .env
   ```

4. Run the application
   ```bash
   python app.py
   ```

## Test Commands (cURL)

**Health check**
```bash
curl http://localhost:5000/api/health
```

**Register**
```bash
curl -X POST http://localhost:5000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"name":"Test User","email":"test@test.com","password":"123456"}'
```

**Login**
```bash
curl -X POST http://localhost:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@test.com","password":"123456"}'
```

**Create trip (replace TOKEN)**
```bash
curl -X POST http://localhost:5000/api/trips \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer TOKEN" \
  -d '{"name":"My Goa Trip","start_date":"2025-06-15","total_budget":30000}'
```

**AI generate trip (replace TOKEN)**
```bash
curl -X POST http://localhost:5000/api/ai/generate-trip \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer TOKEN" \
  -d '{"destinations":["Goa"],"days":3,"budget":25000}'
```

**Weather test**
```bash
curl "http://localhost:5000/api/weather?city=Mumbai"
```

**Cities search**
```bash
curl "http://localhost:5000/api/cities/search?q=goa"
```
