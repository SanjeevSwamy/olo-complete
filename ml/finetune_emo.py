import torch
import torch.nn as nn
from datasets import load_dataset
from transformers import (
    DistilBertTokenizerFast,
    DistilBertForSequenceClassification,
    Trainer,
    TrainingArguments
)
import os

# -----------------------------
# 1. Load dataset
# -----------------------------
dataset = load_dataset("go_emotions")

# -----------------------------
# 2. Load tokenizer
# -----------------------------
tokenizer = DistilBertTokenizerFast.from_pretrained("distilbert-base-uncased")

def tokenize(batch):
    return tokenizer(batch["text"], padding="max_length", truncation=True, max_length=128)

dataset = dataset.map(tokenize, batched=True)

# -----------------------------
# 3. Prepare labels (multi-hot)
# -----------------------------
num_labels = len(dataset["train"].features["labels"].feature.names)

def convert_labels(batch):
    labels = batch["labels"]
    multi_hot = torch.zeros(num_labels)
    for l in labels:
        multi_hot[l] = 1
    batch["labels"] = multi_hot
    return batch

dataset = dataset.map(convert_labels)

# -----------------------------
# 4. Set dataset format for PyTorch
# -----------------------------
dataset.set_format(type="torch", columns=["input_ids", "attention_mask", "labels"])

# -----------------------------
# 5. Load model
# -----------------------------
model = DistilBertForSequenceClassification.from_pretrained(
    "distilbert-base-uncased",
    num_labels=num_labels,
    problem_type="multi_label_classification"
)

# -----------------------------
# 6. Custom Trainer for BCEWithLogitsLoss
# -----------------------------
class MultiLabelTrainer(Trainer):
    def compute_loss(self, model, inputs, return_outputs=False, **kwargs):
        labels = inputs.get("labels").float()
        outputs = model(
            input_ids=inputs["input_ids"],
            attention_mask=inputs["attention_mask"]
        )
        logits = outputs.logits
        loss_fct = nn.BCEWithLogitsLoss()
        loss = loss_fct(logits, labels)
        return (loss, outputs) if return_outputs else loss

# -----------------------------
# 7. Training arguments with checkpoint support
# -----------------------------
training_args = TrainingArguments(
    output_dir="./results",
    eval_strategy="epoch",
    save_strategy="epoch",
    save_total_limit=3,             # keep last 3 checkpoints
    learning_rate=2e-5,
    per_device_train_batch_size=16,
    per_device_eval_batch_size=16,
    num_train_epochs=3,
    weight_decay=0.01,
    logging_dir="./logs",
    logging_steps=100,
    push_to_hub=False
)

# -----------------------------
# 8. Initialize Trainer
# -----------------------------
trainer = MultiLabelTrainer(
    model=model,
    args=training_args,
    train_dataset=dataset["train"],
    eval_dataset=dataset["validation"],
    tokenizer=tokenizer
)

# -----------------------------
# 9. Resume from checkpoint if exists
# -----------------------------
last_checkpoint = None
if os.path.exists("./results") and os.listdir("./results"):
    # Find latest checkpoint
    checkpoints = [os.path.join("./results", d) for d in os.listdir("./results") if "checkpoint" in d]
    if checkpoints:
        last_checkpoint = sorted(checkpoints, key=os.path.getmtime)[-1]
        print(f"Resuming from checkpoint: {last_checkpoint}")

trainer.train(resume_from_checkpoint=last_checkpoint)

# -----------------------------
# 10. Evaluate model
# -----------------------------
trainer.evaluate()

# -----------------------------
# 11. Example prediction
# -----------------------------
text = "I am so happy and excited!"
inputs = tokenizer(text, return_tensors="pt", padding=True, truncation=True)
with torch.no_grad():
    logits = model(**inputs).logits
    probs = torch.sigmoid(logits)
    print("Predicted probabilities:", probs)
