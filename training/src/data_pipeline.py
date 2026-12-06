"""Patient-group-aware TensorFlow input pipeline."""

import tensorflow as tf

from app.services.image_preprocessing import preprocess_image_bytes


def build_datasets(manifest, class_names, config):
    image_config = config["image"]
    training_config = config["training"]

    height = image_config["height"]
    width = image_config["width"]
    batch_size = training_config["batch_size"]

    class_to_index = {
        name: index for index, name in enumerate(class_names)
    }

    def load_image(path, label):
        image_bytes = tf.io.read_file(path)
        image = tf.numpy_function(
            lambda content: preprocess_image_bytes(
                content,
                height=height,
                width=width,
            ),
            [image_bytes],
            tf.float32,
        )
        image.set_shape([height, width, 3])

        return image, label

    augmentation = tf.keras.Sequential([
        tf.keras.layers.RandomFlip("horizontal"),
        tf.keras.layers.RandomRotation(0.05),
        tf.keras.layers.RandomZoom(0.10)
    ], name="training_augmentation")

    datasets = {}

    for partition in ("train", "validation", "test"):
        subset = manifest[
            manifest["partition"] == partition
        ].copy()

        if subset.empty:
            raise ValueError(f"Empty partition: {partition}")

        paths = subset["image_path"].tolist()

        labels = [
            class_to_index[name]
            for name in subset["target_class"]
        ]

        dataset = tf.data.Dataset.from_tensor_slices(
            (paths, labels)
        )

        if partition == "train":
            dataset = dataset.shuffle(
                buffer_size=len(subset),
                seed=config["reproducibility"]["random_seed"],
                reshuffle_each_iteration=True
            )

        dataset = dataset.map(
            load_image,
            num_parallel_calls=tf.data.AUTOTUNE
        )

        if partition == "train":
            dataset = dataset.map(
                lambda images, labels: (
                    augmentation(images, training=True),
                    labels
                ),
                num_parallel_calls=tf.data.AUTOTUNE
            )

        dataset = dataset.batch(batch_size)
        dataset = dataset.prefetch(tf.data.AUTOTUNE)

        datasets[partition] = dataset

    return datasets
