from datasets import load_dataset
import pandas as pd
import matplotlib.pyplot as plt

# Load your dataset (if you already loaded it, skip this step)
dataset = load_dataset("go_emotions", "simplified")

# Convert splits to DataFrames for easy exploration
train_df = pd.DataFrame(dataset['train'])
val_df = pd.DataFrame(dataset['validation'])
test_df = pd.DataFrame(dataset['test'])

# 1. Samples per split
print("Samples per split:")
print({split: len(dataset[split]) for split in dataset.keys()})

# 2. Emotion counts in training data
# GoEmotions is multi-label; flatten the labels
all_labels = [label for labels in train_df['labels'] for label in labels]
label_counts = pd.Series(all_labels).value_counts()

# Map label IDs to emotion names
id2label = dataset['train'].features['labels'].feature.names
label_counts.index = [id2label[i] for i in label_counts.index]

print("\nEmotion counts (training set):")
print(label_counts)

# Plot emotion distribution
plt.figure(figsize=(12, 5))
label_counts.sort_values(ascending=False).plot(kind='bar')
plt.title("Emotion Distribution in Training Set")
plt.xticks(rotation=90)
plt.tight_layout()
plt.show()

# 3. Text length statistics
train_df['word_count'] = train_df['text'].apply(lambda x: len(x.split()))
print("\nText length stats:")
print(train_df['word_count'].describe())
