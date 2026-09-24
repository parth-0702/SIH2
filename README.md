# RETINAAI — SIH26038

A frontend-only cinematic prototype for SIH 2026: Explainable AI for Diabetic Retinopathy Screening.

## Run

```sh
npm install
npm run dev
```

Production validation: `npm run build`. Preview the production output: `npm run preview`.

## Experience

Eight chapters connect a procedural Three.js eye to synthetic retinal screening, illustrative AI output, attention/evidence layers, clinician review, rural centres, a capacity simulation, and the final eye scene. GSAP ScrollTrigger synchronizes chapter transitions. React Three Fiber interpolates the eye pose and camera against scroll position. Tailwind is available alongside the custom editorial stylesheet.

All interactions use local React state. “Upload demo image” intentionally loads the built-in synthetic sample rather than requesting personal files. Scan runs for 2.4 seconds; Analyze reveals a fixed demo result. Explainability toggles three locally drawn image layers. Clinical review changes ephemeral UI state. Capacity controls update illustrative arithmetic and charts.

## Asset replacement

`src/components/Hero3DEye.tsx` isolates `EyeModel` from the camera/story rig. Replace its procedural geometry with a licensed local GLTF model in that component. The original iris texture is generated locally. `drawRetina` in `RetinaViewer.tsx` draws deterministic synthetic fundus illustrations. No reference assets are redistributed.

## Safety and accessibility

No backend, database, API calls, real AI, medical diagnosis, or patient data. Results and metrics are clearly marked as simulated. Clinical actions are not saved or transmitted. Reduced motion is respected, ambient motion can be paused, and all primary interactions are keyboard accessible. WebGL failure uses a simplified visual fallback; text and all demo interactions remain available. The font uses Google Fonts when available and falls back to Arial.

## Reference access

The supplied Pinterest page was inspected in-browser; its full playback became login-gated. The X post loaded but embedded videos reported playback unavailable. The supplied screenshot and detailed motion direction informed the original composition. The Sketchfab reference was not importable in this environment; the eye is an original procedural replacement.

## Verification

Verified in the browser at desktop and 390px mobile widths: hero spacing and absence of horizontal overflow; sample loading; simulated scanning and quality values; mock analysis; original/attention/evidence controls; accept, modify, and reassess actions; capacity changes through native slider interaction; mobile navigation; ambient-motion pause/resume. No browser console errors were reported during those checks. Production build includes TypeScript validation. The Three.js engine remains the largest asset; the scene is lazy-loaded and uses capped pixel density, bounded particle count, and no external model downloads.
