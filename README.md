# 🏠 BD Property Valuation & Real Estate Marketplace

An intelligent, full-stack real estate price estimation and property listing platform tailored for Bangladesh. Powered by Machine Learning (**Random Forest Regressor**), the system provides instant apartment market valuations in BDT alongside a peer-to-peer marketplace where owners and brokers can list and manage properties for sale.

🌐 **Live Demo:** [https://bd-property-valuation.onrender.com]

---

## ✨ Key Features

- **Instant AI Price Valuation:** Predicts realistic apartment prices in BDT using a trained Random Forest model based on city, neighborhood, square footage, bedrooms, and bathrooms.
- **📊 Neighborhood Price Guide:** Interactive area directory showing average price per square foot (`৳/sqft`), typical property prices, and market comparison metrics.
- **🏢 Property Marketplace (Buy & Sell):** Property owners and real estate brokers can publish apartment listings with photos, pricing, descriptions, and direct contact numbers.
- **💡 Smart Price Helper:** Built-in valuation assistant on the ad-posting page that suggests fair market prices before sellers list their property.
- **🔐 Secret PIN Ownership Verification:** Sellers set a private 4-to-6 digit PIN when posting an ad, ensuring only the authorized creator can delete the listing later.
- **🌐 Bilingual Support (English & বাংলা):** Seamless one-click language toggle (`English` / `বাংলা`) with persistent state across all pages and dynamically loaded content.
- **📱 Fully Mobile Responsive:** Adaptive UI optimized for desktops, tablets, and mobile devices.

---

## 🛠️ Tech Stack

| Layer | Technologies Used |
| :--- | :--- |
| **Frontend** | HTML5, CSS3 (Custom Responsive Grid), Vanilla JavaScript (ES6+) |
| **Backend** | Python 3, Flask, Gunicorn (Production WSGI Server) |
| **Machine Learning** | Scikit-learn (Random Forest Regressor), Pandas, NumPy, Joblib |
| **Database** | SQLite3 (`listings.db` for user-submitted property ads) |
| **Deployment** | GitHub & Render Cloud Platform |

---

## 📈 Dataset & Model Training

- **Data Source:** Real estate apartment listings across major neighborhoods in Bangladesh collected from **pbazaar.com** using a scraper **Web Scraper extension**.
- **Data Preprocessing:** Cleaned raw scraped records by removing duplicates, handling missing values, and filtering extreme outliers (`300–10,000 sqft`).
- **Model Selection:** Evaluated Linear Regression, Decision Tree, and **Random Forest Regressor**, selecting Random Forest for production due to its superior accuracy and lower prediction error.

---

## 📂 Project Structure

```text
real-estate-price-prediction/
├── backend/
│   └── app.py                 # Flask REST API, ML inference & SQLite CRUD endpoints
├── frontend/
│   ├── css/
│   │   └── style.css          # Responsive styling and mobile media queries
│   ├── js/
│   │   ├── common.js          # Shared API helpers, BDT formatting & EN/BN translator
│   │   ├── config.js          # API base configuration
│   │   ├── predict.js         # Valuation form validation & result rendering
│   │   └── areas.js           # Area guide sorting & search logic
│   ├── uploads/               # Directory for user-uploaded property images
│   ├── index.html             # Instant Property Price Estimator (Home)
│   ├── properties.html        # Live Property Listings Marketplace
│   ├── post-property.html     # Property Ad Submission Form + Smart Price Helper
│   ├── areas.html             # Neighborhood Price Guide
│   └── about.html             # Platform Overview & Contact Page
├── model/
│   ├── price_model.joblib     # Pre-trained Random Forest pipeline
│   └── model_meta.json        # Model performance metrics & supported locations
├── data/
│   └── listings.db            # Auto-generated SQLite database for property ads
├── ml/                        # Data cleaning and model training scripts
├── requirements.txt           # Python dependencies
└── render.yaml                # Render deployment configuration
```

---

## 🚀 Local Setup & Installation

Follow these steps to run the project locally on your machine:

### 1. Clone or Extract the Repository
```bash
git clone https://github.com
cd Real-Estate-Price-Prediction-System

```

### 2. Install Required Dependencies
Make sure Python 3.9+ is installed, then run:
```bash
pip install -r requirements.txt
```

### 3. Start the Flask Server
```bash
python -m backend.app
```

### 4. Open in Browser
Visit **`http://localhost:5000`** in your web browser.

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Check server and ML model status |
| `GET` | `/locations` | Retrieve supported cities, neighborhoods, and median `৳/sqft` |
| `POST` | `/predict` | Calculate estimated property value from JSON payload |
| `GET` | `/api/listings` | Fetch all active property listings (supports `?location=` filter) |
| `POST` | `/api/listings` | Publish a new property listing with image upload (`multipart/form-data`) |
| `DELETE` | `/api/listings/<id>` | Delete a property listing after verifying the seller's Secret PIN |

---

## ⚠️ Disclaimer

The price estimates generated by this system are statistical predictions based on historical market trends and are intended for informational purposes only. They do not replace a certified legal or financial property appraisal.


