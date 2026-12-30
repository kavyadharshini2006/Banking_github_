
import streamlit as st
import requests
import pandas as pd

# ==========================================
# BANKGUARD CONFIGURATION
# ==========================================

API_URL = "http://127.0.0.1:8000"

st.set_page_config(
    page_title="BANKGUARD",
    page_icon="🛡️",
    layout="wide"
)

# ==========================================
# SESSION STATE
# ==========================================

defaults = {
    "token": None,
    "user": None,
    "captcha_id": None,
    "captcha_question": None,
    "signup_captcha_id": None,
    "signup_question": None
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ==========================================
# API HELPER
# ==========================================

def api(method, path, data=None):

    headers = {}

    if st.session_state.token:
        headers["Authorization"] = (
            "Bearer " + st.session_state.token
        )

    try:
        response = requests.request(
            method,
            API_URL + path,
            json=data,
            headers=headers,
            timeout=15
        )

        try:
            result = response.json()
        except ValueError:
            result = {}

        return response.status_code, result

    except requests.exceptions.RequestException:
        return 500, {"detail": "Backend connection failed."}


# ==========================================
# CAPTCHA
# ==========================================

def load_captcha(signup=False):

    try:
        response = requests.get(
            API_URL + "/captcha",
            timeout=10
        )

        result = response.json()

        if response.status_code == 200:

            if signup:
                st.session_state.signup_captcha_id = result.get("captcha_id")
                st.session_state.signup_question = result.get("question")
            else:
                st.session_state.captcha_id = result.get("captcha_id")
                st.session_state.captcha_question = result.get("question")

            return True

        return False

    except requests.exceptions.RequestException:
        st.error("Unable to connect to CAPTCHA service.")
        return False


# ==========================================
# LOGIN
# ==========================================

def login(email, password, answer):

    if not st.session_state.captcha_id:
        st.error("Please refresh CAPTCHA.")
        return

    payload = {
        "email": email.strip().lower(),
        "password": password,
        "captcha_id": st.session_state.captcha_id,
        "captcha_answer": str(answer).strip()
    }

    status, result = api("POST", "/login", payload)

    if status == 200:

        st.session_state.token = result["access_token"]

        st.session_state.user = {
            "user_id": result["user_id"],
            "name": result["name"],
            "role": result["role"],
            "email": email.strip().lower()
        }

        st.session_state.captcha_id = None
        st.session_state.captcha_question = None

        st.success("Login successful!")
        st.rerun()

    else:

        error = result.get("detail", "Login failed")

        if status == 401:
            st.error("Invalid email or password.")
        elif status == 400:
            st.error("CAPTCHA incorrect or expired. Try again.")
        else:
            st.error(f"Login failed: {error}")

        st.session_state.captcha_id = None
        st.session_state.captcha_question = None
        st.session_state.login_answer = ""

        load_captcha()


# ==========================================
# LOGOUT
# ==========================================

def logout():

    api("POST", "/logout")

    st.session_state.token = None
    st.session_state.user = None

    st.rerun()


# ==========================================
# LOGIN AND SIGNUP PAGE
# ==========================================

def login_page():

    st.title("🛡️ BANKGUARD")
    st.subheader("Banking IT SLA Risk Management System")

    login_tab, signup_tab = st.tabs(
        ["Login", "Create Account"]
    )

    # LOGIN TAB
    with login_tab:

        st.subheader("User Login")

        if not st.session_state.captcha_id:
            load_captcha()

        email = st.text_input(
            "Email Address",
            key="login_email"
        )

        password = st.text_input(
            "Password",
            type="password",
            key="login_password"
        )

        st.markdown("### Security Verification")

        if st.session_state.captcha_question:
            st.info(st.session_state.captcha_question)
        else:
            st.warning("CAPTCHA unavailable. Refresh it.")

        answer = st.text_input(
            "CAPTCHA Answer",
            key="login_answer"
        )

        col1, col2 = st.columns(2)

        with col1:

            if st.button("Login", use_container_width=True):

                if email and password and answer:
                    login(email, password, answer)
                else:
                    st.warning("Please fill all fields.")

        with col2:

            if st.button("Refresh CAPTCHA", use_container_width=True):

                st.session_state.captcha_id = None
                st.session_state.captcha_question = None
                st.session_state.login_answer = ""

                load_captcha()
                st.rerun()

    # SIGNUP TAB
    with signup_tab:

        st.subheader("Create New Account")

        name = st.text_input(
            "Full Name",
            key="signup_name"
        )

        new_email = st.text_input(
            "Email Address",
            key="signup_email"
        )

        new_password = st.text_input(
            "Create Password",
            type="password",
            key="signup_password"
        )

        if not st.session_state.signup_captcha_id:
            load_captcha(signup=True)

        if st.session_state.signup_question:
            st.info(st.session_state.signup_question)

        signup_answer = st.text_input(
            "Signup CAPTCHA Answer",
            key="signup_answer"
        )

        if st.button("Refresh Signup CAPTCHA"):

            st.session_state.signup_captcha_id = None
            st.session_state.signup_question = None

            load_captcha(signup=True)
            st.rerun()

        if st.button("Create Account"):

            if not all([
                name,
                new_email,
                new_password,
                signup_answer,
                st.session_state.signup_captcha_id
            ]):

                st.warning("Please complete all fields.")

            else:

                payload = {
                    "name": name.strip(),
                    "email": new_email.strip().lower(),
                    "password": new_password,
                    "captcha_id": st.session_state.signup_captcha_id,
                    "captcha_answer": signup_answer.strip()
                }

                status, result = api(
                    "POST",
                    "/signup",
                    payload
                )

                if status in [200, 201]:

                    st.success(
                        "Account created successfully. Please login."
                    )

                    st.session_state.signup_captcha_id = None
                    st.session_state.signup_question = None

                else:

                    st.error(
                        result.get("detail", "Signup failed")
                    )

                    st.session_state.signup_captcha_id = None
                    st.session_state.signup_question = None

                    load_captcha(signup=True)


# ==========================================
# USER DASHBOARD
# ==========================================

def user_dashboard():

    st.title("User Dashboard")

    menu = st.sidebar.radio(
        "Navigation",
        [
            "Overview",
            "Submit Issue",
            "My Tickets",
            "Prediction History",
            "My Profile"
        ]
    )

    # USER OVERVIEW
    if menu == "Overview":

        st.subheader("My Overview")

        status, data = api(
            "GET",
            "/dashboard/summary"
        )

        if status == 200:

            c1, c2, c3, c4 = st.columns(4)

            c1.metric(
                "Total Tickets",
                data.get("total_tickets", 0)
            )

            c2.metric(
                "Predictions",
                data.get("total_predictions", 0)
            )

            c3.metric(
                "High Risk",
                data.get("high_risk", 0)
            )

            c4.metric(
                "Medium Risk",
                data.get("medium_risk", 0)
            )

        else:
            st.error(data.get("detail", "Unable to load overview"))

    # SUBMIT ISSUE
    elif menu == "Submit Issue":

        st.subheader("Report Banking IT Issue")

        title = st.text_input("Issue Title")

        description = st.text_area(
            "Issue Description"
        )

        if st.button("Analyze Issue"):

            if len(title.strip()) < 3 or len(description.strip()) < 10:

                st.warning(
                    "Enter a valid title and description."
                )

            else:

                status, result = api(
                    "POST",
                    "/issues/analyze",
                    {
                        "title": title,
                        "description": description
                    }
                )

                if status in [200, 201]:

                    st.success(
                        "Issue submitted successfully!"
                    )

                    st.json(result)

                else:

                    st.error(
                        result.get("detail", "Submission failed")
                    )

    # MY TICKETS
    elif menu == "My Tickets":

        st.subheader("My Tickets")

        status, data = api(
            "GET",
            "/tickets"
        )

        if status == 200:

            if data:

                st.dataframe(
                    pd.DataFrame(data),
                    use_container_width=True,
                    hide_index=True
                )

            else:

                st.info("No tickets found.")

        else:

            st.error(
                data.get("detail", "Unable to load tickets")
            )

    # PREDICTION HISTORY
    elif menu == "Prediction History":

        st.subheader("Prediction History")

        status, data = api(
            "GET",
            "/history"
        )

        if status == 200:

            if data:

                st.dataframe(
                    pd.DataFrame(data),
                    use_container_width=True,
                    hide_index=True
                )

            else:

                st.info("No predictions found.")

        else:

            st.error(
                data.get("detail", "Unable to load history")
            )

    # USER PROFILE
    elif menu == "My Profile":

        st.subheader("My Profile")

        status, profile = api(
            "GET",
            "/profile"
        )

        if status == 200:

            st.write("Name:", profile.get("name"))
            st.write("Email:", profile.get("email"))
            st.write("Role:", profile.get("role"))

            new_name = st.text_input(
                "Update Name",
                value=profile.get("name", ""),
                key="update_profile_name"
            )

            if st.button("Save Profile"):

                status, result = api(
                    "PUT",
                    "/profile",
                    {"name": new_name}
                )

                if status == 200:

                    st.success("Profile updated.")

                    st.session_state.user["name"] = new_name

                    st.rerun()

                else:

                    st.error(
                        result.get("detail", "Update failed")
                    )


# ==========================================
# ADMIN DASHBOARD
# ==========================================

def admin_dashboard():

    st.title("BANKGUARD - Admin Dashboard")

    menu = st.sidebar.radio(
        "Admin Navigation",
        [
            "Overview",
            "Ticket Management",
            "User Management",
            "SLA Analytics",
            "Alarm Management",
            "My Profile"
        ]
    )

    # ADMIN OVERVIEW
    if menu == "Overview":

        st.subheader("System Overview")

        status, data = api(
            "GET",
            "/dashboard/summary"
        )

        if status == 200:

            st.json(data)

        else:

            st.error(
                data.get("detail", "Unable to load overview")
            )

        status, tickets = api(
            "GET",
            "/admin/tickets"
        )

        if status == 200 and tickets:

            st.subheader("All Tickets")

            st.dataframe(
                pd.DataFrame(tickets),
                use_container_width=True,
                hide_index=True
            )

    # TICKET MANAGEMENT
    elif menu == "Ticket Management":

        st.subheader("Ticket Management")

        status, tickets = api(
            "GET",
            "/admin/tickets"
        )

        if status == 200 and tickets:

            st.markdown("### All Banking IT Tickets")

            st.dataframe(
                pd.DataFrame(tickets),
                use_container_width=True,
                hide_index=True
            )

            st.divider()

            st.markdown("### Update Ticket")

            ticket_ids = [
                str(ticket.get("ticket_id"))
                for ticket in tickets
                if ticket.get("ticket_id")
            ]

            selected_ticket = st.selectbox(
                "Select Ticket ID",
                ticket_ids
            )

            selected_data = next(
                (
                    ticket for ticket in tickets
                    if str(ticket.get("ticket_id")) == selected_ticket
                ),
                {}
            )

            current_status = selected_data.get(
                "status", "Open"
            )

            current_priority = selected_data.get(
                "priority", "Medium"
            )

            current_assigned = selected_data.get(
                "assigned_to"
            ) or ""

            st.write(
                "Current Status:",
                current_status
            )

            st.write(
                "Current Priority:",
                current_priority
            )

            status_options = [
                "Open",
                "In Progress",
                "Resolved",
                "Closed",
                "Needs Admin Review"
            ]

            priority_options = [
                "Low",
                "Medium",
                "High",
                "Critical"
            ]

            new_status = st.selectbox(
                "Update Status",
                status_options,
                index=(
                    status_options.index(current_status)
                    if current_status in status_options
                    else 0
                )
            )

            new_priority = st.selectbox(
                "Update Priority",
                priority_options,
                index=(
                    priority_options.index(current_priority)
                    if current_priority in priority_options
                    else 1
                )
            )

            new_assigned = st.text_input(
                "Assign To",
                value=current_assigned
            )

            if st.button("Save Ticket Changes"):

                status, result = api(
                    "PATCH",
                    f"/admin/tickets/{selected_ticket}",
                    {
                        "status": new_status,
                        "priority": new_priority,
                        "assigned_to": new_assigned
                    }
                )

                if status == 200:

                    st.success(
                        "Ticket updated successfully!"
                    )

                    st.rerun()

                else:

                    st.error(
                        result.get("detail", "Ticket update failed")
                    )

        elif status == 200:

            st.info("No tickets available.")

        else:

            st.error(
                tickets.get("detail", "Unable to load tickets")
            )

    # USER MANAGEMENT
    elif menu == "User Management":

        st.subheader("User Management")

        status, users = api(
            "GET",
            "/admin/users"
        )

        if status == 200:

            if users:

                st.markdown("### Registered Users")

                st.dataframe(
                    pd.DataFrame(users),
                    use_container_width=True,
                    hide_index=True
                )

                st.divider()

                # UPDATE USER STATUS
                st.markdown("### Update Account Status")

                user_ids = [
                    int(user.get("id"))
                    for user in users
                    if user.get("id") is not None
                ]

                if user_ids:

                    selected_user = st.selectbox(
                        "Select User ID",
                        user_ids,
                        key="status_user_id"
                    )

                    active = st.selectbox(
                        "Account Status",
                        ["Active", "Inactive"]
                    )

                    if st.button("Update Account Status"):

                        status, result = api(
                            "PATCH",
                            f"/admin/users/{selected_user}/status",
                            {
                                "is_active": (
                                    1 if active == "Active" else 0
                                )
                            }
                        )

                        if status == 200:

                            st.success(
                                "Account status updated successfully!"
                            )

                            st.rerun()

                        else:

                            st.error(
                                result.get(
                                    "detail",
                                    "Status update failed"
                                )
                            )

                st.divider()

                # DELETE USER
                st.markdown("### Delete User")

                current_user_id = (
                    st.session_state.user.get("user_id")
                )

                deletable_users = [
                    int(user.get("id"))
                    for user in users
                    if user.get("id") is not None
                    and int(user.get("id")) != current_user_id
                ]

                if deletable_users:

                    delete_id = st.selectbox(
                        "Select User ID to Delete",
                        deletable_users,
                        key="delete_user_id"
                    )

                    confirm_delete = st.checkbox(
                        "I confirm that I want to permanently delete this user."
                    )

                    if st.button(
                        "Delete User",
                        type="primary"
                    ):

                        if not confirm_delete:

                            st.warning(
                                "Please confirm before deleting."
                            )

                        else:

                            status, result = api(
                                "DELETE",
                                f"/admin/users/{delete_id}"
                            )

                            if status == 200:

                                st.success(
                                    "User deleted successfully!"
                                )

                                st.rerun()

                            else:

                                st.error(
                                    result.get(
                                        "detail",
                                        "User deletion failed"
                                    )
                                )

                else:

                    st.info(
                        "No other users available to delete."
                    )

            else:

                st.info("No registered users found.")

        else:

            st.error(
                users.get("detail", "Unable to load users")
            )

    # SLA ANALYTICS
    elif menu == "SLA Analytics":

        st.subheader("SLA Risk Distribution")

        status, data = api(
            "GET",
            "/dashboard/risk-distribution"
        )

        if status == 200:

            if data:

                chart_data = pd.DataFrame({
                    "Risk Level": list(data.keys()),
                    "Count": list(data.values())
                })

                st.bar_chart(
                    chart_data.set_index("Risk Level")
                )

                st.dataframe(
                    chart_data,
                    use_container_width=True,
                    hide_index=True
                )

            else:

                st.info("No SLA prediction data available.")

        else:

            st.error(
                data.get("detail", "Unable to load analytics")
            )

    # ALARM MANAGEMENT
    elif menu == "Alarm Management":

        st.subheader("System Alarms")

        status, alarms = api(
            "GET",
            "/alarms"
        )

        if status == 200:

            if alarms:

                st.dataframe(
                    pd.DataFrame(alarms),
                    use_container_width=True,
                    hide_index=True
                )

                st.divider()

                st.markdown("### Mark Alarm as Read")

                alarm_ids = [
                    str(alarm.get("alarm_id"))
                    for alarm in alarms
                    if alarm.get("alarm_id")
                ]

                if alarm_ids:

                    selected_alarm = st.selectbox(
                        "Select Alarm ID",
                        alarm_ids
                    )

                    if st.button("Mark Alarm as Read"):

                        status, result = api(
                            "PATCH",
                            f"/alarms/{selected_alarm}/read"
                        )

                        if status == 200:

                            st.success(
                                "Alarm marked as read."
                            )

                            st.rerun()

                        else:

                            st.error(
                                result.get(
                                    "detail",
                                    "Unable to update alarm"
                                )
                            )

            else:

                st.info("No alarms available.")

        else:

            st.error(
                alarms.get("detail", "Unable to load alarms")
            )

    # ADMIN PROFILE
    elif menu == "My Profile":

        st.subheader("Admin Profile")

        status, profile = api(
            "GET",
            "/profile"
        )

        if status == 200:

            st.write("Name:", profile.get("name"))
            st.write("Email:", profile.get("email"))
            st.write("Role:", profile.get("role"))

            new_name = st.text_input(
                "Update Name",
                value=profile.get("name", ""),
                key="admin_profile_name"
            )

            if st.button("Save Profile"):

                status, result = api(
                    "PUT",
                    "/profile",
                    {"name": new_name}
                )

                if status == 200:

                    st.success("Profile updated.")

                    st.session_state.user["name"] = new_name

                    st.rerun()

                else:

                    st.error(
                        result.get("detail", "Profile update failed")
                    )


# ==========================================
# MAIN APPLICATION
# ==========================================

if st.session_state.token is None:

    login_page()

else:

    user = st.session_state.user or {}

    st.sidebar.title("🛡️ BANKGUARD")

    st.sidebar.write(
        "Welcome,",
        user.get("name", "User")
    )

    st.sidebar.write(
        "Role:",
        user.get("role", "user").upper()
    )

    if st.sidebar.button("Logout"):
        logout()

    if user.get("role") == "admin":

        admin_dashboard()

    else:

        user_dashboard()
