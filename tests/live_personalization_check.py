"""Opt-in LIVE Gemini smoke test with synthetic patients only; no database access.

Run from repository root: python -B tests/live_personalization_check.py
Calls the configured provider and may consume provider quota. Unit tests use mocks instead.
"""
import concurrent.futures
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services' / 'backend'))
from dotenv import dotenv_values

for path in (ROOT / 'services/backend/.env', ROOT / '.env'):
    for key, value in dotenv_values(path).items():
        if key in ('GEMINI_API_KEY', 'GEMINI_CARE_MODEL') and value:
            os.environ.setdefault(key, value)
os.environ['RAG_ENABLED'] = 'false'

from care_rag import generate_care_plan_options

ASSESSED = {'baseline_activity': 'sedentary', 'mobility': 'independent',
    'fall_risk': 'assessed_low', 'foot_status': 'assessed_no_ulcer',
    'cardiovascular_status': 'assessed_stable', 'renal_status': 'assessed_stable',
    'blood_pressure_status': 'assessed_controlled', 'hypoglycemia_risk': 'assessed_low',
    'retinal_status': 'assessed_stable'}
BASE = {'patient_age': 35, 'ai_grade': 1, 'doctor_grade': 1,
    'exercise_context': ASSESSED, 'care_context': {'dietary_pattern': 'vegetarian',
        'current_medications': ['metformin'], 'clinician_confirmed_diagnosis': 'Type 2 diabetes',
        'recent_vitals': {'hba1c_percent': 7.1, 'bp_systolic': 120, 'bp_diastolic': 80}}}
PROFILES = {
    'adult': BASE,
    'older': {**BASE, 'patient_age': 75},
    'advanced_retina': {**BASE, 'ai_grade': 4, 'doctor_grade': 4},
    'kidney_review': {**BASE, 'exercise_context': {**ASSESSED, 'renal_status': 'specialist_review_needed'}},
    'fall_risk': {**BASE, 'exercise_context': {**ASSESSED, 'fall_risk': 'high'}},
    'vegan': {**BASE, 'care_context': {**BASE['care_context'], 'dietary_pattern': 'vegan'}},
    'medicine_risk': {**BASE, 'exercise_context': {**ASSESSED, 'hypoglycemia_risk': 'medication_related'},
        'care_context': {**BASE['care_context'], 'current_medications': ['insulin']}},
    'missing_details': {'patient_age': 55, 'ai_grade': 2},
}


def check(item):
    name, case = item
    try:
        draft = generate_care_plan_options(case, [])
        return name, draft, None
    except Exception as exc:
        # Never print credentials or provider error bodies.
        return name, None, str(exc.__cause__) if isinstance(exc.__cause__, ValueError) else type(exc.__cause__ or exc).__name__


if __name__ == '__main__':
    if not os.environ.get('GEMINI_API_KEY'):
        raise SystemExit('GEMINI_API_KEY is required for this live test.')
    names = sys.argv[1:] or list(PROFILES)
    with patch('care_rag.query_index', side_effect=RuntimeError('live test uses reviewed lexical evidence')):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(check, [(name, PROFILES[name]) for name in names]))
    successful = []
    for name, draft, error in results:
        if error:
            print(json.dumps({'profile': name, 'passed': False, 'reason': error}))
        else:
            plan = draft['options'][0]['plan']
            successful.append(plan)
            print(json.dumps({'profile': name, 'passed': True, 'mode': draft['generation_mode'],
                'option_count': len(draft['options']), 'diet': plan['nutrition_guidance'],
                'exercise': plan['activity_restrictions']}, ensure_ascii=True))
    distinct = len({p['nutrition_guidance'] for p in successful})
    print(json.dumps({'profiles': len(results), 'successful': len(successful), 'distinct_first_option_diets': distinct}))
    if len(successful) != len(results) or distinct != len(successful):
        raise SystemExit(1)
