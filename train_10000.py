import joblib
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

# 1. Load dataset (cardio_train.csv ';' separator use karta hai)
df = pd.read_csv("cardio_train.csv", sep=";")

# 2. Drop 'id' column & clean unrealistic BP outliers
df = df.drop(columns=["id"])
df = df[
    (df["ap_hi"] >= 70)
    & (df["ap_hi"] <= 240)
    & (df["ap_lo"] >= 40)
    & (df["ap_lo"] <= 160)
]

# 3. Convert age from days to years & gender (1->0 Female, 2->1 Male)
df["age"] = (df["age"] / 365.25).round().astype(int)
df["gender"] = df["gender"].map({1: 0, 2: 1})

# 4. Extract exactly 10,000 real patient records
df_10000 = df.sample(n=10000, random_state=42).reset_index(drop=True)
df_10000.to_csv("cardio_10000_clean.csv", index=False)

X = df_10000.drop(columns=["cardio"])
y = df_10000["cardio"]

# 5. Train-Test Split (8,000 train, 2,000 test) & Scaling
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)

# 6. Train Logistic Regression
model = LogisticRegression(max_iter=1000)
model.fit(X_train_scaled, y_train)

acc = accuracy_score(y_test, model.predict(X_test_scaled))
print(f"Dataset shape: {df_10000.shape}")
print(f"Test Accuracy on 10,000 records: {acc * 100:.2f}%")

# 7. Save updated model & scaler in backend/
joblib.dump(model, "backend/logistic_model.pkl")
joblib.dump(scaler, "backend/scaler.pkl")
print("Updated logistic_model.pkl and scaler.pkl saved in backend/!")