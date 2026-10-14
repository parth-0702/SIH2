# Patient application integration plan

The existing Flask/MongoDB service remains the clinical source of truth. A screening case stays in the health worker and doctor workflow until its assigned doctor saves a final grade. The AI grade is retained separately. The patient app reads only cases linked to its authenticated patient ID.

## Assumptions from repository inspection

- Existing case IDs are UUID strings; clinician user IDs are sequential integers. Patient IDs will be separate UUID strings, with an associated `users` document for JWT authentication.
- Existing cases have no verified patient identity. They will not be automatically linked by name or mobile. A new case can be linked through a consented email invitation after review; an existing account needs an explicit verified claim path before linking.
- MongoDB Atlas and SMTP credentials are not present in this workspace. Real delivery and cross-device verification require deployment credentials. A failed or unconfigured provider must stay visible to clinicians.
- The current model may be unavailable or unvalidated. Patient facing screens must say “AI screening grade” and show a clinician result only after review.

## Implementation sequence

1. Add optional email and separate electronic communication consent to intake. Validate and persist both on the server.
2. Save structured, versioned doctor plans and link a finalized case to a stable patient ID. Create a single-use activation token and delivery status only for consented email.
3. Add activation, patient login, recovery, authorized case/image access, and patient observation APIs with audit events and idempotent writes.
4. Add a separate Flutter Android application using the backend API, secure token storage, accessible blue visual system, and explicit unavailable states.
5. Verify Flask contracts, existing web build, Flutter analyzer/tests, and an Android APK build. List any external integration that could not be exercised.

No exercise clearance, glucose target, prescription, or diet plan is inferred from an image or grade. Doctor authored values remain optional. Patient observations are labelled separately from doctor decisions.
