from datasets import load_dataset
from transformers import AutoTokenizer, DataCollatorWithPadding

# Load dataset again (if not already loaded)
dataset = load_dataset("go_emotions", "simplified")

# Use DistilBERT tokenizer
tokenizer = AutoTokenizer.from_pretrained("distilbert-base-uncased")

# Tokenization function
def tokenize(batch):
    return tokenizer(batch["text"], truncation=True, padding=False)  # Padding later

# Apply tokenization
tokenized_datasets = dataset.map(tokenize, batched=True)

# Data collator handles dynamic padding in batches
data_collator = DataCollatorWithPadding(tokenizer=tokenizer)

# Check one sample
print("Sample tokenized input:")
print(tokenized_datasets["train"][0])
