"""Authorized real-data training entry point for Google Colab.

The authorization guard executes before TensorFlow imports,
image loading, or model initialization.
"""

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "training" / "src"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from training_guard import require_training_authorization


def main():
    print("===== APPROVED TRAINING PIPELINE =====")

    # Mandatory first operation before TensorFlow or image access.
    try:
        require_training_authorization()
    except RuntimeError as error:
        print(error)
        print("\nPIPELINE STATUS: BLOCKED")
        print("TensorFlow imported: NO")
        print("Images loaded: NO")
        print("Models initialized: NO")
        print("Training started: NO")
        raise SystemExit(2)

    print("Authorization guard: PASSED")

    # Heavy imports are deliberately delayed until authorization passes.
    import json
    import hashlib
    import numpy as np
    import tensorflow as tf

    from manifest_validator import validate_manifest
    from data_pipeline import build_datasets
    from model_architectures import build_model
    from evaluation import (
        evaluate_predictions,
        measure_inference_time,
        get_model_size_mb,
        save_evaluation_report,
        save_confusion_matrix,
        save_training_curves
    )

    config_path = ROOT / "training" / "config" / "model_config.json"
    labels_path = ROOT / "training" / "config" / "class_labels.json"
    manifest_path = (
        ROOT / "training" / "data" / "approved_split_manifest.csv"
    )

    with config_path.open("r", encoding="utf-8-sig") as file:
        config = json.load(file)

    with labels_path.open("r", encoding="utf-8-sig") as file:
        label_config = json.load(file)

    if label_config.get("class_indices_are_provisional") is not False:
        raise RuntimeError(
            "Training blocked: class indices are still provisional."
        )

    if config.get("class_indices_are_provisional") is not False:
        raise RuntimeError(
            "Training blocked: model configuration has provisional labels."
        )

    if label_config["num_classes"] != len(label_config["classes"]):
        raise RuntimeError("Class count and label list do not match.")

    class_names = label_config["classes"]

    manifest = validate_manifest(manifest_path, class_names)

    tf.keras.utils.set_random_seed(
        config["reproducibility"]["random_seed"]
    )

    datasets = build_datasets(manifest, class_names, config)

    output_root = ROOT / "models" / "training_runs"
    output_root.mkdir(parents=True, exist_ok=True)

    for model_name, model_settings in config["models"].items():
        if not model_settings.get("enabled", False):
            continue

        print(f"\n===== TRAINING {model_name} =====")

        pretrained = model_name in ("mobilenet_v2", "efficientnet_b0")

        model = build_model(
            model_name,
            pretrained=pretrained
        )

        model.compile(
            optimizer=tf.keras.optimizers.Adam(),
            loss="sparse_categorical_crossentropy",
            metrics=["accuracy"]
        )

        run_dir = output_root / model_name
        run_dir.mkdir(parents=True, exist_ok=True)

        model_path = run_dir / f"{model_name}.keras"

        callbacks = [
            tf.keras.callbacks.ModelCheckpoint(
                filepath=str(model_path),
                monitor="val_loss",
                save_best_only=True,
                mode="min"
            ),
            tf.keras.callbacks.TerminateOnNaN()
        ]

        if config["training"].get("early_stopping", True):
            callbacks.append(
                tf.keras.callbacks.EarlyStopping(
                    monitor="val_loss",
                    patience=config["training"]["early_stopping_patience"],
                    restore_best_weights=True
                )
            )

        history = model.fit(
            datasets["train"],
            validation_data=datasets["validation"],
            epochs=config["training"]["epochs"],
            callbacks=callbacks
        )

        # Reload the best checkpoint before final test evaluation.
        best_model = tf.keras.models.load_model(model_path)

        true_labels = np.concatenate([
            labels.numpy()
            for _, labels in datasets["test"]
        ])

        probabilities = best_model.predict(
            datasets["test"],
            verbose=1
        )

        predicted_labels = np.argmax(probabilities, axis=1)

        metrics = evaluate_predictions(
            true_labels,
            predicted_labels,
            class_names
        )

        sample_images, _ = next(iter(datasets["test"]))

        timing = measure_inference_time(
            best_model,
            sample_images[:1]
        )

        metrics["inference"] = timing
        metrics["model_name"] = model_name
        metrics["model_file_size_mb"] = get_model_size_mb(model_path)
        metrics["epochs_completed"] = len(history.history["loss"])
        metrics["dataset_version"] = manifest_path.name
        metrics["research_status"] = (
            "EXPERIMENTAL_NOT_CLINICALLY_VALIDATED"
        )
        metrics["clinical_use"] = False

        save_evaluation_report(
            metrics,
            run_dir / "evaluation_report.json"
        )

        save_confusion_matrix(
            metrics,
            run_dir / "confusion_matrix.png"
        )

        save_training_curves(
            history,
            run_dir / "training_curves"
        )

        digest = hashlib.sha256(model_path.read_bytes()).hexdigest()

        with (run_dir / "model_sha256.txt").open(
            "w", encoding="utf-8"
        ) as file:
            file.write(digest + "\n")

        print("Model:", model_name)
        print("Test accuracy:", metrics["accuracy"])
        print("Macro F1:", metrics["f1_macro"])
        print("Model size (MB):", metrics["model_file_size_mb"])
        print("SHA-256:", digest)
        print("Clinical validation: NOT PERFORMED")

        del best_model
        del model
        tf.keras.backend.clear_session()

    print("\nTRAINING PIPELINE COMPLETED")
    print("Results directory:", output_root)
    print("Clinical validation: NOT PERFORMED")
    print("Production deployment approval: NOT GRANTED")


if __name__ == "__main__":
    main()
