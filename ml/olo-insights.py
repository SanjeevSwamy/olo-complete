# app.py
import time
from datetime import datetime, timezone
from collections import Counter
import numpy as np
import pandas as pd
import streamlit as st
from streamlit_extras.st_autorefresh import st_autorefresh
from sentence_transformers import SentenceTransformer

from supabase import create_client
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from hdbscan import HDBSCAN
from sklearn.cluster import DBSCAN

# -----------------------
# CONFIG
# -----------------------
SUPABASE_URL = "https://dfphcfrxjuiwlgljdisb.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImRmcGhjZnJ4anVpd2xnbGpkaXNiIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc1NjI3MzE4MCwiZXhwIjoyMDcxODQ5MTgwfQ.pv4HlwK1NWvX50T4zzu1U_Hc1nn6UM0R4cZfjaB9XJU"

EMOTION_MODEL_PATH = "checkpoint-8142"
CONFIDENCE_THRESHOLD = 25.0
DEFAULT_LABEL = "uncertain"
POLL_INTERVAL = 5  # seconds

# -----------------------
# SETUP
# -----------------------
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

tokenizer = AutoTokenizer.from_pretrained(EMOTION_MODEL_PATH)
emotion_model = AutoModelForSequenceClassification.from_pretrained(EMOTION_MODEL_PATH)
emotion_model.eval()

emotion_labels = [
    "admiration","amusement","anger","annoyance","approval","caring","confusion","curiosity",
    "desire","disappointment","disapproval","disgust","embarrassment","excitement","fear","gratitude",
    "grief","joy","love","nervousness","optimism","pride","realization","relief","remorse","sadness",
    "surprise","neutral"
]
id2label = {i: label for i, label in enumerate(emotion_labels)}

embed_model = SentenceTransformer("all-MiniLM-L6-v2")

# -----------------------
# HELPER FUNCTIONS
# -----------------------
def predict_emotions(text):
    inputs = tokenizer(text, return_tensors="pt", truncation=True, padding=True)
    with torch.no_grad():
        outputs = emotion_model(**inputs)
        probs = torch.sigmoid(outputs.logits)[0].cpu().numpy()
    emotions = [id2label[i] for i, p in enumerate(probs) if float(p)*100 >= CONFIDENCE_THRESHOLD]
    return emotions if emotions else [DEFAULT_LABEL]

def get_embeddings_local(sentences, batch_size=32):
    return embed_model.encode(sentences, batch_size=batch_size, show_progress_bar=False, convert_to_numpy=True)

def cluster_embeddings(embeddings, method="hdbscan", min_cluster_size=2, eps=0.55):
    if method == "hdbscan":
        try:
            clusterer = HDBSCAN(min_cluster_size=max(2, min_cluster_size), metric="euclidean")
            labels = clusterer.fit_predict(embeddings)
            return labels
        except:
            method = "dbscan"
    if method == "dbscan":
        clusterer = DBSCAN(eps=eps, min_samples=1, metric="cosine")
        labels = clusterer.fit_predict(embeddings)
        return labels

def top_keywords_for_cluster(texts, top_n=3):
    if not texts:
        return "misc"
    vect = TfidfVectorizer(stop_words="english", max_features=200)
    X = vect.fit_transform(texts)
    feature_names = np.array(vect.get_feature_names_out())
    sums = np.asarray(X.sum(axis=0)).ravel()
    if sums.sum() == 0:
        return "misc"
    top_indices = sums.argsort()[::-1][:top_n]
    return " ".join(feature_names[top_indices]).title()

def build_topics(posts_df, cluster_method="hdbscan"):
    texts = posts_df["content"].fillna("").astype(str).tolist()
    if not texts:
        return posts_df, {}, np.array([[]])
    embeddings = get_embeddings_local(texts)
    sim = cosine_similarity(embeddings)
    labels = cluster_embeddings(embeddings, method=cluster_method)
    posts_df = posts_df.copy()
    posts_df["embedding"] = list(embeddings)
    posts_df["cluster"] = labels
    topics = {}
    for lab in sorted(set(labels)):
        posts_in_cluster = posts_df[posts_df["cluster"] == lab]
        title = "Noise" if lab == -1 else top_keywords_for_cluster(posts_in_cluster["content"].tolist(), top_n=3)
        topics[lab] = {"title": title, "post_ids": posts_in_cluster["id"].tolist(), "posts": posts_in_cluster.reset_index(drop=True)}
    return posts_df, topics, sim

def display_post_card(post, reply_emotion):
    st.markdown(f"**Post:** {post['content']}")
    st.markdown(f"**Emotion:** {post['emotion_pred']}")
    st.markdown(f"**Avg Reply Emotion:** {reply_emotion}")
    st.markdown("---")

@st.cache_data(ttl=30)
def fetch_posts_from_supabase():
    res = supabase.table("posts").select("*").execute()
    data = res.data if res and hasattr(res, "data") else []
    df = pd.DataFrame(data)
    if df.empty:
        df = pd.DataFrame(columns=["id", "content", "created_at", "parent_id", "emotion"])
    else:
        df["created_at"] = df["created_at"].astype(str)
    return df

# -----------------------
# STREAMLIT UI
# -----------------------
st.set_page_config(layout="wide", page_title="Social Posts + Emotions")

st.sidebar.header("Controls")
refresh_button = st.sidebar.button("Refresh Now")
polling = st.sidebar.checkbox("Enable auto-refresh", value=True)
poll_interval = st.sidebar.number_input("Polling interval (s)", min_value=1, value=POLL_INTERVAL, step=1)
cluster_method = st.sidebar.selectbox("Clustering method", options=["hdbscan", "dbscan"], index=0)
min_cluster_size = st.sidebar.number_input("HDBSCAN min cluster size", min_value=2, value=2, step=1)

# Auto-refresh if polling enabled
if polling:
    st_autorefresh(interval=poll_interval * 1000, key="polling_counter")

# -----------------------
# MAIN PIPELINE
# -----------------------
posts_df = fetch_posts_from_supabase()
if posts_df.empty:
    st.warning("No posts found.")
else:
    # Only current posts (new posts not shown before)
    posts_df = posts_df.sort_values("created_at", ascending=False).reset_index(drop=True)

    # Predict emotions
    posts_df["emotion_pred"] = posts_df["content"].fillna("").apply(lambda t: ", ".join(predict_emotions(t)))

    # Compute average reply emotion per post
    reply_emotions = {}
    for pid in posts_df["id"].unique():
        replies = posts_df[posts_df["parent_id"] == pid]
        if not replies.empty:
            all_replies_emotions = []
            for r in replies["emotion_pred"]:
                all_replies_emotions.extend(r.split(", "))
            reply_emotions[pid] = Counter(all_replies_emotions).most_common(1)[0][0] if all_replies_emotions else "no replies"
        else:
            reply_emotions[pid] = "no replies"

    # -----------------------
    # Display posts (main feed)
    # -----------------------
    st.header("📝 Latest Posts")
    for idx, row in posts_df.iterrows():
        display_post_card(row, reply_emotions.get(row["id"], "no replies"))

    # -----------------------
    # Topics & Correlation section
    # -----------------------
    st.header("📊 Topic Discovery & Correlation")
    posts_df_for_cluster = posts_df[["id", "content", "created_at", "parent_id", "emotion_pred"]].dropna(subset=["content"]).reset_index(drop=True)
    clustered_df, topics, sim = build_topics(posts_df_for_cluster, cluster_method=cluster_method)

    topic_keys = list(topics.keys())
    topic_options = [f"{k} — {topics[k]['title']} ({len(topics[k]['post_ids'])})" for k in topic_keys]
    sel_topic = st.sidebar.selectbox("Select topic to inspect", options=topic_options)
    sel_label = topic_keys[topic_options.index(sel_topic)]

    for lab in topic_keys:
        t = topics[lab]
        with st.expander(f"[{lab}] {t['title']} — {len(t['post_ids'])} posts", expanded=(lab == sel_label)):
            for idx, row in t["posts"].iterrows():
                display_post_card(row, reply_emotions.get(row["id"], "no replies"))

    st.markdown("---")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Recompute topics"):
            st.experimental_rerun()
    with col2:
        if st.button("Save topic snapshot"):
            rows = []
            for lab in topic_keys:
                rows.append({
                    "topic_id": str(lab),
                    "title": topics[lab]["title"],
                    "post_ids": topics[lab]["post_ids"],
                    "created_at": datetime.now(timezone.utc).isoformat()
                })
            for r in rows:
                supabase.table("topics_snapshot").insert(r).execute()
            st.success("Snapshot saved.")
