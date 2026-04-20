# QuizForge — AI Quiz Platform

A full-stack AI-powered quiz platform built with HTML/Tailwind CSS/JavaScript (frontend) and Python Flask (backend).

---

## Project Structure

```
quiz-platform/
├── frontend/
│   ├── dashboard.html      # User dashboard with Chart.js analytics
│   ├── setup.html          # 3-step quiz configuration wizard
│   └── quiz.html           # Timed quiz interface with question navigator
│
└── backend/
    ├── app.py              # Flask API server
    ├── requirements.txt    # Python dependencies
    └── uploads/            # Uploaded PDFs/images (auto-created)
```

---

## Setup Instructions

### 1. Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Set your API key as an environment variable:

```bash
# For Gemini (recommended)
export GEMINI_API_KEY="your_key_here"

# For OpenAI (optional)
export OPENAI_API_KEY="your_key_here"
```

Start the Flask server:

```bash
python app.py
```

Server runs at: http://localhost:5000

### 2. Frontend

Open `frontend/dashboard.html` directly in your browser, OR serve via Flask (already configured — just visit http://localhost:5000).

---

## API Endpoints

| Method | Endpoint              | Description                          |
|--------|-----------------------|--------------------------------------|
| POST   | /api/generate         | Upload file + config → get questions |
| POST   | /api/attempt          | Submit quiz answers → get score      |
| GET    | /api/quiz/:id         | Fetch a saved quiz                   |
| GET    | /api/stats            | Dashboard statistics                 |
| GET    | /api/health           | Health check                         |

### POST /api/generate — Form Data Fields

| Field    | Type              | Description                                |
|----------|-------------------|--------------------------------------------|
| file     | File (PDF/Image)  | Source document (optional if text provided)|
| text     | String            | Pasted study material (optional)           |
| engine   | String            | `gemini` or `openai`                       |
| config   | JSON String       | See config schema below                    |

### Config Schema (JSON)

```json
{
  "title": "Physics Quiz",
  "num_questions": 25,
  "num_options": 4,
  "difficulty": "medium",
  "focus_topic": "Newton's Laws",
  "language": "English",
  "marking": {
    "correct": 4,
    "wrong": 1,
    "negative": true
  }
}
```

---

## Frontend → Backend Integration

In `setup.html`, replace the simulated `startGeneration()` with a real API call:

```javascript
async function startGeneration() {
  const formData = new FormData();
  formData.append("file", document.getElementById("fileInput").files[0]);
  formData.append("text", document.querySelector("textarea").value);
  formData.append("engine", "gemini");
  formData.append("config", JSON.stringify({
    title: "My Quiz",
    num_questions: parseInt(document.getElementById("qCountSlider").value),
    num_options: 4,
    difficulty: "medium",
    marking: { correct: 4, wrong: 1, negative: false }
  }));

  const res = await fetch("http://localhost:5000/api/generate", {
    method: "POST",
    body: formData
  });
  const data = await res.json();
  // Store quiz_id in sessionStorage and redirect to quiz.html
  sessionStorage.setItem("quiz_id", data.quiz_id);
  sessionStorage.setItem("questions", JSON.stringify(data.questions));
  window.location.href = "quiz.html";
}
```

In `quiz.html`, load questions from `sessionStorage`:

```javascript
const questions = JSON.parse(sessionStorage.getItem("questions") || "[]");
```

---

## How the AI Generation Works

```
User uploads PDF/Image
        ↓
Flask receives file via /api/generate
        ↓
File saved to /uploads/ folder
        ↓
File converted to base64
        ↓
Sent to Gemini API with structured prompt
        ↓
Gemini returns JSON array of questions
        ↓
Questions saved to SQLite database
        ↓
quiz_id + questions returned to frontend
        ↓
Frontend renders quiz interface
```

---

## Environment Variables

Create a `.env` file in `/backend/`:

```
GEMINI_API_KEY=AIza...
OPENAI_API_KEY=sk-...
```

Load in app.py with `python-dotenv`:

```python
from dotenv import load_dotenv
load_dotenv()
```

---

## Get API Keys

- **Gemini**: https://aistudio.google.com/app/apikey (free tier available)
- **OpenAI**: https://platform.openai.com/api-keys