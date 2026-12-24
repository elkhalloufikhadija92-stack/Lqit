# Lqit

Lost something? Don't panic! Lqit is a lost and found platform for Moroccan cities.

## Features
- Accounts with hashed passwords
- Lost and found posts with optional photo
- Search by city, status and category
- Match suggestions with machine learning (TF-IDF and cosine similarity)
- Reward points and badges for people who return items

## Built with
Python, Streamlit, SQLite and scikit-learn.

## Run
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Limitations
This is a local prototype. Points have no real value, and a suggested match is not proof of ownership.
