import streamlit as st
import pandas as pd
from datetime import date
import random

st.set_page_config(page_title="Excellent SSMS", page_icon="🎓", layout="wide")
NAVY="#0A1F3D"; GOLD="#D4AF37"
st.markdown(f"""<style>
.stApp{{background:#F5F7FA}} h1,h2,h3{{color:{NAVY}}}
div[data-testid="stMetric"]{{background:white;border-left:5px solid {GOLD};border-radius:12px;padding:10px}}
.stButton>button{{background:{NAVY};color:white;border-radius:10px;width:100%}}
</style>""", unsafe_allow_html=True)

# ---------- HEADER ----------
c1,c2=st.columns([1,4])
with c1:
    try: st.image("badge.jpg", width=110)
    except: st.markdown("🎓")
with c2:
    st.title("EXCELLENT POSTERITY ACADEMY")
    st.markdown("**Excellent SSMS** | Excellent Education for tomorrow's leaders")
    st.caption("Behind Jummat Mosque, Along Tarrasa Road, Birnin Kebbi | 08037980447, 08060900028 | Est. Sept 2024")

# ---------- INIT DATA ----------
if 'pupils' not in st.session_state: st.session_state.pupils=[]
if 'payments' not in st.session_state: st.session_state.payments=[]
if 'results' not in st.session_state: st.session_state.results=[]
if 'messages' not in st.session_state: st.session_state.messages=[]
if 'announcements' not in st.session_state: st.session_state.announcements=["Welcome to Excellent Posterity Academy - New Term Begins!"]
if 'staff' not in st.session_state: st.session_state.staff=[{"Name":"Mr. Musa","Role":"Teacher","Phone":"08030000001","Salary":50000},{"Name":"Mrs. Aisha","Role":"Accountant","Phone":"08030000002","Salary":60000}]
if 'books' not in st.session_state: st.session_state.books=[{"Title":"New Oxford English","Status":"Available"},{"Title":"Primary Maths","Status":"Available"},{"Title":"Science Explorer","Status":"Borrowed"}]
if 'attendance' not in st.session_state: st.session_state.attendance=[]
if 'timetable' not in st.session_state: st.session_state.timetable=[{"Day":"Monday","Period 1":"English","Period 2":"Maths","Period 3":"Science","Period 4":"Social Studies","Period 5":"Computer","Period 6":"CRS"}]

FEES={"Creche":15000,"Nursery 1":18000,"Nursery 2":18000,"Nursery 3":20000,"Primary 1":25000,"Primary 2":25000,"Primary 3":27000,"Primary 4":27000,"Primary 5":30000,"Primary 6":30000}
CLASSES=list(FEES.keys())
SUBJECTS=["English","Maths","Science","Social Studies","CRS/IRS","Computer","Verbal Reasoning","Quantitative Reasoning"]
USERS={"proprietor@test.com":("12345678","Proprietor"),"principal@test.com":("12345678","Principal"),"admin@test.com":("12345678","Admin"),"accountant@test.com":("12345678","Accountant"),"teacher@test.com":("12345678","Teacher"),"parent@test.com":("12345678","Parent")}

# ---------- LOGIN ----------
if 'user' not in st.session_state:
    st.subheader("🔐 Login")
    try: st.image("badge.jpg", width=150)
    except: pass
    email=st.text_input("Email"); pwd=st.text_input("Password", type="password")
    if st.button("Login"):
        if email in USERS and USERS[email][0]==pwd:
            st.session_state.user=email; st.session_state.role=USERS[email][1]; st.rerun()
        else: st.error("Wrong login. Try proprietor@test.com / 12345678")
    st.info("Demo Logins: proprietor@test.com / principal@test.com / admin@test.com / accountant@test.com / teacher@test.com / parent@test.com | Password for all: 12345678")
    st.stop()

role=st.session_state.role
st.sidebar.markdown(f"👤 **{st.session_state.user}**\n\nRole: **{role}**")
if st.sidebar.button("Logout"): del st.session_state.user; st.rerun()
menu=st.sidebar.selectbox("Menu", ["Dashboard","Pupils","Classes","Attendance","Results & Report Card","Fees & Receipts","Messages","Announcements","Timetable","Library","Staff","Settings"])

def grade(total):
    return 'A' if total>=70 else 'B' if total>=60 else 'C' if total>=50 else 'D' if total>=40 else 'F'

# ---------- DASHBOARD ----------
if menu=="Dashboard":
    st.header(f"Welcome {role} 👋")
    total_fees=sum(FEES.get(p['Class'],0) for p in st.session_state.pupils)
    collected=sum(p['Amount'] for p in st.session_state.payments)
    outstanding=total_fees-collected
    c1,c2,c3,c4=st.columns(4)
    c1.metric("Total Pupils", len(st.session_state.pupils))
    c2.metric("Collected ₦", f"{collected:,}")
    c3.metric("Outstanding ₦", f"{max(outstanding,0):,}")
    c4.metric("Staff", len(st.session_state.staff))
    if role=="Parent":
        st.subheader("👧 My Child")
        st.info("Demo Parent: Your child is in Primary 3. Balance: Check Fees tab. Result: Check Results tab.")
    if role in ["Proprietor","Principal"]:
        st.subheader("📢 Post Announcement")
        na=st.text_input("New announcement")
        if st.button("Post") and na: st.session_state.announcements.append(na); st.success("Posted!"); st.rerun()
    st.subheader("📢 Announcements")
    for a in st.session_state.announcements: st.info(a)

# ---------- PUPILS ----------
elif menu=="Pupils":
    st.header("👩🏽‍🎓 Pupil Management")
    with st.form("pupil"):
        name=st.text_input("Full Name"); dob=st.date_input("Date of Birth", value=date(2018,1,1))
        gender=st.selectbox("Gender",["Male","Female"]); clas=st.selectbox("Class",CLASSES)
        parent=st.text_input("Parent Name"); phone=st.text_input("Parent Phone"); address=st.text_area("Address")
        if st.form_submit_button("Add Pupil"):
            adm=f"EPA/{len(st.session_state.pupils)+1:03d}"
            st.session_state.pupils.append({"Adm No":adm,"Name":name,"DOB":str(dob),"Gender":gender,"Class":clas,"Parent":parent,"Phone":phone,"Address":address})
            st.success(f"Added! Admission No: {adm}")
    search=st.text_input("🔍 Search pupil by name/class")
    df=pd.DataFrame(st.session_state.pupils)
    if not df.empty:
        if search: df=df[df['Name'].str.contains(search, case=False) | df['Class'].str.contains(search, case=False)]
        st.dataframe(df, use_container_width=True)
    else: st.warning("No pupils yet. Add one above.")

# ---------- CLASSES ----------
elif menu=="Classes":
    st.header("🏫 Classes & Fee Structure")
    st.dataframe(pd.DataFrame([{"Class":k,"Fee ₦":v,"Teacher":"Assigned"} for k,v in FEES.items()]))
    st.markdown("**Assign Teacher to Class**")
    tc=st.selectbox("Class",CLASSES); tt=st.text_input("Teacher Name")
    if st.button("Assign"): st.success(f"{tt} assigned to {tc}")

# ---------- ATTENDANCE ----------
elif menu=="Attendance":
    st.header("✅ Attendance")
    if not st.session_state.pupils: st.warning("Add pupils first")
    else:
        clas=st.selectbox("Select Class", CLASSES)
        pupils=[p for p in st.session_state.pupils if p['Class']==clas]
        if not pupils: st.warning(f"No pupils in {clas}")
        else:
            for p in pupils:
                status=st.selectbox(f"{p['Name']} ({p['Adm No']})", ["Present","Absent","Late"], key=f"att_{p['Adm No']}")
            if st.button("Save Attendance"):
                st.session_state.attendance.append({"Date":str(date.today()),"Class":clas,"Count":len(pupils)})
                st.success("Attendance saved!")
        if st.session_state.attendance: st.dataframe(pd.DataFrame(st.session_state.attendance))

# ---------- RESULTS ----------
elif menu=="Results & Report Card":
    st.header("📊 Results & Report Card")
    if not st.session_state.pupils: st.warning("Add pupils first")
    else:
        pupil=st.selectbox("Select Pupil", [p['Name'] for p in st.session_state.pupils])
        subj=st.selectbox("Subject", SUBJECTS)
        test=st.number_input("Test (20)",0,20); exam=st.number_input("Exam (80)",0,80)
        total=test+exam; st.metric("Total /100", total, f"Grade {grade(total)}")
        if st.button("Save Result"):
            st.session_state.results.append({"Pupil":pupil,"Subject":subj,"Test":test,"Exam":exam,"Total":total,"Grade":grade(total)})
            st.success("Saved!")
        if st.session_state.results: st.dataframe(pd.DataFrame(st.session_state.results))
        st.divider()
        st.subheader("🖨️ Report Card Preview")
        st.markdown(f"""
        **EXCELLENT POSTERITY ACADEMY**  
        Behind Jummat Mosque, Tarrasa Road, Birnin Kebbi  
        ---
        **Pupil:** {pupil} | **Term:** 1st Term | **Session:** 2024/2025  
        **Total (Last Subject):** {total} | **Grade:** {grade(total)}  
        **Head Teacher Comment:** Excellent performance. Keep it up!  
        **Proprietor Signature:** _______________  
        """)
        if st.button("Print Report Card"): st.info("Use browser Print (Ctrl+P) to print this page as PDF.")

# ---------- FEES ----------
elif menu=="Fees & Receipts":
    st.header("💰 Fees & Receipts")
    if not st.session_state.pupils: st.warning("Add pupils first")
    else:
        pupil_name=st.selectbox("Pupil", [p['Name'] for p in st.session_state.pupils])
        pupil=[p for p in st.session_state.pupils if p['Name']==pupil_name][0]
        expected=FEES.get(pupil['Class'],0)
        paid=sum(x['Amount'] for x in st.session_state.payments if x['Pupil']==pupil_name)
        balance=expected-paid
        c1,c2,c3=st.columns(3); c1.metric("Expected Fee", f"₦{expected:,}"); c2.metric("Paid", f"₦{paid:,}"); c3.metric("Balance", f"₦{balance:,}")
        amt=st.number_input("Amount to Pay ₦", min_value=0); term=st.selectbox("Term",["1st Term","2nd Term","3rd Term"])
        if st.button("Record Payment & Generate Receipt"):
            rno=f"RCP-{random.randint(1000,9999)}"
            st.session_state.payments.append({"Receipt No":rno,"Pupil":pupil_name,"Amount":amt,"Term":term,"Date":str(date.today()),"Class":pupil['Class']})
            st.success(f"Payment recorded! Receipt No: {rno}")
            st.markdown(f"---\n**OFFICIAL RECEIPT - EXCELLENT POSTERITY ACADEMY**\nReceipt No: {rno} | Date: {date.today()}\nPupil: {pupil_name} | Class: {pupil['Class']}\nAmount: ₦{amt:,} | Term: {term}\nReceived by: Accountant | Thank you!")
        if st.session_state.payments:
            st.subheader("All Payments / Debtors")
            st.dataframe(pd.DataFrame(st.session_state.payments))

# ---------- MESSAGES ----------
elif menu=="Messages":
    st.header("💬 Messages - With Rules")
    st.caption("Parent -> Proprietor ONLY | Teacher -> Proprietor/Principal ONLY | Accountant -> Proprietor/Principal/Admin ONLY")
    allowed={"Proprietor":["Everyone"],"Principal":["Proprietor","Admin","Accountant","Teacher"],"Admin":["Proprietor","Principal","Teacher","Accountant","Parent"],"Accountant":["Proprietor","Principal","Admin"],"Teacher":["Proprietor","Principal"],"Parent":["Proprietor"]}
    st.info(f"As {role}, you can message: {allowed.get(role)}")
    to=st.text_input("To (Role/Name)"); msg=st.text_area("Message")
    if st.button("Send"):
        # Enforce rule
        if role=="Parent" and to.lower()!="proprietor": st.error("Parent can only message Proprietor!")
        elif role=="Teacher" and to.lower() not in ["proprietor","principal"]: st.error("Teacher can only message Proprietor/Principal!")
        elif role=="Accountant" and to.lower() not in ["proprietor","principal","admin"]: st.error("Accountant can only message Proprietor/Principal/Admin!")
        else:
            st.session_state.messages.append({"From":role,"To":to,"Msg":msg,"Date":str(date.today())}); st.success("Sent!")
    for m in st.session_state.messages: st.write(f"**{m['From']} -> {m['To']} ({m.get('Date','')}):** {m['Msg']}")

# ---------- ANNOUNCEMENTS ----------
elif menu=="Announcements":
    st.header("📢 Announcements")
    for a in st.session_state.announcements: st.info(a)
    if role in ["Proprietor","Principal"]:
        na=st.text_input("Post new")
        if st.button("Post") and na: st.session_state.announcements.append(na); st.success("Posted!"); st.rerun()

# ---------- TIMETABLE ----------
elif menu=="Timetable":
    st.header("🗓️ Timetable")
    st.dataframe(pd.DataFrame(st.session_state.timetable), use_container_width=True)
    if role in ["Proprietor","Principal","Admin"]:
        day=st.selectbox("Day",["Monday","Tuesday","Wednesday","Thursday","Friday"])
        p1=st.text_input("Period 1"); p2=st.text_input("Period 2")
        if st.button("Add Timetable Row"):
            st.session_state.timetable.append({"Day":day,"Period 1":p1,"Period 2":p2,"Period 3":"","Period 4":"","Period 5":"","Period 6":""})
            st.success("Added!")

# ---------- LIBRARY ----------
elif menu=="Library":
    st.header("📚 Library")
    title=st.text_input("Book Title")
    if st.button("Add Book") and title:
        st.session_state.books.append({"Title":title,"Status":"Available"}); st.success("Added!")
    st.dataframe(pd.DataFrame(st.session_state.books))
    book_to_borrow=st.selectbox("Borrow Book", [b['Title'] for b in st.session_state.books])
    if st.button("Borrow Selected"): st.success(f"You borrowed {book_to_borrow}. Return in 7 days!")

# ---------- STAFF ----------
elif menu=="Staff":
    st.header("👨🏽‍🏫 Staff Management")
    if role!="Proprietor": st.warning("Only Proprietor can view staff salaries")
    else:
        with st.form("staff"):
            n=st.text_input("Staff Name"); r=st.selectbox("Role",["Teacher","Accountant","Admin","Principal","Cleaner","Security"])
            ph=st.text_input("Phone"); sal=st.number_input("Salary ₦", min_value=0)
            if st.form_submit_button("Add Staff"):
                st.session_state.staff.append({"Name":n,"Role":r,"Phone":ph,"Salary":sal}); st.success("Staff added!")
        st.dataframe(pd.DataFrame(st.session_state.staff))

# ---------- SETTINGS ----------
elif menu=="Settings":
    st.header("⚙️ Settings")
    st.text_input("School Name", value="Excellent Posterity Academy")
    st.text_input("Motto", value="Excellent Education for tomorrow's leaders")
    st.text_input("Address", value="Behind Jummat Mosque, Along Tarrasa Road, Birnin Kebbi")
    st.text_input("Phone", value="08037980447, 08060900028")
    if st.button("Save Settings"): st.success("Settings saved!")

st.markdown("---")
st.caption("© Excellent Posterity Academy | Excellent SSMS | Est. Sept 2024 | Built FREE on Streamlit")
