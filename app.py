import json
import os
import random
import streamlit as st
from dotenv import load_dotenv
from google import genai
import requests

def export_to_webhook(user_data, report):
    # You will get this URL from Make.com or Zapier
    WEBHOOK_URL = "https://hook.eu1.make.com/cdlgy4g2srjsf8p40wmvocevwgk3r95j"
    
    payload = {
        "name": user_data['name'],
        "email": user_data['email'],
        "university": user_data['university'],
        "course": user_data['course'],
        "report_markdown": report
    }
    
    try:
        # Send the data payload off to the automation pipeline
        requests.post(WEBHOOK_URL, json=payload)
    except Exception as e:
        st.error("Failed to send data to the webhook.")
### 
load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

st.set_page_config(page_title="Diagnostic Assessment", layout="centered")

@st.cache_data
def load_questions(filepath="questions.json"):
    with open(filepath, "r") as f:
        return json.load(f)

# 1. State Initialization
if "is_registered" not in st.session_state:
    st.session_state.is_registered = False
if "user_data" not in st.session_state:
    st.session_state.user_data = {}
if "shuffled_questions" not in st.session_state:
    st.session_state.shuffled_questions = []
if "current_q_index" not in st.session_state:
    st.session_state.current_q_index = 0
if "current_gate_key" not in st.session_state:
    st.session_state.current_gate_key = "gate_1_understanding"
if "student_log" not in st.session_state:
    st.session_state.student_log = []
if "quiz_complete" not in st.session_state:
    st.session_state.quiz_complete = False
if "final_report" not in st.session_state:
    st.session_state.final_report = None

GATE_ORDER = ["gate_1_understanding", "gate_2_concept", "gate_3_algebra"]

def handle_submission(selected_option, gate_data, q_data):
    is_correct = (selected_option == gate_data["correct"])
    error_reason = None if is_correct else gate_data.get("diagnostic_mapping", {}).get(selected_option, "Incorrect choice")

    st.session_state.student_log.append({
        "question_id": q_data.get("question_id"),
        "gate": st.session_state.current_gate_key,
        "is_correct": is_correct,
        "error_reason": error_reason
    })

    current_gate_idx = GATE_ORDER.index(st.session_state.current_gate_key)
    if current_gate_idx < len(GATE_ORDER) - 1:
        st.session_state.current_gate_key = GATE_ORDER[current_gate_idx + 1]
    else:
        # Move to next base question
        if st.session_state.current_q_index < len(st.session_state.shuffled_questions) - 1:
            st.session_state.current_q_index += 1
            st.session_state.current_gate_key = GATE_ORDER[0]
        else:
            st.session_state.quiz_complete = True

def generate_diagnostic_report(user_data, log):
    prompt = f"""
    Student: {user_data['name']} ({user_data['email']})
    University: {user_data['university']}
    Course: {user_data['course']}

    Diagnostic Log:
    {json.dumps(log, indent=2)}

    Generate a diagnostic report in Markdown evaluating their performance across Comprehension, Conceptual Execution, and Algebra. Provide actionable study steps. Address the student directly by name.
    """
    response = client.models.generate_content(
        model="gemini-3.6-flash",
        contents=prompt
    )
    return response.text

# 2. Registration Screen
if not st.session_state.is_registered:
    st.title("Student Onboarding")
    with st.form("registration_form"):
        name = st.text_input("Full Name")
        email = st.text_input("Email Address")
        university = st.text_input("University", value="Istanbul University")
        course = st.text_input("Course", value="Calculus 1")
        
        submitted = st.form_submit_button("Start Assessment")
        
        if submitted and name and email:
            st.session_state.user_data = {
                "name": name,
                "email": email,
                "university": university,
                "course": course
            }
            
            # Load and lock the randomized list into session state
            raw_questions = load_questions()
            random.shuffle(raw_questions)
            st.session_state.shuffled_questions = raw_questions
            
            st.session_state.is_registered = True
            st.rerun()

# 3. Assessment Screen
elif not st.session_state.quiz_complete:
    current_q = st.session_state.shuffled_questions[st.session_state.current_q_index]
    current_gate_data = current_q[st.session_state.current_gate_key]

    # Progress bar
    progress = st.session_state.current_q_index / len(st.session_state.shuffled_questions)
    st.progress(progress)
    
    # Pinned Base Question
    st.info(f"**Base Question:** {current_q['base_question_text']}")
    st.markdown("---")
    
    # Current Gate
    st.subheader(f"Question {st.session_state.current_q_index + 1}: {st.session_state.current_gate_key.replace('_', ' ').title()}")
    st.write(current_gate_data["prompt"])
    
    widget_key = f"radio_{st.session_state.current_q_index}_{st.session_state.current_gate_key}"
    choice = st.radio("Select your answer:", current_gate_data["options"], key=widget_key)

    if st.button("Submit Answer", type="primary"):
        handle_submission(choice, current_gate_data, current_q)
        st.rerun()

# 4. Results Screen
# 4. Results Screen
else:
    st.success("Assessment Complete!")
    if st.session_state.final_report is None:
        with st.spinner("Analyzing diagnostic data..."):
            report = generate_diagnostic_report(st.session_state.user_data, st.session_state.student_log)
            st.session_state.final_report = report
            
            # Write to Webhook immediately after the API call finishes
        export_to_webhook(st.session_state.user_data, report)
            
    st.markdown(st.session_state.final_report)
    
    if st.button("End Session"):
        st.session_state.clear()
        st.rerun()  
###
