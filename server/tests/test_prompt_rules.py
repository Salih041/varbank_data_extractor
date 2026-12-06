from app.agent.prompts import SUMMARY_PROMPT, SYSTEM_PROMPT


def test_patient_phenotype_line_is_used_without_asking_again():
    assert 'The "Patient phenotype" line lists the patient\'s HPO terms' in SYSTEM_PROMPT
    assert "do not ask for the phenotype again" in SYSTEM_PROMPT
    assert 'no "Patient phenotype" line' in SYSTEM_PROMPT
    assert "HPO terms with their codes" in SUMMARY_PROMPT


def test_varfreq_is_described_as_gnomad():
    line = next(line for line in SYSTEM_PROMPT.splitlines() if line.startswith("- VarFreq"))
    assert "gnomAD" in line and "not in Varbank's own data" in line


def test_all_key_columns_are_explained():
    for column in ["Ih_freq", "Orphanet", "MedPred dbNSFP", "CADD Phred", "VarInfo"]:
        assert column in SYSTEM_PROMPT


def test_clinvar_classification_is_never_inferred_from_an_id():
    assert "Never state a ClinVar classification from an ID or from memory" in SYSTEM_PROMPT


def test_disease_filter_columns_are_explained():
    assert '"HPO disease filter"' in SYSTEM_PROMPT
    for column in ("Disease", "Inheritance", "Disease_match"):
        assert column in SYSTEM_PROMPT
    assert "single disease" in SYSTEM_PROMPT
