// Local testing ke liye "http://127.0.0.1:5000" rakhein; Render deploy ke baad Render URL uncomment karein
// const API_BASE_URL = "http://127.0.0.1:5000";
const API_BASE_URL = "https://heart-failure-detection-ml-project.onrender.com";
// const API_BASE_URL = "https://heart-failure-detection-ml-project.onrender.com";

const $ = (id) => document.getElementById(id);
const SESSION_KEY = "cardiocare_user_session";

let authMode = "login";   // "login" | "signup"
let otpSent = false;      // Tracks whether OTP has been sent during signup

function setAuthMode(mode) {
  authMode = mode;
  otpSent = false;

  $("authTitle").textContent = mode === "login"
    ? "Sign in to your workspace"
    : "Create your workspace account";

  $("authSubtitle").textContent = mode === "login"
    ? "Enter your details to continue."
    : "Verify your email with a 6-digit OTP to register.";

  $("nameField").classList.toggle("hidden", mode === "login");

  // Hide OTP field whenever switching modes
  const otpField = $("otpField");
  if (otpField) {
    otpField.classList.add("hidden");
    $("otpInput").value = "";
  }

  $("authSubmit").innerHTML = mode === "login"
    ? 'Sign in <span>→</span>'
    : 'Send OTP <span>→</span>';

  $("switchText").textContent = mode === "login"
    ? "New here?"
    : "Already have an account?";

  $("switchAuth").textContent = mode === "login"
    ? "Create an account"
    : "Sign in";

  $("password").autocomplete = mode === "login" ? "current-password" : "new-password";
  $("authError").textContent = "";
}

function enterApp(user) {
  const displayName = user.full_name || user.name || "User";
  localStorage.setItem(SESSION_KEY, JSON.stringify({
    id: user.id,
    name: displayName,
    email: user.email
  }));

  $("userName").textContent = displayName;
  $("welcomeName").textContent = displayName.split(" ")[0];
  $("userAvatar").textContent = (displayName.trim()[0] || "U").toUpperCase();

  $("authScreen").classList.add("hidden");
  $("dashboardPage").classList.remove("hidden");
  checkApi();
}

function logout() {
  localStorage.removeItem(SESSION_KEY);
  $("authScreen").classList.remove("hidden");
  $("dashboardPage").classList.add("hidden");
  $("authForm").reset();
  setAuthMode("login");
}

$("switchAuth").addEventListener("click", () => {
  setAuthMode(authMode === "login" ? "signup" : "login");
});

$("togglePassword").addEventListener("click", () => {
  const input = $("password");
  input.type = input.type === "password" ? "text" : "password";
  $("togglePassword").textContent = input.type === "password" ? "Show" : "Hide";
});

$("authForm").addEventListener("submit", async (e) => {
  e.preventDefault();

  const full_name = $("fullName").value.trim();
  const email = $("email").value.trim().toLowerCase();
  const password = $("password").value;
  const error = $("authError");
  const submitBtn = $("authSubmit");

  error.textContent = "";

  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    error.textContent = "Please enter a valid email address.";
    return;
  }
  if (password.length < 8) {
    error.textContent = "Password must contain at least 8 characters.";
    return;
  }

  submitBtn.disabled = true;

  try {
    if (authMode === "signup") {
      if (full_name.length < 2) {
        error.textContent = "Please enter your full name.";
        return;
      }

      // STEP 1: Send OTP to user's Gmail
      if (!otpSent) {
        submitBtn.textContent = "Sending OTP…";
        const res = await fetch(`${API_BASE_URL}/send-otp`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ full_name, email, password })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Failed to send OTP.");

        otpSent = true;
        $("otpField").classList.remove("hidden");
        $("otpInput").focus();
        $("authSubtitle").textContent = `We sent a 6-digit OTP to ${email}. Enter it below.`;
        submitBtn.innerHTML = 'Verify OTP & Create Account <span>→</span>';
        return;
      }

      // STEP 2: Verify OTP & Save user in Supabase
      const otp = $("otpInput").value.trim();
      if (otp.length !== 6) {
        error.textContent = "Please enter the 6-digit OTP sent to your email.";
        return;
      }

      submitBtn.textContent = "Verifying OTP…";
      const res = await fetch(`${API_BASE_URL}/verify-otp`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, otp })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "OTP verification failed.");

      enterApp(data.user);

    } else {
      // LOGIN: Verify credentials against Supabase
      submitBtn.textContent = "Signing in…";
      const res = await fetch(`${API_BASE_URL}/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Login failed.");

      enterApp(data.user);
    }
  } catch (err) {
    error.textContent = err.message;
  } finally {
    submitBtn.disabled = false;
    if (authMode === "login") {
      submitBtn.innerHTML = 'Sign in <span>→</span>';
    } else if (!otpSent) {
      submitBtn.innerHTML = 'Send OTP <span>→</span>';
    } else {
      submitBtn.innerHTML = 'Verify OTP & Create Account <span>→</span>';
    }
  }
});

$("logoutBtn").addEventListener("click", logout);
$("startAssessment").addEventListener("click", () => $("assessmentPanel").scrollIntoView({ behavior: "smooth" }));
$("nav-assessment").addEventListener("click", () => $("assessmentPanel").scrollIntoView({ behavior: "smooth" }));
$("nav-dashboard").addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
$("menuBtn").addEventListener("click", () => $("sidebar").classList.toggle("open"));

async function checkApi() {
  $("apiStatus").textContent = "Checking…";
  try {
    const r = await fetch(`${API_BASE_URL}/`, { method: "GET" });
    if (!r.ok) throw new Error("API responded " + r.status);
    $("apiStatus").textContent = "Connected";
    $("apiStatusFoot").textContent = "Backend & 10k ML model active";
  } catch {
    $("apiStatus").textContent = "Offline";
    $("apiStatusFoot").textContent = "Start your Python backend to connect";
  }
}

function showResult({ title, text, raw = "", warning = false }) {
  const box = $("resultBox");
  box.classList.remove("hidden", "warning");
  if (warning) box.classList.add("warning");

  $("resultTitle").textContent = title;
  $("resultText").textContent = text;
  $("resultRaw").textContent = raw;
  $("resultSymbol").textContent = warning ? "!" : "✓";
  $("latestResult").textContent = title;

  box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

$("predictionForm").addEventListener("reset", () => {
  setTimeout(() => {
    $("formError").textContent = "";
    $("resultBox").classList.add("hidden");
  }, 0);
});

$("predictionForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("formError").textContent = "";
  $("resultBox").classList.add("hidden");

  const form = e.currentTarget;
  if (!form.reportValidity()) {
    $("formError").textContent = "Please complete every field with a valid value.";
    return;
  }

  const fd = new FormData(form);

  // 11 clinical features matching cardio_10000_clean.csv
  const payload = {
    age: Number(fd.get("age")),
    gender: Number(fd.get("gender")),
    height: Number(fd.get("height")),
    weight: Number(fd.get("weight")),
    ap_hi: Number(fd.get("ap_hi")),
    ap_lo: Number(fd.get("ap_lo")),
    cholesterol: Number(fd.get("cholesterol")),
    gluc: Number(fd.get("gluc")),
    smoke: Number(fd.get("smoke")),
    alco: Number(fd.get("alco")),
    active: Number(fd.get("active"))
  };

  if (payload.age < 10 || payload.age > 120) {
    $("formError").textContent = "Please enter a valid age between 10 and 120 years.";
    return;
  }
  if (payload.ap_hi < 70 || payload.ap_hi > 240 || payload.ap_lo < 40 || payload.ap_lo > 160) {
    $("formError").textContent = "Please enter realistic Blood Pressure values (Systolic 70–240, Diastolic 40–160).";
    return;
  }

  const btn = $("predictBtn");
  btn.disabled = true;
  btn.textContent = "Sending to model…";

  try {
    const response = await fetch(`${API_BASE_URL}/predict`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || data.error || "Prediction API returned HTTP " + response.status);
    }
    if (data.prediction === undefined) {
      throw new Error("API response has no 'prediction' field.");
    }

    const value = data.prediction;
    const isPositive = value === 1 || value === "1";

    showResult({
      title: isPositive ? "High Cardiovascular Risk" : "Low Cardiovascular Risk",
      text: data.result || ("Prediction: " + value),
      raw: data.probability !== undefined
        ? `Estimated Risk Probability: ${data.probability}% (Trained on 10,000 clinical records)`
        : `Prediction: ${value}`,
      warning: isPositive
    });
  } catch (err) {
    showResult({
      title: "Could not get prediction",
      text: err.message + " Make sure your backend is running and accepts the 11 clinical features.",
      raw: "Expected API: " + API_BASE_URL + "/predict",
      warning: true
    });
  } finally {
    btn.disabled = false;
    btn.innerHTML = 'Run prediction <span>→</span>';
  }
});

(function init() {
  const session = localStorage.getItem(SESSION_KEY);
  if (session) {
    try {
      enterApp(JSON.parse(session));
    } catch {
      logout();
    }
  } else {
    setAuthMode("login");
  }
})();