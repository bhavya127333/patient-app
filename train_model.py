"""
train_model.py
--------------
Generates synthetic training data and trains an XGBoost multi-class classifier
to predict disease categories from binary symptom vectors.

Run once before starting the Flask app:
    python train_model.py
"""

import pickle
import numpy as np
from xgboost import XGBClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report

# ── Feature & Label definitions (must match app.py) ──────────────────────────
SYMPTOMS = [
    "fever", "cough", "fatigue", "headache", "nausea", "vomiting",
    "chest_pain", "shortness_of_breath", "sore_throat", "runny_nose",
    "diarrhea", "abdominal_pain", "rash", "dizziness", "joint_pain",
    "muscle_pain", "back_pain", "chills", "sweating", "loss_of_appetite"
]

# Disease index → name (must match DISEASES list in app.py)
DISEASE_PATTERNS = {
    0: {"name": "Common Cold",          "core": [1,1,1,1,0,0,0,0,1,1,0,0,0,0,0,0,0,0,0,0]},
    1: {"name": "Influenza",            "core": [1,1,1,1,1,0,0,0,1,1,0,0,0,1,1,1,0,1,1,1]},
    2: {"name": "COVID-19",             "core": [1,1,1,1,1,0,0,1,1,0,0,0,0,1,1,1,0,1,1,1]},
    3: {"name": "Pneumonia",            "core": [1,1,1,1,0,0,1,1,0,0,0,0,0,0,0,1,0,1,1,1]},
    4: {"name": "Gastroenteritis",      "core": [1,0,1,1,1,1,0,0,0,0,1,1,0,0,0,1,0,1,1,1]},
    5: {"name": "Dengue Fever",         "core": [1,0,1,1,1,0,0,0,0,0,0,1,1,1,1,1,1,1,1,1]},
    6: {"name": "Migraine",             "core": [0,0,1,1,1,1,0,0,0,0,0,0,0,1,0,0,0,0,0,0]},
    7: {"name": "Hypertension",         "core": [0,0,1,1,0,0,1,1,0,0,0,0,0,1,0,0,1,0,1,0]},
    8: {"name": "Diabetes Complication","core": [0,0,1,1,0,0,0,1,0,0,0,0,0,1,0,1,0,0,1,1]},
    9: {"name": "Allergic Reaction",    "core": [0,1,0,1,1,0,0,1,1,1,0,0,1,0,0,0,0,0,0,0]},
}

N_SAMPLES_PER_CLASS = 300
rng = np.random.RandomState(42)

X, y = [], []
for label, info in DISEASE_PATTERNS.items():
    core = np.array(info["core"])
    for _ in range(N_SAMPLES_PER_CLASS):
        noise = rng.binomial(1, 0.15, size=len(SYMPTOMS))
        sample = np.clip(core + noise - rng.binomial(1, 0.1, size=len(SYMPTOMS)), 0, 1)
        X.append(sample)
        y.append(label)

X = np.array(X, dtype=float)
y = np.array(y)

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

model = XGBClassifier(
    n_estimators=200,
    max_depth=6,
    learning_rate=0.1,
    subsample=0.8,
    colsample_bytree=0.8,
    eval_metric="mlogloss",
    random_state=42
)
model.fit(X_train, y_train)

print("=== Training Complete ===")
print(classification_report(y_test, model.predict(X_test),
                             target_names=[DISEASE_PATTERNS[i]["name"] for i in range(10)]))

with open("disease_model.pkl", "wb") as f:
    pickle.dump(model, f)

print("[SUCCESS] Model saved to disease_model.pkl")