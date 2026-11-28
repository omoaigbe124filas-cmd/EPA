import streamlit as st
import pandas as pd
from datetime import datetime

st.set_page_config(page_title="Excellent SSMS", page_icon="🎓", layout="wide")

# --- BRANDING ---
st.markdown("""
<style>
.main { background-color: #F7F9FF; }
.stButton>button { background-color: #7A4A91; color: white; border-radius: 12px; }
h1,h2,h3 { color: #1A3A5A; font-family: Montserrat, sans-serif; }
</style>
""", unsafe_allow_html=True)

# --- SESSION STATE ---
if "users" not in st.session_state:
    st.session_state.users = [
        {"name":"Proprietor","email":"proprietor@test.com","password":"12345678","role":"Proprietor"},
        {"name":"Principal","email":"principal@test.com","password":"12345678","role":"Principal"},
        {"name":"Admin","email":"admin@test.com","password":"12345678","role":"Admin"},
        {"name":"Accountant","email":"accountant@test.com","password":"12345678","role":"Accountant"},
        {"name":"Teacher Musa","email":"teacher@test.com","password":"12345678","role":"Teacher"},
        {"name":"Librarian","email":"librarian@test.com","password":"12345678","role":"Librarian"},
        {"name":"Receptionist","email":"reception@test.com","password":"12345678","role":"Receptionist"},
        {"name":"Parent Aisha","email":"parent@test.com","password":"12345678","role":"Parent"},
    ]
if "pupils" not in st.session_state:
    st.session_state.pupils = [
        {"Name":"Aisha Bello","Class":"Primary 3","Parent":"Parent Aisha","Fees Owed":15000,"Paid":35000,"Attendance":"92%"},
        {"Name":"Musa Abdullahi","Class":"Nursery 2","Parent":"Parent Aisha","Fees Owed":0,"Paid":40000,"Attendance":"98%"},
        {"Name":"Fatima Musa","Class":"Primary 1","Parent":"Parent Aisha","Fees Owed":5000,"Paid":25000,"Attendance":"88%"},
    ]
if "messages" not in st.session_state:
    st.session_state.messages = [
        {"From":"Accountant","To":"Proprietor","Msg":"Receipt #001 for Aisha - N35,000 - Please approve","Time":"10:02"},
        {"From":"Teacher Musa","To":"Principal","Msg":"Primary 3 results ready for approval","Time":"09:30"},
    ]
if "logged" not in st.session_state:
    st.session_state.logged = None

# --- MESSAGING RULES ---
RULES = {
    "Proprietor": ["Proprietor","Proprietress","Principal","Admin","Accountant","Teacher","Librarian","Receptionist","Parent"],
    "Proprietress": ["Proprietor","Proprietress","Principal","Admin","Accountant","Teacher","Librarian","Receptionist","Parent"],
    "Principal": ["Proprietor","Admin","Accountant","Teacher","Librarian","Receptionist"],
    "Admin": ["Proprietor","Principal","Teacher","Accountant","Receptionist"],
    "Accountant": ["Proprietor","Proprietress","Principal","Admin"],
    "Teacher": ["Proprietor","Proprietress","Principal","Teacher","Admin"],
    "Librarian": ["Proprietor","Principal","Admin"],
    "Receptionist": ["Proprietor","Principal","Admin"],
    "Parent": ["Proprietor","Proprietress"],
}

# --- LANDING / LOGIN ---
if not st.session_state.logged:
    st.title("🎓 EXCELLENT POSTERITY ACADEMY")
    st.subheader("Excellent SSMS - Excellent Smart School Management System")
    st.write("**Motto:** Excellent Education for tomorrow's leaders | 📍 Behind Jummat Mosque, Along Tarrasa Road, Birnin Kebbi | 📞 08037980447 / 08060900028")
    st.info("Classes: Creche • Nursery • Primary • JSS coming next session")
    
    tab1, tab2, tab3 = st.tabs(["🔐 Login","🤖 AI Receptionist","ℹ️ About"])
    with tab1:
        email = st.text_input("Email", value="proprietor@test.com")
        pwd = st.text_input("Password", type="password", value="12345678")
        if st.button("Login"):
            found = [u for u in st.session_state.users if u["email"]==email and u["password"]==pwd]
            if found:
                st.session_state.logged = found[0]
                st.rerun()
            else:
                st.error("Wrong email or password. Try proprietor@test.com / 12345678")
        st.caption("Demo logins: proprietor@test.com, principal@test.com, teacher@test.com, parent@test.com, accountant@test.com — password: 12345678")
    with tab2:
        st.write("**AI Receptionist (Gemini)** — Ask only about Excellent Posterity Academy")
        q = st.text_input("Ask e.g. What are fees for Primary 3?")
        if st.button("Ask Receptionist"):
            if not q:
                st.warning("Type a question")
            elif any(k in q.lower() for k in ["fee","admission","class","location","address","contact","timetable","school"]):
                st.success(f"For '{q}' — Please contact school office. Primary fees: N40,000/term, Nursery: N35,000/term, Creche: N30,000/term. Admission is open. Location: Behind Jummat Mosque, Tarrasa Road, Birnin Kebbi. Call 08037980447. (Connect Gemini API key in Secrets for live AI)")
            else:
                st.warning("Please contact the school office on 08037980447 for that question.")
    with tab3:
        st.write("Excellent SSMS manages pupils, fees, results, library, messaging, documents — all in one place. Built for phone + laptop.")
    st.stop()

# --- LOGGED IN ---
user = st.session_state.logged
st.sidebar.title(f"👋 {user['name']}")
st.sidebar.write(f"Role: **{user['role']}** | {user['email']}")
if st.sidebar.button("Logout"):
    st.session_state.logged = None
    st.rerun()

st.title(f"Excellent SSMS — {user['role']} Dashboard")
menu = st.sidebar.radio("Go to", ["Dashboard","Pupils","Fees & Bookkeeping","Messaging","Results","Library & Reception","Announcements"])

if menu == "Dashboard":
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Total Pupils", len(st.session_state.pupils))
    c2.metric("Fees Collected", "₦100,000")
    c3.metric("Debtors", "₦20,000")
    c4.metric("Staff", len(st.session_state.users))
    st.success(f"Welcome {user['name']} — You are logged in as {user['role']}. Proprietor/Proprietress sees everything.")
    if user["role"] in ["Proprietor","Proprietress"]:
        st.write("**Super Admin View:** All pupils, all staff, all messages, all approvals.")
    st.dataframe(pd.DataFrame(st.session_state.pupils))

elif menu == "Pupils":
    st.subheader("Pupil Registration")
    with st.form("pupil"):
        n = st.text_input("Pupil Full Name")
        cl = st.selectbox("Class", ["Creche","Nursery 1","Nursery 2","Nursery 3","Primary 1","Primary 2","Primary 3","Primary 4","Primary 5","Primary 6","JSS 1","JSS 2","JSS 3"])
        p = st.text_input("Parent Name")
        if st.form_submit_button("Add Pupil"):
            st.session_state.pupils.append({"Name":n,"Class":cl,"Parent":p,"Fees Owed":40000,"Paid":0,"Attendance":"-"})
            st.success(f"Added {n} to {cl}")
    st.dataframe(pd.DataFrame(st.session_state.pupils))

elif menu == "Fees & Bookkeeping":
    st.subheader("Fees & Receipts")
    st.dataframe(pd.DataFrame(st.session_state.pupils))
    pupil = st.selectbox("Select Pupil", [p["Name"] for p in st.session_state.pupils])
    amt = st.number_input("Amount Paid", min_value=0, value=10000)
    if st.button("Generate Receipt"):
        st.success(f"🧾 RECEIPT — {pupil} — ₦{amt:,} — Date: {datetime.now().strftime('%d/%m/%Y')} — Excellent Posterity Academy — Balance updated. (Accountant can send this to Proprietor for approval in Messaging)")
        st.balloons()

elif menu == "Messaging":
    st.subheader("In-App Messaging — Strict Role Rules Applied")
    allowed_roles = RULES.get(user["role"], [])
    st.caption(f"As {user['role']}, you can message: {', '.join(allowed_roles)}")
    # Directory
    directory = [u for u in st.session_state.users if u["role"] in allowed_roles]
    to_name = st.selectbox("Find by Name / Email", [f"{u['name']} — {u['email']} ({u['role']})" for u in directory])
    msg = st.text_area("Message")
    attach = st.file_uploader("Attach Report Card / Receipt / Lesson Note (PDF/Image)")
    if st.button("Send Message"):
        if msg:
            to = to_name.split(" — ")[0]
            st.session_state.messages.append({"From":user["name"],"To":to,"Msg":msg,"Time":datetime.now().strftime("%H:%M")})
            st.success(f"Sent to {to}")
    st.write("### Chat History")
    for m in st.session_state.messages:
        st.write(f"**{m['From']} → {m['To']}** ({m['Time']}): {m['Msg']}")
        if user["role"] in ["Proprietor","Principal"] and "approve" in m["Msg"].lower():
            col1,col2 = st.columns(2)
            if col1.button("✅ Approve", key=f"ap{m['Msg']}"):
                st.success("Approved!")
            if col2.button("❌ Reject", key=f"rj{m['Msg']}"):
                st.error("Rejected!")

elif menu == "Results":
    st.subheader("Results & Report Card")
    pupil = st.selectbox("Pupil", [p["Name"] for p in st.session_state.pupils])
    test = st.number_input("Test (20)", 0, 20, 15)
    exam = st.number_input("Exam (80)", 0, 80, 60)
    total = test + exam
    st.metric("Total / 100", total)
    st.write(f"Grade: {'A' if total>=70 else 'B' if total>=60 else 'C' if total>=50 else 'D'} | Position: Auto-calculated")
    if st.button("Generate Report Card PDF"):
        st.success(f"Report Card for {pupil} — Total {total}/100 — Ready to download (PDF generation enabled in full version)")

elif menu == "Library & Reception":
    st.subheader("Library")
    st.dataframe(pd.DataFrame([
        {"Book":"Basic English","Author":"A. Musa","Qty":12,"Status":"Available"},
        {"Book":"Maths for Primary","Author":"B. Bello","Qty":8,"Status":"Available"},
        {"Book":"Quran & Moral","Author":"School","Qty":20,"Status":"Available"},
    ]))
    st.subheader("Reception — Visitor Log")
    v = st.text_input("Visitor Name")
    pur = st.text_input("Purpose")
    if st.button("Log Visitor"):
        st.success(f"Logged {v} — {pur} — {datetime.now().strftime('%H:%M')}")

elif menu == "Announcements":
    st.subheader("Announcements")
    if user["role"] in ["Proprietor","Proprietress"]:
        a = st.text_area("New Announcement (Only Proprietor can post)")
        if st.button("Post Announcement"):
            st.success(f"Posted: {a}")
    else:
        st.info("Only Proprietor/Proprietress can post announcements. You can read them here.")
    st.write("📢 **Announcement:** School resumes Monday 8am. Admission for JSS 1 is now open. — Proprietor")
