from supabase import create_client
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from collections import Counter
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
import torch
import time
from datetime import datetime, timezone

# --- CONFIG ---
SUPABASE_URL = "https://dfphcfrxjuiwlgljdisb.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImRmcGhjZnJ4anVpd2xnbGpkaXNiIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc1NjI3MzE4MCwiZXhwIjoyMDcxODQ5MTgwfQ.pv4HlwK1NWvX50T4zzu1U_Hc1nn6UM0R4cZfjaB9XJU"
MODEL_PATH = "checkpoint-8142"
CONFIDENCE_THRESHOLD = 25.0
POLL_INTERVAL = 5
# ---------------

# --- Setup ---
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH)
model = AutoModelForSequenceClassification.from_pretrained(MODEL_PATH)
console = Console()
SESSION_START = datetime.now(timezone.utc)

emotion_labels = [
    "admiration","amusement","anger","annoyance","approval","caring","confusion","curiosity",
    "desire","disappointment","disapproval","disgust","embarrassment","excitement","fear","gratitude",
    "grief","joy","love","nervousness","optimism","pride","realization","relief","remorse","sadness",
    "surprise","neutral"
]
id2label = {i: label for i, label in enumerate(emotion_labels)}

# --- Predict emotions ---
def predict_emotions(text, min_threshold=CONFIDENCE_THRESHOLD):
    inputs = tokenizer(text, return_tensors="pt", truncation=True, padding=True)
    with torch.no_grad():
        outputs = model(**inputs)
        probs = torch.sigmoid(outputs.logits)[0].cpu().numpy()

    emotions = [id2label[i] for i, p in enumerate(probs) if p*100 >= min_threshold]
    if not emotions:
        emotions = [id2label[int(probs.argmax())]]  # Pick highest even if below threshold
    return emotions

# --- Detailed reply emotion ---
def get_detailed_reply_emotion(post_id):
    replies = supabase.table("posts").select("*").eq("parent_id", post_id).execute().data
    emotion_scores = Counter()

    for r in replies:
        inputs = tokenizer(r["content"], return_tensors="pt", truncation=True, padding=True)
        with torch.no_grad():
            outputs = model(**inputs)
            probs = torch.sigmoid(outputs.logits)[0].cpu().numpy()

        for i, p in enumerate(probs):
            if p*100 >= 5:  # very sensitive
                emotion_scores[id2label[i]] += p  

    if not emotion_scores:
        return "no_replies"

    top_emotions = [e for e, _ in emotion_scores.most_common(3)]
    return ", ".join(top_emotions)

# --- Display live posts only ---
def display_post(post, post_emotions, reply_emotion, new_reply=False):
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Post ID", style="cyan")
    table.add_column("Content", style="yellow")
    table.add_column("Post Emotion", style="green")
    table.add_column("Reply Emotions", style="blue")

    table.add_row(post["id"][:8], post["content"], ", ".join(post_emotions), reply_emotion)
    title = "🆕 New Post" if not new_reply else "💬 New Reply Detected"
    panel = Panel(table, title=title, border_style="bold green")
    console.print(panel)

# --- Silent processing for old posts ---
def process_old_posts():
    all_posts = supabase.table("posts").select("*").execute().data
    for p in all_posts:
        if not p.get("emotion"):
            post_emotions = predict_emotions(p["content"])
            reply_emotion = get_detailed_reply_emotion(p["id"])
            supabase.table("posts").update({
                "emotion": ", ".join(post_emotions),
                "reply_emotion": reply_emotion
            }).eq("id", p["id"]).execute()

# --- Process new post ---
def process_new_post(post):
    post_emotions = predict_emotions(post["content"])
    reply_emotion = get_detailed_reply_emotion(post["id"])
    supabase.table("posts").update({
        "emotion": ", ".join(post_emotions),
        "reply_emotion": reply_emotion
    }).eq("id", post["id"]).execute()
    display_post(post, post_emotions, reply_emotion)

# --- Process new reply ---
def process_new_reply(reply):
    parent_id = reply["parent_id"]
    parent_post = supabase.table("posts").select("*").eq("id", parent_id).execute().data[0]
    post_emotions = predict_emotions(parent_post["content"])
    reply_emotion = get_detailed_reply_emotion(parent_id)
    supabase.table("posts").update({
        "emotion": ", ".join(post_emotions),
        "reply_emotion": reply_emotion
    }).eq("id", parent_id).execute()
    display_post(parent_post, post_emotions, reply_emotion, new_reply=True)

# --- Main loop ---
def watch_posts():
    console.print(f"[bold yellow]Pre-processing old posts...[/bold yellow]")
    process_old_posts()
    console.print(f"[bold yellow]Watching for new posts & replies...[/bold yellow]")
    seen_posts, seen_replies = set(), set()

    while True:
        all_posts = supabase.table("posts").select("*").execute().data

        for p in all_posts:
            if p["parent_id"] is None and p["id"] not in seen_posts:
                created_time = datetime.fromisoformat(p["created_at"].replace("Z", "+00:00"))
                if created_time > SESSION_START:
                    process_new_post(p)
                    seen_posts.add(p["id"])

        for r in all_posts:
            if r["parent_id"] is not None and r["id"] not in seen_replies:
                created_time = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
                if created_time > SESSION_START:
                    process_new_reply(r)
                    seen_replies.add(r["id"])

        time.sleep(POLL_INTERVAL)

# --- Run ---
watch_posts()
