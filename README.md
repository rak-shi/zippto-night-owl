# 🌙 Zippto Night Owl Analytics

### Night-Time Delivery Performance, Unit Economics and Experiment Analysis

## Project Overview

Zippto Night Owl is a data analytics project focused on understanding the performance and profitability of a late-night food delivery service across four cities: Bengaluru, Mumbai, Gurugram and Hyderabad.

The project analyses customer behaviour, delivery performance, operating costs and the impact of a free-delivery experiment.

The objective is to understand whether night-time delivery can become a sustainable business and identify opportunities to improve profitability.
## Live Dashboard

[Open Zippto Night Owl Dashboard](https://zippto-night-owl-4515.streamlit.app/)

## Business Objectives

- Understand night-time order demand across cities.
- Evaluate revenue, costs and contribution margins.
- Identify operational challenges and low-performing cities.
- Measure customer conversion and repeat-order behaviour.
- Evaluate the impact of free delivery through an experiment.
- Build an interactive dashboard for business decision-making.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Data analysis and processing |
| Pandas and NumPy | Data cleaning and transformation |
| DuckDB | SQL-based business analysis |
| Matplotlib | Data visualisation |
| SciPy and Statsmodels | Statistical testing |
| Streamlit | Interactive dashboard |
| Plotly | Interactive charts |

## Project Structure

```text
zippto-night-owl/
│
├── dashboard/
│   └── app.py
│
├── data/
│   ├── raw/
│   └── processed/
│
├── notebooks/
│   ├── 01_data_understanding.ipynb
│   └── 02_sql_analysis.ipynb
│
├── reports/
│   ├── data_quality_audit.csv
│   ├── unit_economics_by_city_hour.csv
│   ├── experiment_analysis_summary.csv
│   ├── experiment_statistical_tests.csv
│   ├── weekly_experiment_analysis.csv
│   ├── weekly_experiment_lift.csv
│   ├── cfo_memo.md
│   └── ai_judgment.md
│
├── sql/
│   └── business_questions.sql
│
├── src/
├── tests/
├── README.md
└── requirements.txt
```

## Key Business Findings

### Night-Service Performance

| Metric | Result |
|---|---:|
| Delivered night orders | 29,343 |
| Night GMV | ₹1.39 Cr |
| Variable contribution | ₹14.29 lakh |
| Night-store operating costs | ₹20.98 lakh |
| Final contribution | -₹6.68 lakh |
| Contribution per night order | -₹22.78 |

### City-Level Performance

Bengaluru performed closest to break-even, while Hyderabad and Gurugram recorded the weakest contribution per order.

### Free-Delivery Experiment

The experiment covered 42,000 assigned customers.

Key observations:

- Night orders per assigned customer increased by 14.86%.
- Conversion-rate improvement was not statistically significant.
- Average order value showed no statistically significant difference.
- Variable contribution per assigned customer decreased by approximately ₹12.48.
- The free-delivery advantage declined significantly across the experiment weeks.

## Interactive Dashboard

The Streamlit dashboard provides:

- City-level performance analysis.
- Weekly order trends.
- Hour-band contribution analysis.
- Night-store operating cost analysis.
- Experiment group comparisons.
- Interactive filters and order-level exploration.
- Filtered order CSV downloads.

## How to Run the Project

### 1. Clone the repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd zippto-night-owl
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

### 3. Activate the environment

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 5. Run the Streamlit dashboard

```bash
python -m streamlit run dashboard/app.py
```

## Business Recommendation

The analysis indicates that night-time demand exists, but the current operating model is not profitable after fixed store expenses.

Free delivery increased ordering frequency but reduced contribution per assigned customer.

The recommendation is to optimise operating costs, introduce targeted promotions and improve unit economics before expanding night operations.

## Project Deliverables

1. Data understanding and quality audit.
2. Unit economics analysis.
3. SQL business analysis.
4. Customer experiment evaluation.
5. Statistical significance and novelty-effect analysis.
6. Streamlit analytics dashboard.
7. CFO decision memo.
8. AI judgment document.

## Final Conclusion

This project demonstrates how data analysis, SQL, statistical testing and interactive visualisation can support practical business decisions.

The focus is not simply increasing order volume, but building a sustainable and profitable delivery operation.
