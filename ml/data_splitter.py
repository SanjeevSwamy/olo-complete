from datasets import load_dataset
import pandas as pd

# Load GoEmotions (simplified version)
dataset = load_dataset("go_emotions", "simplified")

# Get label names
label_names = dataset["train"].features["labels"].feature.names

# Function to map numeric IDs to actual emotion names
def map_labels(example):
    example["emotion_names"] = [label_names[i] for i in example["labels"]]
    return example

# Apply mapping to all splits
dataset = dataset.map(map_labels)

# Convert each split to DataFrame and save as CSV
for split in ["train", "validation", "test"]:
    df = dataset[split].to_pandas()
    df.to_csv(f"goemotions_{split}.csv", index=False)
    print(f"Saved {split} split as goemotions_{split}.csv")
