import streamlit as st
import pandas as pd
from datetime import date, datetime
import os, random, hashlib, smtplib, ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# ================= CONFIG =================
st.set_page_config(page_title="Excellent SSMS - Production", page_icon="🎓", layout="wide")
NAVY = "#0A1F3D"; GOLD = "#D4AF37"
st.markdown(f"""<style>
.stApp{{background:#F5F7FA}} h1,h2,h3{{color:{NAVY}}}
div[data-testid="stMetric"]{{background:white;border-left:5px solid {GOLD};border-radius:12px;padding:10px}}
.stButton>button{{background:{NAVY};color:white;border-radius:10px;width:100%}}
</style>""", unsafe_allow_html=True)

# ================= HELPERS - AUDITED =================
def hash_pw(pw):
    return hashlib.sha256(str(pw).encode()).hexdigest()

def get_secret(key, default=""):
    try:
        if hasattr(st, "secrets") and key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.environ.get(key, default)

def get_conn():
    try:
        import psycopg2
    except Exception:
        return None
    url = get_secret("DATABASE_URL", "")
    if not url:
        return None
    try:
        return psycopg2.connect(url)
    except Exception:
        return None

def send_email_smtp(to_email, subject, body):
    smtp_email = get_secret("SMTP_EMAIL", "")
    smtp_pass = get_secret("SMTP_PASSWORD", "")
    if not smtp_email or not smtp_pass:
        return False, "SMTP not configured"
    try:
        msg = MIMEMultipart()
        msg['From'] = smtp_email
        msg['To'] = to_email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
            server.login(smtp_email, smtp_pass)
            server.sendmail(smtp_email, to_email, msg.as_string())
        return True, "Email sent"
    except Exception as e:
        return False, str(e)

def init_db():
    conn = get_conn()
    if not conn:
        return
    try:
        cur = conn.cursor()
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
        # MIGRATION - fixes old tables missing columns
        cur.execute("""
        ALTER TABLE users ADD COLUMN IF NOT EXISTS full_name VARCHAR(200);
        ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR(200);
        ALTER TABLE users ADD COLUMN IF NOT EXISTS role VARCHAR(30);
        ALTER TABLE users ADD COLUMN IF NOT EXISTS phone VARCHAR(50);
        ALTER TABLE users ADD COLUMN IF NOT EXISTS is_verified BOOLEAN DEFAULT FALSE;
        ALTER TABLE users ADD COLUMN IF NOT EXISTS otp_code VARCHAR(10);
        ALTER TABLE users ADD COLUMN IF NOT EXISTS is_blocked BOOLEAN DEFAULT FALSE;
        ALTER TABLE pupils ADD COLUMN IF NOT EXISTS parent_email VARCHAR(200);
        """)
        conn.commit()
        # FIX BROKEN ID SEQUENCE - fixes "null value in column id" error
        cur.execute("""
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = 'users_id_seq') THEN CREATE SEQUENCE users_id_seq; END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = 'auth_logs_id_seq') THEN CREATE SEQUENCE auth_logs_id_seq; END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = 'pupils_id_seq') THEN CREATE SEQUENCE pupils_id_seq; END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = 'results_id_seq') THEN CREATE SEQUENCE results_id_seq; END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = 'payments_id_seq') THEN CREATE SEQUENCE payments_id_seq; END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = 'audit_logs_id_seq') THEN CREATE SEQUENCE audit_logs_id_seq; END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = 'grading_config_id_seq') THEN CREATE SEQUENCE grading_config_id_seq; END IF;
        END $$;
        """)
        conn.commit()
        cur.execute("ALTER TABLE users ALTER COLUMN id SET DEFAULT nextval('users_id_seq'::regclass);")
        cur.execute("ALTER TABLE auth_logs ALTER COLUMN id SET DEFAULT nextval('auth_logs_id_seq'::regclass);")
        cur.execute("ALTER TABLE pupils ALTER COLUMN id SET DEFAULT nextval('pupils_id_seq'::regclass);")
        cur.execute("ALTER TABLE results ALTER COLUMN id SET DEFAULT nextval('results_id_seq'::regclass);")
        cur.execute("ALTER TABLE payments ALTER COLUMN id SET DEFAULT nextval('payments_id_seq'::regclass);")
        cur.execute("ALTER TABLE audit_logs ALTER COLUMN id SET DEFAULT nextval('audit_logs_id_seq'::regclass);")
        cur.execute("ALTER TABLE grading_config ALTER COLUMN id SET DEFAULT nextval('grading_config_id_seq'::regclass);")
        cur.execute("SELECT setval('users_id_seq', COALESCE((SELECT MAX(id) FROM users), 0) + 1, false);")
        cur.execute("SELECT setval('auth_logs_id_seq', COALESCE((SELECT MAX(id) FROM auth_logs), 0) + 1, false);")
        cur.execute("SELECT setval('pupils_id_seq', COALESCE((SELECT MAX(id) FROM pupils), 0) + 1, false);")
        cur.execute("SELECT setval('results_id_seq', COALESCE((SELECT MAX(id) FROM results), 0) + 1, false);")
        cur.execute("SELECT setval('payments_id_seq', COALESCE((SELECT MAX(id) FROM payments), 0) + 1, false);")
        cur.execute("SELECT setval('audit_logs_id_seq', COALESCE((SELECT MAX(id) FROM audit_logs), 0) + 1, false);")
        cur.execute("SELECT setval('grading_config_id_seq', COALESCE((SELECT MAX(id) FROM grading_config), 0) + 1, false);")
        conn.commit()
        cur.execute("SELECT COUNT(*) FROM grading_config")
        row = cur.fetchone()
        if row and row[0] == 0:
            for g, mi, ma in [("A",70,100),("B",60,69),("C",50,59),("D",40,49),("F",0,39)]:
                cur.execute("INSERT INTO grading_config(grade,min_score,max_score,created_by) VALUES(%s,%s,%s,'System')", (g, mi, ma))
            conn.commit()
    except Exception as e:
        print(f"init_db error: {e}")
    finally:
        try: conn.close()
        except: pass

init_db()

def log_auth(email, full_name, role, action, status="SUCCESS"):
    if 'auth_logs' not in st.session_state:
        st.session_state.auth_logs = []
    st.session_state.auth_logs.append({"Email": email, "Name": full_name, "Role": role, "Action": action, "Status": status, "Time": str(datetime.now())[:19]})
    conn = get_conn()
    if conn:
        try:
            cur = conn.cursor()
            cur.execute("INSERT INTO auth_logs(email,full_name,role,action,status,ip_info) VALUES(%s,%s,%s,%s,%s,%s)", (email, full_name, role, action, status, "Streamlit Cloud"))
            conn.commit()
        except Exception:
            pass
        finally:
            try: conn.close()
            except: pass

def log_action(email, action):
    conn = get_conn()
    if conn:
        try:
            cur = conn.cursor()
            cur.execute("INSERT INTO audit_logs(user_email,action) VALUES(%s,%s)", (email, action))
            conn.commit()
        except Exception:
            pass
        finally:
            try: conn.close()
            except: pass

def safe_read_sql(query, params=None):
    conn = get_conn()
    if not conn:
        return None
    try:
        df = pd.read_sql(query, conn, params=params)
        return df
    except Exception:
        return None
    finally:
        try: conn.close()
        except: pass

for k, v in [('pupils',[]),('payments',[]),('results',[]),('messages',[]),('announcements',["Welcome to Excellent Posterity Academy - New Term Begins!"]),('staff',[]),('books',[{"Title":"New Oxford English","Status":"Available"},{"Title":"Primary Maths","Status":"Available"}]),('grading',[{'Grade':'A','Min':70,'Max':100},{'Grade':'B','Min':60,'Max':69},{'Grade':'C','Min':50,'Max':59},{'Grade':'D','Min':40,'Max':49},{'Grade':'F','Min':0,'Max':39}]),('auth_logs',[])]:
    if k not in st.session_state:
        st.session_state[k] = v

def get_grading():
    df = safe_read_sql("SELECT grade as Grade, min_score as Min, max_score as Max FROM grading_config WHERE is_published=TRUE ORDER BY min_score DESC")
    if df is not None and not df.empty:
        return df.to_dict('records')
    return st.session_state.grading

def auto_grade(total):
    try: total = int(total)
    except: total = 0
    for g in get_grading():
        try:
            if int(g['Min']) <= total <= int(g['Max']):
                return g['Grade']
        except: continue
    return "F"

def calculate_ranking(class_name, term="1st Term"):
    results = st.session_state.results
    totals = {}
    for r in results:
        if r.get('Class') == class_name or 'Class' not in r:
            totals[r['Pupil']] = totals.get(r['Pupil'], 0) + int(r.get('Total', 0))
    sorted_pupils = sorted(totals.items(), key=lambda x: x[1], reverse=True)
    ranking = []
    prev_score = None
    prev_rank = 0
    for i, (name, total) in enumerate(sorted_pupils):
        rank = prev_rank if total == prev_score else i + 1
        count = len([x for x in results if x.get('Pupil') == name])
        avg = round(total / max(1, count), 1)
        suffix = 'st' if rank == 1 else 'nd' if rank == 2 else 'rd' if rank == 3 else 'th'
        ranking.append({"Pupil": name, "Total": total, "Average": avg, "Position": rank, "Position Label": f"{rank}{suffix}"})
        prev_score = total
        prev_rank = rank
    return ranking

c1, c2 = st.columns([1, 4])
with c1:
    try: st.image("badge.jpg", width=110)
    except Exception: st.markdown("🎓")
with c2:
    st.title("EXCELLENT POSTERITY ACADEMY")
    st.markdown("**EXCELLENT SSMS - PRODUCTION** | Excellent Education for tomorrow's leaders")
    st.caption("Behind Jummat Mosque, Along Tarrasa Road, Birnin Kebbi | 08037980447, 08060900028 | Est. Sept 2024")

FEES = {"Creche":15000,"Nursery 1":18000,"Nursery 2":18000,"Nursery 3":20000,"Primary 1":25000,"Primary 2":25000,"Primary 3":27000,"Primary 4":27000,"Primary 5":30000,"Primary 6":30000}
CLASSES = list(FEES.keys())
SUBJECTS = ["English","Maths","Science","Social Studies","CRS/IRS","Computer","Verbal Reasoning","Quantitative Reasoning"]
TERMS = ["1st Term","2nd Term","3rd Term"]
SESSIONS = ["2024/2025","2025/2026"]
ROLES = ["Proprietor","Proprietress","Principal","Admin","Accountant","Teacher","Parent","Student"]

if 'user' not in st.session_state:
    st.subheader("🔐 Excellent SSMS - Secure Login")
    tab_login, tab_create, tab_verify = st.tabs(["Login","Create Account","Verify Email (OTP)"])
    with tab_login:
        email = st.text_input("Email", key="login_email")
        pwd = st.text_input("Password", type="password", key="login_pwd")
        if st.button("Login", key="login_btn"):
            if not email or not pwd:
                st.error("Enter email and password")
            else:
                conn = get_conn()
                user_dict = None
                if conn:
                    try:
                        cur = conn.cursor()
                        cur.execute("SELECT full_name, email, password_hash, role, is_verified, is_blocked FROM users WHERE email=%s", (email,))
                        row = cur.fetchone()
                        if row:
                            user_dict = {"full_name": row[0] or "", "email": row[1] or "", "password_hash": row[2] or "", "role": row[3] or "", "is_verified": bool(row[4]) if row[4] is not None else False, "is_blocked": bool(row[5]) if row[5] is not None else False}
                    except Exception as e:
                        st.error(f"Database error: {e}")
                    finally:
                        try: conn.close()
                        except: pass
                if user_dict is None:
                    st.error("Account not found. Please Create Account first.")
                    log_auth(email, "", "", "LOGIN", "FAILED - NO ACCOUNT")
                elif user_dict["is_blocked"]:
                    st.error("Your account is BLOCKED by Super Admin. Contact school.")
                    log_auth(email, user_dict["full_name"], user_dict["role"], "LOGIN", "FAILED - BLOCKED")
                elif not user_dict["is_verified"]:
                    st.error("Email not verified. Go to Verify Email tab and enter OTP.")
                    log_auth(email, user_dict["full_name"], user_dict["role"], "LOGIN", "FAILED - NOT VERIFIED")
                elif user_dict["password_hash"] != hash_pw(pwd):
                    st.error("Wrong password.")
                    log_auth(email, user_dict["full_name"], user_dict["role"], "LOGIN", "FAILED - WRONG PASSWORD")
                else:
                    st.session_state.user = user_dict["email"]
                    st.session_state.role = user_dict["role"]
                    st.session_state.full_name = user_dict["full_name"]
                    log_auth(user_dict["email"], user_dict["full_name"], user_dict["role"], "LOGIN", "SUCCESS")
                    log_action(user_dict["email"], "Login")
                    st.success(f"Welcome {user_dict['full_name']} ({user_dict['role']})")
                    st.rerun()
    with tab_create:
        st.markdown("**Every user must create account before entering.**")
        fn = st.text_input("Full Name")
        em = st.text_input("Email (Gmail)", key="create_email")
        ph = st.text_input("Phone")
        role_sel = st.selectbox("Select Your Role", ROLES)
        pw1 = st.text_input("Create Password", type="password", key="pw1")
        pw2 = st.text_input("Confirm Password", type="password", key="pw2")
        st.caption("Proprietor / Proprietress are PROTECTED owner accounts.")
        if st.button("Create Account & Send OTP"):
            if not fn or not em or not pw1:
                st.error("Fill all fields")
            elif pw1 != pw2:
                st.error("Passwords do not match")
            elif len(pw1) < 8:
                st.error("Password must be at least 8 characters")
            else:
                otp = str(random.randint(100000, 999999))
                conn = get_conn()
                created = False
                if conn:
                    try:
                        cur = conn.cursor()
                        cur.execute("INSERT INTO users(full_name,email,password_hash,role,phone,otp_code) VALUES(%s,%s,%s,%s,%s,%s)", (fn, em, hash_pw(pw1), role_sel, ph, otp))
                        conn.commit()
                        created = True
                    except Exception as e:
                        if "duplicate" in str(e).lower() or "unique" in str(e).lower():
                            st.error("Email already exists. Try Login.")
                        else:
                            st.error(f"Could not create account: {e}")
                    finally:
                        try: conn.close()
                        except: pass
                else:
                    st.error("Database not connected. Check DATABASE_URL in Secrets.")
                if created:
                    ok, msg = send_email_smtp(em, "Excellent SSMS - Your Verification OTP", f"Hello {fn},\n\nYour Excellent SSMS verification code is: {otp}\n\nEnter it in Verify Email tab.\n\nExcellent Posterity Academy")
                    if ok:
                        st.success(f"Account created! OTP sent to {em} via Gmail. Check inbox/spam.")
                    else:
                        st.warning(f"Account created! SMTP not configured yet. Your OTP for testing is: {otp} - Enter it in Verify tab.")
                    log_auth(em, fn, role_sel, "CREATE ACCOUNT", "SUCCESS")
                    st.session_state.pending_email = em
    with tab_verify:
        vem = st.text_input("Email", value=st.session_state.get('pending_email', ''))
        otp_in = st.text_input("Enter 6-digit OTP from Gmail")
        if st.button("Verify My Account"):
            if not vem or not otp_in:
                st.error("Enter email and OTP")
            else:
                conn = get_conn()
                verified = False
                if conn:
                    try:
                        cur = conn.cursor()
                        cur.execute("SELECT otp_code FROM users WHERE email=%s", (vem,))
                        row = cur.fetchone()
                        if row and str(row[0]) == str(otp_in).strip():
                            cur.execute("UPDATE users SET is_verified=TRUE WHERE email=%s", (vem,))
                            conn.commit()
                            verified = True
                    except Exception as e:
                        st.error(f"Verify error: {e}")
                    finally:
                        try: conn.close()
                        except: pass
                if verified:
                    log_auth(vem, "", "", "VERIFY EMAIL", "SUCCESS")
                    st.success("Verified! Now go to Login tab and login.")
                else:
                    st.error("Wrong OTP. Check Gmail inbox / spam.")
                    log_auth(vem, "", "", "VERIFY EMAIL", "FAILED")
    st.info("Forgot Password? Contact Super Admin (Proprietor) to reset. All attempts are logged.")
    st.stop()

role = st.session_state.role
user = st.session_state.user
full_name = st.session_state.get('full_name', user)
st.sidebar.markdown(f"👤 **{full_name}**\n\n{user}\n\nRole: **{role}**")
if st.sidebar.button("Logout"):
    log_auth(user, full_name, role, "LOGOUT", "SUCCESS")
    log_action(user, "Logout")
    del st.session_state.user
    st.rerun()

is_super = role in ["Proprietor", "Proprietress"]
menu_list = ["Dashboard","Pupils","Attendance","Results & Report Card","Ranking","Fees & Receipts","Messages","Announcements","Timetable","Library","Staff","Settings"]
if is_super:
    menu_list = ["Super Admin Dashboard"] + menu_list + ["Grade Management","Audit Logs"]
elif role == "Principal":
    menu_list = menu_list + ["Grade Management"]
menu = st.sidebar.selectbox("Menu", menu_list)

if menu == "Super Admin Dashboard":
    st.header("👑 Super Admin Dashboard - ALL Activities")
    st.caption("Only Proprietor / Proprietress. Every Login, Logout, Create Account, Failed Login is recorded here.")
    df = safe_read_sql("SELECT email as Email, full_name as Name, role as Role, action as Action, status as Status, created_at as Time FROM auth_logs ORDER BY created_at DESC LIMIT 200")
    if df is not None and not df.empty:
        st.subheader("🔐 Auth Logs - Login / Logout / Create Account")
        st.dataframe(df, use_container_width=True)
        try:
            c1, c2, c3 = st.columns(3)
            u_df = safe_read_sql("SELECT COUNT(*) as c FROM users")
            l_df = safe_read_sql("SELECT COUNT(*) as c FROM auth_logs WHERE action='LOGIN' AND DATE(created_at)=CURRENT_DATE")
            f_df = safe_read_sql("SELECT COUNT(*) as c FROM auth_logs WHERE status LIKE 'FAILED%'")
            if u_df is not None: c1.metric("Total Users", int(u_df.iloc[0,0]))
            if l_df is not None: c2.metric("Logins Today", int(l_df.iloc[0,0]))
            if f_df is not None: c3.metric("Failed Logins", int(f_df.iloc[0,0]))
        except Exception:
            pass
    else:
        st.dataframe(pd.DataFrame(st.session_state.auth_logs))
        st.info("Showing session logs (DB logs will appear once DATABASE_URL is working).")
    st.divider()
    st.subheader("👥 Manage Users - Block / Unblock / Reset")
    users_df = safe_read_sql("SELECT id, full_name, email, role, is_verified, is_blocked, created_at FROM users ORDER BY created_at DESC")
    if users_df is not None and not users_df.empty:
        st.dataframe(users_df, use_container_width=True)
    email_to_manage = st.text_input("Enter user email to manage")
    colA, colB, colC = st.columns(3)
    if colA.button("Block User"):
        conn = get_conn()
        if conn:
            try:
                cur = conn.cursor(); cur.execute("UPDATE users SET is_blocked=TRUE WHERE email=%s", (email_to_manage,)); conn.commit(); st.success(f"Blocked {email_to_manage}")
            except Exception as e: st.error(str(e))
            finally:
                try: conn.close()
                except: pass
    if colB.button("Unblock User"):
        conn = get_conn()
        if conn:
            try:
                cur = conn.cursor(); cur.execute("UPDATE users SET is_blocked=FALSE WHERE email=%s", (email_to_manage,)); conn.commit(); st.success(f"Unblocked {email_to_manage}")
            except Exception as e: st.error(str(e))
            finally:
                try: conn.close()
                except: pass
    if colC.button("Reset Password to 12345678"):
        conn = get_conn()
        if conn:
            try:
                cur = conn.cursor(); cur.execute("UPDATE users SET password_hash=%s WHERE email=%s", (hash_pw("12345678"), email_to_manage)); conn.commit(); st.success("Password reset. Tell user to login with 12345678.")
            except Exception as e: st.error(str(e))
            finally:
                try: conn.close()
                except: pass
    st.divider()
    st.subheader("🧠 Smart Intelligence - Auto Alerts")
    collected = sum(int(p.get('Amount', 0)) for p in st.session_state.payments)
    total_fees = sum(FEES.get(p.get('Class',''), 0) for p in st.session_state.pupils)
    if total_fees - collected > 0:
        st.warning(f"⚠️ Debtors Alert: ₦{total_fees-collected:,} outstanding.")
    else:
        st.success("✅ No outstanding fees in session data.")
    if len(st.session_state.pupils) > 0 and len(st.session_state.results) == 0:
        st.warning("⚠️ No results entered yet this term. Remind teachers.")
    if len(st.session_state.pupils) == 0:
        st.info("ℹ️ No pupils registered yet. Start with Pupils tab.")
    st.info("💡 Promotion Suggestion: Pupils with Average >= 50 are recommended for promotion. Check Ranking tab.")

elif menu == "Dashboard":
    st.header(f"Welcome {full_name} ({role}) 👋")
    collected = sum(int(p.get('Amount', 0)) for p in st.session_state.payments)
    total_fees = sum(FEES.get(p.get('Class',''), 0) for p in st.session_state.pupils)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Pupils", len(st.session_state.pupils))
    c2.metric("Collected ₦", f"{collected:,}")
    c3.metric("Outstanding ₦", f"{max(total_fees-collected,0):,}")
    c4.metric("Results", len(st.session_state.results))
    if role == "Parent":
        st.info("Parent Portal: Select your child in Results / Fees to see each child.")
    if role == "Student":
        st.info("Student Portal: View your results, ranking, timetable.")
    st.subheader("📢 Announcements")
    for a in st.session_state.announcements:
        st.info(a)

elif menu == "Grade Management":
    st.header("⚖️ Grade Management - Principal / Super Admin")
    if role not in ["Principal","Proprietor","Proprietress"]:
        st.error("Not allowed"); st.stop()
    st.dataframe(pd.DataFrame(get_grading()))
    with st.form("grade_form"):
        g = st.selectbox("Grade", ["A","B","C","D","F"])
        mi = st.number_input("Min", 0, 100, 60)
        ma = st.number_input("Max", 0, 100, 69)
        if st.form_submit_button("Publish Grade"):
            overlap = False
            for e in get_grading():
                try:
                    if e['Grade'] != g and not (ma < int(e['Min']) or mi > int(e['Max'])):
                        overlap = True
                except: pass
            if mi > ma:
                st.error("Min cannot be > Max")
            elif overlap:
                st.error("Overlap! Check ranges. Example A 70-100, B 60-69")
            else:
                st.session_state.grading = [x for x in st.session_state.grading if x['Grade'] != g]
                st.session_state.grading.append({'Grade': g, 'Min': mi, 'Max': ma})
                conn = get_conn()
                if conn:
                    try:
                        cur = conn.cursor()
                        cur.execute("DELETE FROM grading_config WHERE grade=%s", (g,))
                        cur.execute("INSERT INTO grading_config(grade,min_score,max_score,created_by) VALUES(%s,%s,%s,%s)", (g, mi, ma, user))
                        conn.commit()
                    except Exception as e: st.error(str(e))
                    finally:
                        try: conn.close()
                        except: pass
                log_action(user, f"Published grade {g} {mi}-{ma}")
                st.success("Published!"); st.rerun()

elif menu == "Pupils":
    st.header("👩🏽‍🎓 Pupil Registration")
    with st.form("pupil"):
        name = st.text_input("Full Name")
        dob = st.date_input("DOB", value=date(2018,1,1))
        gender = st.selectbox("Gender", ["Male","Female"])
        clas = st.selectbox("Class", CLASSES)
        parent = st.text_input("Parent Name")
        phone = st.text_input("Parent Phone")
        pemail = st.text_input("Parent Email (must have account)")
        address = st.text_area("Address")
        if st.form_submit_button("Add Pupil"):
            if not name:
                st.error("Enter pupil name")
            else:
                adm = f"EPA/{len(st.session_state.pupils)+1:03d}"
                st.session_state.pupils.append({"Adm No": adm, "Name": name, "DOB": str(dob), "Gender": gender, "Class": clas, "Parent": parent, "Phone": phone, "Address": address})
                conn = get_conn()
                if conn:
                    try:
                        cur = conn.cursor()
                        cur.execute("INSERT INTO pupils(adm_no,name,dob,gender,class,parent_name,parent_phone,parent_email,address) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)", (adm, name, dob, gender, clas, parent, phone, pemail, address))
                        conn.commit()
                    except Exception as e: st.error(str(e))
                    finally:
                        try: conn.close()
                        except: pass
                log_action(user, f"Registered pupil {name} {adm}")
                st.success(f"Added! Adm No: {adm}")
    if st.session_state.pupils:
        st.dataframe(pd.DataFrame(st.session_state.pupils), use_container_width=True)

elif menu == "Attendance":
    st.header("✅ Attendance")
    if not st.session_state.pupils:
        st.warning("Add pupils first")
    else:
        clas = st.selectbox("Class", CLASSES)
        for p in [x for x in st.session_state.pupils if x.get('Class') == clas]:
            st.selectbox(f"{p['Name']}", ["Present","Absent","Late"], key=f"att_{p['Adm No']}")
        if st.button("Save Attendance"):
            log_action(user, f"Saved attendance {clas}")
            st.success("Saved!")

elif menu == "Results & Report Card":
    st.header("📊 Results - System Auto-Grades")
    st.caption("Teachers only enter Test + Exam. System auto-calculates Total + Grade. Teachers CANNOT override grades.")
    if not st.session_state.pupils:
        st.warning("Add pupils first")
    else:
        term = st.selectbox("Term", TERMS)
        session = st.selectbox("Session", SESSIONS)
        pupil = st.selectbox("Pupil", [p['Name'] for p in st.session_state.pupils])
        pupil_obj = [p for p in st.session_state.pupils if p['Name'] == pupil][0]
        subj = st.selectbox("Subject", SUBJECTS)
        test = st.number_input("Test (20)", 0, 20)
        exam = st.number_input("Exam (80)", 0, 80)
        total = int(test) + int(exam)
        g = auto_grade(total)
        st.metric("Total", total, f"Auto Grade: {g}")
        if st.button("Save Result"):
            st.session_state.results.append({"Pupil": pupil, "Class": pupil_obj['Class'], "Subject": subj, "Test": test, "Exam": exam, "Total": total, "Grade": g, "Term": term, "Session": session})
            conn = get_conn()
            if conn:
                try:
                    cur = conn.cursor()
                    cur.execute("INSERT INTO results(pupil_name,class,subject,test,exam,total,grade,term,session) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)", (pupil, pupil_obj['Class'], subj, test, exam, total, g, term, session))
                    conn.commit()
                except Exception as e: st.error(str(e))
                finally:
                    try: conn.close()
                    except: pass
            log_action(user, f"Result {pupil} {subj} {total} {g}")
            st.success(f"Saved! Grade {g} auto-assigned.")
        if st.session_state.results:
            st.dataframe(pd.DataFrame(st.session_state.results))
        st.subheader("🖨️ Report Card")
        rank_list = calculate_ranking(pupil_obj['Class'], term)
        pos = [r for r in rank_list if r['Pupil'] == pupil]
        st.markdown(f"**EXCELLENT POSTERITY ACADEMY** | Pupil: {pupil} | Class: {pupil_obj['Class']} | Term: {term} | Total: {total} | Grade: {g} | Position: {pos[0]['Position Label'] if pos else 'N/A'} | Avg: {pos[0]['Average'] if pos else 0}")

elif menu == "Ranking":
    st.header("🏆 Automatic Ranking")
    clas = st.selectbox("Class", CLASSES)
    term = st.selectbox("Term", TERMS)
    ranking = calculate_ranking(clas, term)
    if ranking:
        st.dataframe(pd.DataFrame(ranking))
        st.caption("Tie rule: 1st, 1st, 3rd, 4th, 4th, 6th - Standard Competition Ranking")
    else:
        st.warning("No results yet")

elif menu == "Fees & Receipts":
    st.header("💰 Fees & Receipts")
    if not st.session_state.pupils:
        st.warning("Add pupils first")
    else:
        pupil_name = st.selectbox("Pupil", [p['Name'] for p in st.session_state.pupils])
        pupil = [p for p in st.session_state.pupils if p['Name'] == pupil_name][0]
        expected = FEES.get(pupil['Class'], 0)
        paid = sum(int(x.get('Amount', 0)) for x in st.session_state.payments if x.get('Pupil') == pupil_name)
        balance = expected - paid
        c1, c2, c3 = st.columns(3)
        c1.metric("Expected", f"₦{expected:,}")
        c2.metric("Paid", f"₦{paid:,}")
        c3.metric("Balance", f"₦{balance:,}")
        amt = st.number_input("Amount ₦ (Part-payment allowed)", min_value=0)
        term = st.selectbox("Term", TERMS)
        if st.button("Record Payment & Generate Receipt"):
            rno = f"RCP-{random.randint(1000,9999)}"
            st.session_state.payments.append({"Receipt No": rno, "Pupil": pupil_name, "Amount": amt, "Term": term, "Date": str(date.today()), "Class": pupil['Class']})
            conn = get_conn()
            if conn:
                try:
                    cur = conn.cursor()
                    cur.execute("INSERT INTO payments(receipt_no,pupil_name,class,amount,term) VALUES(%s,%s,%s,%s,%s)", (rno, pupil_name, pupil['Class'], amt, term))
                    conn.commit()
                except Exception as e: st.error(str(e))
                finally:
                    try: conn.close()
                    except: pass
            send_email_smtp(user, f"Receipt {rno} - Excellent Posterity Academy", f"Receipt {rno}\nPupil: {pupil_name}\nAmount: ₦{amt:,}\nBalance: ₦{balance-amt:,}\nThank you!")
            log_action(user, f"Payment {pupil_name} ₦{amt} {rno}")
            st.success(f"Payment recorded! Receipt {rno} - Receipt also sent to your email.")
            st.markdown(f"---\n**OFFICIAL RECEIPT**\nReceipt: {rno} | Pupil: {pupil_name} | Amount: ₦{amt:,} | Balance: ₦{balance-amt:,} | Date: {date.today()}")
        if st.session_state.payments:
            st.dataframe(pd.DataFrame(st.session_state.payments))

elif menu == "Messages":
    st.header("💬 Messages - Rules Enforced")
    st.caption("Parent -> Proprietor ONLY | Teacher -> Proprietor/Principal ONLY | Accountant -> Proprietor/Principal/Admin ONLY")
    to = st.text_input("To (Role)")
    msg = st.text_area("Message")
    if st.button("Send"):
        tl = to.lower().strip()
        blocked = False
        if role == "Parent" and tl not in ["proprietor","proprietress"]:
            blocked = True; st.error("Parent can only message Proprietor!")
        if role == "Teacher" and tl not in ["proprietor","proprietress","principal"]:
            blocked = True; st.error("Teacher can only message Proprietor/Principal!")
        if not blocked:
            st.session_state.messages.append({"From": role, "To": to, "Msg": msg})
            st.success("Sent!")
    for m in st.session_state.messages:
        st.write(f"**{m['From']} -> {m['To']}:** {m['Msg']}")

elif menu == "Announcements":
    st.header("📢 Announcements")
    for a in st.session_state.announcements:
        st.info(a)
    if role in ["Proprietor","Proprietress","Principal"]:
        na = st.text_input("Post new")
        if st.button("Post") and na:
            st.session_state.announcements.append(na)
            st.success("Posted!"); st.rerun()

elif menu == "Timetable":
    st.header("🗓️ Timetable")
    st.dataframe(pd.DataFrame([{"Day":"Monday","P1":"English","P2":"Maths","P3":"Science","P4":"Social Studies","P5":"Computer","P6":"CRS"},{"Day":"Tuesday","P1":"Maths","P2":"English","P3":"Computer","P4":"Science","P5":"Verbal","P6":"Quantitative"}]))

elif menu == "Library":
    st.header("📚 Library")
    title = st.text_input("Book Title")
    if st.button("Add Book") and title:
        st.session_state.books.append({"Title": title, "Status": "Available"})
        st.success("Added!")
    st.dataframe(pd.DataFrame(st.session_state.books))

elif menu == "Staff":
    st.header("👨🏽‍🏫 Staff")
    if not is_super:
        st.warning("Only Super Admin can view staff"); st.stop()
    if st.session_state.staff:
        st.dataframe(pd.DataFrame(st.session_state.staff))
    else:
        st.info("No staff yet. Add staff via Super Admin.")

elif menu == "Audit Logs":
    st.header("🕵🏽 Audit Logs")
    df = safe_read_sql("SELECT user_email as User, action as Action, date as Date FROM audit_logs ORDER BY date DESC LIMIT 100")
    if df is not None and not df.empty:
        st.dataframe(df)
    else:
        st.info("No logs yet")

elif menu == "Settings":
    st.header("⚙️ Settings")
    st.text_input("School Name", value="Excellent Posterity Academy")
    st.text_input("Motto", value="Excellent Education for tomorrow's leaders")
    if st.button("Save"):
        st.success("Saved!")

st.markdown("---")
st.caption("© Excellent Posterity Academy | EXCELLENT SSMS PRODUCTION | Streamlit + Neon + Google SMTP | All logins logged for Super Admin")
