import pandas as pd

classes = [
    "Vitamin A deficiency",
    "Vitamin B complex deficiency",
    "Vitamin B12 deficiency",
    "Vitamin B2 deficiency",
    "Vitamin B3 deficiency",
    "Vitamin B9 deficiency",
    "Vitamin C deficiency",
    "Vitamin D deficiency",
    "Vitamin E deficiency",
    "Vitamin K deficiency",
    "Zinc deficiency",
    "Iron deficiency",
    "Biotin deficiency",
    "Protein deficiency"
]

df = pd.DataFrame({
    "target_class": classes,
    "in_original_kaggle": [
        "Separate folder", "Separate folder", "Separate folder",
        "Separate folder", "Separate folder", "Separate folder",
        "Separate folder", "Separate folder", "Separate folder",
        "Separate folder", "Combined folder only", "Combined folder only",
        "Combined folder only", "Combined folder only"
    ],
    "additional_source": ["To investigate"] * 14,
    "label_verification": ["Pending"] * 14,
    "license_verification": ["Pending"] * 14,
    "approved_for_training": ["No"] * 14
})

df.to_csv("research/metrics/14_class_source_inventory.csv", index=False)
print(df.to_string(index=False))
print("\nSaved: research/metrics/14_class_source_inventory.csv")
