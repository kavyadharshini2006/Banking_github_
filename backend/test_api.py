
import requests
import re
import uuid
from getpass import getpass

BASE = "http://127.0.0.1:8000"
s = requests.Session()
s.timeout = 30

passed = 0
failed = 0
skipped = 0

admin_token = None
user_token = None
user_id = None
ticket_id = None
prediction_id = None

temp_email = "bgtest_" + uuid.uuid4().hex[:8] + "@example.com"


# ---------- COMMON FUNCTIONS ----------

def check(name, response, expected=(200, 201)):
    global passed, failed

    if response.status_code in expected:
        print(f"PASS | {name} | {response.status_code}")
        passed += 1
        return True

    print(f"FAIL | {name} | {response.status_code}")
    print(response.text[:500])
    failed += 1
    return False


def skip(name, reason):
    global skipped
    print(f"SKIP | {name} | {reason}")
    skipped += 1


def request(method, path, **kwargs):
    kwargs.setdefault("timeout", 30)
    return s.request(method, BASE + path, **kwargs)


def captcha():
    r = request("GET", "/captcha")

    if r.status_code != 200:
        raise Exception("CAPTCHA failed")

    data = r.json()
    numbers = re.findall(r"\d+", data.get("question", ""))

    if len(numbers) < 2:
        raise Exception("Cannot read CAPTCHA question")

    answer = str(int(numbers[0]) + int(numbers[1]))

    return data["captcha_id"], answer


def login(email, password, label):
    cid, answer = captcha()

    r = request("POST", "/login", json={
        "email": email,
        "password": password,
        "captcha_id": cid,
        "captcha_answer": answer
    })

    if check(label, r):
        return r.json().get("access_token")

    return None


def find_id(data, key):
    if isinstance(data, dict):
        value = data.get(key)

        if value:
            return str(value)

        for item in data.values():
            result = find_id(item, key)
            if result:
                return result

    if isinstance(data, list):
        for item in data:
            result = find_id(item, key)
            if result:
                return result

    return None


def get_records(data):
    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ["tickets", "alarms", "items", "data", "results"]:
            if isinstance(data.get(key), list):
                return data[key]

    return []


print("\n========== BANKGUARD FULL API TEST ==========")
print("Server:", BASE)

# ---------- ROUTE REGISTRATION ----------

print("\n========== ROUTE REGISTRATION ==========")

expected_routes = [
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
    ("GET", "/health")
]

try:
    r = request("GET", "/openapi.json")

    if check("OpenAPI", r):
        paths = r.json().get("paths", {})
        actual_count = sum(
            1 for path, methods in paths.items()
            for method in methods
            if method.lower() in [
                "get", "post", "put", "patch", "delete"
            ]
        )

        print("Registered endpoints:", actual_count)

        for method, path in expected_routes:
            if method.lower() in paths.get(path, {}):
                print("PASS |", method, path)
                passed += 1
            else:
                print("FAIL | Missing", method, path)
                failed += 1

        if actual_count == 25:
            print("PASS | Exactly 25 endpoints")
            passed += 1
        else:
            print("FAIL | Expected 25, found", actual_count)
            failed += 1

except Exception as e:
    print("FAIL | OpenAPI:", e)
    failed += 1


# ---------- PUBLIC ENDPOINTS ----------

print("\n========== PUBLIC ENDPOINTS ==========")

try:
    check("Health", request("GET", "/health"))
    check("CAPTCHA", request("GET", "/captcha"))
except Exception as e:
    print("Public endpoint error:", e)


# ---------- ADMIN LOGIN ----------

print("\n========== ADMIN LOGIN ==========")

admin_email = input("Admin email: ")
admin_password = getpass("Admin password: ")

try:
    admin_token = login(
        admin_email,
        admin_password,
        "Admin Login"
    )
except Exception as e:
    print("Login error:", e)

if not admin_token:
    print("Admin login failed. Stopping tests.")
    raise SystemExit

admin_headers = {
    "Authorization": "Bearer " + admin_token
}


# ---------- TEMPORARY USER SIGNUP ----------

print("\n========== USER SIGNUP ==========")

try:
    cid, answer = captcha()

    r = request("POST", "/signup", json={
        "name": "BANKGUARD Test User",
        "email": temp_email,
        "password": "BgTest@12345",
        "captcha_id": cid,
        "captcha_answer": answer
    })

    if check("Temporary Signup", r):
        user_id = r.json().get("user_id")

        if not user_id:
            user_id = find_id(r.json(), "id")

        print("Temporary user ID:", user_id)

except Exception as e:
    print("Signup error:", e)


# ---------- USER LOGIN ----------

print("\n========== USER LOGIN ==========")

if user_id:
    user_token = login(
        temp_email,
        "BgTest@12345",
        "Temporary User Login"
    )

if not user_token:
    skip("User tests", "Temporary user login unavailable")

user_headers = (
    {"Authorization": "Bearer " + user_token}
    if user_token else {}
)


# ---------- PROFILE ----------

print("\n========== PROFILE TESTS ==========")

if user_token:
    check("Get Profile", request(
        "GET", "/profile", headers=user_headers
    ))

    check("Update Profile", request(
        "PUT", "/profile",
        headers=user_headers,
        json={"name": "BANKGUARD Updated User"}
    ))

    check("Normal User Admin Restriction", request(
        "GET", "/admin/users",
        headers=user_headers
    ), (403,))

else:
    skip("Profile Tests", "No user token")


# ---------- TICKET CREATION ----------

print("\n========== TICKET TESTS ==========")

ticket_data = {
    "created_date": "2026-12-29",
    "created_hour": 14,
    "created_day_of_week": "Tuesday",
    "created_during_business_hours": "Yes",
    "ticket_type": "Incident",
    "ticket_category": "Application",
    "affected_system": "Core Banking",
    "priority": "High",
    "sla_resolution_target_hrs": 4,
    "impact_level": "High",
    "affected_users_count": 10,
    "requestor_department": "IT",
    "requestor_seniority": "Manager",
    "vip_flag": "No",
    "is_regulatory_compliance_related": "No",
    "description_word_count": 15,
    "attachments_count": 0,
    "requires_vendor_involvement": "No",
    "requires_change_approval": "No",
    "resolution_team_region": "Chennai",
    "known_issue_flag": "No",
    "agent_queue_depth_at_creation": 5,
    "change_freeze_period": "No",
    "holiday_week_flag": "No",
    "related_incident_count": 0
}

if user_token:

    r = request(
        "POST", "/tickets",
        headers=user_headers,
        json=ticket_data
    )

    if check("Create Ticket", r):
        print("CREATE TICKET RESPONSE:", r.json())
        ticket_id = find_id(r.json(), "ticket_id")
        print("EXTRACTED TICKET ID:", ticket_id)

    # Get the user's ticket list
    r = request("GET", "/tickets", headers=user_headers)

    if check("Get My Tickets", r):

        if not ticket_id:
            ticket_id = find_id(r.json(), "ticket_id")

        print("TICKET LIST RESPONSE:", r.json())

    if ticket_id:
        print("Ticket ID used:", ticket_id)

        check("Get Ticket Detail", request(
            "GET",
            "/tickets/" + ticket_id,
            headers=user_headers
        ))
    else:
        skip("Get Ticket Detail", "Ticket ID unavailable")
        print("Ticket creation/list responses must be inspected.")

else:
    skip("Ticket Tests", "No user token")


# ---------- ISSUE ANALYZER ----------

print("\n========== ISSUE ANALYZER ==========")

if user_token:
    r = request(
        "POST", "/issues/analyze",
        headers=user_headers,
        json={
            "title": "BANKGUARD Test " + uuid.uuid4().hex[:6],
            "description": "Banking application error requires investigation"
        }
    )

    check("Issue Analyzer", r)

else:
    skip("Issue Analyzer", "No user token")


# ---------- ML PREDICTION ----------

print("\n========== ML PREDICTION ==========")

if user_token:

    r = request(
        "POST", "/predict",
        headers=user_headers,
        json=ticket_data
    )

    if check("ML Prediction", r):
        prediction_id = find_id(r.json(), "prediction_id")

    if prediction_id:
        check("Prediction Detail", request(
            "GET",
            "/predictions/" + prediction_id,
            headers=user_headers
        ))
    else:
        skip("Prediction Detail", "Prediction ID unavailable")

    check("Prediction History", request(
        "GET", "/history", headers=user_headers
    ))

else:
    skip("ML Tests", "No user token")


# ---------- ADMIN ENDPOINTS ----------

print("\n========== ADMIN TESTS ==========")

check("Admin Ticket List", request(
    "GET", "/admin/tickets", headers=admin_headers
))

check("Admin User List", request(
    "GET", "/admin/users", headers=admin_headers
))

if user_id:

    check("Admin User Detail", request(
        "GET",
        f"/admin/users/{user_id}",
        headers=admin_headers
    ))

    check("Disable Test User", request(
        "PATCH",
        f"/admin/users/{user_id}/status",
        headers=admin_headers,
        json={"is_active": False}
    ))

    check("Reactivate Test User", request(
        "PATCH",
        f"/admin/users/{user_id}/status",
        headers=admin_headers,
        json={"is_active": True}
    ))

if ticket_id:
    check("Admin Update Ticket", request(
        "PATCH",
        "/admin/tickets/" + ticket_id,
        headers=admin_headers,
        json={"status": "Under Review"}
    ))
else:
    skip("Admin Update Ticket", "Ticket ID unavailable")

check("Admin Dashboard", request(
    "GET", "/admin/dashboard", headers=admin_headers
))

check("SLA Report", request(
    "GET", "/admin/reports/sla", headers=admin_headers
))


# ---------- ALARM TESTS ----------

print("\n========== ALARM TESTS ==========")

r = request("GET", "/alarms", headers=admin_headers)

if check("Get Alarms", r):

    print("ALARM RESPONSE:", r.text[:3000])

    alarm_records = get_records(r.json())
    alarm_id = find_id(alarm_records, "alarm_id")

    if alarm_id:
        print("EXTRACTED ALARM ID:", alarm_id)

        check("Mark Alarm Read", request(
            "PATCH",
            f"/alarms/{alarm_id}/read",
            headers=admin_headers
        ))
    else:
        skip("Mark Alarm Read", "No alarm ID found in response")

else:
    skip("Mark Alarm Read", "Could not retrieve alarms")


# ---------- PASSWORD TESTS ----------

print("\n========== PASSWORD TESTS ==========")

if user_id:

    r = request("POST", "/password", json={
        "mode": "forgot",
        "email": temp_email
    })

    reset_token = None

    if check("Forgot Password", r):
        reset_token = r.json().get("reset_token")

    if reset_token:

        r = request("POST", "/password", json={
            "mode": "reset",
            "reset_token": reset_token,
            "new_password": "BgReset@12345"
        })

        if check("Reset Password", r):

            new_token = login(
                temp_email,
                "BgReset@12345",
                "Login After Reset"
            )

            if new_token:

                new_headers = {
                    "Authorization": "Bearer " + new_token
                }

                r = request(
                    "POST", "/password",
                    headers=new_headers,
                    json={
                        "mode": "change",
                        "current_password": "BgReset@12345",
                        "new_password": "BgChanged@12345"
                    }
                )

                if check("Change Password", r):
                    login(
                        temp_email,
                        "BgChanged@12345",
                        "Login After Password Change"
                    )

    else:
        skip("Reset Password", "Reset token unavailable")

else:
    skip("Password Tests", "No temporary user")


# ---------- LOGOUT ----------

print("\n========== LOGOUT ==========")

if user_token:
    check("User Logout", request(
        "POST", "/logout", headers=user_headers
    ))
else:
    skip("User Logout", "No user token")

check("Admin Logout", request(
    "POST", "/logout", headers=admin_headers
))


# ---------- CLEANUP ----------

print("\n========== CLEANUP ==========")

if user_id:
    check("Delete Temporary User", request(
        "DELETE",
        f"/admin/users/{user_id}",
        headers=admin_headers
    ))
else:
    skip("Delete Temporary User", "No temporary user created")


# ---------- FINAL REPORT ----------

print("\n========== BANKGUARD FINAL REPORT ==========")
print("Passed :", passed)
print("Failed :", failed)
print("Skipped:", skipped)
print("Total  :", passed + failed + skipped)

if failed == 0 and skipped == 0:
    print("\nALL TESTS PASSED")
elif failed == 0:
    print("\nNO FAILURES, BUT SOME TESTS WERE SKIPPED")
else:
    print("\nSOME TESTS FAILED - CHECK DETAILS")

print("Temporary email:", temp_email)
print("============================================")
