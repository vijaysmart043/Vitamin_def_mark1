from pathlib import Path
import csv
import json
import sys
import tensorflow as tf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "training" / "src"))

from model_architectures import build_model

SAMPLE_ROOT = ROOT / "research" / "sample_phase"
DATA_ROOT = SAMPLE_ROOT / "sample_dataset"
MANIFEST = DATA_ROOT / "synthetic_sample_manifest.csv"
OUTPUT = SAMPLE_ROOT / "model_comparison"
RESULTS = SAMPLE_ROOT / "test_results"

OUTPUT.mkdir(parents=True, exist_ok=True)
RESULTS.mkdir(parents=True, exist_ok=True)

with open(ROOT / "training/config/class_labels.json",
          encoding="utf-8-sig") as f:
    labels_config = json.load(f)

classes = labels_config["classes"]
class_to_index = {name: i for i, name in enumerate(classes)}

with open(MANIFEST, newline="", encoding="utf-8") as f:
    records = list(csv.DictReader(f))

assert len(records) == 280
assert all(r["synthetic_only"] == "TRUE" for r in records)

def make_dataset(partition):
    selected = [r for r in records if r["partition"] == partition]
    paths = [str(ROOT / Path(r["image_path"].replace("\\", "/"))) for r in selected]
    targets = [class_to_index[r["target_class"]] for r in selected]

    dataset = tf.data.Dataset.from_tensor_slices((paths, targets))

    def load_image(path, target):
        image = tf.io.read_file(path)
        image = tf.io.decode_png(image, channels=3)
        image = tf.image.resize(image, [224, 224])
        image = tf.cast(image, tf.float32)
        return image, target

    dataset = dataset.map(
        load_image,
        num_parallel_calls=tf.data.AUTOTUNE
    )
    return dataset.batch(16).prefetch(tf.data.AUTOTUNE)

train_ds = make_dataset("train")
validation_ds = make_dataset("validation")
test_ds = make_dataset("test")

architectures = [
    "custom_cnn",
    "mobilenet_v2",
    "efficientnet_b0"
]

summary = {
    "experiment": "SYNTHETIC_TECHNICAL_SMOKE_TEST",
    "synthetic_images_only": True,
    "medical_data_used": False,
    "clinical_validation": False,
    "epochs": 2,
    "results": []
}

for name in architectures:
    print(f"\n===== TESTING {name} =====")

    tf.keras.backend.clear_session()
    tf.keras.utils.set_random_seed(42)

    model = build_model(name, pretrained=False)
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"]
    )

    history = model.fit(
        train_ds,
        validation_data=validation_ds,
        epochs=2,
        verbose=1
    )

    test_loss, test_accuracy = model.evaluate(test_ds, verbose=0)

    model_path = OUTPUT / f"{name}_synthetic_test.keras"
    model.save(model_path)

    result = {
        "architecture": name,
        "epochs_completed": len(history.history["loss"]),
        "test_loss": float(test_loss),
        "test_accuracy": float(test_accuracy),
        "model_file": str(model_path.relative_to(ROOT)),
        "interpretation": "SYNTHETIC_PIPELINE_TEST_ONLY"
    }

    summary["results"].append(result)
    print("Test execution completed:", name)

report = RESULTS / "synthetic_model_smoke_test.json"
with open(report, "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2)

print("\n===== SYNTHETIC MODEL TEST COMPLETE =====")
print("Architectures tested:", len(summary["results"]))
print("Synthetic images used:", len(records))
print("Report:", report)
print("Clinical validation: NOT PERFORMED")
print("Real-data authorization: NOT CHANGED")

