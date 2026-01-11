import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification

# -------- Load Model & Tokenizer --------
MODEL_PATH = "checkpoint-8142"
tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH)
model = AutoModelForSequenceClassification.from_pretrained(MODEL_PATH)

# -------- Emotion Labels (Match Your Dataset) --------
emotion_labels = [
    "admiration", "amusement", "anger", "annoyance", "approval", "caring",
    "confusion", "curiosity", "desire", "disappointment", "disapproval", "disgust",
    "embarrassment", "excitement", "fear", "gratitude", "grief", "joy", "love",
    "nervousness", "optimism", "pride", "realization", "relief", "remorse",
    "sadness", "surprise", "neutral"
]
id2label = {i: label for i, label in enumerate(emotion_labels)}

# -------- Prediction Function --------
def predict_emotions(text, threshold=0.2):
    inputs = tokenizer(text, return_tensors="pt")
    with torch.no_grad():
        outputs = model(**inputs)
        probs = torch.softmax(outputs.logits, dim=-1)[0]

    scores = [(id2label[i], float(probs[i])) for i in range(len(probs))]
    scores.sort(key=lambda x: x[1], reverse=True)
    return [(label, score) for label, score in scores if score > threshold]

# -------- Interactive Loop --------
print("\n=== Emotion Detector Ready! Type 'quit' to exit ===\n")

while True:
    text = input("Enter a sentence: ").strip()
    if text.lower() == "quit":
        print("\nGoodbye!\n")
        break

    predictions = predict_emotions(text)

    if not predictions:
        print("No strong emotions detected.\n" + "-" * 40)
    else:
        print("\nPredicted Emotions:")
        for label, score in predictions:
            print(f"  {label:<12}: {score:.2f}")
        print("-" * 40)
