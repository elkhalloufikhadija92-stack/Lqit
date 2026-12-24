"""Lqit: lost and found items in Morocco. Run with: streamlit run app.py"""
import hashlib
import hmac
import os
import sqlite3
from datetime import date
from pathlib import Path

import streamlit as st
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

CITIES = ["Rabat", "Salé", "Casablanca", "Fès", "Meknès", "Marrakech", "Tanger", "Tétouan",
          "Agadir", "Oujda", "Kénitra", "Témara", "Mohammedia", "El Jadida", "Safi", "Nador"]
CATEGORIES = ["Wallet / money", "Phone / electronics", "Keys", "Documents",
              "Bag / clothing", "Jewelry / watch", "Pet", "Other"]

st.set_page_config(page_title="Lqit", page_icon="📍", layout="wide")

FOLDER = Path(__file__).parent
CONFIG = FOLDER / ".streamlit" / "config.toml"
THEME = ('[theme]\nbase="dark"\nprimaryColor="#E5604D"\nbackgroundColor="#111827"\n'
         'secondaryBackgroundColor="#1E293B"\ntextColor="#F1F5F9"\n')
if not CONFIG.exists() or CONFIG.read_text(encoding="utf-8") != THEME:  # applied at the next start
    CONFIG.parent.mkdir(exist_ok=True)
    CONFIG.write_text(THEME, encoding="utf-8")

st.markdown("""<style>
.block-container {max-width: 1150px; padding-top: 3.5rem;}
[data-testid="stSidebar"] {background: #162A4A;}
[data-testid="stSidebar"] .stButton button {justify-content: flex-start; border: 0; background: transparent;}
[data-testid="stSidebar"] .stButton button[kind="primary"] {background: #ffffff1f; border-left: 4px solid #E5604D;}
.stButton button, .stFormSubmitButton button {border-radius: 30px; font-weight: 600;}
input:focus, textarea:focus {outline: 2px solid #38BDF8;}
.hero {background: linear-gradient(120deg, #162A4A, #3730A3 60%, #0E7490); border: 1px solid #ffffff1f;
       border-radius: 22px; padding: 1.8rem 2rem; margin-bottom: 1rem;}
.hero h1 {color: white; margin: 0; padding: 0;}
.hero p {margin: .4rem 0 0;}
.kpi {background: #1E293B; border-radius: 16px; border-top: 4px solid #E5604D; padding: 1rem; margin-bottom: 1rem;}
.kpi b {display: block; font-size: 2rem;}
.found {border-top-color: #10B981;}
.badge {border-radius: 20px; padding: .2rem .8rem; font-weight: 700; background: #E5604D33; color: #FCA5A5;}
.badge.found {background: #10B98133; color: #6EE7B7;}
.thumb {font-size: 2.8rem; text-align: center; background: #0F172A; border-radius: 14px; padding: 1rem 0;}
.empty {text-align: center; border: 1px dashed #64748B; border-radius: 18px; padding: 2rem; margin-bottom: 1rem;}
</style>""", unsafe_allow_html=True)

db = sqlite3.connect("lqit.db", timeout=10)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, salt BLOB, hash BLOB);
CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY, owner INTEGER, kind TEXT, city TEXT, title TEXT,
  category TEXT, description TEXT, place TEXT, day TEXT, phone TEXT, photo BLOB, points INTEGER, finder INTEGER);
CREATE TABLE IF NOT EXISTS claims(post INTEGER, user INTEGER, UNIQUE(post, user));
""")


def run(sql, *values):
    with db:
        return db.execute(sql, values).fetchall()


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)


def total(column, user):
    return run(f"SELECT COALESCE(SUM(points), 0) FROM posts WHERE {column} = ?", user)[0][0]


def balance(user):
    return 100 - total("owner", user) + total("finder", user)


def badge(earned):
    return "🥇 Gold" if earned >= 100 else "🥈 Silver" if earned >= 50 else "🥉 Bronze" if earned >= 20 else "No badge yet"


def best_match(post, others):
    """Machine learning: compare the texts with TF-IDF and cosine similarity."""
    texts = [f"{p['title']} {p['description']} {p['place']}" for p in [post, *others]]
    vectors = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4)).fit_transform(texts)
    scores = cosine_similarity(vectors[0], vectors[1:])[0]
    index = scores.argmax()
    return others[index], scores[index]


def account_page():
    login, signup = st.tabs(["Log in", "Sign up"])
    with login, st.form("login"):
        email = st.text_input("Email").strip().lower()
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Log in"):
            found = run("SELECT * FROM users WHERE email = ?", email)
            if found and hmac.compare_digest(found[0]["hash"], hash_password(password, found[0]["salt"])):
                st.session_state.user = found[0]["id"]
                st.rerun()
            st.error("Wrong email or password.")
    with signup, st.form("signup"):
        name = st.text_input("Nickname").strip()
        email = st.text_input("Your email").strip().lower()
        password = st.text_input("Password (8 characters minimum)", type="password")
        if st.form_submit_button("Create account"):
            if not name or "@" not in email or len(password) < 8:
                st.error("Enter a nickname, a valid email and at least 8 characters.")
            else:
                salt = os.urandom(16)
                try:
                    run("INSERT INTO users(name, email, salt, hash) VALUES(?, ?, ?, ?)",
                        name, email, salt, hash_password(password, salt))
                    st.success("Account created. You can now log in.")
                except sqlite3.IntegrityError:
                    st.error("This email already has an account.")


def publish_page(user, city):
    with st.form("post", clear_on_submit=False):
        kind = st.radio("I...", ["Lost", "Found"], horizontal=True)
        title = st.text_input("Item", max_chars=60)
        category = st.selectbox("Category", CATEGORIES)
        description = st.text_area("Description", max_chars=300)
        place = st.text_input("Exact place", max_chars=80)
        day = st.date_input("Date", max_value=date.today())
        phone = st.text_input("Phone (visible to logged-in users)", max_chars=20)
        photo = st.file_uploader("Photo (optional)", type=["jpg", "jpeg", "png"])
        points = st.number_input("Reward in points (lost items only)", min_value=0, step=5)
        if st.form_submit_button("Post"):
            reward = int(points) if kind == "Lost" else 0
            if not all(x.strip() for x in (title, description, place, phone)):
                st.error("Fill in the item, description, place and phone.")
            elif reward > balance(user):
                st.error("You don't have enough points.")
            else:
                run("INSERT INTO posts(owner, kind, city, title, category, description, place, day, phone, photo, points)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?)", user, kind, city, title, category, description, place,
                    str(day), phone, photo.getvalue() if photo else None, reward)
                st.success("Your post is published.")


ICONS = dict(zip(CATEGORIES, ["👛", "📱", "🔑", "📄", "🎒", "⌚", "🐾", "📦"]))


def go(page):
    st.session_state.page = page


def set_search(text):
    st.session_state.search = text


def reset():
    st.session_state.update(search="", status="All", category="All")


def ago(day):
    days = (date.today() - date.fromisoformat(day)).days
    return "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"


def actions(p, posts, user):
    if not user:
        st.caption("Log in to see the contact.")
        return
    st.text(f"Phone: {p['phone']}")
    others = [o for o in posts if o["kind"] != p["kind"] and o["category"] == p["category"] and not o["finder"]]
    if others and st.button("Find a match with AI", key=f"ai{p['id']}"):
        match, score = best_match(p, others)
        st.text(f"Closest post: {match['title']}, {match['place']} (similarity {score:.0%})")
    if p["finder"]:
        return
    if p["owner"] == user:
        for c in run("SELECT user AS id FROM claims WHERE post = ?", p["id"]):
            if st.button(f"Confirm return by user #{c['id']}", key=f"ok{p['id']}-{c['id']}"):
                run("UPDATE posts SET finder = ? WHERE id = ? AND finder IS NULL", c["id"], p["id"])
                st.rerun()
        if st.button("Remove my post", key=f"del{p['id']}"):
            run("DELETE FROM claims WHERE post = ?", p["id"])
            run("DELETE FROM posts WHERE id = ?", p["id"])
            st.rerun()
    elif p["kind"] == "Lost" and st.button(f"I returned this item (I am user #{user})", key=f"cl{p['id']}"):
        run("INSERT OR IGNORE INTO claims VALUES(?, ?)", p["id"], user)
        st.success("Waiting for the owner to confirm.")


def posts_page(user, city, status, category):
    search = st.text_input("Search", key="search", placeholder="🔎 Wallet, keys, station...").lower().strip()
    for column, word in zip(st.columns(4), ["Keys", "Wallet", "Station", "Tram"]):
        column.button(word, on_click=set_search, args=(word,), use_container_width=True)
    if search or status != "All" or category != "All":
        st.button("Reset filters", on_click=reset)
    posts = run("SELECT p.*, u.name FROM posts p JOIN users u ON u.id = p.owner WHERE city = ? ORDER BY p.id DESC", city)
    for column, kind, style in zip(st.columns(2), ["Lost", "Found"], ["", "found"]):
        count = sum(p["kind"] == kind for p in posts)
        column.markdown(f'<div class="kpi {style}">{kind} items · {city}<b>{count}</b></div>', unsafe_allow_html=True)
    shown = [p for p in posts
             if search in f"{p['title']} {p['category']} {p['description']} {p['place']}".lower()
             and status in ("All", p["kind"]) and category in ("All", p["category"])]
    if not shown:
        st.markdown('<div class="empty"><h3>📭 Nothing here yet</h3>Declare an item to help the community.</div>',
                    unsafe_allow_html=True)
        st.button("+ Declare an item", type="primary", on_click=go, args=("New post",))
    columns = st.columns(2)
    for number, p in enumerate(shown):
        with columns[number % 2], st.container(border=True):
            picture, text = st.columns([1, 2])
            if p["photo"]:
                picture.image(p["photo"])
            else:
                picture.markdown(f'<div class="thumb">{ICONS.get(p["category"], "📦")}</div>', unsafe_allow_html=True)
            style = "found" if p["kind"] == "Found" else ""
            text.markdown(f'<span class="badge {style}">{p["kind"]}</span>', unsafe_allow_html=True)
            text.text(f"{p['title']}\n{city} · {p['place']}\n{ago(p['day'])}")
            if p["points"]:
                text.caption(f"Reward: {p['points']} points" + (" (transferred)" if p["finder"] else ""))
            with st.expander("View details"):
                st.text(f"{p['description']}\nCategory: {p['category']}\nDate: {p['day']}\nPosted by: {p['name']}")
                actions(p, posts, user)


user = st.session_state.get("user")
page = st.session_state.setdefault("page", "Posts")
with st.sidebar:
    st.header("📍 Lqit")
    for name, icon in [("Posts", "🏠"), ("New post", "➕"), ("My account", "👤")]:
        st.button(f"{icon} {name}", key=name, on_click=go, args=(name,), use_container_width=True,
                  type="primary" if page == name else "secondary")
    with st.container(border=True):
        st.caption("🔧 FILTERS")
        city = st.selectbox("City", CITIES)
        status = st.radio("Show", ["All", "Lost", "Found"], horizontal=True, key="status")
        category = st.selectbox("Category", ["All", *CATEGORIES], key="category")
    if user:
        st.metric("Points", balance(user))
        st.write(badge(total("finder", user)))
        if st.button("Log out"):
            del st.session_state.user
            st.rerun()

st.markdown('<div class="hero"><h1>📍 Lqit</h1><p>Lost something? Don’t panic! '
            'Lost and found items in Morocco.</p></div>', unsafe_allow_html=True)
if page == "Posts":
    posts_page(user, city, status, category)
elif not user:
    account_page()
elif page == "New post":
    publish_page(user, city)
else:
    st.success("You are logged in.")
