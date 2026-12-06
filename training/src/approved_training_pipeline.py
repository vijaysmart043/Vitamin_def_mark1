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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from training_guard import require_training_authorization


def _validate_manifest_or_exit(
    validator,
    manifest_path,
    class_names,
    dataset_identity,
):
    try:
        return validator(
            manifest_path,
            class_names,
            approved_identity=dataset_identity,
        )
    except (
        OSError,
        TypeError,
        ValueError,
        OverflowError,
        RecursionError,
    ) as error:
        print(
            "Approved training manifest validation failed ({})".format(
                type(error).__name__
            )
        )
        print("\nPIPELINE STATUS: BLOCKED")
        print("Images loaded: NO")
        print("Models initialized: NO")
        print("Training started: NO")
        raise SystemExit(2) from None


def main():
    print("===== APPROVED TRAINING PIPELINE =====")

    # Mandatory first operation before TensorFlow or image access.
    try:
        dataset_identity = require_training_authorization()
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
    from importlib.metadata import PackageNotFoundError, version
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
    from app.services.image_preprocessing import PREPROCESSING_VERSION
    from app.services.model_contract import (
        ARCHITECTURE_PREPROCESSING,
        FRAMEWORK_NAME,
        INPUT_DTYPE,
        INPUT_PIXEL_RANGE,
        RESEARCH_STATUS,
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

    keras_version = getattr(tf.keras, "__version__", None)
    if not isinstance(keras_version, str) or not keras_version.strip():
        try:
            keras_version = version("keras")
        except PackageNotFoundError as error:
            raise RuntimeError(
                "The installed Keras version could not be recorded."
            ) from error

    if config.get("framework") != FRAMEWORK_NAME:
        raise RuntimeError("The configured model framework is unsupported.")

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

    manifest = _validate_manifest_or_exit(
        validate_manifest,
        manifest_path,
        class_names,
        dataset_identity,
    )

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
        metrics["model_file_size_mb"] = get_model_size_mb(model_path)
        metrics["epochs_completed"] = len(history.history["loss"])
        metrics["dataset_version"] = dataset_identity["dataset_version"]

        digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
        metrics.update({
            "model_name": model_name,
            "model_version": f"{model_name}-{digest[:12]}",
            "model_sha256": digest,
            "architecture": model_name,
            "architecture_preprocessing": (
                ARCHITECTURE_PREPROCESSING[model_name]
            ),
            "framework": config["framework"],
            "framework_version": str(tf.__version__),
            "keras_version": keras_version,
            "preprocessing_version": PREPROCESSING_VERSION,
            "training_authorization": "APPROVED",
            "evaluation_status": "COMPLETED",
            "research_status": RESEARCH_STATUS,
            "clinical_use": False,
            "class_indices_are_provisional": False,
            "synthetic_only": False,
            "dataset_manifest_sha256": dataset_identity[
                "dataset_manifest_sha256"
            ],
            "split_identity": dataset_identity["split_identity"],
            "approval_binding_sha256": dataset_identity[
                "approval_binding_sha256"
            ],
            "class_indices": {
                name: index for index, name in enumerate(class_names)
            },
            "training_seed": config["reproducibility"]["random_seed"],
            "training_config": {
                "batch_size": config["training"]["batch_size"],
                "epochs_requested": config["training"]["epochs"],
                "early_stopping": config["training"].get(
                    "early_stopping",
                    True,
                ),
                "early_stopping_patience": config["training"].get(
                    "early_stopping_patience",
                ),
                "augmentation": config["training"].get("augmentation"),
            },
            "input_size": [
                config["image"]["height"],
                config["image"]["width"],
            ],
            "input_channels": config["image"]["channels"],
            "input_dtype": INPUT_DTYPE,
            "input_range": list(INPUT_PIXEL_RANGE),
        })

        save_evaluation_report(metrics, run_dir / "evaluation_report.json")

        save_confusion_matrix(
            metrics,
            run_dir / "confusion_matrix.png"
        )

        save_training_curves(
            history,
            run_dir / "training_curves"
        )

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
