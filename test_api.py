
import requests
from backend.main import app

BASE_URL = "http://127.0.0.1:8000"

print("\n========== BANKGUARD API TEST ==========\n")

# Check all registered API endpoints
expected = {
    ("GET", "/captcha"),
    ("POST", "/signup"),
    ("POST", "/login"),
    ("POST", "/password"),
    ("POST", "/logout"),
    ("GET", "/profile"),
    ("PUT", "/profile"),
    ("GET", "/tickets"),
    ("POST", "/tickets"),
    ("GET", "/tickets/{ticket_id}"),
    ("POST", "/issues/analyze"),
    ("POST", "/predict"),
    ("GET", "/predictions/{prediction_id}"),
    ("GET", "/history"),
    ("GET", "/admin/tickets"),
    ("PATCH", "/admin/tickets/{ticket_id}"),
    ("GET", "/admin/users"),
    ("GET", "/admin/users/{user_id}"),
    ("DELETE", "/admin/users/{user_id}"),
    ("PATCH", "/admin/users/{user_id}/status"),
    ("GET", "/alarms"),
    ("PATCH", "/alarms/{alarm_id}/read"),
    ("GET", "/admin/dashboard"),
    ("GET", "/admin/reports/sla"),
    ("GET", "/health"),
}

actual = set()

for route in app.routes:
    for method in getattr(route, "methods", set()):
        if method in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
            actual.add((method, route.path))

missing = expected - actual

print("Registered endpoints:", len(expected) - len(missing), "/ 25")

if missing:
    print("\nMISSING ENDPOINTS:")
    for method, path in sorted(missing):
        print("FAIL", method, path)
else:
    print("PASS All 25 endpoints registered")

# Check live backend
try:
    response = requests.get(BASE_URL + "/health", timeout=10)
    print("\nHealth status:", response.status_code)
    print("Response:", response.text)

    if response.status_code == 200:
        print("PASS Backend is running")
    else:
        print("FAIL Backend health check")

except Exception as error:
    print("FAIL Backend connection:", error)

print("\n========== TEST COMPLETED ==========")
