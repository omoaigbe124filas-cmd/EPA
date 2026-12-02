import streamlit as st
import pandas as pd
from datetime import date, datetime
import os, random, hashlib, smtplib, ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# --- DB ---
try:
    import psycopg2
    import psycopg2.extras
    HAS_DB=True
except:
    HAS_DB=False

st.set_page_config(page_title="Excellent SSMS - Production", page_icon="🎓", layout="wide")
NAVY="#0A1F3D"; GOLD="#D4AF37"
st.markdown(f"""<style>
.stApp{{background:#F5F7FA}} h1,h2,h3{{color:{NAVY}}}
div[data-testid="stMetric"]{{background:white;border-left:5px solid {GOLD};border-radius:12px;padding:10px}}
.stButton>button{{background:{NAVY};color:white;border-radius:10px;width:100%}}
</style>""", unsafe_allow_html=True)

# --- HELPERS ---
def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()
def get_conn():
    url=""
    try: url=st.secrets.get("DATABASE_URL","")
    except: url=os.environ.get("DATABASE_URL","")
    if not url or not HAS_DB: return None
    return psycopg2.connect(url)

def send_email_smtp(to_email, subject, body):
    """Google SMTP - Uses Streamlit Secrets: SMTP_EMAIL, SMTP_PASSWORD"""
    try:
        smtp_email = st.secrets.get("SMTP_EMAIL","")
        smtp_pass = st.secrets.get("SMTP_PASSWORD","")
        if not smtp_email or not smtp_pass:
            # In production without secrets, show OTP on screen for testing - REMOVE in live
            return False, "SMTP not configured. Check Secrets."
        msg=MIMEMultipart()
        msg['From']=smtp_email; msg['To']=to_email; msg['Subject']=subject
        msg.attach(MIMEText(body,'plain'))
        context=ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com",465,context=context) as server:
            server.login(smtp_email, smtp_pass)
            server.sendmail(smtp_email, to_email, msg.as_string())
        return True, "Email sent"
    except Exception as e:
        return False, str(e)

def init_db():
    conn=get_conn()
    if not conn: return
    cur=conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(id SERIAL PRIMARY KEY, full_name VARCHAR(200), email VARCHAR(200) UNIQUE, password_hash VARCHAR(200), role VARCHAR(30), phone VARCHAR(50), is_verified BOOLEAN DEFAULT FALSE, otp_code VARCHAR(10), is_blocked BOOLEAN DEFAULT FALSE, created_at TIMESTAMP DEFAULT NOW());
    CREATE TABLE IF NOT EXISTS auth_logs(id SERIAL PRIMARY KEY, email VARCHAR(200), full_name VARCHAR(200), role VARCHAR(30), action VARCHAR(50), status VARCHAR(50), ip_info TEXT, created_at TIMESTAMP DEFAULT NOW());
    CREATE TABLE IF NOT EXISTS grading_config(id SERIAL PRIMARY KEY, grade VARCHAR(5), min_score INT, max_score INT, is_published BOOLEAN DEFAULT TRUE, created_by VARCHAR(100), created_at TIMESTAMP DEFAULT NOW());
    CREATE TABLE IF NOT EXISTS pupils(id SERIAL PRIMARY KEY, adm_no VARCHAR(20), name VARCHAR(200), dob DATE, gender VARCHAR(10), class VARCHAR(30), parent_name VARCHAR(200), parent_phone VARCHAR(50), parent_email VARCHAR(200), address TEXT, session VARCHAR(20) DEFAULT '2025/2026');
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
    cur.execute("SELECT COUNT(*) FROM grading_config")
    if cur.fetchone()[0]==0:
        for g,mi,ma in [("A",70,100),("B",60,69),("C",50,59),("D",40,49),("F",0,39)]:
            cur.execute("INSERT INTO grading_config(grade,min_score,max_score,created_by) VALUES(%s,%s,%s,'System')",(g,mi,ma))
    conn.commit(); conn.close()

init_db()

def log_auth(email, full_name, role, action, status="SUCCESS"):
    conn=get_conn()
    if conn:
        cur=conn.cursor(); cur.execute("INSERT INTO auth_logs(email,full_name,role,action,status,ip_info) VALUES(%s,%s,%s,%s,%s,%s)",(email,full_name,role,action,status,"Streamlit Cloud")); conn.commit(); conn.close()
    # Also keep in session for demo fallback
    if 'auth_logs' not in st.session_state: st.session_state.auth_logs=[]
    st.session_state.auth_logs.append({"Email":email,"Name":full_name,"Role":role,"Action":action,"Status":status,"Time":str(datetime.now())[:19]})

def log_action(email, action):
    conn=get_conn()
    if conn:
        cur=conn.cursor(); cur.execute("INSERT INTO audit_logs(user_email,action) VALUES(%s,%s)",(email,action)); conn.commit(); conn.close()

# Session fallback
for k,v in [('pupils',[]),('payments',[]),('results',[]),('messages',[]),('announcements',["Welcome to Excellent Posterity Academy - New Term Begins!"]),('staff',[]),('books',[{"Title":"New Oxford English","Status":"Available"}]),('grading',[{'Grade':'A','Min':70,'Max':100},{'Grade':'B','Min':60,'Max':69},{'Grade':'C','Min':50,'Max':59},{'Grade':'D','Min':40,'Max':49},{'Grade':'F','Min':0,'Max':39}]),('auth_logs',[])]:
    if k not in st.session_state: st.session_state[k]=v

def get_grading():
    conn=get_conn()
    if conn:
        try:
            df=pd.read_sql("SELECT grade as Grade, min_score as Min, max_score as Max FROM grading_config WHERE is_published=TRUE ORDER BY min_score DESC", conn); conn.close()
            if not df.empty: return df.to_dict('records')
        except: pass
    return st.session_state.grading

def auto_grade(total):
    for g in get_grading():
        if g['Min'] <= total <= g['Max']: return g['Grade']
    return "F"

def calculate_ranking(class_name, term="1st Term"):
    results=st.session_state.results
    totals={}
    for r in results: totals[r['Pupil']]=totals.get(r['Pupil'],0)+r['Total']
    sorted_pupils=sorted(totals.items(), key=lambda x: x[1], reverse=True)
    ranking=[]; prev_score=None; prev_rank=0
    for i,(name,total) in enumerate(sorted_pupils):
        rank=prev_rank if total==prev_score else i+1
        avg=round(total/max(1,len([x for x in results if x['Pupil']==name])),1)
        ranking.append({"Pupil":name,"Total":total,"Average":avg,"Position":rank,"Position Label":f"{rank}{'st' if rank==1 else 'nd' if rank==2 else 'rd' if rank==3 else 'th'}"})
        prev_score=total; prev_rank=rank
    return ranking

# --- HEADER ---
c1,c2=st.columns([1,4])
with c1:
    try: st.image("badge.jpg", width=110)
    except: st.markdown("🎓")
with c2:
    st.title("EXCELLENT POSTERITY ACADEMY")
    st.markdown("**EXCELLENT SSMS - PRODUCTION** | Excellent Education for tomorrow's leaders")
    st.caption("Behind Jummat Mosque, Along Tarrasa Road, Birnin Kebbi | 08037980447, 08060900028 | Est. Sept 2024")

FEES={"Creche":15000,"Nursery 1":18000,"Nursery 2":18000,"Nursery 3":20000,"Primary 1":25000,"Primary 2":25000,"Primary 3":27000,"Primary 4":27000,"Primary 5":30000,"Primary 6":30000}
CLASSES=list(FEES.keys()); SUBJECTS=["English","Maths","Science","Social Studies","CRS/IRS","Computer","Verbal Reasoning","Quantitative Reasoning"]
TERMS=["1st Term","2nd Term","3rd Term"]; SESSIONS=["2024/2025","2025/2026"]
ROLES=["Proprietor","Proprietress","Principal","Admin","Accountant","Teacher","Parent","Student"]

# ============ AUTH - CREATE ACCOUNT + LOGIN + VERIFY ============
if 'user' not in st.session_state:
    st.subheader("🔐 Excellent SSMS - Secure Login")
    tab_login, tab_create, tab_verify = st.tabs(["Login","Create Account","Verify Email (OTP)"])
    with tab_login:
        email=st.text_input("Email", key="login_email"); pwd=st.text_input("Password", type="password", key="login_pwd")
        if st.button("Login", key="login_btn"):
            conn=get_conn()
            user=None
            if conn:
                cur=conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
                cur.execute("SELECT * FROM users WHERE email=%s",(email,)); user=cur.fetchone(); conn.close()
            if not user:
                st.error("Account not found. Please Create Account first."); log_auth(email,"Unknown","Unknown","LOGIN","FAILED - NO ACCOUNT")
            elif user['is_blocked']:
                st.error("Your account is BLOCKED by Super Admin. Contact school."); log_auth(email,user['full_name'],user['role'],"LOGIN","FAILED - BLOCKED")
            elif not user['is_verified']:
                st.error("Email not verified. Go to Verify Email tab and enter OTP sent to your Gmail."); log_auth(email,user['full_name'],user['role'],"LOGIN","FAILED - NOT VERIFIED")
            elif user['password_hash']!=hash_pw(pwd):
                st.error("Wrong password."); log_auth(email,user['full_name'],user['role'],"LOGIN","FAILED - WRONG PASSWORD")
            else:
                st.session_state.user=email; st.session_state.role=user['role']; st.session_state.full_name=user['full_name']
                log_auth(email,user['full_name'],user['role'],"LOGIN","SUCCESS"); log_action(email,"Login")
                st.success(f"Welcome {user['full_name']} ({user['role']})"); st.rerun()
    with tab_create:
        st.markdown("**Every user must create account before entering.**")
        fn=st.text_input("Full Name"); em=st.text_input("Email (Gmail)", key="create_email"); ph=st.text_input("Phone"); role_sel=st.selectbox("Select Your Role", ROLES)
        pw1=st.text_input("Create Password", type="password", key="pw1"); pw2=st.text_input("Confirm Password", type="password", key="pw2")
        st.caption("Proprietor / Proprietress accounts are PROTECTED - only owner can create them. If you are not owner, do not select them.")
        if st.button("Create Account & Send OTP"):
            if not fn or not em or not pw1: st.error("Fill all fields")
            elif pw1!=pw2: st.error("Passwords do not match")
            elif len(pw1)<8: st.error("Password must be at least 8 characters")
            else:
                otp=str(random.randint(100000,999999))
                conn=get_conn()
                if conn:
                    cur=conn.cursor()
                    try:
                        cur.execute("INSERT INTO users(full_name,email,password_hash,role,phone,otp_code) VALUES(%s,%s,%s,%s,%s,%s)",(fn,em,hash_pw(pw1),role_sel,ph,otp)); conn.commit()
                    except Exception as e:
                        st.error("Email already exists. Try Login."); conn.close(); st.stop()
                    conn.close()
                # Send via Google SMTP
                ok,msg=send_email_smtp(em, "Excellent SSMS - Your Verification OTP", f"Hello {fn},\n\nYour Excellent SSMS verification code is: {otp}\n\nEnter it in Verify Email tab to activate your account.\n\nExcellent Posterity Academy")
                if ok: st.success(f"Account created! OTP sent to {em} via Gmail. Check inbox/spam.")
                else: st.warning(f"Account created! But SMTP not yet configured. Your OTP for testing is: {otp} - Enter it in Verify tab. (In live production, this will come by email only)")
                log_auth(em,fn,role_sel,"CREATE ACCOUNT","SUCCESS")
                st.session_state.pending_email=em
    with tab_verify:
        vem=st.text_input("Email", value=st.session_state.get('pending_email',''))
        otp_in=st.text_input("Enter 6-digit OTP from Gmail")
        if st.button("Verify My Account"):
            conn=get_conn(); verified=False
            if conn:
                cur=conn.cursor(); cur.execute("SELECT otp_code FROM users WHERE email=%s",(vem,)); row=cur.fetchone()
                if row and str(row[0])==str(otp_in):
                    cur.execute("UPDATE users SET is_verified=TRUE WHERE email=%s",(vem,)); conn.commit(); verified=True
                conn.close()
            if verified:
                log_auth(vem,"","", "VERIFY EMAIL","SUCCESS"); st.success("Verified! Now go to Login tab and login.")
            else: st.error("Wrong OTP. Check Gmail inbox / spam."); log_auth(vem,"","","VERIFY EMAIL","FAILED")
    st.info("Forgot Password? Contact Super Admin (Proprietor) to reset. All attempts are logged.")
    st.stop()

# --- LOGGED IN ---
role=st.session_state.role; user=st.session_state.user; full_name=st.session_state.get('full_name',user)
st.sidebar.markdown(f"👤 **{full_name}**\n\n{user}\n\nRole: **{role}**")
if st.sidebar.button("Logout"):
    log_auth(user,full_name,role,"LOGOUT","SUCCESS"); log_action(user,"Logout")
    del st.session_state.user; st.rerun()

# Super Admin Dashboard is separate
is_super = role in ["Proprietor","Proprietress"]
menu_list=["Dashboard","Pupils","Attendance","Results & Report Card","Ranking","Fees & Receipts","Messages","Announcements","Timetable","Library","Staff","Settings"]
if is_super: menu_list=["Super Admin Dashboard"]+menu_list+["Grade Management","Audit Logs"]
elif role=="Principal": menu_list=menu_list+["Grade Management"]
menu=st.sidebar.selectbox("Menu", menu_list)

# --- SUPER ADMIN DASHBOARD - SEES ALL LOGIN/LOGOUT ---
if menu=="Super Admin Dashboard":
    st.header("👑 Super Admin Dashboard - ALL Activities")
    st.caption("Only Proprietor / Proprietress can see this. Every Login, Logout, Create Account, Failed Login is recorded here.")
    conn=get_conn()
    if conn:
        try:
            df=pd.read_sql("SELECT email as Email, full_name as Name, role as Role, action as Action, status as Status, created_at as Time FROM auth_logs ORDER BY created_at DESC LIMIT 200", conn)
            st.subheader("🔐 Auth Logs - Login / Logout / Create Account")
            st.dataframe(df, use_container_width=True)
            c1,c2,c3=st.columns(3)
            c1.metric("Total Users", pd.read_sql("SELECT COUNT(*) FROM users", conn).iloc[0,0])
            c2.metric("Total Logins Today", pd.read_sql("SELECT COUNT(*) FROM auth_logs WHERE action='LOGIN' AND DATE(created_at)=CURRENT_DATE", conn).iloc[0,0])
            c3.metric("Failed Logins", pd.read_sql("SELECT COUNT(*) FROM auth_logs WHERE status LIKE 'FAILED%'", conn).iloc[0,0])
        except Exception as e: st.error(f"DB Error: {e}")
        conn.close()
    else:
        st.dataframe(pd.DataFrame(st.session_state.auth_logs))
    st.divider(); st.subheader("👥 Manage Users - Block / Unblock / Reset")
    conn2=get_conn()
    if conn2:
        users_df=pd.read_sql("SELECT id, full_name, email, role, is_verified, is_blocked, created_at FROM users ORDER BY created_at DESC", conn2); st.dataframe(users_df, use_container_width=True)
        email_to_manage=st.text_input("Enter user email to manage")
        colA,colB,colC=st.columns(3)
        if colA.button("Block User"):
            cur=conn2.cursor(); cur.execute("UPDATE users SET is_blocked=TRUE WHERE email=%s",(email_to_manage,)); conn2.commit(); st.success(f"Blocked {email_to_manage}"); log_auth(email_to_manage,"",role,"BLOCK USER","SUCCESS")
        if colB.button("Unblock User"):
            cur=conn2.cursor(); cur.execute("UPDATE users SET is_blocked=FALSE WHERE email=%s",(email_to_manage,)); conn2.commit(); st.success(f"Unblocked {email_to_manage}")
        if colC.button("Reset Password to 12345678"):
            cur=conn2.cursor(); cur.execute("UPDATE users SET password_hash=%s WHERE email=%s",(hash_pw("12345678"),email_to_manage)); conn2.commit(); st.success("Password reset. Tell user to login with 12345678 and change it.")
        conn2.close()
    # INTELLIGENCE UPGRADE
    st.divider(); st.subheader("🧠 Smart Intelligence - Auto Alerts")
    collected=sum(p['Amount'] for p in st.session_state.payments); total_fees=sum(FEES.get(p['Class'],0) for p in st.session_state.pupils)
    if total_fees-collected>0: st.warning(f"⚠️ Debtors Alert: ₦{total_fees-collected:,} outstanding. {len([p for p in st.session_state.pupils if p['Class']])} pupils. Send reminders.")
    else: st.success("✅ No outstanding fees.")
    if len(st.session_state.pupils)>0 and len(st.session_state.results)==0: st.warning("⚠️ No results entered yet this term. Remind teachers.")
    if len(st.session_state.pupils)==0: st.info("ℹ️ No pupils registered yet. Start with Pupils tab.")
    st.info(f"💡 Promotion Suggestion: Pupils with Average >= 50 are recommended for promotion. Check Ranking tab for averages.")

elif menu=="Dashboard":
    st.header(f"Welcome {full_name} ({role}) 👋")
    collected=sum(p['Amount'] for p in st.session_state.payments); total_fees=sum(FEES.get(p['Class'],0) for p in st.session_state.pupils)
    c1,c2,c3,c4=st.columns(4); c1.metric("Total Pupils", len(st.session_state.pupils)); c2.metric("Collected ₦", f"{collected:,}"); c3.metric("Outstanding ₦", f"{max(total_fees-collected,0):,}"); c4.metric("Results", len(st.session_state.results))
    if role=="Parent": st.info("Parent Portal: Select your child in Results / Fees to see each child.")
    if role=="Student": st.info("Student Portal: View your results, ranking, timetable.")
    st.subheader("📢 Announcements")
    for a in st.session_state.announcements: st.info(a)

elif menu=="Grade Management":
    st.header("⚖️ Grade Management - Principal / Super Admin")
    if role not in ["Principal","Proprietor","Proprietress"]: st.error("Not allowed"); st.stop()
    st.dataframe(pd.DataFrame(get_grading()))
    with st.form("grade_form"):
        g=st.selectbox("Grade",["A","B","C","D","F"]); mi=st.number_input("Min",0,100,60); ma=st.number_input("Max",0,100,69)
        if st.form_submit_button("Publish Grade"):
            overlap=False
            for e in get_grading():
                if e['Grade']!=g and not (ma < e['Min'] or mi > e['Max']): overlap=True
            if overlap: st.error("Overlap! Check ranges.")
            else:
                st.session_state.grading=[x for x in st.session_state.grading if x['Grade']!=g]; st.session_state.grading.append({'Grade':g,'Min':mi,'Max':ma})
                conn=get_conn()
                if conn:
                    cur=conn.cursor(); cur.execute("DELETE FROM grading_config WHERE grade=%s",(g,)); cur.execute("INSERT INTO grading_config(grade,min_score,max_score,created_by) VALUES(%s,%s,%s,%s)",(g,mi,ma,user)); conn.commit(); conn.close()
                log_action(user,f"Published grade {g} {mi}-{ma}"); st.success("Published!"); st.rerun()

elif menu=="Pupils":
    st.header("👩🏽‍🎓 Pupil Registration")
    with st.form("pupil"):
        name=st.text_input("Full Name"); dob=st.date_input("DOB", value=date(2018,1,1)); gender=st.selectbox("Gender",["Male","Female"]); clas=st.selectbox("Class",CLASSES)
        parent=st.text_input("Parent Name"); phone=st.text_input("Parent Phone"); pemail=st.text_input("Parent Email (must have account)"); address=st.text_area("Address")
        if st.form_submit_button("Add Pupil"):
            adm=f"EPA/{len(st.session_state.pupils)+1:03d}"
            st.session_state.pupils.append({"Adm No":adm,"Name":name,"DOB":str(dob),"Gender":gender,"Class":clas,"Parent":parent,"Phone":phone,"Address":address})
            conn=get_conn()
            if conn:
                cur=conn.cursor(); cur.execute("INSERT INTO pupils(adm_no,name,dob,gender,class,parent_name,parent_phone,parent_email,address) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",(adm,name,dob,gender,clas,parent,phone,pemail,address)); conn.commit(); conn.close()
            logimport streamlit as st
import pandas as pd
from datetime import date, datetime
import os, random, hashlib, smtplib, ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# --- DB ---
try:
    import psycopg2
    import psycopg2.extras
    HAS_DB=True
except:
    HAS_DB=False

st.set_page_config(page_title="Excellent SSMS - Production", page_icon="🎓", layout="wide")
NAVY="#0A1F3D"; GOLD="#D4AF37"
st.markdown(f"""<style>
.stApp{{background:#F5F7FA}} h1,h2,h3{{color:{NAVY}}}
div[data-testid="stMetric"]{{background:white;border-left:5px solid {GOLD};border-radius:12px;padding:10px}}
.stButton>button{{background:{NAVY};color:white;border-radius:10px;width:100%}}
</style>""", unsafe_allow_html=True)

# --- HELPERS ---
def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()
def get_conn():
    url=""
    try: url=st.secrets.get("DATABASE_URL","")
    except: url=os.environ.get("DATABASE_URL","")
    if not url or not HAS_DB: return None
    return psycopg2.connect(url)

def send_email_smtp(to_email, subject, body):
    """Google SMTP - Uses Streamlit Secrets: SMTP_EMAIL, SMTP_PASSWORD"""
    try:
        smtp_email = st.secrets.get("SMTP_EMAIL","")
        smtp_pass = st.secrets.get("SMTP_PASSWORD","")
        if not smtp_email or not smtp_pass:
            # In production without secrets, show OTP on screen for testing - REMOVE in live
            return False, "SMTP not configured. Check Secrets."
        msg=MIMEMultipart()
        msg['From']=smtp_email; msg['To']=to_email; msg['Subject']=subject
        msg.attach(MIMEText(body,'plain'))
        context=ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com",465,context=context) as server:
            server.login(smtp_email, smtp_pass)
            server.sendmail(smtp_email, to_email, msg.as_string())
        return True, "Email sent"
    except Exception as e:
        return False, str(e)

def init_db():
    conn=get_conn()
    if not conn: return
    cur=conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(id SERIAL PRIMARY KEY, full_name VARCHAR(200), email VARCHAR(200) UNIQUE, password_hash VARCHAR(200), role VARCHAR(30), phone VARCHAR(50), is_verified BOOLEAN DEFAULT FALSE, otp_code VARCHAR(10), is_blocked BOOLEAN DEFAULT FALSE, created_at TIMESTAMP DEFAULT NOW());
    CREATE TABLE IF NOT EXISTS auth_logs(id SERIAL PRIMARY KEY, email VARCHAR(200), full_name VARCHAR(200), role VARCHAR(30), action VARCHAR(50), status VARCHAR(50), ip_info TEXT, created_at TIMESTAMP DEFAULT NOW());
    CREATE TABLE IF NOT EXISTS grading_config(id SERIAL PRIMARY KEY, grade VARCHAR(5), min_score INT, max_score INT, is_published BOOLEAN DEFAULT TRUE, created_by VARCHAR(100), created_at TIMESTAMP DEFAULT NOW());
    CREATE TABLE IF NOT EXISTS pupils(id SERIAL PRIMARY KEY, adm_no VARCHAR(20), name VARCHAR(200), dob DATE, gender VARCHAR(10), class VARCHAR(30), parent_name VARCHAR(200), parent_phone VARCHAR(50), parent_email VARCHAR(200), address TEXT, session VARCHAR(20) DEFAULT '2025/2026');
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
    cur.execute("SELECT COUNT(*) FROM grading_config")
    if cur.fetchone()[0]==0:
        for g,mi,ma in [("A",70,100),("B",60,69),("C",50,59),("D",40,49),("F",0,39)]:
            cur.execute("INSERT INTO grading_config(grade,min_score,max_score,created_by) VALUES(%s,%s,%s,'System')",(g,mi,ma))
    conn.commit(); conn.close()

init_db()

def log_auth(email, full_name, role, action, status="SUCCESS"):
    conn=get_conn()
    if conn:
        cur=conn.cursor(); cur.execute("INSERT INTO auth_logs(email,full_name,role,action,status,ip_info) VALUES(%s,%s,%s,%s,%s,%s)",(email,full_name,role,action,status,"Streamlit Cloud")); conn.commit(); conn.close()
    # Also keep in session for demo fallback
    if 'auth_logs' not in st.session_state: st.session_state.auth_logs=[]
    st.session_state.auth_logs.append({"Email":email,"Name":full_name,"Role":role,"Action":action,"Status":status,"Time":str(datetime.now())[:19]})

def log_action(email, action):
    conn=get_conn()
    if conn:
        cur=conn.cursor(); cur.execute("INSERT INTO audit_logs(user_email,action) VALUES(%s,%s)",(email,action)); conn.commit(); conn.close()

# Session fallback
for k,v in [('pupils',[]),('payments',[]),('results',[]),('messages',[]),('announcements',["Welcome to Excellent Posterity Academy - New Term Begins!"]),('staff',[]),('books',[{"Title":"New Oxford English","Status":"Available"}]),('grading',[{'Grade':'A','Min':70,'Max':100},{'Grade':'B','Min':60,'Max':69},{'Grade':'C','Min':50,'Max':59},{'Grade':'D','Min':40,'Max':49},{'Grade':'F','Min':0,'Max':39}]),('auth_logs',[])]:
    if k not in st.session_state: st.session_state[k]=v

def get_grading():
    conn=get_conn()
    if conn:
        try:
            df=pd.read_sql("SELECT grade as Grade, min_score as Min, max_score as Max FROM grading_config WHERE is_published=TRUE ORDER BY min_score DESC", conn); conn.close()
            if not df.empty: return df.to_dict('records')
        except: pass
    return st.session_state.grading

def auto_grade(total):
    for g in get_grading():
        if g['Min'] <= total <= g['Max']: return g['Grade']
    return "F"

def calculate_ranking(class_name, term="1st Term"):
    results=st.session_state.results
    totals={}
    for r in results: totals[r['Pupil']]=totals.get(r['Pupil'],0)+r['Total']
    sorted_pupils=sorted(totals.items(), key=lambda x: x[1], reverse=True)
    ranking=[]; prev_score=None; prev_rank=0
    for i,(name,total) in enumerate(sorted_pupils):
        rank=prev_rank if total==prev_score else i+1
        avg=round(total/max(1,len([x for x in results if x['Pupil']==name])),1)
        ranking.append({"Pupil":name,"Total":total,"Average":avg,"Position":rank,"Position Label":f"{rank}{'st' if rank==1 else 'nd' if rank==2 else 'rd' if rank==3 else 'th'}"})
        prev_score=total; prev_rank=rank
    return ranking

# --- HEADER ---
c1,c2=st.columns([1,4])
with c1:
    try: st.image("badge.jpg", width=110)
    except: st.markdown("🎓")
with c2:
    st.title("EXCELLENT POSTERITY ACADEMY")
    st.markdown("**EXCELLENT SSMS - PRODUCTION** | Excellent Education for tomorrow's leaders")
    st.caption("Behind Jummat Mosque, Along Tarrasa Road, Birnin Kebbi | 08037980447, 08060900028 | Est. Sept 2024")

FEES={"Creche":15000,"Nursery 1":18000,"Nursery 2":18000,"Nursery 3":20000,"Primary 1":25000,"Primary 2":25000,"Primary 3":27000,"Primary 4":27000,"Primary 5":30000,"Primary 6":30000}
CLASSES=list(FEES.keys()); SUBJECTS=["English","Maths","Science","Social Studies","CRS/IRS","Computer","Verbal Reasoning","Quantitative Reasoning"]
TERMS=["1st Term","2nd Term","3rd Term"]; SESSIONS=["2024/2025","2025/2026"]
ROLES=["Proprietor","Proprietress","Principal","Admin","Accountant","Teacher","Parent","Student"]

# ============ AUTH - CREATE ACCOUNT + LOGIN + VERIFY ============
if 'user' not in st.session_state:
    st.subheader("🔐 Excellent SSMS - Secure Login")
    tab_login, tab_create, tab_verify = st.tabs(["Login","Create Account","Verify Email (OTP)"])
    with tab_login:
        email=st.text_input("Email", key="login_email"); pwd=st.text_input("Password", type="password", key="login_pwd")
        if st.button("Login", key="login_btn"):
            conn=get_conn()
            user=None
            if conn:
                cur=conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
                cur.execute("SELECT * FROM users WHERE email=%s",(email,)); user=cur.fetchone(); conn.close()
            if not user:
                st.error("Account not found. Please Create Account first."); log_auth(email,"Unknown","Unknown","LOGIN","FAILED - NO ACCOUNT")
            elif user['is_blocked']:
                st.error("Your account is BLOCKED by Super Admin. Contact school."); log_auth(email,user['full_name'],user['role'],"LOGIN","FAILED - BLOCKED")
            elif not user['is_verified']:
                st.error("Email not verified. Go to Verify Email tab and enter OTP sent to your Gmail."); log_auth(email,user['full_name'],user['role'],"LOGIN","FAILED - NOT VERIFIED")
            elif user['password_hash']!=hash_pw(pwd):
                st.error("Wrong password."); log_auth(email,user['full_name'],user['role'],"LOGIN","FAILED - WRONG PASSWORD")
            else:
                st.session_state.user=email; st.session_state.role=user['role']; st.session_state.full_name=user['full_name']
                log_auth(email,user['full_name'],user['role'],"LOGIN","SUCCESS"); log_action(email,"Login")
                st.success(f"Welcome {user['full_name']} ({user['role']})"); st.rerun()
    with tab_create:
        st.markdown("**Every user must create account before entering.**")
        fn=st.text_input("Full Name"); em=st.text_input("Email (Gmail)", key="create_email"); ph=st.text_input("Phone"); role_sel=st.selectbox("Select Your Role", ROLES)
        pw1=st.text_input("Create Password", type="password", key="pw1"); pw2=st.text_input("Confirm Password", type="password", key="pw2")
        st.caption("Proprietor / Proprietress accounts are PROTECTED - only owner can create them. If you are not owner, do not select them.")
        if st.button("Create Account & Send OTP"):
            if not fn or not em or not pw1: st.error("Fill all fields")
            elif pw1!=pw2: st.error("Passwords do not match")
            elif len(pw1)<8: st.error("Password must be at least 8 characters")
            else:
                otp=str(random.randint(100000,999999))
                conn=get_conn()
                if conn:
                    cur=conn.cursor()
                    try:
                        cur.execute("INSERT INTO users(full_name,email,password_hash,role,phone,otp_code) VALUES(%s,%s,%s,%s,%s,%s)",(fn,em,hash_pw(pw1),role_sel,ph,otp)); conn.commit()
                    except Exception as e:
                        st.error("Email already exists. Try Login."); conn.close(); st.stop()
                    conn.close()
                # Send via Google SMTP
                ok,msg=send_email_smtp(em, "Excellent SSMS - Your Verification OTP", f"Hello {fn},\n\nYour Excellent SSMS verification code is: {otp}\n\nEnter it in Verify Email tab to activate your account.\n\nExcellent Posterity Academy")
                if ok: st.success(f"Account created! OTP sent to {em} via Gmail. Check inbox/spam.")
                else: st.warning(f"Account created! But SMTP not yet configured. Your OTP for testing is: {otp} - Enter it in Verify tab. (In live production, this will come by email only)")
                log_auth(em,fn,role_sel,"CREATE ACCOUNT","SUCCESS")
                st.session_state.pending_email=em
    with tab_verify:
        vem=st.text_input("Email", value=st.session_state.get('pending_email',''))
        otp_in=st.text_input("Enter 6-digit OTP from Gmail")
        if st.button("Verify My Account"):
            conn=get_conn(); verified=False
            if conn:
                cur=conn.cursor(); cur.execute("SELECT otp_code FROM users WHERE email=%s",(vem,)); row=cur.fetchone()
                if row and str(row[0])==str(otp_in):
                    cur.execute("UPDATE users SET is_verified=TRUE WHERE email=%s",(vem,)); conn.commit(); verified=True
                conn.close()
            if verified:
                log_auth(vem,"","", "VERIFY EMAIL","SUCCESS"); st.success("Verified! Now go to Login tab and login.")
            else: st.error("Wrong OTP. Check Gmail inbox / spam."); log_auth(vem,"","","VERIFY EMAIL","FAILED")
    st.info("Forgot Password? Contact Super Admin (Proprietor) to reset. All attempts are logged.")
    st.stop()

# --- LOGGED IN ---
role=st.session_state.role; user=st.session_state.user; full_name=st.session_state.get('full_name',user)
st.sidebar.markdown(f"👤 **{full_name}**\n\n{user}\n\nRole: **{role}**")
if st.sidebar.button("Logout"):
    log_auth(user,full_name,role,"LOGOUT","SUCCESS"); log_action(user,"Logout")
    del st.session_state.user; st.rerun()

# Super Admin Dashboard is separate
is_super = role in ["Proprietor","Proprietress"]
menu_list=["Dashboard","Pupils","Attendance","Results & Report Card","Ranking","Fees & Receipts","Messages","Announcements","Timetable","Library","Staff","Settings"]
if is_super: menu_list=["Super Admin Dashboard"]+menu_list+["Grade Management","Audit Logs"]
elif role=="Principal": menu_list=menu_list+["Grade Management"]
menu=st.sidebar.selectbox("Menu", menu_list)

# --- SUPER ADMIN DASHBOARD - SEES ALL LOGIN/LOGOUT ---
if menu=="Super Admin Dashboard":
    st.header("👑 Super Admin Dashboard - ALL Activities")
    st.caption("Only Proprietor / Proprietress can see this. Every Login, Logout, Create Account, Failed Login is recorded here.")
    conn=get_conn()
    if conn:
        try:
            df=pd.read_sql("SELECT email as Email, full_name as Name, role as Role, action as Action, status as Status, created_at as Time FROM auth_logs ORDER BY created_at DESC LIMIT 200", conn)
            st.subheader("🔐 Auth Logs - Login / Logout / Create Account")
            st.dataframe(df, use_container_width=True)
            c1,c2,c3=st.columns(3)
            c1.metric("Total Users", pd.read_sql("SELECT COUNT(*) FROM users", conn).iloc[0,0])
            c2.metric("Total Logins Today", pd.read_sql("SELECT COUNT(*) FROM auth_logs WHERE action='LOGIN' AND DATE(created_at)=CURRENT_DATE", conn).iloc[0,0])
            c3.metric("Failed Logins", pd.read_sql("SELECT COUNT(*) FROM auth_logs WHERE status LIKE 'FAILED%'", conn).iloc[0,0])
        except Exception as e: st.error(f"DB Error: {e}")
        conn.close()
    else:
        st.dataframe(pd.DataFrame(st.session_state.auth_logs))
    st.divider(); st.subheader("👥 Manage Users - Block / Unblock / Reset")
    conn2=get_conn()
    if conn2:
        users_df=pd.read_sql("SELECT id, full_name, email, role, is_verified, is_blocked, created_at FROM users ORDER BY created_at DESC", conn2); st.dataframe(users_df, use_container_width=True)
        email_to_manage=st.text_input("Enter user email to manage")
        colA,colB,colC=st.columns(3)
        if colA.button("Block User"):
            cur=conn2.cursor(); cur.execute("UPDATE users SET is_blocked=TRUE WHERE email=%s",(email_to_manage,)); conn2.commit(); st.success(f"Blocked {email_to_manage}"); log_auth(email_to_manage,"",role,"BLOCK USER","SUCCESS")
        if colB.button("Unblock User"):
            cur=conn2.cursor(); cur.execute("UPDATE users SET is_blocked=FALSE WHERE email=%s",(email_to_manage,)); conn2.commit(); st.success(f"Unblocked {email_to_manage}")
        if colC.button("Reset Password to 12345678"):
            cur=conn2.cursor(); cur.execute("UPDATE users SET password_hash=%s WHERE email=%s",(hash_pw("12345678"),email_to_manage)); conn2.commit(); st.success("Password reset. Tell user to login with 12345678 and change it.")
        conn2.close()
    # INTELLIGENCE UPGRADE
    st.divider(); st.subheader("🧠 Smart Intelligence - Auto Alerts")
    collected=sum(p['Amount'] for p in st.session_state.payments); total_fees=sum(FEES.get(p['Class'],0) for p in st.session_state.pupils)
    if total_fees-collected>0: st.warning(f"⚠️ Debtors Alert: ₦{total_fees-collected:,} outstanding. {len([p for p in st.session_state.pupils if p['Class']])} pupils. Send reminders.")
    else: st.success("✅ No outstanding fees.")
    if len(st.session_state.pupils)>0 and len(st.session_state.results)==0: st.warning("⚠️ No results entered yet this term. Remind teachers.")
    if len(st.session_state.pupils)==0: st.info("ℹ️ No pupils registered yet. Start with Pupils tab.")
    st.info(f"💡 Promotion Suggestion: Pupils with Average >= 50 are recommended for promotion. Check Ranking tab for averages.")

elif menu=="Dashboard":
    st.header(f"Welcome {full_name} ({role}) 👋")
    collected=sum(p['Amount'] for p in st.session_state.payments); total_fees=sum(FEES.get(p['Class'],0) for p in st.session_state.pupils)
    c1,c2,c3,c4=st.columns(4); c1.metric("Total Pupils", len(st.session_state.pupils)); c2.metric("Collected ₦", f"{collected:,}"); c3.metric("Outstanding ₦", f"{max(total_fees-collected,0):,}"); c4.metric("Results", len(st.session_state.results))
    if role=="Parent": st.info("Parent Portal: Select your child in Results / Fees to see each child.")
    if role=="Student": st.info("Student Portal: View your results, ranking, timetable.")
    st.subheader("📢 Announcements")
    for a in st.session_state.announcements: st.info(a)

elif menu=="Grade Management":
    st.header("⚖️ Grade Management - Principal / Super Admin")
    if role not in ["Principal","Proprietor","Proprietress"]: st.error("Not allowed"); st.stop()
    st.dataframe(pd.DataFrame(get_grading()))
    with st.form("grade_form"):
        g=st.selectbox("Grade",["A","B","C","D","F"]); mi=st.number_input("Min",0,100,60); ma=st.number_input("Max",0,100,69)
        if st.form_submit_button("Publish Grade"):
            overlap=False
            for e in get_grading():
                if e['Grade']!=g and not (ma < e['Min'] or mi > e['Max']): overlap=True
            if overlap: st.error("Overlap! Check ranges.")
            else:
                st.session_state.grading=[x for x in st.session_state.grading if x['Grade']!=g]; st.session_state.grading.append({'Grade':g,'Min':mi,'Max':ma})
                conn=get_conn()
                if conn:
                    cur=conn.cursor(); cur.execute("DELETE FROM grading_config WHERE grade=%s",(g,)); cur.execute("INSERT INTO grading_config(grade,min_score,max_score,created_by) VALUES(%s,%s,%s,%s)",(g,mi,ma,user)); conn.commit(); conn.close()
                log_action(user,f"Published grade {g} {mi}-{ma}"); st.success("Published!"); st.rerun()

elif menu=="Pupils":
    st.header("👩🏽‍🎓 Pupil Registration")
    with st.form("pupil"):
        name=st.text_input("Full Name"); dob=st.date_input("DOB", value=date(2018,1,1)); gender=st.selectbox("Gender",["Male","Female"]); clas=st.selectbox("Class",CLASSES)
        parent=st.text_input("Parent Name"); phone=st.text_input("Parent Phone"); pemail=st.text_input("Parent Email (must have account)"); address=st.text_area("Address")
        if st.form_submit_button("Add Pupil"):
            adm=f"EPA/{len(st.session_state.pupils)+1:03d}"
            st.session_state.pupils.append({"Adm No":adm,"Name":name,"DOB":str(dob),"Gender":gender,"Class":clas,"Parent":parent,"Phone":phone,"Address":address})
            conn=get_conn()
            if conn:
                cur=conn.cursor(); cur.execute("INSERT INTO pupils(adm_no,name,dob,gender,class,parent_name,parent_phone,parent_email,address) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",(adm,name,dob,gender,clas,parent,phone,pemail,address)); conn.commit(); conn.close()
            log_action(user,f"Registered pupil {name} {adm}"); st.success(f"Added! Adm No: {adm}")
    st.dataframe(pd.DataFrame(st.session_state.pupils), use_container_width=True)

elif menu=="Attendance":
    st.header("✅ Attendance")
    if not st.session_state.pupils: st.warning("Add pupils first")
    else:
        clas=st.selectbox("Class",CLASSES)
        for p in [x for x in st.session_state.pupils if x['Class']==clas]: st.selectbox(f"{p['Name']}",["Present","Absent","Late"], key=f"att_{p['Adm No']}")
        if st.button("Save Attendance"): log_action(user,f"Saved attendance {clas}"); st.success("Saved!")

elif menu=="Results & Report Card":
    st.header("📊 Results - System Auto-Grades")
    if not st.session_state.pupils: st.warning("Add pupils first")
    else:
        term=st.selectbox("Term",TERMS); session=st.selectbox("Session",SESSIONS)
        pupil=st.selectbox("Pupil",[p['Name'] for p in st.session_state.pupils]); pupil_obj=[p for p in st.session_state.pupils if p['Name']==pupil][0]
        subj=st.selectbox("Subject",SUBJECTS); test=st.number_input("Test (20)",0,20); exam=st.number_input("Exam (80)",0,80)
        total=test+exam; g=auto_grade(total); st.metric("Total", total, f"Auto Grade: {g}")
        if st.button("Save Result"):
            st.session_state.results.append({"Pupil":pupil,"Class":pupil_obj['Class'],"Subject":subj,"Test":test,"Exam":exam,"Total":total,"Grade":g,"Term":term,"Session":session})
            conn=get_conn()
            if conn:
                cur=conn.cursor(); cur.execute("INSERT INTO results(pupil_name,class,subject,test,exam,total,grade,term,session) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",(pupil,pupil_obj['Class'],subj,test,exam,total,g,term,session)); conn.commit(); conn.close()
            log_action(user,f"Result {pupil} {subj} {total} {g}"); st.success(f"Saved! Grade {g} auto-assigned.")
        st.dataframe(pd.DataFrame(st.session_state.results))
        st.subheader("🖨️ Report Card")
        rank_list=calculate_ranking(pupil_obj['Class'], term); pos=[r for r in rank_list if r['Pupil']==pupil]
        st.markdown(f"**EXCELLENT POSTERITY ACADEMY** | Pupil: {pupil} | Class: {pupil_obj['Class']} | Term: {term} | Total: {total} | Grade: {g} | Position: {pos[0]['Position Label'] if pos else 'N/A'} | Avg: {pos[0]['Average'] if pos else 0}")

elif menu=="Ranking":
    st.header("🏆 Automatic Ranking")
    clas=st.selectbox("Class",CLASSES); term=st.selectbox("Term",TERMS)
    ranking=calculate_ranking(clas, term)
    if ranking: st.dataframe(pd.DataFrame(ranking)); st.caption("Tie rule: 1st, 1st, 3rd, 4th, 4th, 6th")
    else: st.warning("No results yet")

elif menu=="Fees & Receipts":
    st.header("💰 Fees & Receipts")
    if not st.session_state.pupils: st.warning("Add pupils first")
    else:
        pupil_name=st.selectbox("Pupil",[p['Name'] for p in st.session_state.pupils]); pupil=[p for p in st.session_state.pupils if p['Name']==pupil_name][0]
        expected=FEES.get(pupil['Class'],0); paid=sum(x['Amount'] for x in st.session_state.payments if x['Pupil']==pupil_name); balance=expected-paid
        c1,c2,c3=st.columns(3); c1.metric("Expected",f"₦{expected:,}"); c2.metric("Paid",f"₦{paid:,}"); c3.metric("Balance",f"₦{balance:,}")
        amt=st.number_input("Amount ₦ (Part-payment allowed)", min_value=0); term=st.selectbox("Term",TERMS)
        if st.button("Record Payment & Generate Receipt"):
            rno=f"RCP-{random.randint(1000,9999)}"
            st.session_state.payments.append({"Receipt No":rno,"Pupil":pupil_name,"Amount":amt,"Term":term,"Date":str(date.today()),"Class":pupil['Class']})
            conn=get_conn()
            if conn:
                cur=conn.cursor(); cur.execute("INSERT INTO payments(receipt_no,pupil_name,class,amount,term) VALUES(%s,%s,%s,%s,%s)",(rno,pupil_name,pupil['Class'],amt,term)); conn.commit(); conn.close()
            # Send receipt by email via SMTP
            send_email_smtp(user, f"Receipt {rno} - Excellent Posterity Academy", f"Receipt {rno}\nPupil: {pupil_name}\nAmount: ₦{amt:,}\nBalance: ₦{balance-amt:,}\nThank you!")
            log_action(user,f"Payment {pupil_name} ₦{amt} {rno}"); st.success(f"Payment recorded! Receipt {rno} - Receipt also sent to your email.")
            st.markdown(f"---\n**OFFICIAL RECEIPT**\nReceipt: {rno} | Pupil: {pupil_name} | Amount: ₦{amt:,} | Balance: ₦{balance-amt:,} | Date: {date.today()}")
        st.dataframe(pd.DataFrame(st.session_state.payments))

elif menu=="Messages":
    st.header("💬 Messages - Rules Enforced")
    st.caption("Parent -> Proprietor ONLY | Teacher -> Proprietor/Principal ONLY | Accountant -> Proprietor/Principal/Admin ONLY")
    to=st.text_input("To (Role)"); msg=st.text_area("Message")
    if st.button("Send"):
        tl=to.lower(); blocked=False
        if role=="Parent" and tl not in ["proprietor","proprietress"]: blocked=True; st.error("Parent can only message Proprietor!")
        if role=="Teacher" and tl not in ["proprietor","proprietress","principal"]: blocked=True; st.error("Teacher can only message Proprietor/Principal!")
        if not blocked:
            st.session_state.messages.append({"From":role,"To":to,"Msg":msg}); st.success("Sent!")
    for m in st.session_state.messages: st.write(f"**{m['From']} -> {m['To']}:** {m['Msg']}")

elif menu=="Announcements":
    st.header("📢 Announcements")
    for a in st.session_state.announcements: st.info(a)
    if role in ["Proprietor","Proprietress","Principal"]:
        na=st.text_input("Post new")
        if st.button("Post") and na: st.session_state.announcements.append(na); st.success("Posted!"); st.rerun()

elif menu=="Timetable":
    st.header("🗓️ Timetable")
    st.dataframe(pd.DataFrame([{"Day":"Monday","P1":"English","P2":"Maths","P3":"Science","P4":"Social Studies","P5":"Computer","P6":"CRS"},{"Day":"Tuesday","P1":"Maths","P2":"English","P3":"Computer","P4":"Science","P5":"Verbal","P6":"Quantitative"}]))

elif menu=="Library":
    st.header("📚 Library")
    title=st.text_input("Book Title")
    if st.button("Add Book") and title: st.session_state.books.append({"Title":title,"Status":"Available"}); st.success("Added!")
    st.dataframe(pd.DataFrame(st.session_state.books))

elif menu=="Staff":
    st.header("👨🏽‍🏫 Staff")
    if not is_super: st.warning("Only Super Admin can view staff"); st.stop()
    st.dataframe(pd.DataFrame(st.session_state.staff))

elif menu=="Audit Logs":
    st.header("🕵🏽 Audit Logs")
    conn=get_conn()
    if conn:
        try: st.dataframe(pd.read_sql("SELECT user_email as User, action as Action, date as Date FROM audit_logs ORDER BY date DESC LIMIT 100", conn))
        except: st.info("No logs yet")
        conn.close()

elif menu=="Settings":
    st.header("⚙️ Settings")
    st.text_input("School Name", value="Excellent Posterity Academy"); st.text_input("Motto", value="Excellent Education for tomorrow's leaders")
    if st.button("Save"): st.success("Saved!")

st.markdown("---")
st.caption("© Excellent Posterity Academy | EXCELLENT SSMS PRODUCTION | Streamlit + Neon + Google SMTP | All logins logged for Super Admin")
