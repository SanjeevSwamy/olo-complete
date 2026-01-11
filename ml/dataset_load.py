from datasets import load_dataset

# Load GoEmotions (simplified version)
dataset = load_dataset("go_emotions", "simplified")

# Convert train set to Pandas DataFrame
df = dataset["train"].to_pandas()

# Save to CSV
df.to_csv("goemotions_train.csv", index=False)
print("Saved as goemotions_train.csv")
