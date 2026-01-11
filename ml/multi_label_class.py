from datasets import load_dataset
from transformers import AutoTokenizer, DataCollatorWithPadding, AutoModelForSequenceClassification
import torch

# Load dataset
dataset = load_dataset("go_emotions", "simplified")

# Get number of labels
num_labels = len(dataset["train"].features["labels"].feature.names)

# Tokenizer
tokenizer = AutoTokenizer.from_pretrained("distilbert-base-uncased")

# Data collator
data_collator = DataCollatorWithPadding(tokenizer=tokenizer)

# Load model for multi-label classification
model = AutoModelForSequenceClassification.from_pretrained(
    "distilbert-base-uncased",
    num_labels=num_labels,
    problem_type="multi_label_classification"
)
