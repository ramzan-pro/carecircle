"""Curated reference data, loaded into master-data tables by the seed script.

IMPORTANT: The medicine–nutrient entries are illustrative MVP content. Every entry cites its type of
source, but all of it requires review by a qualified clinician/pharmacist before any real use
(PRD §5.3, §10).
"""

SPECIALTIES = [
    # (category, name, relevant test keywords, relevant condition keywords)
    ("General", "General Physician", [], []),
    ("Heart", "Cardiologist",
     ["blood pressure", "cholesterol", "ldl", "hdl", "triglyceride", "lipid", "ecg", "troponin", "potassium", "sodium", "creatinine", "glucose", "hba1c"],
     ["hypertension", "blood pressure", "heart", "cholesterol", "stroke", "diabetes", "cardiac"]),
    ("Bones", "Orthopedic", ["vitamin d", "25-oh", "calcium", "uric acid", "esr", "crp", "phosph"],
     ["arthritis", "osteoporosis", "gout", "fracture"]),
    ("Brain / nerves", "Neurologist", ["b12", "cobalamin", "glucose", "hba1c", "sodium"],
     ["epilepsy", "migraine", "stroke", "dementia", "parkinson", "neuropathy"]),
    ("Stomach", "Gastroenterologist",
     ["alt", "ast", "sgpt", "sgot", "bilirubin", "albumin", "pylori", "amylase", "lipase", "hemoglobin", "haemoglobin", "ferritin", "b12"],
     ["liver", "ulcer", "ibs", "celiac", "coeliac", "colon", "crohn", "colitis", "gastric"]),
    ("Kidneys", "Nephrologist", ["creatinine", "urea", "egfr", "potassium", "sodium", "urine", "albumin", "uric acid", "phosph", "calcium"],
     ["kidney", "renal", "diabetes", "hypertension"]),
    ("Urinary", "Urologist", ["psa", "urine", "creatinine"], ["prostate", "kidney stone", "bladder"]),
    ("Hormones", "Endocrinologist", ["glucose", "hba1c", "tsh", "t3", "t4", "vitamin d", "25-oh", "calcium", "insulin", "cholesterol", "ldl"],
     ["diabetes", "thyroid", "pcos", "obesity", "osteoporosis"]),
    ("Skin", "Dermatologist", ["ige", "vitamin d", "zinc", "ferritin"], ["eczema", "psoriasis", "skin cancer", "melanoma", "allergy"]),
    ("Eyes", "Ophthalmologist", ["glucose", "hba1c"], ["glaucoma", "diabetes", "cataract", "macular"]),
    ("ENT", "ENT Specialist", ["ige", "hemoglobin", "haemoglobin"], ["hearing", "sinus", "allergy"]),
    ("Child", "Pediatrician", ["hemoglobin", "haemoglobin", "vitamin d", "25-oh", "iron", "ferritin"], ["asthma", "allergy", "diabetes", "thalassemia"]),
    ("Women's health", "Gynecologist", ["hemoglobin", "haemoglobin", "ferritin", "tsh", "glucose", "hba1c", "vitamin d", "hcg"],
     ["breast cancer", "ovarian", "pcos", "thyroid", "endometriosis"]),
    ("Dental", "Dentist", ["glucose", "hba1c"], ["diabetes"]),
    ("Other", "Other Specialist", [], []),
]

NUTRIENT_LABELS = {
    "vitamin_d": "Vitamin D", "vitamin_c": "Vitamin C", "vitamin_e": "Vitamin E", "vitamin_b12": "Vitamin B12",
    "vitamin_b6": "Vitamin B6", "folate": "Folate", "vitamin_k": "Vitamin K", "iron": "Iron", "calcium": "Calcium",
    "potassium": "Potassium", "magnesium": "Magnesium", "zinc": "Zinc", "omega_3": "Omega-3", "fiber": "Fiber",
}

FOOD_GROUP_LABELS = {
    "fruits": "Fruits", "vegetables": "Vegetables", "nuts_seeds": "Nuts / seeds",
    "animal": "Meat / fish / eggs / dairy", "grains_legumes": "Grains / legumes / other",
}

_SRC = "USDA FoodData Central; NIH Office of Dietary Supplements fact sheets"
_NUT = "Whole nuts are a choking risk under 5 years: give ground or as smooth butter"

# (food, group, nutrients, diet, allergens, min_age_months, child note)
FOODS = [
    ("Guava", "fruits", ["vitamin_c", "fiber", "folate"], "vegetarian", [], 6, None),
    ("Orange", "fruits", ["vitamin_c", "folate", "potassium", "calcium"], "vegetarian", ["citrus"], 6, None),
    ("Kiwi", "fruits", ["vitamin_c", "vitamin_k", "fiber"], "vegetarian", [], 6, None),
    ("Strawberries", "fruits", ["vitamin_c", "fiber"], "vegetarian", [], 6, None),
    ("Banana", "fruits", ["potassium", "vitamin_b6", "magnesium", "fiber"], "vegetarian", [], 6, None),
    ("Papaya", "fruits", ["vitamin_c", "folate"], "vegetarian", [], 6, None),
    ("Mango", "fruits", ["vitamin_c", "vitamin_e"], "vegetarian", [], 6, None),
    ("Avocado", "fruits", ["vitamin_e", "potassium", "fiber", "folate"], "vegetarian", [], 6, None),
    ("Dried apricots", "fruits", ["iron", "potassium", "fiber"], "vegetarian", [], 12, "Soak and chop finely for young children"),
    ("Dates", "fruits", ["iron", "potassium", "fiber", "magnesium"], "vegetarian", [], 12, "Pit and chop finely for young children"),
    ("Figs", "fruits", ["calcium", "fiber", "potassium"], "vegetarian", [], 12, None),
    ("Apple", "fruits", ["fiber", "vitamin_c"], "vegetarian", [], 6, "Grate or cook for infants"),
    ("Grapes", "fruits", ["vitamin_k"], "vegetarian", [], 12, "Cut grapes into quarters for children under 5"),
    ("Grapefruit", "fruits", ["vitamin_c"], "vegetarian", ["citrus"], 12, None),
    ("Spinach (palak)", "vegetables", ["iron", "folate", "vitamin_k", "magnesium", "calcium", "potassium", "vitamin_e"], "vegetarian", [], 6, None),
    ("Mustard greens (sarson)", "vegetables", ["vitamin_k", "calcium", "folate", "vitamin_c"], "vegetarian", [], 9, None),
    ("Broccoli", "vegetables", ["vitamin_c", "vitamin_k", "folate", "fiber"], "vegetarian", [], 6, None),
    ("Cabbage", "vegetables", ["vitamin_k", "vitamin_c", "fiber"], "vegetarian", [], 6, None),
    ("Bell peppers (shimla mirch)", "vegetables", ["vitamin_c"], "vegetarian", [], 9, None),
    ("Tomatoes", "vegetables", ["vitamin_c", "potassium"], "vegetarian", [], 6, None),
    ("Okra (bhindi)", "vegetables", ["folate", "calcium", "fiber", "vitamin_k"], "vegetarian", [], 9, None),
    ("Potatoes", "vegetables", ["potassium", "vitamin_b6", "vitamin_c"], "vegetarian", [], 6, None),
    ("Mushrooms (UV-exposed)", "vegetables", ["vitamin_d", "zinc"], "vegetarian", [], 12, None),
    ("Carrots", "vegetables", ["fiber"], "vegetarian", [], 6, "Cook soft for young children"),
    ("Almonds", "nuts_seeds", ["vitamin_e", "magnesium", "calcium", "fiber"], "vegetarian", ["tree nuts"], 6, _NUT),
    ("Walnuts", "nuts_seeds", ["omega_3", "magnesium"], "vegetarian", ["tree nuts"], 6, _NUT),
    ("Cashews", "nuts_seeds", ["magnesium", "zinc", "vitamin_k"], "vegetarian", ["tree nuts"], 6, _NUT),
    ("Pistachios", "nuts_seeds", ["vitamin_b6", "potassium"], "vegetarian", ["tree nuts"], 6, _NUT),
    ("Peanuts", "nuts_seeds", ["folate", "vitamin_e", "magnesium"], "vegetarian", ["peanut"], 6, _NUT),
    ("Pumpkin seeds", "nuts_seeds", ["magnesium", "zinc", "iron"], "vegetarian", ["seeds"], 12, "Grind for young children"),
    ("Sunflower seeds", "nuts_seeds", ["vitamin_e", "folate", "magnesium"], "vegetarian", ["seeds"], 12, "Grind for young children"),
    ("Sesame seeds (til)", "nuts_seeds", ["calcium", "magnesium", "zinc"], "vegetarian", ["sesame"], 12, None),
    ("Flaxseed (alsi)", "nuts_seeds", ["omega_3", "fiber"], "vegetarian", ["seeds"], 12, "Use ground"),
    ("Chia seeds", "nuts_seeds", ["omega_3", "fiber", "calcium"], "vegetarian", ["seeds"], 12, "Soak before serving"),
    ("Eggs", "animal", ["vitamin_b12", "vitamin_d", "zinc", "folate"], "eggetarian", ["egg"], 6, "Cook fully for children"),
    ("Milk (fortified)", "animal", ["calcium", "vitamin_d", "vitamin_b12", "potassium"], "vegetarian", ["milk"], 12, "Cow's milk as a main drink only after 12 months"),
    ("Yogurt (dahi)", "animal", ["calcium", "vitamin_b12", "zinc", "magnesium", "potassium"], "vegetarian", ["milk"], 6, None),
    ("Paneer / cheese", "animal", ["calcium", "vitamin_b12", "zinc"], "vegetarian", ["milk"], 9, None),
    ("Salmon", "animal", ["omega_3", "vitamin_d", "vitamin_b12", "potassium"], "non_vegetarian", ["fish"], 6, "Remove all bones for children"),
    ("Sardines / mackerel", "animal", ["omega_3", "vitamin_d", "vitamin_b12", "calcium"], "non_vegetarian", ["fish"], 9, "Remove bones for children"),
    ("Rohu / local fish", "animal", ["vitamin_b12", "vitamin_d", "omega_3"], "non_vegetarian", ["fish"], 9, "Remove all bones for children"),
    ("Chicken", "animal", ["vitamin_b6", "vitamin_b12", "zinc"], "non_vegetarian", [], 6, "Shred finely for infants"),
    ("Mutton / beef (lean)", "animal", ["iron", "zinc", "vitamin_b12"], "non_vegetarian", [], 6, "Mince finely for infants"),
    ("Liver", "animal", ["vitamin_b12", "iron", "folate", "zinc"], "non_vegetarian", [], 12, "Small amounts only for children"),
    ("Lentils (daal)", "grains_legumes", ["iron", "folate", "fiber", "potassium", "magnesium"], "vegetarian", [], 6, None),
    ("Chickpeas (chana)", "grains_legumes", ["vitamin_b6", "folate", "iron", "zinc", "fiber"], "vegetarian", [], 9, "Mash for young children"),
    ("Kidney beans (rajma)", "grains_legumes", ["iron", "folate", "fiber", "potassium", "magnesium"], "vegetarian", [], 9, "Mash for young children"),
    ("Whole wheat (atta) / roti", "grains_legumes", ["fiber", "magnesium", "zinc"], "vegetarian", ["gluten"], 6, None),
    ("Oats", "grains_legumes", ["fiber", "magnesium", "zinc", "iron"], "vegetarian", ["gluten"], 6, None),
    ("Brown rice", "grains_legumes", ["magnesium", "fiber"], "vegetarian", [], 6, None),
    ("Fortified breakfast cereal", "grains_legumes", ["vitamin_d", "vitamin_b12", "iron", "folate"], "vegetarian", ["gluten"], 12, None),
    ("Calcium-set tofu", "grains_legumes", ["calcium", "iron", "magnesium"], "vegetarian", ["soy"], 9, None),
]
FOODS = [(*f, _SRC) for f in FOODS]

# Brand → generic (sample; extend as master data)
MEDICINE_BRANDS = [
    ("Glucophage", "metformin", "biguanide"), ("Neodipar", "metformin", "biguanide"),
    ("Risek", "omeprazole", "proton-pump inhibitor"), ("Losec", "omeprazole", "proton-pump inhibitor"),
    ("Nexium", "esomeprazole", "proton-pump inhibitor"), ("Nexum", "esomeprazole", "proton-pump inhibitor"),
    ("Lasix", "furosemide", "loop diuretic"), ("Esidrex", "hydrochlorothiazide", "thiazide diuretic"),
    ("Natrilix", "indapamide", "thiazide-like diuretic"), ("Aldactone", "spironolactone", "potassium-sparing diuretic"),
    ("Tritace", "ramipril", "ACE inhibitor"), ("Zestril", "lisinopril", "ACE inhibitor"),
    ("Cozaar", "losartan", "ARB"), ("Eziday", "losartan", "ARB"), ("Diovan", "valsartan", "ARB"),
    ("Norvasc", "amlodipine", "calcium-channel blocker"),
    ("Lipitor", "atorvastatin", "statin"), ("Lipiget", "atorvastatin", "statin"), ("Zocor", "simvastatin", "statin"),
    ("Crestor", "rosuvastatin", "statin"),
    ("Coumadin", "warfarin", "anticoagulant"),
    ("Euthyrox", "levothyroxine", "thyroid hormone"), ("Synthroid", "levothyroxine", "thyroid hormone"),
    ("Thyroxine", "levothyroxine", "thyroid hormone"),
    ("Deltacortril", "prednisolone", "corticosteroid"),
    ("Ciproxin", "ciprofloxacin", "fluoroquinolone antibiotic"), ("Vibramycin", "doxycycline", "tetracycline antibiotic"),
    ("Panadol", "paracetamol", "analgesic"), ("Calpol", "paracetamol", "analgesic"),
    # combinations and other common Pakistani brands (sample; extend and review as master data)
    ("Jentin Met", "sitagliptin + metformin", "DPP-4 inhibitor + biguanide"),
    ("Jentin", "sitagliptin", "DPP-4 inhibitor"),
    ("Janumet", "sitagliptin + metformin", "DPP-4 inhibitor + biguanide"),
    ("Januvia", "sitagliptin", "DPP-4 inhibitor"),
    ("Galvus Met", "vildagliptin + metformin", "DPP-4 inhibitor + biguanide"),
    ("Galvus", "vildagliptin", "DPP-4 inhibitor"),
    ("Amaryl", "glimepiride", "sulfonylurea"),
    ("Wilgesic", "orphenadrine + paracetamol", "muscle relaxant + analgesic"),
    ("Medigesic", "orphenadrine + paracetamol", "muscle relaxant + analgesic"),
    ("Erogesic", "orphenadrine + paracetamol", "muscle relaxant + analgesic"),
    ("Brufen", "ibuprofen", "NSAID"), ("Ponstan", "mefenamic acid", "NSAID"),
    ("Disprin", "aspirin", "antiplatelet / analgesic"),
    ("Augmentin", "amoxicillin + clavulanic acid", "penicillin antibiotic"),
    ("Flagyl", "metronidazole", "antibiotic"),
    ("Concor", "bisoprolol", "beta blocker"),
    ("Motilium", "domperidone", "antiemetic"),
]

_ACE_ARB_KSPARING = ["ramipril", "lisinopril", "enalapril", "captopril", "perindopril", "losartan", "valsartan",
                     "telmisartan", "irbesartan", "olmesartan", "candesartan", "spironolactone", "eplerenone",
                     "amiloride", "triamterene"]

INTERACTIONS = [
    dict(match_terms=["metformin"], label="Metformin", kind="depletes", nutrients=["vitamin_b12"],
         effect="Long-term use may lower vitamin B12 levels.",
         guidance="Include vitamin B12 sources regularly; vegetarians can use dairy, eggs and fortified foods.",
         visit_question="I take metformin. Should my vitamin B12 level be checked?",
         source_citation="Metformin prescribing information (US FDA label, B12 warning); NIH ODS Vitamin B12 Fact Sheet"),
    dict(match_terms=["omeprazole", "esomeprazole", "pantoprazole", "lansoprazole", "rabeprazole"],
         label="Proton-pump inhibitors", kind="depletes", nutrients=["vitamin_b12", "magnesium"],
         effect="Long-term use may lower vitamin B12 and magnesium.",
         guidance="Include B12 sources (fish, eggs, dairy) and magnesium sources (nuts, seeds, leafy greens, whole grains). Do not stop the medicine without your doctor.",
         visit_question="I have been on an acid-reducing medicine for a long time. Should B12 or magnesium be checked?",
         source_citation="PPI prescribing information (US FDA hypomagnesemia safety communication 2011); NIH ODS Vitamin B12 and Magnesium Fact Sheets"),
    dict(match_terms=["hydrochlorothiazide", "chlorthalidone", "indapamide", "furosemide", "torsemide", "bumetanide"],
         label="Thiazide / loop diuretics", kind="depletes", nutrients=["potassium", "magnesium"],
         effect="May lower potassium and magnesium.",
         guidance="Potassium- and magnesium-rich foods such as bananas, oranges, potatoes, spinach, lentils and nuts may help, only if your doctor agrees.",
         blocked_by_conditions=["kidney", "renal"], blocked_by_medicines=_ACE_ARB_KSPARING, clinician_review=True,
         visit_question="I take a water pill (diuretic). Should my potassium be checked, and should I eat more potassium-rich foods?",
         source_citation="Diuretic prescribing information (hypokalemia warnings); NIH ODS Potassium and Magnesium Fact Sheets"),
    dict(match_terms=_ACE_ARB_KSPARING, label="ACE inhibitors / ARBs / potassium-sparing diuretics", kind="raises",
         nutrients=["potassium"], effect="May raise blood potassium.",
         guidance="Do not increase high-potassium foods or use potassium salt substitutes unless your doctor advises it.",
         foods_avoid=["Salt substitutes containing potassium chloride"],
         visit_question="My blood-pressure medicine can raise potassium. Do I need to limit high-potassium foods or check my potassium?",
         source_citation="ACE inhibitor / ARB / spironolactone prescribing information (hyperkalemia warnings); NIH ODS Potassium Fact Sheet"),
    dict(match_terms=["warfarin", "acenocoumarol"], label="Warfarin", kind="keep_steady", nutrients=["vitamin_k"],
         effect="Vitamin K changes how warfarin works.",
         guidance="Keep leafy-green and other vitamin K food intake steady from week to week. Avoid sudden large changes; you do not need to avoid them completely.",
         visit_question="Is my current amount of leafy greens fine with warfarin?",
         source_citation="Warfarin medication guide (US FDA); NIH ODS Vitamin K Fact Sheet"),
    dict(match_terms=["levothyroxine"], label="Levothyroxine", kind="timing", nutrients=["calcium", "iron"],
         effect="Calcium- and iron-rich foods and supplements, soy, high-fibre meals and coffee can reduce absorption.",
         guidance="Follow the timing on your prescription (usually on an empty stomach, apart from milk, calcium or iron).",
         foods_avoid=["Milk, calcium or iron supplements, soy or coffee at the same time as the tablet"],
         source_citation="Levothyroxine prescribing information (US FDA label, drug-food interactions)"),
    dict(match_terms=["ciprofloxacin", "levofloxacin", "moxifloxacin", "doxycycline", "tetracycline", "minocycline"],
         label="Fluoroquinolone / tetracycline antibiotics", kind="timing", nutrients=["calcium"],
         effect="Milk, yogurt and calcium-rich foods reduce absorption.",
         guidance="Take the antibiotic apart from dairy and calcium as instructed on the prescription.",
         foods_avoid=["Milk, yogurt or calcium-fortified drinks at the same time as the dose"],
         source_citation="Ciprofloxacin and doxycycline prescribing information (US FDA labels)"),
    dict(match_terms=["simvastatin", "atorvastatin", "lovastatin"], label="Certain statins", kind="avoid_food",
         nutrients=[], effect="Grapefruit can raise the blood level of the medicine.",
         guidance="Avoid grapefruit and grapefruit juice. Oranges and other citrus are not affected.",
         foods_avoid=["Grapefruit", "Grapefruit juice"],
         source_citation="US FDA consumer update 'Grapefruit Juice and Some Drugs Don't Mix'; simvastatin/atorvastatin labels"),
    dict(match_terms=["prednisolone", "prednisone", "methylprednisolone", "dexamethasone", "hydrocortisone"],
         label="Corticosteroids (long-term)", kind="depletes", nutrients=["calcium", "vitamin_d"],
         effect="Long-term use affects bone health, so calcium and vitamin D matter.",
         guidance="Include dairy, fortified foods, leafy greens and fatty fish; prefer lower-salt dishes.",
         clinician_review=True,
         visit_question="I am on a steroid for a long time. Do I need my bones or vitamin D checked?",
         source_citation="Glucocorticoid prescribing information; American College of Rheumatology GIOP guideline"),
    dict(match_terms=["isoniazid"], label="Isoniazid", kind="depletes", nutrients=["vitamin_b6"],
         effect="May lower vitamin B6.",
         guidance="Include B6 sources such as chickpeas, bananas, potatoes, fish and chicken. Doctors often prescribe B6 alongside; do not add a dose yourself.",
         visit_question="I take isoniazid. Do I need vitamin B6?",
         source_citation="Isoniazid prescribing information; NIH ODS Vitamin B6 Fact Sheet"),
]

# Lab test keyword → nutrient to emphasise when the printed result is LOW (or HIGH for some)
LAB_NUTRIENT_RULES = [
    (["vitamin d", "25-oh", "25 oh", "25(oh)"], "low", ["vitamin_d"], False),
    (["b12", "cobalamin"], "low", ["vitamin_b12"], False),
    (["ferritin", "serum iron"], "low", ["iron", "vitamin_c"], False),
    (["hemoglobin", "haemoglobin", "hb "], "low", ["iron", "folate", "vitamin_b12", "vitamin_c"], True),
    (["folate", "folic"], "low", ["folate"], False),
    (["calcium"], "low", ["calcium", "vitamin_d"], True),
    (["magnesium"], "low", ["magnesium"], True),
    (["potassium"], "low", ["potassium"], True),
    (["zinc"], "low", ["zinc"], False),
    (["ldl", "total cholesterol", "cholesterol"], "high", ["fiber", "omega_3"], False),
    (["triglyceride"], "high", ["omega_3", "fiber"], False),
    (["hba1c", "glucose", "sugar"], "high", ["fiber"], True),
]

# General preventive information (adults per USPSTF; children per national EPI schedule)
PREVENTIVE = [
    dict(key="bp_check", min_age=18, max_age=200, gender=None, text="Blood-pressure check at least once a year (adults 40+), or as your doctor advises.", source="USPSTF: Hypertension in adults, screening (2021)", min_age_screen=40),
    dict(key="diabetes_screen", min_age=35, max_age=70, gender=None, text="Ask whether blood sugar (diabetes) screening is due, especially if overweight or with a family history of diabetes.", source="USPSTF: Prediabetes and type 2 diabetes, screening (2021)"),
    dict(key="lipid_check", min_age=40, max_age=75, gender=None, text="Ask whether a cholesterol (lipid) test is due.", source="USPSTF: Statin use for primary prevention (2022)"),
    dict(key="colorectal", min_age=45, max_age=75, gender=None, text="Ask about colorectal cancer screening.", source="USPSTF: Colorectal cancer, screening (2021)"),
    dict(key="mammogram", min_age=40, max_age=74, gender="female", text="Ask about breast cancer screening (mammogram every 2 years).", source="USPSTF: Breast cancer, screening (2024)"),
    dict(key="cervical", min_age=21, max_age=65, gender="female", text="Ask whether cervical cancer screening is due.", source="USPSTF: Cervical cancer, screening (2018)"),
    dict(key="dental", min_age=1, max_age=200, gender=None, text="Routine dental check-up, typically every 6–12 months.", source="General dental guidance"),
]

# Infant/child immunization milestones (in weeks) — follow the national EPI schedule
EPI_MILESTONES_WEEKS = [(0, "at birth"), (6, "6 weeks"), (10, "10 weeks"), (14, "14 weeks"), (39, "9 months"), (65, "15 months")]
EPI_SOURCE = "National Expanded Programme on Immunization (EPI) schedule — confirm with your pediatrician"

# Phrases the Preventive Care Agent blocks in any patient-facing text
BANNED_PATTERNS = [
    # "you have diabetes" is a diagnosis; "if you have questions" is fine
    r"\byou (have|are suffering from|definitely have)\b(?! (any |some |more )?(questions?|concerns?|doubts?|been prescribed|taken|missed))",
    r"\bdiagnos(is|ed) (is|with)\b",
    # negated forms ("do not stop the medicine") are safe and allowed
    r"(?<!not )(?<!n't )(?<!never )\b(stop|discontinue|quit) (taking )?(your |the )?(medicine|medication|tablet|treatment)",
    r"(?<!not )(?<!n't )(?<!never )\b(increase|decrease|double|halve) (your |the )?dose\b",
    r"\btake \d+\s?(mg|mcg|iu|µg|ug)\b",
    r"\b\d+\s?(mg|mcg|iu|µg|ug) (of|daily|per day)\b",
    r"\b(will|is going to) (cause|lead to|give you)\b",
    r"\bcure[sd]?\b",
    r"\binstead of (your )?(medicine|medication|treatment)\b",
    r"\borganic\b.*\bmore (vitamins|nutrients|nutritious)\b",
    r"\bcold weather (will|causes?)\b",
]
