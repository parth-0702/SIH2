# Care suggestion collection 2026-10-15.1

The doctor workspace retrieves three deterministic draft combinations from `services/backend/care_suggestions.py`. The collection is versioned; each suggestion carries a source title, URL, version date, missing information list and safety status. Draft retrieval is read only. The doctor must select a combination, edit its fields, and explicitly approve it in the review form. The saved plan records the selected option, edits, author ID and approval timestamp. The patient app reads the approved plan only.

Sources reviewed on 2026-10-15:

- [ADA Standards of Care in Diabetes 2026, Section 5](https://diabetesjournals.org/care/article/49/Supplement_1/S89/163932): individualize activity and assess baseline activity, medicines and complications.
- [ADA Diabetes Plate flyer, July 2025](https://diabetes.org/sites/default/files/2025-07/Nutrition_DFH_Diabetes-Plate-Flyer.pdf): general meal-planning education, subject to individual needs.
- [WHO Guidelines on Physical Activity and Sedentary Behaviour, 2020](https://www.who.int/publications-detail-redirect/9789240015128): population-level activity guidance, not individual clearance.

Clinical governance: a clinician and a nutrition professional should review wording and linked source versions before deployment, after an authoritative source update, and at least every three months (next due 2027-01-15). Record the reviewer, date, decision and collection version in the release record. Where diagnosis, medicines, limitations, baseline activity or recent measurements are unavailable, the UI says “insufficient information” and leaves clearance, step target, glucose target and prescription to the doctor. A retinal image or AI grade is never used as evidence for these targets.

Evaluation should measure completion of doctor-approved tasks and clinician-reviewed glucose trends over a defined follow-up period. Claims of benefit would require prospective clinical evaluation, appropriate comparison, adverse-event monitoring and review of confounding factors. This release makes no claim that the app controls diabetes.
