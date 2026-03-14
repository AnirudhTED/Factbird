# Factbird Ticket Analyzer 🚀

A powerful, AI-driven dashboard designed for **Factbird** to transform raw support tickets into actionable business intelligence. This tool automates the classification of customer issues, identifies churn risks, and uncovers upsell opportunities using state-of-the-art Large Language Models.

## 🌟 Key Features

- **Automated AI Classification**: Uses Claude 3.5 Sonnet to categorize tickets with high precision.
- **Problem Statement Alignment**: Fully mapped to business requirements, extracting:
  - **Company & Domain**: Automatically identifies the customer's organization.
  - **Resolution Tiers**: Categorizes issues into Tier 1 (Self-serve), Tier 2 (Support), or Tier 3 (Engineering).
  - **Upsell & Features**: Detects revenue opportunities and customer product requests.
  - **Sentiment & Churn**: Monitors customer health and identifies "at-risk" accounts.
- **Rich Analytics**: Visual dashboard with Chart.js showing trends in categories, severity, and top customers.
- **Robust Parsing**: Advanced regex and unescaping logic to handle complex, nested JSON data exported from Zendesk/CSV.
- **Demo-Ready UI**: A clean, modern interface built with Tailwind CSS and FastAPI.

## 🛠 Technology Stack

### Backend
- **Framework**: [FastAPI](https://fastapi.tiangolo.com/) (Python) - High-performance, modern web framework.
- **AI Engine**: [Anthropic Claude 3.5 Sonnet](https://www.anthropic.com/) - Advanced reasoning for multilingual ticket analysis.
- **Data Processing**: [Pandas](https://pandas.pydata.org/) - For efficient CSV manipulation and data handling.
- **Environment**: [Python-dotenv](https://pypi.org/project/python-dotenv/) - Secure management of API keys.

### Frontend
- **Styling**: [Tailwind CSS](https://tailwindcss.com/) - Modern utility-first CSS for a premium look.
- **Visuals**: [Chart.js](https://www.chartjs.org/) - Dynamic, interactive data visualizations.
- **Templating**: [Jinja2](https://jinja.palletsprojects.com/) - Server-side rendering for fast, SEO-friendly pages.

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.8+
- An Anthropic API Key

### 2. Setup
1. Clone the repository and navigate to the folder.
2. Install dependencies:
   ```bash
   pip install fastapi uvicorn requests pandas python-dotenv jinja2
   ```
3. Create a `.env` file in the `factbird_app/` directory:
   ```env
   ANTHROPIC_API_KEY=your_key_here
   CONFIDENCE_THRESHOLD=7
   ```

### 3. Run the App
Navigate to the `factbird_app/` folder and run:
```bash
uvicorn main:app --reload
```
Open **[http://localhost:8000](http://localhost:8000)** in your browser.

## 📁 Project Structure

- `main.py`: Core FastAPI logic, AI prompt engineering, and data parsing.
- `temp.py`: Single-file setup script to recreate the entire application environment.
- `templates/`: HTML views for the Dashboard, Ticket Details, and Analytics.
- `data/`: Automated storage for uploaded ticket CSVs for persistence.

---
*Built for Factbird — Turning Support into Strategy.*
