# Netra-Screen · MC-2 demo script

**Five minutes.** Demonstrate the health worker’s offline capture first, then show the evaluation and follow an uncertain screening into the doctor’s queue.

## Before the demo

- Start the web app, API, model service and isolated demo database. From the project root, set `$env:MODEL_PATH = 'services/ml/models/robust_efficientnet_b4_dr.pth'` in PowerShell before `npm start` so the live demo uses the checkpoint in the report. Sign in as a health worker and keep the assigned doctor’s workspace open in a separate browser profile so both sessions stay active. [Local setup and demo accounts](../README.md#quick-start)
- While connected, open **Offline capture → Enable offline capture → Download offline files**. Wait for **Ready for offline capture**. Open DevTools → **Network** in the health-worker tab so you can switch between **Offline** and **No throttling**.
- Have a solid black PNG at least 256 × 256 pixels ready. It reproduces the dark, blurry and incomplete-field warnings used in the browser test. Keep the two retinal fixtures and the evaluation report open. [Clear retinal fixture](audit-assets/non_referable-original.png) · [Uncertain retinal fixture](audit-assets/uncertain-original.png) · [Evaluation report](../services/ml/models/robust_efficientnet_b4_dr.meta.json)

To make the black test image from the project root using the existing ML environment, run this in PowerShell.

```powershell
.\services\ml\.venv\Scripts\python.exe -c "from PIL import Image; Image.new('RGB', (256, 256), 'black').save('tmp/mc2-dark.png')"
```

## 0:00–0:20 · Opening

> “Netra-Screen helps a health worker capture a usable retinal image during a screening visit, even when the connection drops. Once the image uploads, the model proposes a diabetic retinopathy grade and sends the case to an assigned doctor for review. I’ll show the offline capture, the evidence behind the model, and what happens when its confidence is low.”

## 0:20–2:30 · R1, capture quality and offline sync

| Show on screen | Say aloud |
| --- | --- |
| **New screening.** Enter pseudonymous ID `MC2-016`, age `55`, and diabetes duration `8`. Use a synthetic name and mobile number for the required intake fields. Find and confirm a demo village while connected. Select a single eye and record why the other eye is missing. | “This screening is linked to MC2-016. The patient is 55 and has had diabetes for eight years. Those fields travel with the retinal image.” |
| Switch the worker tab to **Offline** and point to **You’re offline**. Select the black PNG. Pause on **Too blurry**, **Too dark**, and **Too little of the retinal field is visible**. | “The checks run on this device as soon as I select the image. The app tells me to refocus, improve the illumination, and centre the retinal field. The worker can act on that feedback during the visit.” |
| Choose **Replace photo**, select the clear retinal fixture and show **Passes on-device focus, lighting and field checks**. Complete the demo confirmations and click **Save for sync**. Point to `MC2-016 · Pending sync`. Reload the tab while it is still offline and show the saved capture again. | “After replacing the first shot, I can save the screening. The image and intake data are stored together in this browser’s IndexedDB queue. The same screening is still pending after a reload.” |
| Switch to **No throttling**. Wait for automatic upload and **1 capture synced**. If needed, use **Sync now** for a retry. Open the uploaded case and show the pseudonymous ID, age and diabetes duration. | “Connectivity is back. The app uploads the saved screening, clears the pending item after the server accepts it, and shows the case with the same ID and intake fields.” |
| Show a slide with the paired 20-image result, once measured. | “Across 20 initial images, **[before] of 20** were ungradable. After a guided retake where needed, **[after] of 20** were still ungradable. That’s **[before minus after]** fewer ungradable images in this trial.” |

**If the trial is pending, say this instead.** “You’ve seen the app prompt for a replacement and accept a clearer image. The paired 20-image result is still pending.”

### How to produce the R1 retake evidence

Use 20 initial photographs from an authorized demo setup with matched retakes of the same eyes or training targets. Score each initial image with one fixed gradability rubric. Use Netra-Screen’s prompts to retake failed images and score the final image with the same rubric. Carry forward first attempts that passed and count any failed attempt without a usable replacement as ungradable after guidance. Keep all 20 cases in both denominators. If a reviewer is available, have them score the images without seeing which attempt came first. Label a staged test as a controlled demo.

Keep one row per image ID with **first image reference**, **first gradability**, **prompt shown**, **replacement image reference** and **final gradability**. Show `Before guidance: ___ / 20 ungradable` and `After guidance: ___ / 20 ungradable`, with one matched example on the slide.

## 2:30–4:45 · R2, evaluation and doctor review

| Show on screen | Say aloud |
| --- | --- |
| Show the saved APTOS 2019 report. Find `test.n`, `test.qwk`, `test.confusionMatrix` and `test.referable`. | “We evaluated EfficientNet-B4 on 701 held-out images from the labelled APTOS 2019 dataset. Quadratic weighted kappa was **0.911**, above the **0.80** requirement. With grades 2 through 4 counted as referable, sensitivity was **93.8%**, or **257 out of 274** referable images. The model missed 17. This was an image-level holdout, and patient-level separation could not be verified.” |
| In the doctor’s **Case Queue**, click **Model reliability** and point to the before and after panels. | “We fitted temperature scaling on the IDRiD training split and checked it on 101 usable held-out IDRiD images. The dashed line is where confidence matches observed accuracy. Expected calibration error fell from **36.52% to 18.47%**. The same **41 of 101** grades were correct in both panels, and some overconfidence remained.” |
| In the worker tab, submit the uncertain fixture as `MC2-017`. Open the result and note the assigned doctor and case ID. In that doctor’s queue, search by case ID, show **Pending**, and open the case’s uncertainty details. | “This image passes the quality gate. The model proposes grade 3. Its raw score is about **78.1%** and its adjusted score is about **55.9%**, below the **60%** review threshold. The system flags the uncertainty and puts the case in the assigned doctor’s queue automatically.” |
| With the case open in the doctor view, show the original and toggle **Show Grad-CAM overlay**. For a two-eye case, switch between eyes to show each eye’s overlay. | “Grad-CAM shows which regions most influenced the proposed grade for this image. The doctor can compare it with the original and record an independent assessment for each eye.” |

The benchmark and confidence chart use different datasets. APTOS establishes the grading threshold for the saved checkpoint. IDRiD measures how closely its reported confidence matches observed accuracy. [APTOS evaluation](../services/ml/models/robust_efficientnet_b4_dr.meta.json) · [IDRiD calibration report](calibration.md) · [Reliability diagram](IDRiD-reliability.png)

## 4:45–5:00 · Close

> “The health worker can correct a poor capture and save the screening offline. The model’s measured APTOS performance clears the MC-2 threshold, and the doctor can see the original image, the uncertainty flag and the Grad-CAM for that case.”

## Evidence to have open for questions

| Check | Evidence |
| --- | --- |
| R1 · Blur, brightness, field of view | Show the three prompts on image selection, then the passing capture message. [On-device checks](../src/capture-quality.ts) |
| R1 · Offline queue and sync | Show the pending item before and after reload, then the uploaded case after reconnect. The browser regression also checks retry behaviour using a simulated API response. [Offline browser check](../tests/offline-capture-browser.cjs) |
| R1 · Attached patient record | Show `MC2-016`, age 55 and diabetes duration 8 on intake and on the uploaded record. |
| R1 · Retake improvement | Bring the completed 20-row paired log and both counts. The repository has the single-capture regression, and the 20-image measure remains pending. |
| R2 · Public-set metric | APTOS 2019 labelled holdout, 701 images. QWK 0.911 and grade-based referable sensitivity 93.8%. [Checkpoint evaluation](../services/ml/models/robust_efficientnet_b4_dr.meta.json) |
| R2 · Temperature scaling | On 101 usable held-out IDRiD images, expected calibration error was 36.52% before and 18.47% after. [Reliability diagram](IDRiD-reliability.png) |
| R2 · Automatic doctor review | Show the uncertain case ID in the assigned doctor’s queue and the flag in its detail view. [Review flag and submission logic](../services/backend/app.py) |
| R2 · Grad-CAM for each graded image | Show the original and overlay for the submitted eye. For a two-eye demo, show the other eye’s overlay as well. [Result view](../src/components/CaseResultCard.tsx) |
