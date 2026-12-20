"""Synthetic provider responses for contract tests, NEVER a production fallback."""
from copy import deepcopy


def provider_fixture(payload):
    context = payload['clinical_context']
    age = context.get('patient_age')
    age_reason = ('Older adult: discuss practical meal preparation and support without assuming frailty.'
                  if isinstance(age, (int, float)) and age >= 65 else
                  'Adult context: adapt food choices to the recorded daily routine.' if isinstance(age, (int, float)) and age >= 18 else
                  'Age-specific clinical assessment is needed before a detailed meal plan.')
    grade = payload['safety_audit']['effective_grade']
    retina = ('More advanced retinal findings require eye-specialist assessment before activity.'
              if grade is not None and grade >= 3 else
              'Review the recorded eye findings; screening alone does not clear activity.')
    assessment = context.get('exercise_context', {})
    renal = ('Kidney assessment needs review; defer individualized meal portions to the treating team.'
             if assessment.get('renal_status') == 'specialist_review_needed' else
             'Use the cited plate examples as discussion ideas, with portions reviewed by the doctor.')
    preference = context.get('dietary_pattern', 'unknown')
    diet = {'vegan': 'Discuss exclusively plant-based options matching the recorded preference.',
            'vegetarian': 'Discuss vegetarian food choices matching the recorded preference.',
            'mixed': 'Discuss familiar food choices from the recorded mixed diet.'}.get(preference,
            'Food preferences and allergies need checking before selecting a menu.')
    activity = ('Do not start an exercise program: complete the missing or flagged assessments first.'
                if payload['exercise_candidates']['hold_reasons'] or payload['exercise_candidates']['missing_information'] else
                'Discuss the eligible supported movement options with the doctor; separate approval is required.')
    result = []
    for scaffold in payload['eligible_options']:
        option = deepcopy(scaffold)
        option['plan'].update({
            'nutrition_guidance': 'For doctor review. ' + age_reason + ' ' + renal + ' ' + diet,
            'activity_restrictions': retina + ' ' + activity,
            'glucose_instructions': 'Review the recorded medicines and available readings with the doctor; do not infer a monitoring schedule or change any medicine.',
            'precautions': retina + ' Missing health assessments must be completed before a personalized activity plan is approved.',
        })
        if len(payload['eligible_options']) == 1:
            caution = context.get('food_allergies') or assessment.get('renal_status') == 'specialist_review_needed'
            option['plan']['nutrition_guidance'] = (
                "Check first: Review food restrictions with your doctor.\nUntil then: Keep your current restrictions."
                if caution else "Choose: Discuss leafy vegetables with your usual meal.\nLimit: Drinks with added sugar.")
        option['field_citations'] = {k: option['citation_ids'] for k in
            ('nutrition_guidance', 'activity_restrictions', 'glucose_instructions', 'precautions')}
        option['personalization'] = {key: 'Synthetic contract explanation: review the recorded ' + key.replace('_', ' ') + ' before approving this plan.' for key in context}
        result.append(option)
    return {'options': result}
