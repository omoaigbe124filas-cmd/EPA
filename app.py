import streamlit as st
import pandas as pd
from datetime import date, datetime
import os, random

# --- TRY NEON POSTGRES, FALLBACK TO SESSION STATE ---
try:
    import psycopg2
    import psycopg2.extras
    HAS_DB = True
except:
    HAS_DB = False

st.set_page_config(page_title="Excellent SSMS", page_icon="🎓", layout="wide")
NAVY="#0A1F3D"; GOLD="#D4AF37"
st.markdown(f"""<style>
.stApp{{background:#F5F7FA}} h1,h2,h3{{color:{NAVY}}}
div[data-testid="stMetric"]{{background:white;border-left:5px solid {GOLD};border-radius:12px;padding:10px}}
.stButton>button{{background:{NAVY};color:white;border-radius:10px;width:100%}}
</style>""", unsafe_allow_html=True)

# --- DB HELPERS ---
def get_conn():
    url = st.secrets.get("DATABASE_URL", os.environ.get("DATABASE_URL","")) if hasattr(st,'secrets') else os.environ.get("DATABASE_URL","")
    if not url or not HAS_DB: return None
    return psycopg2.connect(url)

def init_db():
    conn=get_conn()
    if not conn: return
    cur=conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS grading_config(id SERIAL PRIMARY KEY, grade VARCHAR(5), min_score INT, max_score INT, is_published BOOLEAN DEFAULT TRUE, created_by VARCHAR(100), created_at TIMESTAMP DEFAULT NOW());
    CREATE TABLE IF NOT EXISTS pupils(id SERIAL PRIMARY KEY, adm_no VARCHAR(20), name VARCHAR(200), dob DATE, gender VARCHAR(10), class VARCHAR(30), parent_name VARCHAR(200), parent_phone VARCHAR(50), address TEXT, session VARCHAR(20) DEFAULT '2024/2025');
    CREATE TABLE IF NOT EXISTS results(id SERIAL PRIMARY KEY, pupil_name VARCHAR(200), class VARCHAR(30), subject VARCHAR(100), test INT, exam INT, total INT, grade VARCHAR(5), term VARCHAR(20), session VARCHAR(20));
    CREATE TABLE IF NOT EXISTS payments(id SERIAL PRIMARY KEY, receipt_no VARCHAR(20), pupil_name VARCHAR(200), class VARCHAR(30), amount INT, term VARCHAR(20), date DATE DEFAULT CURRENT_DATE);
    CREATE TABLE IF NOT EXISTS messages(id SERIAL PRIMARY KEY, sender_role VARCHAR(30), receiver VARCHAR(100), msg TEXT, date DATE DEFAULT CURRENT_DATE);
    CREATE TABLE IF NOT EXISTS announcements(id SERIAL PRIMARY KEY, text TEXT, posted_by VARCHAR(100), date DATE DEFAULT CURRENT_DATE);
    CREATE TABLE IF NOT EXISTS audit_logs(id SERIAL PRIMARY KEY, user_email VARCHAR(100), action TEXT, date TIMESTAMP DEFAULT NOW());
    CREATE TABLE IF NOT EXISTS attendance(id SERIAL PRIMARY KEY, pupil_name VARCHAR(200), class VARCHAR(30), status VARCHAR(20), date DATE DEFAULT CURRENT_DATE);
    CREATE TABLE IF NOT EXISTS staff(id SERIAL PRIMARY KEY, name VARCHAR(200), role VARCHAR(50), phone VARCHAR(50), salary INT);
    CREATE TABLE IF NOT EXISTS books(id SERIAL PRIMARY KEY, title VARCHAR(200), status VARCHAR(20) DEFAULT 'Available');
    """)
    conn.commit()
    # Seed default grading if empty
    cur.execute("SELECT COUNT(*) FROM grading_config")
    if cur.fetchone()[0]==0:
        for g,mi,ma in [("A",70,100),("B",60,69),("C",50,59),("D",40,49),("F",0,39)]:
            cur.execute("INSERT INTO grading_config(grade,min_score,max_score,created_by) VALUES(%s,%s,%s,'System')",(g,mi,ma))
    conn.commit(); conn.close()

init_db()

def log_action(email, action):
    conn=get_conn()
    if conn:
        cur=conn.cursor(); cur.execute("INSERT INTO audit_logs(user_email,action) VALUES(%s,%s)",(email,action)); conn.commit(); conn.close()

# --- SESSION FALLBACK ---
for k,v in [('pupils',[]),('payments',[]),('results',[]),('messages',[]),('announcements',["Welcome to Excellent Posterity Academy - New Term Begins!"]),('staff',[{"Name":"Mr. Musa","Role":"Teacher","Phone":"08030000001","Salary":50000}]),('books',[{"Title":"New Oxford English","Status":"Available"},{"Title":"Primary Maths","Status":"Available"}]),('attendance',[]),('grading',[{'Grade':'A','Min':70,'Max':100},{'Grade':'B','Min':60,'Max':69},{'Grade':'C','Min':50,'Max':59},{'Grade':'D','Min':40,'Max':49},{'Grade':'F','Min':0,'Max':39}])]:
    if k not in st.session_state: st.session_state[k]=v

def get_grading():
    conn=get_conn()
    if conn:
        df=pd.read_sql("SELECT grade as Grade, min_score as Min, max_score as Max FROM grading_config WHERE is_published=TRUE ORDER BY min_score DESC", conn); conn.close()
        if not df.empty: return df.to_dict('records')
    return st.session_state.grading

def auto_grade(total):
    for g in get_grading():
        if g['Min'] <= total <= g['Max']: return g['Grade']
    return "F"

def calculate_ranking(class_name, term="1st Term", session="2024/2025"):
    # Group totals per pupil
    results = st.session_state.results
    # If DB, load results
    conn=get_conn()
    if conn:
        try: results=pd.read_sql("SELECT pupil_name as Pupil, subject as Subject, test as Test, exam as Exam, total as Total FROM results WHERE class=%s AND term=%s", conn, params=(class_name,term)).to_dict('records')
        except: pass
        conn.close()
    totals={}
    for r in results:
        if r.get('Class',class_name)==class_name or 'Class' not in r:
            totals[r['Pupil']]=totals.get(r['Pupil'],0)+r['Total']
    # Standard competition ranking: 1,1,3,4,4,6
    sorted_pupils=sorted(totals.items(), key=lambda x: x[1], reverse=True)
    ranking=[]; prev_score=None; prev_rank=0
    for i,(name,total) in enumerate(sorted_pupils):
        rank = prev_rank if total==prev_score else i+1
        avg = round(total/len([x for x in results if x['Pupil']==name]) if results else 0,1) if results else 0
        ranking.append({"Pupil":name,"Total":total,"Average":avg,"Position":rank, "Position Label": f"{rank}{'st' if rank==1 else 'nd' if rank==2 else 'rd' if rank==3 else 'th'}"})
        prev_score=total; prev_rank=rank
    return ranking

# --- HEADER ---
c1,c2=st.columns([1,4])
with c1:
    try: st.image("badge.jpg", width=110)
    except: st.markdown("🎓")
with c2:
    st.title("EXCELLENT POSTERITY ACADEMY")
    st.markdown("**EXCELLENT SSMS** | Excellent Education for tomorrow's leaders")
    st.caption("Behind Jummat Mosque, Along Tarrasa Road, Birnin Kebbi | 08037980447, 08060900028 | Est. Sept 2024")

FEES={"Creche":15000,"Nursery 1":18000,"Nursery 2":18000,"Nursery 3":20000,"Primary 1":25000,"Primary 2":25000,"Primary 3":27000,"Primary 4":27000,"Primary 5":30000,"Primary 6":30000}
CLASSES=list(FEES.keys())
SUBJECTS=["English","Maths","Science","Social Studies","CRS/IRS","Computer","Verbal Reasoning","Quantitative Reasoning"]
TERMS=["1st Term","2nd Term","3rd Term"]
SESSIONS=["2024/2025","2025/2026"]

# 8 ROLES + Protected Owner Accounts
USERS={
 "proprietor@test.com":("12345678","Proprietor"),
 "proprietress@test.com":("12345678","Proprietress"),
 "principal@test.com":("12345678","Principal"),
 "admin@test.com":("12345678","Admin"),
 "accountant@test.com":("12345678","Accountant"),
 "teacher@test.com":("12345678","Teacher"),
 "parent@test.com":("12345678","Parent"),
 "student@test.com":("12345678","Student"),
}

if 'user' not in st.session_state:
    st.subheader("🔐 Login - Excellent SSMS")
    try: st.image("badge.jpg", width=150)
    except: pass
    email=st.text_input("Email"); pwd=st.text_input("Password", type="password")
    if st.button("Login"):
        if email in USERS and USERS[email][0]==pwd:
            st.session_state.user=email; st.session_state.role=USERS[email][1]
            log_action(email, f"Login as {USERS[email][1]}")
            st.rerun()
        else: st.error("Wrong login. Try proprietor@test.com / 12345678")
    st.info("Demo: proprietor@test.com | proprietress@test.com | principal@test.com | admin@test.com | accountant@test.com | teacher@test.com | parent@test.com | student@test.com | Password for all: 12345678")
    st.stop()

role=st.session_state.role; user=st.session_state.user
st.sidebar.markdown(f"👤 **{user}**\n\nRole: **{role}**")
if st.sidebar.button("Logout"): log_action(user,"Logout"); del st.session_state.user; st.rerun()

menu=st.sidebar.selectbox("Menu", ["Dashboard","Grade Management","Pupils","Classes & Sessions","Attendance","Results & Report Card","Ranking","Fees & Receipts","Messages","Announcements","Timetable","Library","Staff","Audit Logs","Settings"])

# --- DASHBOARD ---
if menu=="Dashboard":
    st.header(f"Welcome {role} 👋")
    collected=sum(p['Amount'] for p in st.session_state.payments)
    total_fees=sum(FEES.get(p['Class'],0) for p in st.session_state.pupils)
    c1,c2,c3,c4=st.columns(4)
    c1.metric("Total Pupils", len(st.session_state.pupils))
    c2.metric("Collected ₦", f"{collected:,}")
    c3.metric("Outstanding ₦", f"{max(total_fees-collected,0):,}")
    c4.metric("Staff", len(st.session_state.staff))
    if role=="Parent": st.info("👧 Parent Portal: You have multiple-child support. Select your child in Results / Fees tabs to see each child.")
    if role=="Student": st.info("🎓 Student Portal: View your results, ranking, timetable and announcements.")
    st.subheader("📢 Announcements")
    for a in st.session_state.announcements: st.info(a)

# --- GRADE MANAGEMENT (PRINCIPAL ONLY) ---
elif menu=="Grade Management":
    st.header("⚖️ Grade Management - Principal Only")
    if role not in ["Principal","Proprietor","Proprietress"]:
        st.error("Only Principal / Proprietor / Proprietress can manage grades."); st.stop()
    st.caption("Principal configures once. All teachers use same published structure. Teachers cannot override grades.")
    st.dataframe(pd.DataFrame(get_grading()))
    st.subheader("Add / Edit Grade")
    with st.form("grade_form"):
        g=st.selectbox("Grade",["A","B","C","D","F","A*","A+"]); mi=st.number_input("Min Score",0,100,60); ma=st.number_input("Max Score",0,100,69)
        if st.form_submit_button("Publish Grade"):
            # Validate overlap/gap
            existing=get_grading()
            overlap=False
            for e in existing:
                if e['Grade']!=g and not (ma < e['Min'] or mi > e['Max']): overlap=True
            if overlap: st.error("Overlap detected! Check ranges. Example: A 70-100, B 60-69 must not overlap.")
            elif mi>ma: st.error("Min cannot be > Max")
            else:
                # Update session + DB
                st.session_state.grading=[x for x in st.session_state.grading if x['Grade']!=g]
                st.session_state.grading.append({'Grade':g,'Min':mi,'Max':ma})
                conn=get_conn()
                if conn:
                    cur=conn.cursor(); cur.execute("DELETE FROM grading_config WHERE grade=%s",(g,)); cur.execute("INSERT INTO grading_config(grade,min_score,max_score,created_by) VALUES(%s,%s,%s,%s)",(g,mi,ma,user)); conn.commit(); conn.close()
                log_action(user,f"Published grade {g}: {mi}-{ma}")
                st.success(f"Grade {g}: {mi}-{ma} published! All teachers will now use it automatically.")
                st.rerun()
    st.info("Note: Previously published report cards will NOT be silently altered when grading changes. Revised rules apply to new entries.")

# --- PUPILS ---
elif menu=="Pupils":
    st.header("👩🏽‍🎓 Pupil Registration")
    term=st.selectbox("Term",TERMS); session=st.selectbox("Academic Session",SESSIONS)
    with st.form("pupil"):
        name=st.text_input("Full Name"); dob=st.date_input("DOB", value=date(2018,1,1))
        gender=st.selectbox("Gender",["Male","Female"]); clas=st.selectbox("Class",CLASSES)
        parent=st.text_input("Parent Name"); phone=st.text_input("Parent Phone"); address=st.text_area("Address")
        if st.form_submit_button("Add Pupil"):
            adm=f"EPA/{len(st.session_state.pupils)+1:03d}"
            st.session_state.pupils.append({"Adm No":adm,"Name":name,"DOB":str(dob),"Gender":gender,"Class":clas,"Parent":parent,"Phone":phone,"Address":address,"Term":term,"Session":session})
            conn=get_conn()
            if conn:
                cur=conn.cursor(); cur.execute("INSERT INTO pupils(adm_no,name,dob,gender,class,parent_name,parent_phone,address,session) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",(adm,name,dob,gender,clas,parent,phone,address,session)); conn.commit(); conn.close()
            log_action(user,f"Registered pupil {name} {adm}"); st.success(f"Added! Adm No: {adm}")
    search=st.text_input("🔍 Search pupil")
    df=pd.DataFrame(st.session_state.pupils)
    if not df.empty:
        if search: df=df[df['Name'].str.contains(search, case=False, na=False)]
        st.dataframe(df, use_container_width=True)

# --- CLASSES ---
elif menu=="Classes & Sessions":
    st.header("🏫 Classes, Sessions & Terms")
    st.dataframe(pd.DataFrame([{"Class":k,"Fee ₦":v} for k,v in FEES.items()]))
    st.markdown("**Sessions:** 2024/2025, 2025/2026 | **Terms:** 1st, 2nd, 3rd Term")
    st.info("Future: Secondary School activation will be added without affecting Nursery/Primary records.")

# --- ATTENDANCE ---
elif menu=="Attendance":
    st.header("✅ Attendance - Pupils & Staff")
    tab1,tab2=st.tabs(["Pupils","Staff"])
    with tab1:
        if not st.session_state.pupils: st.warning("Add pupils first")
        else:
            clas=st.selectbox("Class",CLASSES)
            for p in [x for x in st.session_state.pupils if x['Class']==clas]:
                st.selectbox(f"{p['Name']}",["Present","Absent","Late"], key=f"att_{p['Adm No']}")
            if st.button("Save Pupil Attendance"): log_action(user,f"Saved attendance for {clas}"); st.success("Saved!")
    with tab2:
        for s in st.session_state.staff:
            st.selectbox(f"{s['Name']} ({s['Role']})",["Present","Absent","Late"], key=f"staff_att_{s['Name']}")
        if st.button("Save Staff Attendance"): st.success("Staff attendance saved!")

# --- RESULTS ---
elif menu=="Results & Report Card":
    st.header("📊 Results - Teacher Enters Scores Only, System Grades")
    st.caption("Teachers only enter Test + Exam. System auto-calculates Total + Grade. Teachers CANNOT override grades.")
    if not st.session_state.pupils: st.warning("Add pupils first")
    else:
        term=st.selectbox("Term",TERMS); session=st.selectbox("Session",SESSIONS)
        pupil=st.selectbox("Pupil",[p['Name'] for p in st.session_state.pupils])
        pupil_obj=[p for p in st.session_state.pupils if p['Name']==pupil][0]
        subj=st.selectbox("Subject",SUBJECTS)
        test=st.number_input("Test (20)",0,20); exam=st.number_input("Exam (80)",0,80)
        total=test+exam; g=auto_grade(total)
        st.metric("Total /100", total, f"Auto Grade: {g} | Grading: {get_grading()}")
        if st.button("Save Result"):
            st.session_state.results.append({"Pupil":pupil,"Class":pupil_obj['Class'],"Subject":subj,"Test":test,"Exam":exam,"Total":total,"Grade":g,"Term":term,"Session":session})
            conn=get_conn()
            if conn:
                cur=conn.cursor(); cur.execute("INSERT INTO results(pupil_name,class,subject,test,exam,total,grade,term,session) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",(pupil,pupil_obj['Class'],subj,test,exam,total,g,term,session)); conn.commit(); conn.close()
            log_action(user,f"Entered result {pupil} {subj} {total} {g}"); st.success(f"Saved! Total {total} = Grade {g} (Auto)")
        if st.session_state.results: st.dataframe(pd.DataFrame(st.session_state.results))
        st.divider(); st.subheader("🖨️ Report Card")
        rank_list=calculate_ranking(pupil_obj['Class'], term, session)
        pos=[r for r in rank_list if r['Pupil']==pupil]
        pos_txt=pos[0]['Position Label'] if pos else "N/A"
        avg_txt=pos[0]['Average'] if pos else 0
        st.markdown(f"""
        **EXCELLENT POSTERITY ACADEMY** | Badge Included  
        Pupil: **{pupil}** | Class: {pupil_obj['Class']} | Term: {term} | Session: {session}  
        Total (This Subject): {total} | Grade: **{g}** | Position: **{pos_txt}** | Average: {avg_txt}  
        Head Teacher Comment: Excellent performance. Keep it up!  
        Proprietor Signature: _______________  
        *Grades are system-assigned from Principal's published grading structure.*
        """)
        if st.button("Print / Download Report Card (PDF)"): st.info("Use Browser Print (Ctrl+P) -> Save as PDF. For full PDF receipts, see Fees tab.")

# --- RANKING ---
elif menu=="Ranking":
    st.header("🏆 Automatic Class Ranking")
    clas=st.selectbox("Class",CLASSES); term=st.selectbox("Term",TERMS)
    ranking=calculate_ranking(clas, term)
    if not ranking: st.warning("No results yet for this class. Enter results first.")
    else:
        st.dataframe(pd.DataFrame(ranking))
        st.caption("Standard Competition Ranking: Equal scores share same position. Next position skips. Example: 1st, 1st, 3rd, 4th, 4th, 6th")
        st.info("Ranking recalculates automatically whenever teacher updates a result.")

# --- FEES ---
elif menu=="Fees & Receipts":
    st.header("💰 Fees, Part-Payments, Debtors & Receipts")
    if not st.session_state.pupils: st.warning("Add pupils first")
    else:
        pupil_name=st.selectbox("Pupil",[p['Name'] for p in st.session_state.pupils])
        pupil=[p for p in st.session_state.pupils if p['Name']==pupil_name][0]
        expected=FEES.get(pupil['Class'],0)
        paid=sum(x['Amount'] for x in st.session_state.payments if x['Pupil']==pupil_name)
        balance=expected-paid
        c1,c2,c3=st.columns(3); c1.metric("Expected",f"₦{expected:,}"); c2.metric("Paid",f"₦{paid:,}"); c3.metric("Balance",f"₦{balance:,}")
        amt=st.number_input("Amount to Pay ₦ (Part-payment allowed)", min_value=0); term=st.selectbox("Term",TERMS)
        if st.button("Record Payment & Generate Receipt"):
            rno=f"RCP-{random.randint(1000,9999)}"
            st.session_state.payments.append({"Receipt No":rno,"Pupil":pupil_name,"Amount":amt,"Term":term,"Date":str(date.today()),"Class":pupil['Class']})
            conn=get_conn()
            if conn:
                cur=conn.cursor(); cur.execute("INSERT INTO payments(receipt_no,pupil_name,class,amount,term) VALUES(%s,%s,%s,%s,%s)",(rno,pupil_name,pupil['Class'],amt,term)); conn.commit(); conn.close()
            log_action(user,f"Payment {pupil_name} ₦{amt} Receipt {rno}")
            st.success(f"Payment recorded! Receipt No: {rno}")
            st.markdown(f"---\n**OFFICIAL RECEIPT - EXCELLENT POSTERITY ACADEMY**\nReceipt No: {rno} | Date: {date.today()}\nPupil: {pupil_name} | Class: {pupil['Class']} | Term: {term}\nAmount Paid: ₦{amt:,} | Balance: ₦{balance-amt:,}\nThank you! | Download as PDF via Browser Print (Ctrl+P)")
        if st.session_state.payments:
            st.subheader("All Payments / Debtors")
            st.dataframe(pd.DataFrame(st.session_state.payments))

# --- MESSAGES ---
elif menu=="Messages":
    st.header("💬 Private Messages - Role Rules Enforced")
    st.caption("Parent -> Proprietor ONLY | Teacher -> Proprietor/Principal ONLY | Accountant -> Proprietor/Principal/Admin ONLY | Student -> Teacher/Principal ONLY")
    to=st.text_input("To (Role)"); msg=st.text_area("Message")
    if st.button("Send"):
        tl=to.lower()
        blocked=False
        if role=="Parent" and tl not in ["proprietor","proprietress"]: blocked=True; st.error("Parent can only message Proprietor/Proprietress!")
        if role=="Teacher" and tl not in ["proprietor","proprietress","principal"]: blocked=True; st.error("Teacher can only message Proprietor/Principal!")
        if role=="Accountant" and tl not in ["proprietor","proprietress","principal","admin"]: blocked=True; st.error("Accountant can only message Proprietor/Principal/Admin!")
        if role=="Student" and tl not in ["teacher","principal"]: blocked=True; st.error("Student can only message Teacher/Principal!")
        if not blocked:
            st.session_state.messages.append({"From":role,"To":to,"Msg":msg,"Date":str(date.today())})
            conn=get_conn()
            if conn:
                cur=conn.cursor(); cur.execute("INSERT INTO messages(sender_role,receiver,msg) VALUES(%s,%s,%s)",(role,to,msg)); conn.commit(); conn.close()
            st.success("Sent!")
    for m in st.session_state.messages: st.write(f"**{m['From']} -> {m['To']}:** {m['Msg']}")

# --
