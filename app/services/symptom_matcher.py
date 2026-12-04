"""Transparent, rule-based educational symptom-to-nutrient associations."""

SYMPTOM_GROUPS = [
    {
        "title": "Skin and Hair",
        "topic": "skin",
        "symptoms": [
            {"id": "dry_rough_skin", "label": "Dry or rough skin"},
            {"id": "poor_wound_healing", "label": "Poor wound healing"},
            {"id": "hair_loss", "label": "Hair loss"},
        ],
    },
    {
        "title": "Eyes and Vision",
        "topic": "eyes",
        "symptoms": [
            {"id": "low_light_difficulty", "label": "Difficulty seeing in low light"},
            {"id": "dry_eyes", "label": "Dry eyes"},
        ],
    },
    {
        "title": "Mouth and Tongue",
        "topic": "mouth",
        "symptoms": [
            {"id": "sore_tongue", "label": "Sore tongue"},
            {"id": "mouth_ulcers", "label": "Mouth ulcers"},
            {"id": "gum_bleeding", "label": "Gum bleeding"},
        ],
    },
    {
        "title": "Bones and Muscles",
        "topic": "bones",
        "symptoms": [
            {"id": "bone_discomfort", "label": "Bone discomfort"},
            {"id": "muscle_weakness", "label": "Muscle weakness"},
            {"id": "difficulty_walking", "label": "Difficulty walking"},
        ],
    },
    {
        "title": "Energy and General Health",
        "topic": "energy",
        "symptoms": [
            {"id": "persistent_fatigue", "label": "Persistent fatigue"},
            {"id": "general_weakness", "label": "General weakness"},
            {"id": "reduced_appetite", "label": "Reduced appetite"},
        ],
    },
]

SYMPTOMS = {
    symptom["id"]: {
        "label": symptom["label"],
        "topic": group["topic"],
        "group": group["title"],
    }
    for group in SYMPTOM_GROUPS
    for symptom in group["symptoms"]
}

ASSOCIATIONS = {
    "Vitamin A": {
        "symptoms": ["dry_rough_skin", "low_light_difficulty", "dry_eyes"],
        "explanation": "Vitamin A contributes to vision, especially low-light adaptation, and normal skin and eye surface function.",
        "alternatives": "Dry skin or eyes, infections, allergies, refractive errors, medication effects and many other conditions can have similar features.",
        "topic": "Eyes and Vision",
        "links": [
            ("NIH ODS: Vitamin A", "https://ods.od.nih.gov/factsheets/VitaminA-Consumer/"),
        ],
    },
    "Vitamin B12": {
        "symptoms": ["sore_tongue", "mouth_ulcers", "persistent_fatigue", "general_weakness", "muscle_weakness"],
        "explanation": "Vitamin B12 supports normal blood formation and neurological function, but these symptoms are not specific to B12 deficiency.",
        "alternatives": "Dental or oral disease, gastrointestinal conditions, medication effects, anemia from other causes and neurological or metabolic disorders.",
        "topic": "Energy and General Health",
        "links": [
            ("NIH ODS: Vitamin B12", "https://ods.od.nih.gov/factsheets/VitaminB12-HealthProfessional/"),
        ],
    },
    "Folate (B9)": {
        "symptoms": ["sore_tongue", "mouth_ulcers", "persistent_fatigue", "general_weakness"],
        "explanation": "Folate contributes to normal blood-cell formation and is one nutritional factor that may be relevant to these non-specific symptoms.",
        "alternatives": "Other causes of anemia, oral disease, infections, medications and dietary or absorption issues may explain the symptoms.",
        "topic": "Mouth and Tongue",
        "links": [
            ("NIH ODS: Folate", "https://ods.od.nih.gov/factsheets/folate-healthprofessional/"),
        ],
    },
    "Niacin (B3)": {
        "symptoms": ["dry_rough_skin", "sore_tongue", "persistent_fatigue", "reduced_appetite"],
        "explanation": "Niacin supports normal cellular metabolism and, in severe deficiency, may be associated with skin and mucosal changes.",
        "alternatives": "Dermatitis, oral infections, digestive disorders, medication effects and other nutrient deficiencies.",
        "topic": "Skin and Hair",
        "links": [
            ("NIH ODS: Niacin", "https://ods.od.nih.gov/factsheets/Niacin-HealthProfessional/"),
        ],
    },
    "Vitamin C": {
        "symptoms": ["dry_rough_skin", "poor_wound_healing", "gum_bleeding", "mouth_ulcers"],
        "explanation": "Vitamin C contributes to collagen formation and normal wound healing.",
        "alternatives": "Gum disease, dental problems, bleeding disorders, medications, skin conditions and local infections.",
        "topic": "Skin and Hair",
        "links": [
            ("NIH ODS: Vitamin C", "https://ods.od.nih.gov/factsheets/VitaminC-Consumer/"),
        ],
    },
    "Vitamin D": {
        "symptoms": ["bone_discomfort", "muscle_weakness", "difficulty_walking", "general_weakness"],
        "explanation": "Vitamin D contributes to normal bone and muscle function. Its relevance depends on clinical context and confirmed health status.",
        "alternatives": "Musculoskeletal injury, arthritis, endocrine disorders, neurological conditions, inactivity and age-related changes.",
        "topic": "Bones and Muscles",
        "links": [
            ("NIH ODS: Vitamin D", "https://ods.od.nih.gov/factsheets/VitaminD-Consumer/"),
            ("CDC: Vitamin D", "https://www.cdc.gov/nutrition-vitamin-d/about/"),
        ],
    },
    "Iron": {
        "symptoms": ["gum_bleeding", "persistent_fatigue", "general_weakness", "hair_loss", "reduced_appetite"],
        "explanation": "Iron is needed for normal blood-cell production. Fatigue or hair loss is common and non-specific.",
        "alternatives": "Sleep or stress problems, infections, hormonal conditions, blood loss, thyroid disorders and anemia from other causes.",
        "topic": "Energy and General Health",
        "links": [
            ("NIH ODS: Iron", "https://ods.od.nih.gov/factsheets/Iron-HealthProfessional/"),
        ],
    },
    "Zinc": {
        "symptoms": ["poor_wound_healing", "hair_loss", "mouth_ulcers", "reduced_appetite"],
        "explanation": "Zinc contributes to normal skin, wound healing and immune function.",
        "alternatives": "Local injury or infection, skin disease, dental or oral conditions, stress, hormonal changes and medications.",
        "topic": "Skin and Hair",
        "links": [
            ("NIH ODS: Zinc", "https://ods.od.nih.gov/factsheets/Zinc-Consumer/"),
        ],
    },
    "Protein": {
        "symptoms": ["poor_wound_healing", "hair_loss", "muscle_weakness", "general_weakness", "reduced_appetite"],
        "explanation": "Adequate protein supports tissue maintenance and muscle function.",
        "alternatives": "Restricted diets, digestive or metabolic conditions, injury, inactivity and several medical illnesses.",
        "topic": "Energy and General Health",
        "links": [
            ("MedlinePlus: Protein", "https://medlineplus.gov/definitions/protein.html"),
        ],
    },
}


class SymptomMatchError(ValueError):
    """Raised when submitted symptom identifiers are invalid."""


def get_symptom_groups():
    """Return a copy of the approved checklist structure."""
    return SYMPTOM_GROUPS


def match_symptoms(selected_ids):
    """Validate identifiers and return educational rule-match results."""
    if not selected_ids:
        return {
            "selected": [],
            "associations": [],
            "error": "Please select at least one symptom.",
        }

    unique_ids = list(dict.fromkeys(selected_ids))
    invalid_ids = [symptom_id for symptom_id in unique_ids if symptom_id not in SYMPTOMS]
    if invalid_ids:
        raise SymptomMatchError("One or more selected symptoms are not approved identifiers.")

    selected = [
        {
            "id": symptom_id,
            "label": SYMPTOMS[symptom_id]["label"],
            "group": SYMPTOMS[symptom_id]["group"],
        }
        for symptom_id in unique_ids
    ]

    associations = []
    for nutrient, rule in ASSOCIATIONS.items():
        matched_ids = [symptom_id for symptom_id in unique_ids if symptom_id in rule["symptoms"]]
        if matched_ids:
            associations.append({
                "nutrient": nutrient,
                "match_count": len(matched_ids),
                "matched_symptoms": [
                    SYMPTOMS[symptom_id]["label"] for symptom_id in matched_ids
                ],
                "explanation": rule["explanation"],
                "alternatives": rule["alternatives"],
                "topic": rule["topic"],
                "links": rule["links"],
            })

    associations.sort(key=lambda item: (-item["match_count"], item["nutrient"]))
    matched_ids = set()
    for association in associations:
        matched_ids.update(
            symptom_id
            for symptom_id in unique_ids
            if symptom_id in ASSOCIATIONS[association["nutrient"]]["symptoms"]
        )
        association["coverage_percentage"] = round(
            association["match_count"] / len(unique_ids) * 100,
            1,
        )

    category_distribution = []
    running_percentage = 0.0
    category_colors = [
        "#2563eb",
        "#0f766e",
        "#7c3aed",
        "#d97706",
        "#be185d",
    ]
    for index, group in enumerate(SYMPTOM_GROUPS):
        group_count = sum(
            1 for selected_item in selected
            if selected_item["group"] == group["title"]
        )
        if group_count:
            percentage = round(group_count / len(unique_ids) * 100, 1)
            category_distribution.append({
                "name": group["title"],
                "count": group_count,
                "percentage": percentage,
                "color": category_colors[index],
                "start": running_percentage,
                "end": round(running_percentage + percentage, 1),
            })
            running_percentage += percentage

    unmatched_ids = [symptom_id for symptom_id in unique_ids if symptom_id not in matched_ids]
    unmatched_symptoms = [
        SYMPTOMS[symptom_id]["label"] for symptom_id in unmatched_ids
    ]
    matched_count = len(matched_ids)
    coverage_percentage = round(matched_count / len(unique_ids) * 100, 1)
    doughnut_gradient = "conic-gradient("
    if category_distribution:
        doughnut_segments = []
        for category in category_distribution:
            doughnut_segments.append(
                "{} {:.1f}% {:.1f}%".format(
                    category["color"],
                    category["start"],
                    category["end"],
                )
            )
        doughnut_gradient += ", ".join(doughnut_segments) + ")"
    else:
        doughnut_gradient += "#e2e8f0 0 100%)"

    return {
        "selected": selected,
        "associations": associations,
        "error": None,
        "metrics": {
            "selected_count": len(unique_ids),
            "association_count": len(associations),
            "matched_count": matched_count,
            "coverage_percentage": coverage_percentage,
            "unmatched_symptoms": unmatched_symptoms,
            "category_distribution": category_distribution,
            "doughnut_gradient": doughnut_gradient,
        },
    }
