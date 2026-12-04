from pathlib import Path
import json
import tensorflow as tf
from tensorflow.keras import layers, Model


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "training/config/model_config.json"
LABEL_PATH = ROOT / "training/config/class_labels.json"


def load_configuration():
    with CONFIG_PATH.open("r", encoding="utf-8-sig") as file:
        config = json.load(file)

    with LABEL_PATH.open("r", encoding="utf-8-sig") as file:
        labels = json.load(file)

    if labels["num_classes"] != len(labels["classes"]):
        raise ValueError("Class count does not match class label list.")

    return config, labels


def build_custom_cnn(input_shape, num_classes):
    inputs = layers.Input(shape=input_shape, name="image_input")

    x = layers.Conv2D(32, 3, padding="same", activation="relu")(inputs)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D()(x)

    x = layers.Conv2D(64, 3, padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D()(x)

    x = layers.Conv2D(128, 3, padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D()(x)

    x = layers.Conv2D(256, 3, padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)

    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.4)(x)
    x = layers.Dense(128, activation="relu")(x)
    x = layers.Dropout(0.3)(x)

    outputs = layers.Dense(
        num_classes,
        activation="softmax",
        name="class_probabilities"
    )(x)

    return Model(inputs, outputs, name="custom_cnn")


def build_mobilenet_v2(input_shape, num_classes, pretrained=False):
    weights = "imagenet" if pretrained else None

    base = tf.keras.applications.MobileNetV2(
        input_shape=input_shape,
        include_top=False,
        weights=weights
    )

    base.trainable = False

    inputs = layers.Input(shape=input_shape, name="image_input")
    x = tf.keras.applications.mobilenet_v2.preprocess_input(inputs)
    x = base(x, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.3)(x)

    outputs = layers.Dense(
        num_classes,
        activation="softmax",
        name="class_probabilities"
    )(x)

    return Model(inputs, outputs, name="mobilenet_v2")


def build_efficientnet_b0(input_shape, num_classes, pretrained=False):
    weights = "imagenet" if pretrained else None

    base = tf.keras.applications.EfficientNetB0(
        input_shape=input_shape,
        include_top=False,
        weights=weights
    )

    base.trainable = False

    inputs = layers.Input(shape=input_shape, name="image_input")
    x = base(inputs, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.3)(x)

    outputs = layers.Dense(
        num_classes,
        activation="softmax",
        name="class_probabilities"
    )(x)

    return Model(inputs, outputs, name="efficientnet_b0")


def build_model(model_name, pretrained=False):
    config, labels = load_configuration()

    image_config = config["image"]
    input_shape = (
        image_config["height"],
        image_config["width"],
        image_config["channels"]
    )
    num_classes = labels["num_classes"]

    builders = {
        "custom_cnn": build_custom_cnn,
        "mobilenet_v2": build_mobilenet_v2,
        "efficientnet_b0": build_efficientnet_b0
    }

    if model_name not in builders:
        raise ValueError(f"Unsupported model architecture: {model_name}")

    if pretrained and model_name == "custom_cnn":
        raise ValueError("Custom CNN does not use pretrained weights.")

    if pretrained and not config["models"][model_name].get(
        "pretrained_weights"
    ):
        raise ValueError("Pretrained weights are not configured.")

    return builders[model_name](
        input_shape=input_shape,
        num_classes=num_classes,
        **(
            {"pretrained": pretrained}
            if model_name != "custom_cnn"
            else {}
        )
    )


if __name__ == "__main__":
    print("This module defines architectures only.")
    print("It does not load datasets or start training.")
    print("Use build_model(model_name, pretrained=False) to construct a model.")

