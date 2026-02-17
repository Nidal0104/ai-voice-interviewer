import streamlit as st
import sqlite3
import bcrypt
import json
import datetime
import tempfile
from gtts import gTTS
from openai import OpenAI

# ==============================
# CONFIGURATION
# ==============================

st.set_page_config(page_title="AI Voice Interview Simulator", layout="wide")

# Set your OpenAI API key in Streamlit Secrets
# st.secrets["OPENAI_API_KEY"]
client = OpenAI(api_key=st.secrets["OPENAI_API_KEY"])

# ==============================
# DATABASE SETUP
# ==============================

conn = sqlite3.connect("interview.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name TEXT,
    last_name TEXT,
    email TEXT UNIQUE,
    phone TEXT,
    age INTEGER,
    address TEXT,
    degree TEXT,
    certifications TEXT,
    password_hash TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS interviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    job_role TEXT,
    date TEXT,
    final_score REAL,
    result TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    interview_id INTEGER,
    question_text TEXT,
    user_answer TEXT,
    ai_feedback TEXT,
    technical_score REAL,
    communication_score REAL,
    grammar_score REAL,
    confidence_score REAL
)
""")

conn.commit()

# ==============================
# HELPER FUNCTIONS
# ==============================

def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt())

def check_password(password, hashed):
    return bcrypt.checkpw(password.encode(), hashed)

def text_to_speech(text):
    tts = gTTS(text)
    tmp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
    tts.save(tmp_file.name)
    return tmp_file.name

def generate_question(profile, job_role):
    prompt = f"""
    Candidate Profile:
    Degree: {profile['degree']}
    Certifications: {profile['certifications']}
    Age: {profile['age']}
    Job Role: {job_role}

    Generate one professional interview question.
    """

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}]
    )

    return response.choices[0].message.content

def evaluate_answer(question, answer):
    prompt = f"""
    Question: {question}
    Candidate Answer: {answer}

    Evaluate professionally and return JSON:

    {{
      "technical_score": 0-10,
      "communication_score": 0-10,
      "grammar_score": 0-10,
      "confidence_score": 0-10,
      "improved_answer": "",
      "feedback": "",
      "strengths": "",
      "weaknesses": ""
    }}
    """

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}]
    )

    content = response.choices[0].message.content
    return json.loads(content)

# ==============================
# SESSION STATE
# ==============================

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if "current_question" not in st.session_state:
    st.session_state.current_question = None

if "interview_id" not in st.session_state:
    st.session_state.interview_id = None

# ==============================
# AUTH SYSTEM
# ==============================

def register():
    st.subheader("Register")

    first = st.text_input("First Name")
    last = st.text_input("Last Name")
    email = st.text_input("Email")
    phone = st.text_input("Phone")
    age = st.number_input("Age", min_value=18, max_value=100)
    address = st.text_area("Address")
    degree = st.text_input("Last Completed Degree")
    certifications = st.text_area("Certifications")
    password = st.text_input("Password", type="password")

    if st.button("Create Account"):
        hashed = hash_password(password)
        try:
            cursor.execute("""
            INSERT INTO users (first_name,last_name,email,phone,age,address,degree,certifications,password_hash)
            VALUES (?,?,?,?,?,?,?,?,?)
            """, (first,last,email,phone,age,address,degree,certifications,hashed))
            conn.commit()
            st.success("Account Created Successfully!")
        except:
            st.error("Email already exists!")

def login():
    st.subheader("Login")
    email = st.text_input("Email")
    password = st.text_input("Password", type="password")

    if st.button("Login"):
        cursor.execute("SELECT * FROM users WHERE email=?", (email,))
        user = cursor.fetchone()
        if user and check_password(password, user[9]):
            st.session_state.logged_in = True
            st.session_state.user = user
            st.success("Login Successful")
        else:
            st.error("Invalid Credentials")

# ==============================
# INTERVIEW SYSTEM
# ==============================

def start_interview():

    st.sidebar.title("Interview Panel")

    job_role = st.sidebar.selectbox("Select Job Role", [
        "Teacher",
        "Lawyer",
        "Corporate Software Engineer",
        "Database Engineer",
        "Civil Servant",
        "Data Scientist",
        "AI Engineer",
        "Business Analyst",
        "Digital Marketer"
    ])

    if st.sidebar.button("Start Interview"):

        profile = {
            "degree": st.session_state.user[7],
            "certifications": st.session_state.user[8],
            "age": st.session_state.user[5]
        }

        question = generate_question(profile, job_role)

        st.session_state.current_question = question

        cursor.execute("""
        INSERT INTO interviews (user_id, job_role, date)
        VALUES (?,?,?)
        """, (st.session_state.user[0], job_role, str(datetime.datetime.now())))
        conn.commit()

        st.session_state.interview_id = cursor.lastrowid

    if st.session_state.current_question:

        st.subheader("Interview Question")
        st.write(st.session_state.current_question)

        audio_file = text_to_speech(st.session_state.current_question)
        st.audio(audio_file)

        answer = st.text_area("Your Answer")

        if st.button("Submit Answer"):

            evaluation = evaluate_answer(
                st.session_state.current_question,
                answer
            )

            total_score = (
                evaluation["technical_score"] +
                evaluation["communication_score"] +
                evaluation["grammar_score"] +
                evaluation["confidence_score"]
            ) / 40 * 100

            result = "PASS" if total_score >= 70 else "FAIL"

            cursor.execute("""
            INSERT INTO questions (
                interview_id, question_text, user_answer,
                ai_feedback, technical_score,
                communication_score, grammar_score,
                confidence_score
            )
            VALUES (?,?,?,?,?,?,?,?)
            """, (
                st.session_state.interview_id,
                st.session_state.current_question,
                answer,
                evaluation["feedback"],
                evaluation["technical_score"],
                evaluation["communication_score"],
                evaluation["grammar_score"],
                evaluation["confidence_score"]
            ))

            cursor.execute("""
            UPDATE interviews SET final_score=?, result=?
            WHERE id=?
            """, (total_score, result, st.session_state.interview_id))

            conn.commit()

            st.success(f"Final Score: {round(total_score,2)}%")
            st.write("Result:", result)
            st.write("Feedback:", evaluation["feedback"])
            st.write("Improved Answer:", evaluation["improved_answer"])
            st.write("Strengths:", evaluation["strengths"])
            st.write("Weaknesses:", evaluation["weaknesses"])

# ==============================
# MAIN ROUTER
# ==============================

st.title("AI Voice Interview Simulator")

menu = st.sidebar.selectbox("Menu", ["Login", "Register"])

if not st.session_state.logged_in:
    if menu == "Login":
        login()
    else:
        register()
else:
    st.sidebar.success("Logged In")
    start_interview()
