# Phase 2 demo rehearsal · 19 December 2026

**Both local cases passed.** Of the [24 organizer checks](PHASE2_REQUIREMENTS.md), 21 have supporting local or recorded evidence and three remain partial. The checks have different weights. The older [implementation notes](PHASE2_IMPLEMENTATION_AND_PROOF.md) describe a live viewfinder and earlier test counts.

## Before you start the clock

1. Start local MongoDB, then run `.\Team-Demo.cmd`. Use the **Netra-Screen web URL** printed in the terminal. The first setup installs dependencies and the first page load can be slow. Wait for the model to finish startup. Keep this window running.
2. Use separate browser profiles for **priya.hw**, **arjun.doc** and **demo.admin**. Tabs in one profile share sign-in state. Only use synthetic details and approved image fixtures. Keep passwords, invitations and QR links out of the recording.
3. At 360 px in Chrome, sign in as the worker. While connected, choose **Enable offline capture → Download offline files**. Wait for **Ready for offline capture**. Keep this same browser, hostname and port until the queue is empty.
4. Prepare a black 256 × 256 PNG for the rejection, the [uncertain image for the right slot](audit-assets/uncertain-original.png), the [clear image for the left slot](audit-assets/non_referable-original.png), the [retake plot](r1_retake_comparison.png), and the [reliability chart](IDRiD-reliability.png). The [MC-2 instructions](MC2_PRESENTATION_SCRIPT.md#before-the-demo) include the black image command. These sample images demonstrate the software and do not constitute a clinical pair.
5. Open the doctor queue before submitting. Use Hyderabad as the demo place. Select the matching location while connected to avoid ambiguous search results on reconnect. Use the **assigned doctor** shown in My Cases if the queue has routed the case elsewhere.

## Three-minute sequence

| Time | Action | Evidence to point out |
| --- | --- | --- |
| 0–25 s | Replay **Quick onboarding guide**, switch to Telugu and Hindi, then return to English. | R5.1–5.4. Five steps, replay, 360 px layout, translated prompts and **Listen**. |
| 25–55 s | **New Screening → Generate ID**. Enter a synthetic name, phone, age 55 and duration 8. Switch the worker offline. Try black, listen, then replace it. Confirm consent, **Save for sync**, reload, reconnect. | R1.1–1.4. Show blur, light and field feedback after selection, **Pending sync**, then **1 capture synced**. Show 16/20 rejected before and 0/20 after in the controlled test. |
| 55–85 s | Open **My Cases**. Match the ID in the assigned doctor's queue, open **Model reliability**, then check each eye and the Grad-CAM overlay. | R2.1–2.4, R3.1. Explain the uncertainty flag. The overlay shows which regions influenced the model. The doctor reviews the result. |
| 85–125 s | **Review Case**. Choose a grade for each eye, change one model grade for the synthetic example, enter a clinical note, choose **Refer Patient** and add a referral note. Leave the follow-up date blank. **Save & Refer**. | R3.2–3.4. Show the retained model grade, saved decision, nearest listed hospital, **Download referral slip**, follow-up and reminder dates. |
| 125–150 s | Sign in as administrator or press **Refresh**. Match the case UUID to the referral PDF filename prefix and show **grade override** and the referral event. | R4.1–4.4. Only event metadata appears. Show the [role, rate-limit and storage assertions](../tests/mongo_integration_test.py) alongside the test results. Use the isolated suite for the 403 and 429 checks. |
| 150–180 s | Show the launcher, accessibility results, coverage and CPU measurements. | NFR.1–4. Quote startup separately from prediction. Identify the 2 GB evidence as an emulator run. |

If the queue shows **Needs attention**, open **Review capture**, confirm the matching village, correct any flagged eye, and resubmit. **Sync now** retries transient errors. Leave the worker signed in until sync completes.

## What happened in the two live rehearsals

Chrome used a disposable MongoDB database, GridFS and the bundled CPU model. The launcher installed dependencies from local caches, created 17 accounts and started all three services on free ports while the defaults were busy. Each health endpoint returned 200. Use the URL printed for your run. Opening the login page cold and preparing offline files took much longer than a normal page refresh.

**Case 1 · offline referral.** The two photos passed on-device checks. At 360 px the worker saved offline and reloaded. On reconnect the app resolved Hyderabad from the local directory and submitted the case once. The right eye was flagged as uncertain. The assigned doctor's row was visible within 13.1 seconds of reconnecting. The doctor opened Grad-CAM, changed the overall grade from 3 to 2 using the example grades 2 and 0, and saved a referral to Sarojini Devi Eye Hospital. Both the slip and report downloaded as PDFs. The saved plan showed a 90-day interval and reminders for 12 and 18 March 2027. The admin saw the same case's override without its patient name or note. No browser errors were reported.

**Case 2 · online confirmation and transfer.** For a separate demo, use the clear image for the right eye, explain the missing left eye, set duration to 0 and verify the place online. After submission, open **Forward case → Dr. Sunita Patel → Confirm forward**. Sign in as **sunita.doc** and select **Transfer to doctor → Dr. Arjun Rao**, choose a reason and send. In **arjun.doc**, show the incoming summary without images, then **Accept**. Open the case and confirm grade 0 with **Save Review**. This run showed **0 yrs**, returned a reviewed case and applied a 365-day interval. The transfer and the confirmation both passed.

The dates and grade choices above are synthetic demonstration settings. The queue timing covers the local computer. The three-minute sequence is a suggested recording plan.

## Evidence from this run

| Check | Result and scope |
| --- | --- |
| R1 | The real browser test covered failed photo checks, single-eye reason, swapped and duplicate photos, encrypted queue migration, offline reload, retry after a simulated 503 and reuse of the submission ID. The [controlled benchmark](R1_RETAKE_EVALUATION.md) reproduced 16 → 0 rejections using four originals across 20 pairs. |
| R2 | Real CPU inference passed the checkpoint, invalid input, grade and Grad-CAM checks. The browser showed the uncertainty queue, chart and overlay at 360, 1167 and 1440 px using saved predictions. [Recorded evaluation](MC2_EVALUATION_REPORT.md) reports APTOS QWK 0.9109 and 94.53% referable sensitivity on 701 images. Separate IDRiD results on 101 images show ECE 36.52% → 18.47% and 40.59% exact-grade agreement. Neither cohort was rescored in this run. |
| R3 | A separate timed worker API upload to automatic doctor queue visibility took 15.34 s. Integration tests covered review, override, referral, authenticated PDF, closed sites, five grade intervals, forwarding and transfer decisions. The integration test independently exercises a 14-day test template. |
| R4 | Tests covered wrong roles, throttling, malformed requests, separate encrypted identity records, anonymous image filenames and pending report restrictions. The authenticated report browser test used a simulated API. All 17 local role selections filled credentials. The rebuilt JavaScript passed the password scan. |
| R5 | Capture at 360 px scored 100/100 in Lighthouse with zero axe findings. English, Telugu and Hindi playback advanced for warnings and results. Chrome decoded 27 non-silent clips. Pronunciation still needs human review. |
| NFR | The build and 57 web tests passed. All 259 Python tests passed, including six live integrations, zero skips and 74.26% branch-aware backend coverage. Flutter analysis was clean and all 52 local tests passed, including one local, untracked screenshot test. Model startup took 2.249 s. The first request took 0.528 s. Twelve warmed requests had a 0.590 s median and 0.707 s maximum. |

Additional checks covered the doctor photo walkthrough with synthetic audio, publishing and replay, cited care-plan drafts with a simulated provider, exercise selection, approval and revision history, patient activation, claim, reset, invalid links, invitation layout and protected reports. The [verification commands](QUALITY_GATES.md) describe the separate browser and integration suites.

## Additional evidence

The local walkthrough in `output/Netra-Screen-Phase2-Demo.mp4` uses actual app screenshots with synthetic narration and captions. It follows one synthetic patient from offline entry to referral and audit. The case appeared in the doctor queue about 10.2 seconds after reconnect. Both PDFs downloaded. The administrator filtered the override, excluded a hospital and restored it. The MP4 is excluded from Git. Its [transcript](../output/Netra-Screen-Phase2-Demo.txt) and [subtitles](../output/Netra-Screen-Phase2-Demo.srt) accompany the export.

The [Android probe](../patient_app/tool/verify_reminders.dart) queued IDs 100 and 101, cleared both and saw test notification 110 posted after about 16 seconds. Android reported 2,531,840 kB of memory despite the 2 GB launch setting. A local SMTP server accepted an invitation over STARTTLS. The test used the delivered link to activate an isolated account and read its own case. No mail left the machine.

### Capture evidence

The [paired quality check](../scripts/evaluate_capture_pairs.py) measured 20 rejected synthetic versions and 2 rejected originals across the first 20 sorted images of the IDRiD training set. It cycles through darkening, blur, reduced field and overexposure. The original [four-source benchmark](R1_RETAKE_EVALUATION.md) remains separate.

Run these commands from the project root using the backend Python environment. For the second command, place 20 genuine paired captures in a private local directory with a CSV headed `before,after`. Each cell contains a relative filename. The script rejects repeated bytes and reports only aggregate counts. Keep the images and manifest outside source control.

```powershell
python scripts/evaluate_capture_pairs.py --controlled "<IDRiD training image folder>"
python scripts/evaluate_capture_pairs.py --manifest "<private folder>/pairs.csv"
```

### Model checks

The [endpoint audit](../services/ml/mc2_audit.py) reran CPU inference and Grad-CAM on 101 eligible IDRiD test images out of 103. It reproduced 41 exact grade matches and writes a confusion matrix in `tmp/mc2/metrics.json`. With a dataset outside the repository, set `IDRID_DATASET_ROOT` to the same grading folder for the browser replay.

The [offline experiment](../services/ml/evaluate_grade_adapter.py) matched the stored calibration input fingerprint and fit logistic regression on 396 training examples. Five-fold validation on training data selected regularization. On the previously evaluated 101-image split the candidate matched 58 grades but predicted grade 1 zero times. The running model correctly graded four of five grade-1 examples. The candidate remains excluded from inference. Independent patient-level evaluation and clinical review are outstanding.

```powershell
python services/ml/mc2_audit.py --dataset-root "<IDRiD grading folder>"
python services/ml/evaluate_grade_adapter.py tmp/eye-logits.jsonl
```

The second command requires the original calibration logits and the training dependencies. Neither command changes the deployed checkpoint.

## Remaining steps

| Check | What remains |
| --- | --- |
| R1.1 | **Take photo** opens the device camera. Feedback runs on the returned or selected image. The current UI has no continuous live preview checks. |
| R1.4 | A field claim needs observed retakes from 20 original captures. The current benchmark models degradation and replacement. |
| NFR.1 | [Earlier Android evidence](verification-snapshot.json) covers an emulator configured for 2 GB. A physical 2 GB handset remains unverified. |
| R3.4 and patient handoff | The emulator queued, cancelled and posted reminders. A physical phone and a real test inbox are still needed. The local launcher disables outbound notifications. |
| Submission | No local `phase2-final` tag was present. Review the narrated walkthrough against event rules and confirm team history and image permissions. No release, upload or remote change was made. |

The [seed script](../services/backend/seed_templates.py) keeps defaults as drafts. Only the isolated team demo opts into example intervals. Ask a clinician to review settings before real use. Verify the directory locally and confirm hospital availability directly. The hosted login page, API health and readiness returned HTTP 200 on retry. Hosted workflows, external geocoding, live providers and inbox delivery still require a controlled staging run.
