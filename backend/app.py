from datetime import datetime, timedelta, timezone
import os
import random
from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_cors import CORS
import joblib
import requests
from supabase import Client, create_client
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

app = Flask(__name__)

# Universal CORS setup
CORS(
    app,
    resources={r"/*": {"origins": "*"}},
    allow_headers=["Content-Type", "Authorization"],
    methods=["GET", "POST", "OPTIONS"],
)


@app.after_request
def add_cors_headers(response):
  response.headers["Access-Control-Allow-Origin"] = "*"
  response.headers["Access-Control-Allow-Headers"] = (
      "Content-Type, Authorization"
  )
  response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
  return response


@app.errorhandler(Exception)
def handle_unexpected_error(e):
  response = jsonify({"error": str(e)})
  response.status_code = 500
  response.headers["Access-Control-Allow-Origin"] = "*"
  return response


# 1. Load 10,000-record trained model & scaler
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
model = joblib.load(os.path.join(BASE_DIR, "logistic_model.pkl"))
scaler = joblib.load(os.path.join(BASE_DIR, "scaler.pkl"))

# 2. Supabase Connection
SUPABASE_URL = os.environ.get(
    "SUPABASE_URL", "https://gcorhtozwijjfxjtuoxp.supabase.co"
)
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "YOUR_SUPABASE_SERVICE_ROLE_KEY")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# 3. Brevo HTTPS Email API Config
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "")
SENDER_EMAIL = os.environ.get("SENDER_EMAIL", "dipalig1080@gmail.com")

# Temporary in-memory OTP store: { email: {otp, expires_at, full_name, password_hash} }
pending_otps = {}


def send_otp_via_brevo(to_email: str, full_name: str, otp: str):
  if not BREVO_API_KEY:
    raise ValueError("BREVO_API_KEY is not configured on Render.")

  url = "https://api.brevo.com/v3/smtp/email"
  headers = {
      "accept": "application/json",
      "api-key": BREVO_API_KEY,
      "content-type": "application/json",
  }
  payload = {
      "sender": {"name": "CardioCare", "email": SENDER_EMAIL},
      "to": [{"email": to_email, "name": full_name}],
      "subject": "CardioCare | Your 6-Digit Verification OTP",
      "htmlContent": f"""
            <div style="font-family: Arial, sans-serif; padding: 20px; color: #1f2937;">
                <h2 style="color: #0f766e;">CardioCare Email Verification</h2>
                <p>Hello <strong>{full_name}</strong>,</p>
                <p>Your 6-digit OTP to complete your registration is:</p>
                <div style="font-size: 28px; font-weight: bold; letter-spacing: 6px; color: #0f766e; padding: 12px 0;">
                    {otp}
                </div>
                <p style="font-size: 13px; color: #6b7280;">This code is valid for 5 minutes.</p>
            </div>
        """,
  }
  resp = requests.post(url, json=payload, headers=headers, timeout=15)
  if resp.status_code not in (200, 201, 202):
    raise RuntimeError(f"Email API error ({resp.status_code}): {resp.text}")


@app.route("/", methods=["GET"])
def home():
  return jsonify(
      {"status": "CardioCare API Running (10,000 Records Model + Brevo OTP)"}
  )


# STEP A: Send 6-Digit OTP during Sign Up
@app.route("/send-otp", methods=["POST"])
def send_otp():
  try:
    data = request.get_json()
    full_name = data.get("full_name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not full_name or not email or not password:
      return jsonify({"error": "All fields are required."}), 400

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

    send_otp_via_brevo(email, full_name, otp)
    return jsonify({"message": f"6-digit OTP sent to {email}"}), 200

  except Exception as e:
    return jsonify({"error": f"Failed to send OTP: {str(e)}"}), 500


# STEP B: Verify 6-Digit OTP & Save User in Supabase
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


if __name__ == "__main__":
  app.run(debug=True)