
import csv
import json
import argparse
from pathlib import Path

import numpy as np
import tensorflow as tf
from sklearn.metrics import classification_report, confusion_matrix

parser = argparse.ArgumentParser()
parser.add_argument("--root", default=".")
args = parser.parse_args()

ROOT = Path(args.root).resolve()
BASE = ROOT / "research" / "phase2_synthetic"
MANIFEST = BASE / "dataset" / "phase2_manifest.csv"
LABELS = ROOT / "training" / "config" / "class_labels.json"
RESULTS = BASE / "results"
MODELS = BASE / "models"

RESULTS.mkdir(parents=True, exist_ok=True)
MODELS.mkdir(parents=True, exist_ok=True)

with LABELS.open(encoding="utf-8-sig") as f:
    classes = json.load(f)["classes"]

with MANIFEST.open(newline="", encoding="utf-8") as f:
    records = list(csv.DictReader(f))

assert len(records) == 1400
assert all(r["synthetic_only"] == "TRUE" for r in records)
assert all(r["target_class"] in classes for r in records)

class_to_index = {name: i for i, name in enumerate(classes)}

def make_dataset(partition, training=False):
    selected = [r for r in records if r["partition"] == partition]
    paths = [str(ROOT / r["image_path"]) for r in selected]
    labels = [class_to_index[r["target_class"]] for r in selected]

    ds = tf.data.Dataset.from_tensor_slices((paths, labels))

    def load_image(path, label):
        image = tf.io.read_file(path)
        image = tf.io.decode_png(image, channels=3)
        image = tf.image.resize(image, [224, 224])
        image = tf.cast(image, tf.float32) / 255.0
        return image, label

    ds = ds.map(load_image, num_parallel_calls=tf.data.AUTOTUNE)

    if training:
        ds = ds.shuffle(980, seed=42, reshuffle_each_iteration=True)

    return ds.batch(16).prefetch(tf.data.AUTOTUNE)

tf.keras.utils.set_random_seed(42)

train_ds = make_dataset("train", training=True)
val_ds = make_dataset("validation")
test_ds = make_dataset("test")

def build_model():
    inputs = tf.keras.Input(shape=(224, 224, 3))
    x = tf.keras.layers.Conv2D(32, 3, padding="same", activation="relu")(inputs)
    x = tf.keras.layers.BatchNormalization()(x)
    x = tf.keras.layers.MaxPooling2D()(x)

    x = tf.keras.layers.Conv2D(64, 3, padding="same", activation="relu")(x)
    x = tf.keras.layers.BatchNormalization()(x)
    x = tf.keras.layers.MaxPooling2D()(x)

    x = tf.keras.layers.Conv2D(128, 3, padding="same", activation="relu")(x)
    x = tf.keras.layers.BatchNormalization()(x)
    x = tf.keras.layers.MaxPooling2D()(x)

    x = tf.keras.layers.Conv2D(192, 3, padding="same", activation="relu")(x)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.35)(x)
    x = tf.keras.layers.Dense(128, activation="relu")(x)
    x = tf.keras.layers.Dropout(0.25)(x)
    outputs = tf.keras.layers.Dense(len(classes), activation="softmax")(x)

    return tf.keras.Model(inputs, outputs)

model = build_model()
model.compile(
    optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"]
)

checkpoint = MODELS / "phase2_best_synthetic_cnn.keras"

callbacks = [
    tf.keras.callbacks.EarlyStopping(
        monitor="val_loss", patience=5, restore_best_weights=True
    ),
    tf.keras.callbacks.ModelCheckpoint(
        str(checkpoint), monitor="val_loss", save_best_only=True
    ),
    tf.keras.callbacks.ReduceLROnPlateau(
        monitor="val_loss", factor=0.5, patience=2, min_lr=1e-6
    )
]

print("PHASE 2 SYNTHETIC EXPERIMENT")
print("Classes:", len(classes))
print("Images:", len(records))
print("Clinical meaning: NONE")
print("Training up to 30 epochs")

history = model.fit(
    train_ds,
    validation_data=val_ds,
    epochs=30,
    callbacks=callbacks,
    verbose=1
)

model = tf.keras.models.load_model(checkpoint)
test_loss, test_accuracy = model.evaluate(test_ds, verbose=0)

y_true = []
y_pred = []

for images, labels_batch in test_ds:
    probabilities = model.predict(images, verbose=0)
    y_true.extend(labels_batch.numpy().tolist())
    y_pred.extend(np.argmax(probabilities, axis=1).tolist())

report = classification_report(
    y_true, y_pred, labels=list(range(len(classes))),
    target_names=classes, output_dict=True, zero_division=0
)

matrix = confusion_matrix(
    y_true, y_pred, labels=list(range(len(classes)))
)

result = {
    "experiment": "PHASE2_SYNTHETIC_GEOMETRIC_CLASSIFICATION",
    "synthetic_only": True,
    "medical_data_used": False,
    "clinical_validation": False,
    "clinical_use": False,
    "classes": classes,
    "images": len(records),
    "split": {"train": 980, "validation": 210, "test": 210},
    "epochs_completed": len(history.history["loss"]),
    "test_loss": float(test_loss),
    "test_accuracy": float(test_accuracy),
    "classification_report": report,
    "confusion_matrix": matrix.tolist(),
    "interpretation": "ARTIFICIAL_GEOMETRIC_PATTERN_CLASSIFICATION_ONLY"
}

with (RESULTS / "phase2_results.json").open("w", encoding="utf-8") as f:
    json.dump(result, f, indent=2)

print("\n===== PHASE 2 RESULTS =====")
print("Test accuracy:", round(test_accuracy * 100, 2), "%")
print("Test loss:", round(test_loss, 4))
print("Epochs completed:", len(history.history["loss"]))
print("Model:", checkpoint)
print("Results:", RESULTS / "phase2_results.json")
print("Clinical validation: NOT PERFORMED")
