export type Family = {
  id: number; name: string; cuisine: string; weekly_budget: string | null; menu_day: string;
  location_name: string | null; latitude: number | null; longitude: number | null;
  notification_email: string | null; is_synthetic: boolean;
};

export type Allergy = { id?: number; allergen: string; category: string; severity: string; reaction: string | null };
export type Condition = { id: number; name: string; source: string; verified: boolean };

export type Member = {
  id: number; full_name: string; date_of_birth: string | null; gender: string | null; relationship_label: string;
  blood_group: string | null; height_cm: number | null; weight_kg: number | null; measured_on: string | null;
  emergency_contact: string | null; lives_in_household: boolean; guardian_consent: boolean; is_synthetic: boolean;
  age: number | null; age_group: string; allergies: Allergy[]; conditions: Condition[]; diet_type: string;
  restrictions: string[]; organic_preference: boolean; person_key: string;
};

export type Medication = {
  id: number; name_as_written: string; generic_name: string | null; strength: string | null;
  dosage_instructions: string | null; instructions_english: string | null; duration: string | null;
  start_date: string | null; end_date: string | null; active: boolean;
  prescribed_by: string | null; reminder_times: string[]; user_notes: string | null; source: string; verified: boolean;
  document_id: number | null;
};

export type LabResult = {
  id: number; test_name: string; value_text: string; unit: string | null; ref_text: string | null; flag: string;
  taken_on: string | null; source: string; verified: boolean; document_id: number | null;
};

export type FamilyHistoryItem = {
  person_key: string; person_name: string; relationship: string; degree: number; degree_label: string;
  condition: string; onset_age: number | null; source: string; condition_id: number;
};

export type FoodsByGroup = Record<string, { food: string; nutrients: string[]; note: string | null }[]>;

export type Recommendation = {
  id: number; member_id: number; trigger: string; trigger_ref: string | null; title: string;
  content: {
    summary?: string; meal_ideas?: string[]; reason?: string; foods?: FoodsByGroup; nutrients?: string[];
    guidance?: string; effect?: string; message?: string; foods_avoid?: string[]; source?: string; status?: string;
    label?: string; kind?: string;
  };
  clinician_review: boolean; status: string; created_at: string;
  validation: { passed: boolean; issues: { problem: string }[] } | null;
};

export type MedGuidance = {
  medication_id: number; medicine: string; generic: string | null; status: "guidance" | "needs_doctor" | "no_reference";
  label?: string; kind?: string; nutrients?: string[]; effect?: string; guidance?: string; foods_avoid?: string[];
  clinician_review?: boolean; visit_question?: string; source?: string; foods?: FoodsByGroup; message?: string;
};

export type Visit = {
  id: number; member_id: number; member_name: string; visit_date: string; doctor_name: string | null;
  specialty_id: number | null; specialty: string | null; hospital: string | null; reason: string | null;
  symptoms_since: string | null; diagnosis: string | null; instructions: string | null; follow_up_date: string | null;
  follow_up_done: boolean; notes: string | null; status: string; brief_id: number | null;
};

export type Specialty = { id: number; category: string; name: string };

export type Point = {
  id: number; text: string; origin_rule: string; priority: number; source_ref: string | null; sort_order: number;
  removed: boolean; user_added: boolean; discussed: boolean | null; doctor_answer: string | null;
};

export type Doc = {
  id: number; member_id: number; visit_id: number | null; doc_type: string; filename: string; mime_type: string;
  size_bytes: number; status: string; is_synthetic: boolean; uploaded_at: string; file_url?: string;
  extraction: {
    id: number; payload: Extraction; verified_payload: Extraction | null; overall_confidence: number | null;
    model: string | null; status: string;
  } | null;
};

export type Extraction = {
  document_type: string; patient_name: string | null; doctor_name: string | null; specialty: string | null;
  hospital: string | null; document_date: string | null;
  medications: ExtractedMedicine[];
  vitals?: { name: string; value: string; unit: string | null }[];
  notes?: string[];
  patient_name_matches?: boolean;
  lab_results: { test_name: string; value: string; unit: string | null; reference_range: string | null; confidence?: number;
    flag?: string; needs_attention?: string }[];
  diagnoses: { text: string; confidence?: number }[];
  instructions: string | null; follow_up_date: string | null; overall_confidence: number; warnings: string[];
};

export type ExtractedMedicine = {
  name_as_written: string; strength: string | null; dosage_instructions: string | null; duration?: string | null;
  instructions_original?: string | null; instructions_english?: string | null;
  confidence?: number; generic_name: string | null; drug_class?: string | null; generic_confirmed?: boolean;
  other_possible_readings?: string[]; name_readings?: string[]; name_agreement?: string;
  name_check?: "consistent" | "matched_reference" | "uncertain"; suggested_name?: string;
  reference_match?: { brand: string; generic: string; drug_class: string | null; score: number; readings_supporting: number } | null;
  instruction_agreement?: string; instruction_readings_agree?: boolean;
  instruction_readings?: { urdu: string | null; english: string | null; duration: string | null }[];
};

export type Notification = {
  id: number; member_id: number | null; category: string; title: string; body: string; link: string | null;
  status: string; channels: string[]; read: boolean; created_at: string;
  delivery_log: { channel: string; result: string }[];
};
