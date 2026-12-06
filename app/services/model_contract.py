FRAMEWORK_NAME = "TensorFlow/Keras"
RESEARCH_STATUS = "EXPERIMENTAL_NOT_CLINICALLY_VALIDATED"
INPUT_DTYPE = "float32"
INPUT_PIXEL_RANGE = (0, 255)

ARCHITECTURE_PREPROCESSING = {
    "custom_cnn": "identity",
    "mobilenet_v2": (
        "tf.keras.applications.mobilenet_v2.preprocess_input"
    ),
    "efficientnet_b0": "tf.keras.applications.EfficientNetB0",
}


def has_exact_class_indices(value, labels):
    if not isinstance(value, dict) or set(value) != set(labels):
        return False

    return all(
        type(value[label]) is int and value[label] == index
        for index, label in enumerate(labels)
    )


def has_supported_input_range(value):
    if (
        not isinstance(value, list)
        or len(value) != 2
        or any(
            not isinstance(item, (int, float))
            or isinstance(item, bool)
            for item in value
        )
    ):
        return False

    return value == list(INPUT_PIXEL_RANGE)
