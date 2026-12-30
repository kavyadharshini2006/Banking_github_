
import streamlit as st
import pandas as pd
import requests

# =====================================
# PAGE CONFIGURATION
# =====================================

st.set_page_config(
    page_title="BANKGUARD",
    page_icon="🛡️",
    layout="wide"
)

API_URL = "http://127.0.0.1:8000"

# =====================================
# PROFESSIONAL DARK THEME
# =====================================

st.markdown("""
<style>
.stApp {
    background-color: #0B1220;
    color: #E2E8F0;
}
.block-container {
    padding-top: 2rem;
}
.header {
    background: linear-gradient(120deg, #14243D, #164E63);
    padding: 28px;
    border-radius: 15px;
    border: 1px solid #28516A;
    margin-bottom: 25px;
}
.header h1 {
    color: #FFFFFF;
    font-size: 38px;
    margin: 0;
}
.header p {
    color: #B8D5E5;
    margin-top: 8px;
}
div[data-testid="stMetric"] {
    background: #16243A;
    border: 1px solid #29415D;
    padding: 18px;
    border-radius: 12px;
}
div[data-testid="stMetricLabel"] {
    color: #A9C5D8;
}
div[data-testid="stMetricValue"] {
    color: #FFFFFF;
}
</style>
""", unsafe_allow_html=True)

# =====================================
# SESSION STATE
# =====================================

if "token" not in st.session_state:
    st.session_state.token = None

# =====================================
# LOGIN PAGE
# =====================================

if st.session_state.token is None:

    st.markdown("""
    <div class="header">
        <h1>BANKGUARD</h1>
        <p>Intelligent Banking IT SLA Breach Prediction System</p>
    </div>
    """, unsafe_allow_html=True)

    st.subheader("User Login")

    with st.form("login_form"):
        email = st.text_input("Email Address")
        password = st.text_input("Password", type="password")

        login = st.form_submit_button(
            "Login",
            width="stretch"
        )

    if login:
        try:
            result = requests.post(
                f"{API_URL}/login",
                json={
                    "email": email,
                    "password": password
                },
                timeout=10
            )

            if result.status_code == 200:
                st.session_state.token = result.json()["access_token"]
                st.success("Login successful!")
                st.rerun()
            else:
                st.error("Invalid email or password.")

        except requests.exceptions.RequestException:
            st.error("Cannot connect to backend. Start FastAPI.")

    st.stop()

# =====================================
# FETCH REAL TICKET HISTORY
# =====================================

headers = {
    "Authorization": f"Bearer {st.session_state.token}"
}

try:
    response = requests.get(
        f"{API_URL}/history",
        headers=headers,
        timeout=10
    )

    if response.status_code == 401:
        st.session_state.token = None
        st.error("Session expired. Please login again.")
        st.rerun()

    response.raise_for_status()
    records = response.json()

except requests.exceptions.RequestException as error:
    st.error(f"Backend connection error: {error}")

    if st.button("Logout"):
        st.session_state.token = None
        st.rerun()

    st.stop()

# =====================================
# DASHBOARD HEADER
# =====================================

st.markdown("""
<div class="header">
    <h1>BANKGUARD</h1>
    <p>Banking IT | SLA Risk Monitoring Dashboard</p>
</div>
""", unsafe_allow_html=True)

left, right = st.columns([5, 1])

with left:
    st.caption("LIVE DATA FROM FASTAPI BACKEND")

with right:
    if st.button("Logout", width="stretch"):
        st.session_state.token = None
        st.rerun()

# =====================================
# DATA PROCESSING
# =====================================

df = pd.DataFrame(records)

if df.empty:
    st.warning("No saved ticket records found.")
    st.metric("Total Tickets", 0)

    if st.button("Refresh Dashboard"):
        st.rerun()

    st.stop()

df.rename(columns={
    "ticket_id": "Ticket ID",
    "priority": "Priority",
    "probability": "Probability %",
    "risk": "Risk",
    "solution": "Recommended Solution"
}, inplace=True)

columns = [
    "Ticket ID",
    "Priority",
    "Probability %",
    "Risk",
    "Recommended Solution"
]

if not all(col in df.columns for col in columns):
    st.error("Backend returned unexpected ticket data.")
    st.stop()

df["Probability %"] = pd.to_numeric(
    df["Probability %"], errors="coerce"
)

# =====================================
# KPI CARDS
# =====================================

st.subheader("Ticket Overview")

total = len(df)
high = int((df["Risk"] == "HIGH").sum())
medium = int((df["Risk"] == "MEDIUM").sum())
low = int((df["Risk"] == "LOW").sum())

average = df["Probability %"].mean()

c1, c2, c3, c4, c5 = st.columns(5)

c1.metric("Total Tickets", total)
c2.metric("High Risk", high)
c3.metric("Medium Risk", medium)
c4.metric("Low Risk", low)
c5.metric("Average Probability", f"{average:.1f}%")

st.divider()

# =====================================
# CHARTS
# =====================================

st.subheader("Risk & Priority Analysis")

chart1, chart2 = st.columns(2)

with chart1:
    st.write("SLA Risk Distribution")

    risk_counts = (
        df["Risk"]
        .value_counts()
        .reindex(["HIGH", "MEDIUM", "LOW"], fill_value=0)
    )

    st.bar_chart(risk_counts)

with chart2:
    st.write("Ticket Priority Analysis")

    st.bar_chart(df["Priority"].value_counts())

st.divider()

# =====================================
# FILTERS
# =====================================

st.subheader("Ticket Search & Filters")

f1, f2 = st.columns(2)

with f1:
    selected_risk = st.selectbox(
        "Filter by Risk",
        ["ALL", "HIGH", "MEDIUM", "LOW"]
    )

with f2:
    ticket_search = st.text_input("Search Ticket ID")

filtered = df.copy()

if selected_risk != "ALL":
    filtered = filtered[
        filtered["Risk"] == selected_risk
    ]

if ticket_search:
    filtered = filtered[
        filtered["Ticket ID"].astype(str).str.contains(
            ticket_search, case=False, na=False
        )
    ]

# =====================================
# TICKET HISTORY TABLE
# =====================================

st.subheader("Saved Ticket Records")

st.dataframe(
    filtered[columns],
    width="stretch",
    hide_index=True
)

st.caption(
    f"Showing {len(filtered)} of {total} saved tickets."
)

st.divider()

# =====================================
# RISK RECOMMENDATIONS
# =====================================

st.subheader("Risk Management Recommendations")

if high > 0:
    st.error(f"{high} HIGH risk ticket(s) - Escalate Immediately")

if medium > 0:
    st.warning(f"{medium} MEDIUM risk ticket(s) - Assign Support Team")

if low > 0:
    st.success(f"{low} LOW risk ticket(s) - Regular Monitoring")

st.divider()

# =====================================
# FOOTER
# =====================================

if st.button("Refresh Dashboard", width="stretch"):
    st.rerun()

st.caption(
    "BANKGUARD | Intelligent Ticket Prioritisation "
    "and Delay Attribution for Banking IT"
)
