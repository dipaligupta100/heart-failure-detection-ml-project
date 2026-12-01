from dotenv import load_dotenv

load_dotenv()

from datetime import datetime, timedelta, timezone
import os
import random
import smtplib
from email.mime.text import MIMEText
from flask import Flask, jsonify, request
from flask_cors import CORS
import joblib
import numpy as np
from supabase import Client, create_client
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}}, allow_headers=["Content-Type", "Authorization"], methods=["GET", "POST", "OPTIONS"])

@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

# 1. Load 10,000-record trained model & scaler
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
model = joblib.load(os.path.join(BASE_DIR, "logistic_model.pkl"))
scaler = joblib.load(os.path.join(BASE_DIR, "scaler.pkl"))

# 2. Supabase Connection
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://gcorhtozwijjfxjtuoxp.supabase.co")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY","YOUR_SUPABASE_SERVICE_ROLE_KEY")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# 3. Gmail SMTP Config (Use 16-digit Google App Password)
SMTP_EMAIL = os.environ.get("SMTP_EMAIL", "your_email@gmail.com")
SMTP_APP_PASSWORD = os.environ.get(
    "SMTP_APP_PASSWORD", "your_16_digit_app_password"
)

# Temporary in-memory OTP store: { email: {otp, expires_at, full_name, password_hash} }
pending_otps = {}


def send_otp_email(to_email: str, otp: str):
  subject = "CardioCare | Your Email Verification OTP"
  body = (
      "Hello,\n\nYour 6-digit OTP for CardioCare registration is:"
      f" {otp}\n\nThis OTP is valid for 5 minutes.\n\nRegards,\nCardioCare"
      " Team"
  )
  msg = MIMEText(body)
  msg["Subject"] = subject
  msg["From"] = SMTP_EMAIL
  msg["To"] = to_email

  with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
    server.login(SMTP_EMAIL, SMTP_APP_PASSWORD)
    server.sendmail(SMTP_EMAIL, to_email, msg.as_string())


@app.route("/", methods=["GET"])
def home():
  return jsonify(
      {"status": "CardioCare API Running (10,000 Records Model + Supabase OTP)"}
  )


# STEP A: Send OTP during Sign Up
@app.route("/send-otp", methods=["POST"])
def send_otp():
  try:
    data = request.get_json()
    full_name = data.get("full_name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not full_name or not email or not password:
      return jsonify({"error": "All fields are required."}), 400

    # Check if email already registered in Supabase
    existing = (
        supabase.table("users").select("id").eq("email", email).execute()
    )
    if existing.data:
      return (
          jsonify({"error": "Email already registered. Please sign in."}),
          409,
      )

    otp = str(random.randint(100000, 999999))
    pending_otps[email] = {
        "otp": otp,
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
        "full_name": full_name,
        "password_hash": generate_password_hash(password),
    }

    send_otp_email(email, otp)
    return jsonify({"message": f"OTP sent to {email}"}), 200

  except Exception as e:
    return jsonify({"error": f"Failed to send OTP: {str(e)}"}), 500


# STEP B: Verify OTP & Save User in Supabase
@app.route("/verify-otp", methods=["POST"])
def verify_otp():
  try:
    data = request.get_json()
    email = data.get("email", "").strip().lower()
    user_otp = str(data.get("otp", "")).strip()

    record = pending_otps.get(email)
    if not record:
      return (
          jsonify({"error": "No OTP request found. Please request again."}),
          400,
      )

    if datetime.now(timezone.utc) > record["expires_at"]:
      del pending_otps[email]
      return jsonify({"error": "OTP expired. Please request a new OTP."}), 400

    if record["otp"] != user_otp:
      return jsonify({"error": "Invalid OTP. Please check and try again."}), 400

    now_iso = datetime.now(timezone.utc).isoformat()
    insert_res = (
        supabase.table("users")
        .insert({
            "full_name": record["full_name"],
            "email": email,
            "password_hash": record["password_hash"],
            "login_count": 1,
            "last_login": now_iso,
        })
        .execute()
    )

    del pending_otps[email]
    user_row = insert_res.data[0]
    return (
        jsonify({
            "message": "Account verified and created!",
            "user": {
                "id": user_row["id"],
                "full_name": user_row["full_name"],
                "email": user_row["email"],
                "login_count": user_row["login_count"],
            },
        }),
        201,
    )

  except Exception as e:
    return jsonify({"error": str(e)}), 500


# STEP C: Login & Track Login Count in Supabase
@app.route("/login", methods=["POST"])
def login():
  try:
    data = request.get_json()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    res = supabase.table("users").select("*").eq("email", email).execute()
    if not res.data:
      return (
          jsonify({"error": "Account not found. Please sign up first."}),
          404,
      )

    user = res.data[0]
    if not check_password_hash(user["password_hash"], password):
      return jsonify({"error": "Incorrect password."}), 401

    new_count = (user.get("login_count") or 0) + 1
    now_iso = datetime.now(timezone.utc).isoformat()

    supabase.table("users").update(
        {"login_count": new_count, "last_login": now_iso}
    ).eq("id", user["id"]).execute()

    return (
        jsonify({
            "message": "Login successful",
            "user": {
                "id": user["id"],
                "full_name": user["full_name"],
                "email": user["email"],
                "login_count": new_count,
            },
        }),
        200,
    )

  except Exception as e:
    return jsonify({"error": str(e)}), 500


# Optional: View All Tracked Users (for Viva Demo)
@app.route("/users", methods=["GET"])
def get_users():
  res = (
      supabase.table("users")
      .select("id, full_name, email, login_count, last_login, created_at")
      .execute()
  )
  return jsonify({"users": res.data}), 200


# STEP D: Predict using 10,000-record trained model (11 features)
@app.route("/predict", methods=["POST"])
def predict():
  try:
    data = request.get_json()
    features = [
        float(data["age"]),
        float(data["gender"]),
        float(data["height"]),
        float(data["weight"]),
        float(data["ap_hi"]),
        float(data["ap_lo"]),
        float(data["cholesterol"]),
        float(data["gluc"]),
        float(data["smoke"]),
        float(data["alco"]),
        float(data["active"]),
    ]

    scaled_features = scaler.transform([features])
    prediction = int(model.predict(scaled_features)[0])
    probability = float(model.predict_proba(scaled_features)[0][1])

    result = (
        "High Risk of Cardiovascular Disease"
        if prediction == 1
        else "Low Risk of Cardiovascular Disease"
    )
    return (
        jsonify({
            "prediction": prediction,
            "result": result,
            "probability": round(probability * 100, 2),
        }),
        200,
    )

  except Exception as e:
    return jsonify({"error": str(e)}), 400
@app.errorhandler(Exception)
def handle_unexpected_error(e):
    response = jsonify({"error": str(e)})
    response.status_code = 500
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response

if __name__ == "__main__":
  app.run(debug=True)