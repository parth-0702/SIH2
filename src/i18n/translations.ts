export type Lang = 'en' | 'te' | 'hi';

export const LANG_META: Record<Lang, { bcp47: string; nativeName: string; shortLabel: string; dateLocale: string }> = {
  en: { bcp47: 'en-IN', nativeName: 'English', shortLabel: 'EN', dateLocale: 'en-IN' },
  te: { bcp47: 'te-IN', nativeName: 'తెలుగు', shortLabel: 'తెలుగు', dateLocale: 'te-IN' },
  hi: { bcp47: 'hi-IN', nativeName: 'हिन्दी', shortLabel: 'हिन्दी', dateLocale: 'hi-IN' },
};

export interface Translations {
  // Global / A11y / Chrome
  appTitle: string;
  skipToMain: string;
  languageLabel: string;
  voiceOn: string;
  voiceOff: string;
  voiceListen: string;
  voiceStop: string;
  voiceRepeat: string;
  voiceSpeaking: string;
  voiceLoading: string;
  voiceSourceSarvam: string;
  voiceSourcePack: string;
  voiceSourceBrowser: string;
  voiceSourceMuted: string;
  voiceDemoNote: string;
  offlineBanner: string;
  onlineStatus: string;
  offlineStatus: string;
  replayGuide: string;
  close: string;
  cancel: string;
  retry: string;
  save: string;
  saving: string;
  remove: string;
  edit: string;

  // Sidebar / Navigation
  navAriaLabel: string;
  navCases: string;
  navNew: string;
  navProfile: string;
  navGuide: string;
  signOut: string;
  signingOut: string;
  disclaimerLine1: string;
  disclaimerLine2: string;
  disclaimerLine3: string;
  workspaceAlert: string;
  eyebrow: string;

  // Login
  loginEyebrow: string;
  loginHeading: string;
  loginSub: string;
  loginRole: string;
  loginRoleHW: string;
  loginRoleDoc: string;
  loginDemoAccount: string;
  loginDemoPlaceholder: string;
  loginUsername: string;
  loginPassword: string;
  loginShow: string;
  loginHide: string;
  loginShowPassword: string;
  loginHidePassword: string;
  loginSubmit: string;
  loginSubmitting: string;
  loginLoadingOverlay: string;
  loginFailed: string;
  loginRoleError: string;
  loginBackHome: string;

  // My Cases & Queue
  casesTitle: string;
  casesSubtitle: string;
  newScreeningBtn: string;
  caseSubmittedPrefix: string;
  caseForwardedPrefix: string;
  openingCase: string;
  preparingPdf: string;
  fetchingCases: string;
  casesLoadErrorTitle: string;
  queueOverviewLabel: string;
  metricSubmitted: string;
  metricSubmittedNote: string;
  metricPending: string;
  metricPendingNote: string;
  metricUrgent: string;
  metricUrgentNote: string;
  metricDone: string;
  metricDoneNote: string;
  filterAriaLabel: string;
  searchLabel: string;
  searchPlaceholder: string;
  sortLabel: string;
  sortPriority: string;
  sortNewest: string;
  sortOldest: string;
  priorityLabel: string;
  priorityAll: string;
  priorityUrgentOnly: string;
  priorityRoutineOnly: string;
  statusLabel: string;
  statusAll: string;
  statusPending: string;
  statusReviewed: string;
  statusReferred: string;
  dateFrom: string;
  dateTo: string;
  resetFilters: string;
  clearFilters: string;
  dateRangeError: string;
  casesCount: (visible: number, total: number) => string;
  datesLocalHint: string;
  noMatchingTitle: string;
  queueClearTitle: string;
  noMatchingDesc: string;
  queueClearDesc: string;
  casePrefix: string;
  badgeUrgent: string;
  badgePriorityReview: string;
  badgeForwarded: string;
  badgeForwardedCount: (n: number) => string;
  badgeTransferredFrom: (name: string) => string;
  badgeNotifyOn: string;
  badgeNotifyOff: string;
  badgeSimulated: string;
  bothEyesSuffix: string;
  singleEyeSuffix: (side: string) => string;
  submittedPrefix: string;
  aiAssessmentLabel: string;
  placeholderAssessmentLabel: string;
  uncertainPrediction: (eyes: string) => string;
  predictedGradeChip: (grade: number, label: string) => string;
  noGradeAvailable: string;
  confidenceCalibrated: (pct: string) => string;
  confidenceUncalibrated: (pct: string) => string;
  confidenceDummy: (pct: string) => string;
  assignedTo: (name: string) => string;
  awaitingAssignment: string;
  viewCase: string;

  // Grades
  grades: Record<number, string>;

  // New Screening Form
  newTitle: string;
  newSubtitle: string;
  patientIntakeTag: string;
  step1Title: string;
  step1Hint: string;
  patientName: string;
  patientMobile: string;
  patientEmail: string;
  patientEmailHint: string;
  patientEmailInvalid: string;
  patientEmailConsent: string;
  patientPlace: string;
  patientPlacePlaceholder: string;
  useCurrentLocation: string;
  detectingLocation: string;
  findingLocationName: string;
  patientAge: string;
  diabetesDuration: string;
  findVillageBtn: string;
  findingVillage: string;
  selectMatchingLocation: string;
  osmAttribution: string;
  locationConfirmed: string;
  step2Title: string;
  step2Hint: string;
  consentTitle: string;
  consentText: string;
  consentRequiredTag: string;
  submitBtn: string;
  submittingBtn: string;
  submitNote: string;
  loadingSteps: string[];

  // Validation & Errors
  errGeoUnsupported: string;
  errGeoDenied: string;
  errGeoUnavailable: string;
  errGeoTimeout: string;
  errGeoGeneric: string;
  errGeoLookupShort: string;
  errGeoNoMatch: string;
  errGeoForbidden: string;
  errGeoLookupFail: string;
  errConsentRequired: string;
  errPlaceRequired: string;
  errEmailInvalid: string;
  errEmailConsentRequired: string;
  errSubmitFailed: string;
  errPdfFailed: string;
  errCaseOpenFailed: string;
  errLoadCases: string;

  // Eye Capture
  eyesCapturedLabel: string;
  modeBoth: string;
  modeRight: string;
  modeLeft: string;
  rightEyeLabel: string;
  leftEyeLabel: string;
  rightWord: string;
  leftWord: string;
  missingEyeReason: (missingSide: string) => string;
  photosSelected: (selected: number, total: number) => string;
  chooseEyeAria: (side: string) => string;
  processingPhoto: string;
  replacePhoto: string;
  dropOrSelect: string;
  fileHint: string;
  takePhoto: string;
  takeEyeAria: (side: string) => string;
  enhanceImage: string;
  useEnhancedLabel: string;
  swapEyesBtn: string;
  filenameConflict: (sidesText: string) => string;
  captureConfirmationNote: string;
  errFileFormat: string;
  errDuplicateEye: string;
  errCannotOpenImage: string;
  errEnhanceFailed: string;
  errRetakeSuffix: string;
  errConfirmEyesFirst: string;
  errAddEyePhoto: (side: string) => string;

  // Case Result Card
  caseDetailAria: string;
  voiceAlertTitle: string;
  voiceAlertUrgent: string;
  voiceAlertUncertain: string;
  voiceAlertRoutine: string;
  voiceAlertNormal: string;
  modelScoreLabel: string;
  placeholderScoreLabel: string;
  realModelNotice: (version: string) => string;
  legacyModelNotice: string;
  selectRetinalImageAria: string;
  singleEyeNote: (reason: string) => string;
  overrideNote: (reason: string) => string;
  simulatedNoPhoto: string;
  enhancedForInference: (version: string) => string;
  originalForInference: string;
  immutableOriginal: string;
  preparingAttention: string;
  gradcamLegendAria: string;
  gradcamHighest: string;
  gradcamHigh: string;
  gradcamSupporting: string;
  gradcamLegacyStrong: string;
  gradcamCaptionTitle: string;
  gradcamCaptionTiered: string;
  gradcamCaptionLegacy: string;
  gradcamGuideTitle: string;
  gradcamGuideText: string;
  legacyHeatmapCaption: string;
  predictedGradeKicker: string;
  placeholderGradeKicker: string;
  gradeWord: (grade: string | number) => string;
  modelConfidenceLabel: (calibrated: boolean) => string;
  dummyConfidenceLabel: string;
  lesionAwareActive: (version: string) => string;
  lesionAwareInactive: string;
  doctorDecision: string;
  mobileField: string;
  emailField: string;
  notSet: string;
  addEmail: string;
  yearsShort: (n: number | string) => string;
  assignedDoctor: string;
  forwardedField: string;
  forwardedCountText: (n: number) => string;
  forwardedSingleText: string;
  transferredField: string;
  transferredFromText: (name: string) => string;
  routingField: string;
  distanceField: string;
  distanceValue: (km: string) => string;
  caseHistoryLabel: string;
  historyEvents: Record<string, string>;
  workspaceLoading: string;
  imageLoading: string;
  workspaceError: string;
  qcSummary: string;
  qcBlur: string;
  qcBrightness: string;
  qcCircle: string;
  qcMessage: string;
  clinicalNote: string;
  referralNote: string;
  downloadPdfBtn: string;
  forwardCaseBtn: string;
  ageMeta: (age: number | string) => string;
  uncertainShort: string;
  priorityShort: string;
  doctorShort: string;
  aiShort: string;

  // Score Details
  scoreUncertainHeading: string;
  scoreSummaryTitle: string;
  scoreCalibrated: string;
  scoreUncalibrated: string;
  scoreRawPrefix: string;
  scoreGap: (pts: string) => string;
  scoreEntropy: (val: string) => string;
  scoreDisclaimer: string;
  scoreReasons: Record<string, string>;

  // Forward Case Modal
  forwardTitle: string;
  forwardSubtitle: string;
  forwardAria: string;
  forwardPatient: string;
  forwardAiGrade: string;
  forwardLocationMissing: string;
  forwardLoading: string;
  forwardLoadError: string;
  forwardRecommended: string;
  forwardCurrent: string;
  forwardBusy: string;
  forwardDistanceUnavailable: string;
  forwardDistanceKm: (km: string) => string;
  forwardPendingCount: (n: number) => string;
  forwardReasonLabel: string;
  forwardReasonPlaceholder: string;
  forwardConfirmBtn: string;
  forwardConfirming: string;
  forwardFailed: string;

  // Health Worker Profile
  profileTitle: string;
  profileSubtitle: string;
  profileTag: string;
  profileSaving: string;
  profileLocating: string;
  profileCentreLegend: string;
  profileFullName: string;
  profileClinic: string;
  profileCity: string;
  profileRegion: string;
  profileDesignation: string;
  profileDesignationPlaceholder: string;
  profilePhone: string;
  profileLocationLegend: string;
  profileLocationExplain: string;
  profileLat: string;
  profileLon: string;
  profileUseLocation: string;
  profileFindingLocation: string;
  profileLocationNote: string;
  profileSaved: string;
  profileSaveBtn: string;
  profileSavingBtn: string;
  profileSaveNote: string;
  profileErrSave: string;
  profileErrGeoUnavailable: string;
  profileErrGeoFailed: string;

  // Voice & Accessibility Settings Card (in Profile)
  a11yCardLegend: string;
  a11yCardExplain: string;
  a11yLanguageHeading: string;
  a11yVoiceHeading: string;
  a11yVoiceStatusLabel: string;
  a11yPreviewHeading: string;
  a11yPreviewPhrases: Array<{ id: string; label: string }>;
  a11yOnboardingHeading: string;
  a11yOnboardingDesc: string;

  // Onboarding Modal (5 steps)
  onboardingAria: string;
  referralSlip: string;
  referralDestination: string;
  referralSlipError: string;
  onboardingStepCounter: (current: number, total: number) => string;
  onboardingSkip: string;
  onboardingBack: string;
  onboardingNext: string;
  onboardingFinish: string;
  onboardingSteps: Array<{
    phraseId: string;
    icon: string;
    title: string;
    body: string;
    tip: string;
  }>;
}

export const TRANSLATIONS: Record<Lang, Translations> = {
  en: {
    appTitle: 'Netra-Screen — PHC Screening Workspace',
    skipToMain: 'Skip to main content',
    languageLabel: 'Language',
    voiceOn: 'Voice On',
    voiceOff: 'Muted',
    voiceListen: 'Listen',
    voiceStop: 'Stop',
    voiceRepeat: 'Repeat alert',
    voiceSpeaking: 'Speaking…',
    voiceLoading: 'Loading voice…',
    voiceSourceSarvam: 'Sarvam AI Voice',
    voiceSourcePack: 'Offline Voice Pack',
    voiceSourceBrowser: 'Device Voice',
    voiceSourceMuted: 'Voice muted',
    voiceDemoNote: 'Tap any alert below to test speech in your selected language.',
    offlineBanner: 'You are offline. Voice alerts still work from the offline audio pack when available. Reconnect to submit cases.',
    onlineStatus: 'Online',
    offlineStatus: 'Offline',
    replayGuide: 'Guide',
    close: 'Close',
    cancel: 'Cancel',
    retry: 'Retry',
    save: 'Save',
    saving: 'Saving…',
    remove: 'Remove',
    edit: 'Edit',

    navAriaLabel: 'Health worker navigation',
    navCases: 'My Cases',
    navNew: 'New Screening',
    navProfile: 'My Profile',
    navGuide: 'Quick Guide',
    signOut: 'Sign out',
    signingOut: 'Signing you out…',
    disclaimerLine1: 'Screening support tool.',
    disclaimerLine2: 'Not a diagnosis.',
    disclaimerLine3: 'The doctor makes the final decision.',
    workspaceAlert: 'AI screening support · Model provenance is shown per case. Outputs require doctor review and are not a diagnosis.',
    eyebrow: 'HEALTH WORKER WORKSPACE',

    loginEyebrow: 'YOUR CARE WORKSPACE',
    loginHeading: 'Welcome back.',
    loginSub: 'Choose your role to continue to Netra-Screen.',
    loginRole: 'Role',
    loginRoleHW: 'Health worker',
    loginRoleDoc: 'Doctor',
    loginDemoAccount: 'Quick Demo Account',
    loginDemoPlaceholder: 'Select a demo account…',
    loginUsername: 'Username',
    loginPassword: 'Password',
    loginShow: 'Show',
    loginHide: 'Hide',
    loginShowPassword: 'Show password',
    loginHidePassword: 'Hide password',
    loginSubmit: 'Sign in',
    loginSubmitting: 'Signing in…',
    loginLoadingOverlay: 'Signing you in…',
    loginFailed: 'Check your login details and try again.',
    loginRoleError: 'This account role is not supported. Sign in as a health worker or doctor.',
    loginBackHome: '← Back to information page',

    casesTitle: 'My cases',
    casesSubtitle: 'Every screening, referral and review in one place.',
    newScreeningBtn: 'New screening',
    caseSubmittedPrefix: 'Case submitted.',
    caseForwardedPrefix: 'Case forwarded to',
    openingCase: 'Opening case details…',
    preparingPdf: 'Preparing your PDF report…',
    fetchingCases: 'Fetching your cases…',
    casesLoadErrorTitle: 'Cases could not be loaded',
    queueOverviewLabel: 'Queue overview',
    metricSubmitted: 'Submitted cases',
    metricSubmittedNote: 'All your cases',
    metricPending: 'Awaiting review',
    metricPendingNote: 'With the assigned doctor',
    metricUrgent: 'Urgent attention',
    metricUrgentNote: 'Urgent · pending review',
    metricDone: 'Review completed',
    metricDoneNote: 'Reviewed or referred',
    filterAriaLabel: 'Filter cases',
    searchLabel: 'Search cases',
    searchPlaceholder: 'Patient name, case ID or location',
    sortLabel: 'Sort by',
    sortPriority: 'Urgent first',
    sortNewest: 'Newest first',
    sortOldest: 'Oldest first',
    priorityLabel: 'Priority',
    priorityAll: 'All priorities',
    priorityUrgentOnly: 'Urgent only',
    priorityRoutineOnly: 'Routine only',
    statusLabel: 'Status',
    statusAll: 'All statuses',
    statusPending: 'Pending',
    statusReviewed: 'Reviewed',
    statusReferred: 'Referred',
    dateFrom: 'Submitted from',
    dateTo: 'Submitted to',
    resetFilters: 'Reset filters',
    clearFilters: 'Clear filters',
    dateRangeError: 'The start date must be on or before the end date.',
    casesCount: (v, total) => `${v} of ${total} cases`,
    datesLocalHint: 'Dates shown in your local time',
    noMatchingTitle: 'No matching cases',
    queueClearTitle: 'Your queue is clear',
    noMatchingDesc: 'Try another date range, priority or search term.',
    queueClearDesc: 'Start a new screening to add your first case.',
    casePrefix: 'CASE',
    badgeUrgent: 'Urgent',
    badgePriorityReview: 'Priority review',
    badgeForwarded: 'Forwarded by health worker',
    badgeForwardedCount: n => `Forwarded ${n} times`,
    badgeTransferredFrom: name => `Transferred from ${name}`,
    badgeNotifyOn: 'Notifications on',
    badgeNotifyOff: 'Off',
    badgeSimulated: 'Simulated',
    bothEyesSuffix: 'Both eyes',
    singleEyeSuffix: side => `${side} eye only`,
    submittedPrefix: 'Submitted',
    aiAssessmentLabel: 'AI screening assessment',
    placeholderAssessmentLabel: 'Placeholder assessment',
    uncertainPrediction: eyes => `Uncertain prediction · ${eyes}`,
    predictedGradeChip: (g, label) => `Predicted Grade ${g} · ${label}`,
    noGradeAvailable: 'No grade available',
    confidenceCalibrated: pct => `${pct}% calibrated confidence`,
    confidenceUncalibrated: pct => `${pct}% uncalibrated confidence`,
    confidenceDummy: pct => `${pct}% dummy confidence`,
    assignedTo: name => `Assigned to ${name}`,
    awaitingAssignment: 'Awaiting assignment',
    viewCase: 'View case',

    grades: {
      0: 'No DR',
      1: 'Mild NPDR',
      2: 'Moderate NPDR',
      3: 'Severe NPDR',
      4: 'Proliferative DR',
    },

    newTitle: 'New screening',
    newSubtitle: 'Record the patient’s details and verify each retinal photo.',
    patientIntakeTag: 'Patient intake',
    step1Title: 'Patient details',
    step1Hint: 'Fields marked * are required.',
    patientName: 'Patient Name *',
    patientMobile: 'Mobile Number * (10 digits)',
    patientEmail: 'Patient email (optional)',
    patientEmailHint: 'Patient will receive status updates by email',
    patientEmailInvalid: 'Enter a valid email with no spaces or line breaks.',
    patientEmailConsent: 'Patient agrees to receive updates about this screening by email',
    patientPlace: 'Place / Village *',
    patientPlacePlaceholder: 'e.g. Rajkot, Gondal, Surat, Sanand…',
    useCurrentLocation: 'Use current location',
    detectingLocation: 'Detecting…',
    findingLocationName: 'Finding current location name…',
    patientAge: 'Age *',
    diabetesDuration: 'Diabetes Duration (years) *',
    findVillageBtn: 'Find village location',
    findingVillage: 'Finding place…',
    selectMatchingLocation: 'Select the matching location:',
    osmAttribution: 'Location data © OpenStreetMap & verified regional hubs',
    locationConfirmed: '✓ Patient location confirmed for nearest-doctor assignment.',
    step2Title: 'Retinal images',
    step2Hint: 'Use the patient’s right and left, even when facing them.',
    consentTitle: 'Consent and submission',
    consentText: 'I confirm the patient has given informed consent for this screening and for their data to be reviewed by the assigned doctor.',
    consentRequiredTag: '(Required)',
    submitBtn: 'Submit & Analyse ↗',
    submittingBtn: 'Submitting & analysing…',
    submitNote: 'Image-quality checks run on submit. AI results come from the configured trained-model service and require doctor review.',
    loadingSteps: [
      'Securely uploading retinal images…',
      'Validating file and patient details…',
      'Checking focus, lighting and retinal field…',
      'Preparing the image for the AI model…',
      'Predicting the diabetic retinopathy grade…',
      'Generating the Grad-CAM attention view…',
      'Saving the report and assigning a doctor…',
    ],

    errGeoUnsupported: 'Geolocation is not supported by your browser. Please type the village name.',
    errGeoDenied: 'Location permission was denied. Please allow location access or type village name.',
    errGeoUnavailable: 'GPS location unavailable. Please type village name.',
    errGeoTimeout: 'Location request timed out. Please retry or type village name.',
    errGeoGeneric: 'Could not access device location.',
    errGeoLookupShort: 'Enter a complete place or village name first.',
    errGeoNoMatch: 'No matching place was found. Add district/state details and search again.',
    errGeoForbidden: 'Forbidden: this browser session is not a health worker account. Sign out and sign in again as a health worker.',
    errGeoLookupFail: 'Place lookup failed.',
    errConsentRequired: 'Patient consent is required.',
    errPlaceRequired: 'Find and select the patient village before submitting.',
    errEmailInvalid: 'Enter a valid patient email with no spaces or line breaks.',
    errEmailConsentRequired: 'Tick the email consent checkbox, or clear the patient email field.',
    errSubmitFailed: 'Submission failed.',
    errPdfFailed: 'PDF download failed. Please retry.',
    errCaseOpenFailed: 'Could not open case.',
    errLoadCases: 'Could not load cases.',

    eyesCapturedLabel: 'Eyes captured',
    modeBoth: 'Both eyes',
    modeRight: 'Right eye only',
    modeLeft: 'Left eye only',
    rightEyeLabel: 'Right eye (OD)',
    leftEyeLabel: 'Left eye (OS)',
    rightWord: 'Right',
    leftWord: 'Left',
    missingEyeReason: side => `Why is the ${side} eye missing?`,
    photosSelected: (s, tot) => `${s} of ${tot} photos selected. Check both the eye label and patient before confirming.`,
    chooseEyeAria: side => `Choose ${side} eye photo`,
    processingPhoto: 'Processing…',
    replacePhoto: 'Replace photo',
    dropOrSelect: 'Drop or select photo',
    fileHint: 'JPEG or PNG, up to 15 MB',
    takePhoto: 'Take photo',
    takeEyeAria: side => `Take ${side} eye photo`,
    enhanceImage: 'Enhance image',
    useEnhancedLabel: 'Use enhanced preview below the original. This aid is unvalidated. The original is retained.',
    swapEyesBtn: 'Swap left and right',
    filenameConflict: sidesText => `Filename conflicts with ${sidesText} eye. Swap or replace the photo, or explain how you verified the side.`,
    captureConfirmationNote: 'Submitting or saving confirms you checked the patient and eye labels against the capture record.',
    errFileFormat: 'Choose a JPEG or PNG up to 15 MB.',
    errDuplicateEye: 'This photo is already in the other slot. Select a separate capture.',
    errCannotOpenImage: 'Cannot open this image.',
    errEnhanceFailed: 'Enhancement failed.',
    errRetakeSuffix: 'Retake this photo.',
    errConfirmEyesFirst: 'Confirm the patient and eye labels first.',
    errAddEyePhoto: side => `Add a photo for the ${side} eye.`,

    caseDetailAria: 'Case detail',
    voiceAlertTitle: 'Spoken Triage Alert',
    voiceAlertUrgent: 'Priority review: The screening flagged this case for the doctor.',
    voiceAlertUncertain: 'Priority review: AI confidence is low or uncertain. Sent to doctor.',
    voiceAlertRoutine: 'Routine review: The model flagged possible retinal changes. A doctor will review the scan.',
    voiceAlertNormal: 'Routine review: The scan has been sent to the doctor for assessment.',
    modelScoreLabel: 'Model score',
    placeholderScoreLabel: 'Placeholder score',
    realModelNotice: () => 'AI Screening Aid — Requires doctor review; not a diagnosis.',
    legacyModelNotice: 'LEGACY PLACEHOLDER OUTPUT. These values are not clinical predictions.',
    selectRetinalImageAria: 'Select retinal image',
    singleEyeNote: r => `Single eye only. ${r}`,
    overrideNote: r => `Operator’s label check — ${r}`,
    simulatedNoPhoto: 'SIMULATED routing case. No photo was acquired and no image quality checks were run.',
    enhancedForInference: v => `Enhanced image used for inference · ${v}`,
    originalForInference: 'Original image used for inference',
    immutableOriginal: 'Immutable original · retained for audit',
    preparingAttention: 'Preparing AI attention view…',
    gradcamLegendAria: 'Grad-CAM relative influence legend',
    gradcamHighest: 'Highest',
    gradcamHigh: 'High',
    gradcamSupporting: 'Supporting',
    gradcamLegacyStrong: 'Strongest influence',
    gradcamCaptionTitle: 'Predicted-grade attention',
    gradcamCaptionTiered: 'Colours show relative influence; not disease severity or lesion boundaries.',
    gradcamCaptionLegacy: 'Outline shows strongest influence; not disease severity or lesion boundaries.',
    gradcamGuideTitle: 'Validation guide',
    gradcamGuideText: 'Check that attention stays inside the retina and overlaps clinically plausible visible findings. Compare the prediction with the original image and doctor assessment.',
    legacyHeatmapCaption: 'Legacy illustration · Not disease evidence',
    predictedGradeKicker: 'MODEL-PREDICTED SCREENING GRADE',
    placeholderGradeKicker: 'PLACEHOLDER GRADE',
    gradeWord: g => `Grade ${g}`,
    modelConfidenceLabel: cal => `Model confidence${cal ? ' (adjusted)' : ' (uncalibrated)'}`,
    dummyConfidenceLabel: 'Dummy confidence',
    lesionAwareActive: v => `Lesion-aware grading: active (${v})`,
    lesionAwareInactive: 'Lesion-aware grading: not active; Grad-CAM does not calculate the grade',
    doctorDecision: 'Doctor decision',
    mobileField: 'Mobile',
    emailField: 'Patient email',
    notSet: 'Not set',
    addEmail: 'Add email',
    yearsShort: n => `${n} yrs`,
    assignedDoctor: 'Assigned Doctor',
    forwardedField: 'Forwarded',
    forwardedCountText: n => `Forwarded ${n} times. Latest by health worker`,
    forwardedSingleText: 'Forwarded by health worker',
    transferredField: 'Transferred',
    transferredFromText: name => `Transferred from ${name}`,
    routingField: 'Routing',
    distanceField: 'Assignment distance',
    distanceValue: km => `${km} km from patient coordinates`,
    imageLoading: 'Loading image…',
    workspaceLoading: 'Loading your workspace…',
    workspaceError: 'Unable to load your workspace',
    historyEvents: {
      forwarded: 'Forwarded',
      transfer_requested: 'Transfer requested',
      transfer_accepted: 'Transfer accepted',
      transfer_declined: 'Transfer declined',
      transfer_cancelled: 'Transfer cancelled',
      transfer_expired: 'Transfer expired',
      doctor_assigned: 'Doctor assigned',
      submitted: 'Submitted',
      email_notification: 'Email update',
      email_opt_out: 'Email updates disabled',
      patient_contact_updated: 'Contact updated',
      second_opinion: 'Second opinion',
      specialist_needed: 'Specialist needed',
      overloaded: 'Queue full',
      unavailable: 'Unavailable',
    },
    caseHistoryLabel: 'Case history · forwards, transfers & emails',
    qcSummary: 'Image quality info',
    qcBlur: 'Blur score',
    qcBrightness: 'Brightness',
    qcCircle: 'Circle coverage',
    qcMessage: 'Message',
    clinicalNote: 'Clinical Note',
    referralNote: 'Referral Note',
    downloadPdfBtn: 'Download PDF Report ↓',
    forwardCaseBtn: 'Forward case ↗',
    ageMeta: age => `Age ${age}`,
    uncertainShort: 'Uncertain',
    priorityShort: 'Priority',
    doctorShort: 'Doctor',
    aiShort: 'AI',

    scoreUncertainHeading: 'Uncertain prediction. Review independently.',
    scoreSummaryTitle: 'How certain is the model?',
    scoreCalibrated: 'IDRiD temperature scaling',
    scoreUncalibrated: 'Uncalibrated model',
    scoreRawPrefix: 'raw',
    scoreGap: pts => `Gap between the top grades · ${pts} percentage points`,
    scoreEntropy: val => `Normalized entropy · ${val} / 1`,
    scoreDisclaimer: 'A smaller gap or higher entropy means more ambiguity. A high score can still be wrong. Clinical calibration is unverified.',
    scoreReasons: {
      very_low_score: 'Very low model confidence',
      low_score: 'Low model confidence',
      low_raw_score: 'Low confidence before scaling',
      close_grades: 'Two grades scored similarly',
      diffuse_probabilities: 'Scores spread across several grades',
    },

    forwardTitle: 'Forward case',
    forwardSubtitle: 'Choose another doctor for this pending case',
    forwardAria: 'Forward case to a doctor',
    forwardPatient: 'Patient',
    forwardAiGrade: 'AI grade',
    forwardLocationMissing: 'Patient location missing — distance unavailable. Doctors are listed alphabetically with no recommendation.',
    forwardLoading: 'Loading nearest doctors…',
    forwardLoadError: 'Could not load doctors.',
    forwardRecommended: 'Recommended · Nearest',
    forwardCurrent: 'Currently assigned',
    forwardBusy: 'Busy',
    forwardDistanceUnavailable: 'Distance unavailable',
    forwardDistanceKm: km => `${km} km from patient`,
    forwardPendingCount: n => `${n} pending`,
    forwardReasonLabel: 'Reason (optional)',
    forwardReasonPlaceholder: 'Why are you forwarding this case?',
    forwardConfirmBtn: 'Confirm forward',
    forwardConfirming: 'Forwarding…',
    forwardFailed: 'Forward failed.',

    profileTitle: 'My profile',
    profileSubtitle: 'Your centre details and location ensure screening cases route to the right doctor.',
    profileTag: 'Centre & location',
    profileSaving: 'Saving your profile…',
    profileLocating: 'Finding your current location…',
    profileCentreLegend: 'Centre details',
    profileFullName: 'Full name *',
    profileClinic: 'Primary health centre / clinic *',
    profileCity: 'City *',
    profileRegion: 'State / region *',
    profileDesignation: 'Designation / role',
    profileDesignationPlaceholder: 'e.g. Primary Care, Community Health',
    profilePhone: 'Contact phone',
    profileLocationLegend: 'Centre location for case routing',
    profileLocationExplain: 'New cases submitted from your centre are assigned to doctors based on the distance from these coordinates to nearby hospitals. City and designation describe your centre; they are not separate routing filters.',
    profileLat: 'Latitude *',
    profileLon: 'Longitude *',
    profileUseLocation: 'Use my current location',
    profileFindingLocation: 'Finding location…',
    profileLocationNote: 'Use this only while at your health centre. Otherwise, enter the centre’s coordinates. Changing the city does not update coordinates automatically.',
    profileSaved: 'Profile saved. New screenings submitted will use your updated centre location.',
    profileSaveBtn: 'Save profile',
    profileSavingBtn: 'Saving profile…',
    profileSaveNote: 'Existing cases keep their previous referral records.',
    profileErrSave: 'Could not save your profile.',
    profileErrGeoUnavailable: 'Location is unavailable. Enter your centre coordinates manually.',
    profileErrGeoFailed: 'Could not get your location. Allow location access or enter centre coordinates manually.',

    a11yCardLegend: 'Language, Voice & Quick Guide',
    a11yCardExplain: 'Switch between English, Telugu and Hindi. Spoken alerts help health workers review photo quality and triage results hands-free.',
    a11yLanguageHeading: 'App language',
    a11yVoiceHeading: 'Voice guidance (Text-to-Speech)',
    a11yVoiceStatusLabel: 'Active voice engine',
    a11yPreviewHeading: 'Test spoken alerts',
    a11yPreviewPhrases: [
      { id: 'qc_blur', label: 'Blur alert' },
      { id: 'qc_dark', label: 'Dark lighting alert' },
      { id: 'net_offline', label: 'Offline alert' },
      { id: 'result_urgent', label: 'Urgent DR alert' },
      { id: 'result_uncertain', label: 'Uncertain alert' },
      { id: 'result_normal', label: 'No urgent signs' },
    ],
    a11yOnboardingHeading: 'Quick onboarding guide',
    a11yOnboardingDesc: 'Replay the 5-step walkthrough anytime in your selected language.',

    onboardingAria: 'Quick onboarding guide',
    referralSlip: 'Download referral slip',
    referralDestination: 'Nearest listed eye hospital by straight-line distance',
    referralSlipError: 'Could not download the referral slip. Try again.',
    onboardingStepCounter: (c, tot) => `Step ${c} of ${tot}`,
    onboardingSkip: 'Skip guide',
    onboardingBack: 'Back',
    onboardingNext: 'Next step',
    onboardingFinish: 'Start screening',
    onboardingSteps: [
      {
        phraseId: 'onboarding_1',
        icon: '🌐',
        title: 'Choose your language & voice',
        body: 'Switch between English, Telugu and Hindi anytime. Tap Listen to hear a quality warning or screening alert.',
        tip: 'Your choice is saved automatically on this phone.',
      },
      {
        phraseId: 'onboarding_2',
        icon: '📍',
        title: 'Enter patient details & village',
        body: 'Record patient name, mobile number, age and diabetes duration. Tap “Use current location” or search the village name.',
        tip: 'Location helps assign the nearest eye doctor automatically.',
      },
      {
        phraseId: 'onboarding_3',
        icon: '👁️',
        title: 'Capture right (OD) & left (OS) eyes',
        body: 'Use the rear camera or select JPEG/PNG photos (up to 15 MB). Keep the eye centered in steady light and verify side labels.',
        tip: 'Use the patient’s right and left even while facing them.',
      },
      {
        phraseId: 'onboarding_4',
        icon: '🔊',
        title: 'Check photo quality warnings',
        body: 'If an image is blurry, too dark, or off-center, follow the retake guidance. Tap Listen to hear the warning.',
        tip: 'Blurry photos should always be retaken for accurate screening.',
      },
      {
        phraseId: 'onboarding_5',
        icon: '✅',
        title: 'Submit, listen & follow up',
        body: 'Confirm patient consent and submit. Listen to the spoken triage summary, download the PDF report, or forward to another doctor.',
        tip: 'Remember: this is screening support. The doctor makes the final decision.',
      },
    ],
  },

  te: {
    appTitle: 'నేత్రా-స్క్రీన్ — PHC స్క్రీనింగ్ వర్క్‌స్పేస్',
    skipToMain: 'ప్రధాన విషయానికి వెళ్ళండి',
    languageLabel: 'భాష',
    voiceOn: 'స్వరం ఆన్',
    voiceOff: 'మ్యూట్',
    voiceListen: 'వినండి',
    voiceStop: 'ఆపండి',
    voiceRepeat: 'మళ్ళీ వినండి',
    voiceSpeaking: 'చెబుతోంది…',
    voiceLoading: 'స్వరం లోడ్ అవుతోంది…',
    voiceSourceSarvam: 'సర్వం AI స్వరం',
    voiceSourcePack: 'ఆఫ్‌లైన్ స్వర ప్యాక్',
    voiceSourceBrowser: 'పరికర స్వరం',
    voiceSourceMuted: 'స్వరం ఆఫ్‌లో ఉంది',
    voiceDemoNote: 'ఎంచుకున్న భాషలో స్వర హెచ్చరికను పరీక్షించడానికి క్రింది బటన్‌ను నొక్కండి.',
    offlineBanner: 'మీరు ఆఫ్‌లైన్‌లో ఉన్నారు. ఆఫ్‌లైన్ ఆడియో ప్యాక్ ఉన్నప్పుడు స్వర హెచ్చరికలు పనిచేస్తాయి. కేసు పంపడానికి ఇంటర్నెట్‌ను కనెక్ట్ చేయండి.',
    onlineStatus: 'ఆన్‌లైన్',
    offlineStatus: 'ఆఫ్‌లైన్',
    replayGuide: 'గైడ్',
    close: 'మూసివేయి',
    cancel: 'రద్దు చేయి',
    retry: 'మళ్ళీ ప్రయత్నించు',
    save: 'సేవ్ చేయి',
    saving: 'సేవ్ అవుతోంది…',
    remove: 'తొలగించు',
    edit: 'సవరించు',

    navAriaLabel: 'ఆరోగ్య కార్యకర్త నావిగేషన్',
    navCases: 'నా కేసులు',
    navNew: 'కొత్త స్క్రీనింగ్',
    navProfile: 'నా ప్రొఫైల్',
    navGuide: 'త్వరిత గైడ్',
    signOut: 'సైన్ అవుట్',
    signingOut: 'సైన్ అవుట్ అవుతోంది…',
    disclaimerLine1: 'స్క్రీనింగ్ సహాయక సాధనం.',
    disclaimerLine2: 'ఇది తుది నిర్ధారణ కాదు.',
    disclaimerLine3: 'తుది నిర్ణయం డాక్టర్ తీసుకుంటారు.',
    workspaceAlert: 'AI స్క్రీనింగ్ సహాయం · ప్రతి కేసులో మోడల్ వివరాలు చూపబడతాయి. ఫలితాలకు డాక్టర్ సమీక్ష తప్పనిసరి, ఇది నిర్ధారణ కాదు.',
    eyebrow: 'ఆరోగ్య కార్యకర్త వర్క్‌స్పేస్',

    loginEyebrow: 'మీ సంరక్షణ వర్క్‌స్పేస్',
    loginHeading: 'మళ్ళీ స్వాగతం.',
    loginSub: 'నేత్రా-స్క్రీన్‌లో కొనసాగడానికి మీ పాత్రను ఎంచుకోండి.',
    loginRole: 'పాత్ర',
    loginRoleHW: 'ఆరోగ్య కార్యకర్త',
    loginRoleDoc: 'డాక్టర్',
    loginDemoAccount: 'త్వరిత డెమో ఖాతా',
    loginDemoPlaceholder: 'డెమో ఖాతాను ఎంచుకోండి…',
    loginUsername: 'యూజర్‌నేమ్',
    loginPassword: 'పాస్‌వర్డ్',
    loginShow: 'చూపించు',
    loginHide: 'దాచు',
    loginShowPassword: 'పాస్‌వర్డ్ చూపించు',
    loginHidePassword: 'పాస్‌వర్డ్ దాచు',
    loginSubmit: 'సైన్ ఇన్',
    loginSubmitting: 'సైన్ ఇన్ అవుతోంది…',
    loginLoadingOverlay: 'మిమ్మల్ని సైన్ ఇన్ చేస్తోంది…',
    loginFailed: 'లాగిన్ వివరాలను తనిఖీ చేసి మళ్ళీ ప్రయత్నించండి.',
    loginRoleError: 'ఈ ఖాతా పాత్రకు మద్దతు లేదు. ఆరోగ్య కార్యకర్త లేదా డాక్టర్‌గా సైన్ ఇన్ చేయండి.',
    loginBackHome: '← సమాచార పేజీకి తిరిగి వెళ్ళండి',

    casesTitle: 'నా కేసులు',
    casesSubtitle: 'అన్ని స్క్రీనింగ్‌లు, రిఫరల్స్ మరియు సమీక్షలు ఒకే చోట.',
    newScreeningBtn: 'కొత్త స్క్రీనింగ్',
    caseSubmittedPrefix: 'కేసు పంపబడింది.',
    caseForwardedPrefix: 'కేసు వీరికి ఫార్వర్డ్ చేయబడింది:',
    openingCase: 'కేసు వివరాలు తెరుస్తోంది…',
    preparingPdf: 'మీ PDF రిపోర్ట్ సిద్ధమవుతోంది…',
    fetchingCases: 'మీ కేసులను తెస్తోంది…',
    casesLoadErrorTitle: 'కేసులను లోడ్ చేయలేకపోయాము',
    queueOverviewLabel: 'క్యూ అవలోకనం',
    metricSubmitted: 'పంపిన కేసులు',
    metricSubmittedNote: 'మీ మొత్తం కేసులు',
    metricPending: 'సమీక్షలో ఉన్నవి',
    metricPendingNote: 'కేటాయించిన డాక్టర్ వద్ద',
    metricUrgent: 'అత్యవసర దృష్టి',
    metricUrgentNote: 'అత్యవసరం · సమీక్ష పెండింగ్',
    metricDone: 'సమీక్ష పూర్తయింది',
    metricDoneNote: 'సమీక్షించినవి లేదా రిఫర్ చేసినవి',
    filterAriaLabel: 'కేసులను ఫిల్టర్ చేయండి',
    searchLabel: 'కేసులను వెతకండి',
    searchPlaceholder: 'రోగి పేరు, కేసు ID లేదా గ్రామం',
    sortLabel: 'క్రమం',
    sortPriority: 'అత్యవసరం మొదట',
    sortNewest: 'కొత్తవి మొదట',
    sortOldest: 'పాతవి మొదట',
    priorityLabel: 'ప్రాధాన్యత',
    priorityAll: 'అన్ని ప్రాధాన్యతలు',
    priorityUrgentOnly: 'అత్యవసరం మాత్రమే',
    priorityRoutineOnly: 'సాధారణం మాత్రమే',
    statusLabel: 'స్థితి',
    statusAll: 'అన్ని స్థితులు',
    statusPending: 'పెండింగ్',
    statusReviewed: 'సమీక్షించబడింది',
    statusReferred: 'రిఫర్ చేయబడింది',
    dateFrom: 'ప్రారంభ తేదీ',
    dateTo: 'ముగింపు తేదీ',
    resetFilters: 'ఫిల్టర్లు రీసెట్',
    clearFilters: 'ఫిల్టర్లు క్లియర్',
    dateRangeError: 'ప్రారంభ తేదీ ముగింపు తేదీకి ముందు లేదా సమానంగా ఉండాలి.',
    casesCount: (v, total) => `${total} లో ${v} కేసులు`,
    datesLocalHint: 'తేదీలు మీ స్థానిక సమయంలో చూపబడతాయి',
    noMatchingTitle: 'సరిపోయే కేసులు లేవు',
    queueClearTitle: 'మీ క్యూ ఖాళీగా ఉంది',
    noMatchingDesc: 'మరో తేదీ, ప్రాధాన్యత లేదా శోధన పదాన్ని ప్రయత్నించండి.',
    queueClearDesc: 'మీ మొదటి కేసును జోడించడానికి కొత్త స్క్రీనింగ్ ప్రారంభించండి.',
    casePrefix: 'కేసు',
    badgeUrgent: 'అత్యవసరం',
    badgePriorityReview: 'ప్రాధాన్యత సమీక్ష',
    badgeForwarded: 'ఆరోగ్య కార్యకర్త ఫార్వర్డ్ చేశారు',
    badgeForwardedCount: n => `${n} సార్లు ఫార్వర్డ్ చేయబడింది`,
    badgeTransferredFrom: name => `${name} నుండి బదిలీ`,
    badgeNotifyOn: 'నోటిఫికేషన్లు ఆన్',
    badgeNotifyOff: 'ఆఫ్',
    badgeSimulated: 'సిమ్యులేటెడ్',
    bothEyesSuffix: 'రెండు కళ్ళు',
    singleEyeSuffix: side => `${side} కన్ను మాత్రమే`,
    submittedPrefix: 'పంపిన తేదీ',
    aiAssessmentLabel: 'AI స్క్రీనింగ్ అంచనా',
    placeholderAssessmentLabel: 'నమూనా అంచనా',
    uncertainPrediction: eyes => `అనిశ్చిత అంచనా · ${eyes}`,
    predictedGradeChip: (g, label) => `అంచనా గ్రేడ్ ${g} · ${label}`,
    noGradeAvailable: 'గ్రేడ్ అందుబాటులో లేదు',
    confidenceCalibrated: pct => `${pct}% సరిదిద్దిన నమ్మకం`,
    confidenceUncalibrated: pct => `${pct}% సరిదిద్దని నమ్మకం`,
    confidenceDummy: pct => `${pct}% డమ్మీ నమ్మకం`,
    assignedTo: name => `కేటాయించిన డాక్టర్: ${name}`,
    awaitingAssignment: 'కేటాయింపు కోసం వేచి ఉంది',
    viewCase: 'కేసు చూడండి',

    grades: {
      0: 'DR లేదు',
      1: 'స్వల్ప NPDR',
      2: 'మధ్యస్థ NPDR',
      3: 'తీవ్ర NPDR',
      4: 'ప్రొలిఫెరేటివ్ DR',
    },

    newTitle: 'కొత్త స్క్రీనింగ్',
    newSubtitle: 'రోగి వివరాలను నమోదు చేసి, ప్రతి రెటీనా ఫోటోను సరిచూడండి.',
    patientIntakeTag: 'రోగి నమోదు',
    step1Title: 'రోగి వివరాలు',
    step1Hint: '* గుర్తు ఉన్న ఫీల్డ్స్ తప్పనిసరి.',
    patientName: 'రోగి పేరు *',
    patientMobile: 'మొబైల్ నంబర్ * (10 అంకెలు)',
    patientEmail: 'రోగి ఇమెయిల్ (ఐచ్ఛికం)',
    patientEmailHint: 'రోగికి ఈ ఇమెయిల్‌కు స్థితి అప్‌డేట్లు వస్తాయి',
    patientEmailInvalid: 'ఖాళీలు లేకుండా సరైన ఇమెయిల్ నమోదు చేయండి.',
    patientEmailConsent: 'ఈ స్క్రీనింగ్ అప్‌డేట్లను ఇమెయిల్ ద్వారా పొందడానికి రోగి అంగీకరించారు',
    patientPlace: 'స్థలం / గ్రామం *',
    patientPlacePlaceholder: 'ఉదా: వరంగల్, రాజకోట, సూరత్…',
    useCurrentLocation: 'ప్రస్తుత స్థానం ఉపయోగించు',
    detectingLocation: 'గుర్తిస్తోంది…',
    findingLocationName: 'ప్రస్తుత స్థానం పేరు వెతుకుతోంది…',
    patientAge: 'వయస్సు *',
    diabetesDuration: 'మధుమేహ కాలం (సంవత్సరాలు) *',
    findVillageBtn: 'గ్రామ స్థానాన్ని వెతకండి',
    findingVillage: 'స్థలం వెతుకుతోంది…',
    selectMatchingLocation: 'సరిపోయే స్థానాన్ని ఎంచుకోండి:',
    osmAttribution: 'స్థాన డేటా © OpenStreetMap & ధృవీకరించిన ప్రాంతీయ కేంద్రాలు',
    locationConfirmed: '✓ దగ్గరి డాక్టర్ కేటాయింపు కోసం రోగి స్థానం నిర్ధారించబడింది.',
    step2Title: 'రెటీనా ఫోటోలు',
    step2Hint: 'రోగి వైపు చూస్తున్నప్పటికీ, రోగి కుడి మరియు ఎడమ కళ్ళను సరిగ్గా ఉపయోగించండి.',
    consentTitle: 'అంగీకారం మరియు సమర్పణ',
    consentText: 'ఈ స్క్రీనింగ్‌కు మరియు కేటాయించిన డాక్టర్ తమ డేటాను సమీక్షించడానికి రోగి అంగీకారం ఇచ్చారని నేను నిర్ధారిస్తున్నాను.',
    consentRequiredTag: '(తప్పనిసరి)',
    submitBtn: 'సమర్పించి విశ్లేషించండి ↗',
    submittingBtn: 'పంపుతోంది మరియు విశ్లేషిస్తోంది…',
    submitNote: 'సమర్పించేటప్పుడు ఫోటో నాణ్యత తనిఖీ జరుగుతుంది. AI ఫలితాలకు డాక్టర్ సమీక్ష తప్పనిసరి.',
    loadingSteps: [
      'రెటీనా ఫోటోలను సురక్షితంగా అప్‌లోడ్ చేస్తోంది…',
      'ఫైల్ మరియు రోగి వివరాలను తనిఖీ చేస్తోంది…',
      'ఫోకస్, వెలుతురు మరియు రెటీనా పరిధిని చూస్తోంది…',
      'AI మోడల్ కోసం ఫోటోను సిద్ధం చేస్తోంది…',
      'డయాబెటిక్ రెటినోపతి గ్రేడ్‌ను అంచనా వేస్తోంది…',
      'Grad-CAM దృష్టి చిత్రాన్ని రూపొందిస్తోంది…',
      'రిపోర్ట్ సేవ్ చేసి డాక్టర్‌ను కేటాయిస్తోంది…',
    ],

    errGeoUnsupported: 'మీ బ్రౌజర్ లొకేషన్‌కు మద్దతు ఇవ్వదు. దయచేసి గ్రామం పేరు టైప్ చేయండి.',
    errGeoDenied: 'లొకేషన్ అనుమతి నిరాకరించబడింది. అనుమతి ఇవ్వండి లేదా గ్రామం పేరు టైప్ చేయండి.',
    errGeoUnavailable: 'GPS స్థానం అందుబాటులో లేదు. దయచేసి గ్రామం పేరు టైప్ చేయండి.',
    errGeoTimeout: 'లొకేషన్ అభ్యర్థన సమయం ముగిసింది. మళ్ళీ ప్రయత్నించండి లేదా గ్రామం పేరు టైప్ చేయండి.',
    errGeoGeneric: 'పరికర స్థానాన్ని పొందలేకపోయాము.',
    errGeoLookupShort: 'మొదట పూర్తి స్థలం లేదా గ్రామం పేరు నమోదు చేయండి.',
    errGeoNoMatch: 'సరిపోయే స్థలం కనుగొనబడలేదు. జిల్లా/రాష్ట్రం వివరాలు జోడించి మళ్ళీ వెతకండి.',
    errGeoForbidden: 'అనుమతి లేదు: ఈ సెషన్ ఆరోగ్య కార్యకర్త ఖాతా కాదు. సైన్ అవుట్ చేసి మళ్ళీ సైన్ ఇన్ చేయండి.',
    errGeoLookupFail: 'స్థలం శోధన విఫలమైంది.',
    errConsentRequired: 'రోగి అంగీకారం తప్పనిసరి.',
    errPlaceRequired: 'సమర్పించే ముందు రోగి గ్రామాన్ని వెతికి ఎంచుకోండి.',
    errEmailInvalid: 'ఖాళీలు లేకుండా సరైన రోగి ఇమెయిల్ నమోదు చేయండి.',
    errEmailConsentRequired: 'ఇమెయిల్ అంగీకార బాక్స్‌ను టిక్ చేయండి లేదా ఇమెయిల్ ఫీల్డ్‌ను ఖాళీ చేయండి.',
    errSubmitFailed: 'సమర్పణ విఫలమైంది.',
    errPdfFailed: 'PDF డౌన్‌లోడ్ విఫలమైంది. దయచేసి మళ్ళీ ప్రయత్నించండి.',
    errCaseOpenFailed: 'కేసును తెరవలేకపోయాము.',
    errLoadCases: 'కేసులను లోడ్ చేయలేకపోయాము.',

    eyesCapturedLabel: 'తీసిన కళ్ళు',
    modeBoth: 'రెండు కళ్ళు',
    modeRight: 'కుడి కన్ను మాత్రమే',
    modeLeft: 'ఎడమ కన్ను మాత్రమే',
    rightEyeLabel: 'కుడి కన్ను (OD)',
    leftEyeLabel: 'ఎడమ కన్ను (OS)',
    rightWord: 'కుడి',
    leftWord: 'ఎడమ',
    missingEyeReason: side => `${side} కన్ను ఫోటో ఎందుకు లేదు?`,
    photosSelected: (s, tot) => `${tot} లో ${s} ఫోటోలు ఎంచుకోబడ్డాయి. నిర్ధారించే ముందు కంటి లేబుల్ మరియు రోగిని సరిచూడండి.`,
    chooseEyeAria: side => `${side} కంటి ఫోటో ఎంచుకోండి`,
    processingPhoto: 'ప్రాసెస్ అవుతోంది…',
    replacePhoto: 'ఫోటో మార్చండి',
    dropOrSelect: 'ఫోటోను ఇక్కడ ఉంచండి లేదా ఎంచుకోండి',
    fileHint: 'JPEG లేదా PNG, గరిష్టం 15 MB',
    takePhoto: 'ఫోటో తీయండి',
    takeEyeAria: side => `${side} కంటి ఫోటో తీయండి`,
    enhanceImage: 'ఫోటో మెరుగుపరచండి',
    useEnhancedLabel: 'అసలు ఫోటో క్రింద ఉన్న మెరుగుపరిచిన ఫోటోను ఉపయోగించండి. అసలు ఫోటో సురక్షితంగా ఉంటుంది.',
    swapEyesBtn: 'కుడి మరియు ఎడమ మార్చండి',
    filenameConflict: sidesText => `ఫైల్ పేరు ${sidesText} కంటితో సరిపోలడం లేదు. ఫోటోను మార్చండి లేదా ఎలా నిర్ధారించారో రాయండి.`,
    captureConfirmationNote: 'సమర్పించడం లేదా సేవ్ చేయడం ద్వారా రోగి వివరాలు, కంటి లేబుళ్లను రికార్డుతో సరిచూశారని నిర్ధారిస్తున్నారు.',
    errFileFormat: '15 MB లోపు JPEG లేదా PNG ఫోటోను ఎంచుకోండి.',
    errDuplicateEye: 'ఈ ఫోటో మరో కంటి స్లాట్‌లో ఇప్పటికే ఉంది. వేరు ఫోటోను ఎంచుకోండి.',
    errCannotOpenImage: 'ఈ ఫోటోను తెరవలేకపోయాము.',
    errEnhanceFailed: 'ఫోటో మెరుగుపరచడం విఫలమైంది.',
    errRetakeSuffix: 'ఈ ఫోటోను మళ్ళీ తీయండి.',
    errConfirmEyesFirst: 'మొదట రోగి మరియు కంటి లేబుళ్లను నిర్ధారించండి.',
    errAddEyePhoto: side => `${side} కంటి కోసం ఫోటోను జోడించండి.`,

    caseDetailAria: 'కేసు వివరాలు',
    voiceAlertTitle: 'స్వర ట్రైయాజ్ హెచ్చరిక',
    voiceAlertUrgent: 'ప్రాధాన్యత సమీక్ష: ఈ స్క్రీనింగ్ కేసును వైద్యుడి సమీక్ష కోసం గుర్తించింది.',
    voiceAlertUncertain: 'ప్రాధాన్యత సమీక్ష: AI నమ్మకం తక్కువగా లేదా అనిశ్చితంగా ఉంది. డాక్టర్‌కు పంపబడింది.',
    voiceAlertRoutine: 'సాధారణ సమీక్ష: రెటీనాలో మార్పులు ఉండవచ్చని నమూనా సూచించింది. వైద్యుడు స్కాన్‌ను సమీక్షిస్తారు.',
    voiceAlertNormal: 'సాధారణ సమీక్ష: స్కాన్‌ను పరిశీలన కోసం వైద్యుడికి పంపాము.',
    modelScoreLabel: 'నమూనా స్కోరు',
    placeholderScoreLabel: 'ఉదాహరణ స్కోరు',
    realModelNotice: () => 'AI స్క్రీనింగ్ సహాయం — డాక్టర్ సమీక్ష అవసరం; ఇది నిర్ధారణ కాదు.',
    legacyModelNotice: 'పాత నమూనా అవుట్‌పుట్. ఇవి వైద్య అంచనాలు కావు.',
    selectRetinalImageAria: 'రెటీనా చిత్రాన్ని ఎంచుకోండి',
    singleEyeNote: r => `ఒక కన్ను మాత్రమే. ${r}`,
    overrideNote: r => `ఆపరేటర్ లేబుల్ తనిఖీ — ${r}`,
    simulatedNoPhoto: 'సిమ్యులేటెడ్ కేసు. ఫోటో తీయబడలేదు మరియు నాణ్యత తనిఖీలు జరగలేదు.',
    enhancedForInference: v => `విశ్లేషణకు మెరుగుపరిచిన ఫోటో · ${v}`,
    originalForInference: 'విశ్లేషణకు అసలు ఫోటో',
    immutableOriginal: 'అసలు ఫోటో · ఆడిట్ కోసం భద్రపరచబడింది',
    preparingAttention: 'AI దృష్టి చిత్రాన్ని సిద్ధం చేస్తోంది…',
    gradcamLegendAria: 'Grad-CAM ప్రభావ సూచిక',
    gradcamHighest: 'అత్యధికం',
    gradcamHigh: 'ఎక్కువ',
    gradcamSupporting: 'సహాయకం',
    gradcamLegacyStrong: 'బలమైన ప్రభావం',
    gradcamCaptionTitle: 'అంచనా గ్రేడ్ దృష్టి',
    gradcamCaptionTiered: 'రంగులు సాపేక్ష ప్రభావాన్ని మాత్రమే చూపుతాయి; వ్యాధి తీవ్రత కాదు.',
    gradcamCaptionLegacy: 'గీత బలమైన ప్రభావాన్ని చూపుతుంది; వ్యాధి తీవ్రత కాదు.',
    gradcamGuideTitle: 'తనిఖీ మార్గదర్శి',
    gradcamGuideText: 'దృష్టి రెటీనా లోపల ఉందో లేదో సరిచూసి, అసలు ఫోటో మరియు డాక్టర్ సమీక్షతో పోల్చండి.',
    legacyHeatmapCaption: 'పాత చిత్రం · వ్యాధి ఆధారం కాదు',
    predictedGradeKicker: 'మోడల్ అంచనా స్క్రీనింగ్ గ్రేడ్',
    placeholderGradeKicker: 'నమూనా గ్రేడ్',
    gradeWord: g => `గ్రేడ్ ${g}`,
    modelConfidenceLabel: cal => `మోడల్ నమ్మకం${cal ? ' (సరిదిద్దినది)' : ' (సరిదిద్దనిది)'}`,
    dummyConfidenceLabel: 'డమ్మీ నమ్మకం',
    lesionAwareActive: v => `లీజన్-అవేర్ గ్రేడింగ్: సక్రియం (${v})`,
    lesionAwareInactive: 'లీజన్-అవేర్ గ్రేడింగ్: సక్రియం కాదు; Grad-CAM గ్రేడ్‌ను లెక్కించదు',
    doctorDecision: 'డాక్టర్ నిర్ణయం',
    mobileField: 'మొబైల్',
    emailField: 'రోగి ఇమెయిల్',
    notSet: 'సెట్ చేయబడలేదు',
    addEmail: 'ఇమెయిల్ జోడించు',
    yearsShort: n => `${n} సం.`,
    assignedDoctor: 'కేటాయించిన డాక్టర్',
    forwardedField: 'ఫార్వర్డ్',
    forwardedCountText: n => `${n} సార్లు ఫార్వర్డ్ చేయబడింది`,
    forwardedSingleText: 'ఆరోగ్య కార్యకర్త ఫార్వర్డ్ చేశారు',
    transferredField: 'బదిలీ',
    transferredFromText: name => `${name} నుండి బదిలీ చేయబడింది`,
    routingField: 'రూటింగ్',
    distanceField: 'కేటాయింపు దూరం',
    distanceValue: km => `రోగి స్థానం నుండి ${km} కి.మీ.`,
    imageLoading: 'చిత్రం తెరుస్తున్నాము…',
    workspaceLoading: 'మీ కార్యస్థలం తెరుస్తున్నాము…',
    workspaceError: 'మీ కార్యస్థలం తెరవలేకపోయాము',
    historyEvents: {
      forwarded: 'పంపబడింది',
      transfer_requested: 'బదిలీ అభ్యర్థన',
      transfer_accepted: 'బదిలీ ఆమోదించబడింది',
      transfer_declined: 'బదిలీ తిరస్కరించబడింది',
      transfer_cancelled: 'బదిలీ రద్దు చేయబడింది',
      transfer_expired: 'బదిలీ గడువు ముగిసింది',
      doctor_assigned: 'వైద్యుడిని కేటాయించారు',
      submitted: 'సమర్పించబడింది',
      email_notification: 'ఇమెయిల్ సమాచారం',
      email_opt_out: 'ఇమెయిల్ సమాచారం ఆపివేయబడింది',
      patient_contact_updated: 'సంప్రదింపు వివరాలు మార్చబడ్డాయి',
      second_opinion: 'రెండవ అభిప్రాయం',
      specialist_needed: 'నిపుణుడు అవసరం',
      overloaded: 'క్యూలో ఖాళీ లేదు',
      unavailable: 'అందుబాటులో లేదు',
    },
    caseHistoryLabel: 'కేసు చరిత్ర · ఫార్వర్డ్స్, బదిలీలు & ఇమెయిల్స్',
    qcSummary: 'ఫోటో నాణ్యత వివరాలు',
    qcBlur: 'బ్లర్ స్కోర్',
    qcBrightness: 'ప్రకాశం',
    qcCircle: 'వృత్త పరిధి',
    qcMessage: 'సందేశం',
    clinicalNote: 'క్లినికల్ నోట్',
    referralNote: 'రిఫరల్ నోట్',
    downloadPdfBtn: 'PDF రిపోర్ట్ డౌన్‌లోడ్ ↓',
    forwardCaseBtn: 'కేసు ఫార్వర్డ్ చేయండి ↗',
    ageMeta: age => `వయస్సు ${age}`,
    uncertainShort: 'అనిశ్చితం',
    priorityShort: 'ప్రాధాన్యత',
    doctorShort: 'డాక్టర్',
    aiShort: 'AI',

    scoreUncertainHeading: 'అనిశ్చిత అంచనా. స్వతంత్రంగా సమీక్షించండి.',
    scoreSummaryTitle: 'మోడల్ ఎంత ఖచ్చితంగా ఉంది?',
    scoreCalibrated: 'IDRiD టెంపరేచర్ స్కేలింగ్',
    scoreUncalibrated: 'సరిదిద్దని మోడల్',
    scoreRawPrefix: 'రా',
    scoreGap: pts => `పై రెండు గ్రేడ్ల మధ్య తేడా · ${pts} శాతం పాయింట్లు`,
    scoreEntropy: val => `సాధారణీకరించిన ఎంట్రోపీ · ${val} / 1`,
    scoreDisclaimer: 'తక్కువ తేడా లేదా ఎక్కువ ఎంట్రోపీ ఎక్కువ అనిశ్చితిని సూచిస్తుంది. ఎక్కువ స్కోర్ కూడా తప్పు కావచ్చు.',
    scoreReasons: {
      very_low_score: 'చాలా తక్కువ మోడల్ నమ్మకం',
      low_score: 'తక్కువ మోడల్ నమ్మకం',
      low_raw_score: 'స్కేలింగ్ ముందు తక్కువ నమ్మకం',
      close_grades: 'రెండు గ్రేడ్లకు దగ్గరి స్కోర్లు',
      diffuse_probabilities: 'అనేక గ్రేడ్లలో స్కోర్లు విస్తరించాయి',
    },

    forwardTitle: 'కేసు ఫార్వర్డ్ చేయండి',
    forwardSubtitle: 'ఈ పెండింగ్ కేసు కోసం మరో డాక్టర్‌ను ఎంచుకోండి',
    forwardAria: 'డాక్టర్‌కు కేసు ఫార్వర్డ్ చేయండి',
    forwardPatient: 'రోగి',
    forwardAiGrade: 'AI గ్రేడ్',
    forwardLocationMissing: 'రోగి స్థానం లేదు — దూరం అందుబాటులో లేదు. డాక్టర్లు అక్షరక్రమంలో చూపబడ్డారు.',
    forwardLoading: 'దగ్గరి డాక్టర్లను లోడ్ చేస్తోంది…',
    forwardLoadError: 'డాక్టర్లను లోడ్ చేయలేకపోయాము.',
    forwardRecommended: 'సిఫార్సు · దగ్గరి వారు',
    forwardCurrent: 'ప్రస్తుతం కేటాయించబడిన వారు',
    forwardBusy: 'రద్దీ',
    forwardDistanceUnavailable: 'దూరం అందుబాటులో లేదు',
    forwardDistanceKm: km => `రోగి నుండి ${km} కి.మీ.`,
    forwardPendingCount: n => `${n} పెండింగ్`,
    forwardReasonLabel: 'కారణం (ఐచ్ఛికం)',
    forwardReasonPlaceholder: 'ఈ కేసును ఎందుకు ఫార్వర్డ్ చేస్తున్నారు?',
    forwardConfirmBtn: 'ఫార్వర్డ్ నిర్ధారించు',
    forwardConfirming: 'ఫార్వర్డ్ అవుతోంది…',
    forwardFailed: 'ఫార్వర్డ్ విఫలమైంది.',

    profileTitle: 'నా ప్రొఫైల్',
    profileSubtitle: 'మీ కేంద్రం వివరాలు మరియు స్థానం సరైన డాక్టర్‌కు కేసులను పంపుతుంది.',
    profileTag: 'కేంద్రం & స్థానం',
    profileSaving: 'మీ ప్రొఫైల్ సేవ్ అవుతోంది…',
    profileLocating: 'ప్రస్తుత స్థానాన్ని వెతుకుతోంది…',
    profileCentreLegend: 'కేంద్రం వివరాలు',
    profileFullName: 'పూర్తి పేరు *',
    profileClinic: 'ప్రాథమిక ఆరోగ్య కేంద్రం / క్లినిక్ *',
    profileCity: 'నగరం *',
    profileRegion: 'రాష్ట్రం / ప్రాంతం *',
    profileDesignation: 'హోదా / పాత్ర',
    profileDesignationPlaceholder: 'ఉదా: ప్రాథమిక ఆరోగ్య సంరక్షణ',
    profilePhone: 'సంప్రదింపు ఫోన్',
    profileLocationLegend: 'కేసు రూటింగ్ కోసం కేంద్రం స్థానం',
    profileLocationExplain: 'మీ కేంద్రం నుండి సమర్పించిన కొత్త కేసులు ఈ అక్షాంశాల ఆధారంగా దగ్గరి ఆసుపత్రులకు కేటాయించబడతాయి.',
    profileLat: 'అక్షాంశం (Latitude) *',
    profileLon: 'రేఖాంశం (Longitude) *',
    profileUseLocation: 'నా ప్రస్తుత స్థానం ఉపయోగించు',
    profileFindingLocation: 'స్థానం వెతుకుతోంది…',
    profileLocationNote: 'మీరు ఆరోగ్య కేంద్రంలో ఉన్నప్పుడు మాత్రమే దీనిని ఉపయోగించండి.',
    profileSaved: 'ప్రొఫైల్ సేవ్ చేయబడింది. కొత్త స్క్రీనింగ్‌లు మీ నవీకరించిన స్థానాన్ని ఉపయోగిస్తాయి.',
    profileSaveBtn: 'ప్రొఫైల్ సేవ్ చేయి',
    profileSavingBtn: 'సేవ్ అవుతోంది…',
    profileSaveNote: 'పాత కేసులు తమ మునుపటి రిఫరల్ రికార్డులను ఉంచుతాయి.',
    profileErrSave: 'ప్రొఫైల్ సేవ్ చేయలేకపోయాము.',
    profileErrGeoUnavailable: 'లొకేషన్ అందుబాటులో లేదు. అక్షాంశాలను మానవీయంగా నమోదు చేయండి.',
    profileErrGeoFailed: 'లొకేషన్ పొందలేకపోయాము. అనుమతి ఇవ్వండి లేదా మానవీయంగా నమోదు చేయండి.',

    a11yCardLegend: 'భాష, స్వరం & త్వరిత గైడ్',
    a11yCardExplain: 'ఇంగ్లీష్, తెలుగు మరియు హిందీ మధ్య మారండి. స్వర హెచ్చరికలు ఫోటో నాణ్యత మరియు ఫలితాలను సులభంగా అర్థం చేసుకోవడంలో సహాయపడతాయి.',
    a11yLanguageHeading: 'యాప్ భాష',
    a11yVoiceHeading: 'స్వర మార్గదర్శకం (Text-to-Speech)',
    a11yVoiceStatusLabel: 'ప్రస్తుత స్వర ఇంజిన్',
    a11yPreviewHeading: 'స్వర హెచ్చరికలను పరీక్షించండి',
    a11yPreviewPhrases: [
      { id: 'qc_blur', label: 'బ్లర్ హెచ్చరిక' },
      { id: 'qc_dark', label: 'చీకటి హెచ్చరిక' },
      { id: 'net_offline', label: 'ఆఫ్‌లైన్ హెచ్చరిక' },
      { id: 'result_urgent', label: 'అత్యవసర DR' },
      { id: 'result_uncertain', label: 'అనిశ్చిత హెచ్చరిక' },
      { id: 'result_normal', label: 'సాధారణ ఫలితం' },
    ],
    a11yOnboardingHeading: 'త్వరిత మార్గదర్శి గైడ్',
    a11yOnboardingDesc: 'ఎంచుకున్న భాషలో 5-దశల గైడ్‌ను ఎప్పుడైనా మళ్ళీ చూడండి.',

    onboardingAria: 'త్వరిత మార్గదర్శి గైడ్',
    referralSlip: 'రిఫరల్ పత్రాన్ని డౌన్‌లోడ్ చేయండి',
    referralDestination: 'జాబితాలో నేరుగా దూరం ప్రకారం అత్యంత సమీప కంటి ఆసుపత్రి',
    referralSlipError: 'రిఫరల్ పత్రాన్ని డౌన్‌లోడ్ చేయలేకపోయాము. మళ్లీ ప్రయత్నించండి.',
    onboardingStepCounter: (c, tot) => `దశ ${c} / ${tot}`,
    onboardingSkip: 'దాటవేయి',
    onboardingBack: 'వెనుకకు',
    onboardingNext: 'తదుపరి దశ',
    onboardingFinish: 'స్క్రీనింగ్ ప్రారంభించు',
    onboardingSteps: [
      {
        phraseId: 'onboarding_1',
        icon: '🌐',
        title: 'మీ భాష & స్వరాన్ని ఎంచుకోండి',
        body: 'ఎప్పుడైనా తెలుగు, హిందీ లేదా ఇంగ్లీష్‌లోకి మారండి. నాణ్యత లేదా స్క్రీనింగ్ హెచ్చరికను వినడానికి వినండి బటన్‌ను నొక్కండి.',
        tip: 'మీ ఎంపిక ఈ ఫోన్‌లో స్వయంచాలకంగా సేవ్ అవుతుంది.',
      },
      {
        phraseId: 'onboarding_2',
        icon: '📍',
        title: 'రోగి వివరాలు & గ్రామం నమోదు చేయండి',
        body: 'పేరు, మొబైల్, వయస్సు మరియు మధుమేహ కాలం నమోదు చేయండి. “ప్రస్తుత స్థానం” నొక్కండి లేదా గ్రామం పేరు వెతకండి.',
        tip: 'ఇది దగ్గరి కంటి డాక్టర్‌ను స్వయంచాలకంగా కేటాయిస్తుంది.',
      },
      {
        phraseId: 'onboarding_3',
        icon: '👁️',
        title: 'కుడి (OD) & ఎడమ (OS) కళ్ళ ఫోటోలు తీయండి',
        body: 'వెనుక కెమెరా వాడండి లేదా JPEG/PNG ఫోటోలను (15 MB లోపు) ఎంచుకోండి. మంచి వెలుతురులో కన్ను మధ్యలో ఉండేలా తీయండి.',
        tip: 'రోగి ఎదురుగా ఉన్నప్పటికీ రోగి కుడి మరియు ఎడమను సరిచూడండి.',
      },
      {
        phraseId: 'onboarding_4',
        icon: '🔊',
        title: 'ఫోటో నాణ్యత హెచ్చరికలను గమనించండి',
        body: 'ఫోటో మసకగా, చీకటిగా లేదా పక్కకు ఉంటే మళ్లీ తీయడానికి ఇచ్చిన సూచనలు పాటించండి. హెచ్చరికను వినడానికి వినండి బటన్‌ను నొక్కండి.',
        tip: 'మసక ఫోటోలను ఎల్లప్పుడూ మళ్ళీ తీయండి.',
      },
      {
        phraseId: 'onboarding_5',
        icon: '✅',
        title: 'సమర్పించండి, వినండి & ఫాలో-అప్ చేయండి',
        body: 'రోగి అంగీకారం నిర్ధారించి పంపండి. ట్రైయాజ్ హెచ్చరికను వినండి, PDF డౌన్‌లోడ్ చేయండి లేదా మరో డాక్టర్‌కు పంపండి.',
        tip: 'గుర్తుంచుకోండి: ఇది స్క్రీనింగ్ సహాయం మాత్రమే. తుది నిర్ణయం డాక్టర్‌దే.',
      },
    ],
  },

  hi: {
    appTitle: 'नेत्रा-स्क्रीन — PHC स्क्रीनिंग कार्यक्षेत्र',
    skipToMain: 'मुख्य सामग्री पर जाएँ',
    languageLabel: 'भाषा',
    voiceOn: 'आवाज़ चालू',
    voiceOff: 'म्यूट',
    voiceListen: 'सुनें',
    voiceStop: 'रोकें',
    voiceRepeat: 'दोबारा सुनें',
    voiceSpeaking: 'बोल रहा है…',
    voiceLoading: 'आवाज़ लोड हो रही है…',
    voiceSourceSarvam: 'सर्वम AI आवाज़',
    voiceSourcePack: 'ऑफ़लाइन वॉइस पैक',
    voiceSourceBrowser: 'डिवाइस आवाज़',
    voiceSourceMuted: 'आवाज़ बंद है',
    voiceDemoNote: 'चुनी हुई भाषा में वॉइस अलर्ट सुनने के लिए नीचे किसी भी बटन पर टैप करें।',
    offlineBanner: 'आप ऑफ़लाइन हैं। ऑफ़लाइन ऑडियो पैक उपलब्ध होने पर आवाज़ अलर्ट काम करते रहेंगे। केस भेजने के लिए इंटरनेट जोड़ें।',
    onlineStatus: 'ऑनलाइन',
    offlineStatus: 'ऑफ़लाइन',
    replayGuide: 'गाइड',
    close: 'बंद करें',
    cancel: 'रद्द करें',
    retry: 'दोबारा कोशिश करें',
    save: 'सहेजें',
    saving: 'सहेज रहा है…',
    remove: 'हटाएँ',
    edit: 'बदलें',

    navAriaLabel: 'स्वास्थ्य कार्यकर्ता नेविगेशन',
    navCases: 'मेरे केस',
    navNew: 'नई स्क्रीनिंग',
    navProfile: 'मेरी प्रोफ़ाइल',
    navGuide: 'त्वरित गाइड',
    signOut: 'साइन आउट',
    signingOut: 'साइन आउट हो रहा है…',
    disclaimerLine1: 'स्क्रीनिंग सहायता उपकरण।',
    disclaimerLine2: 'यह अंतिम निदान नहीं है।',
    disclaimerLine3: 'अंतिम निर्णय डॉक्टर लेते हैं।',
    workspaceAlert: 'AI स्क्रीनिंग सहायता · हर केस में मॉडल की जानकारी दिखती है। नतीजों की डॉक्टर समीक्षा अनिवार्य है, यह निदान नहीं है।',
    eyebrow: 'स्वास्थ्य कार्यकर्ता कार्यक्षेत्र',

    loginEyebrow: 'आपका देखभाल कार्यक्षेत्र',
    loginHeading: 'वापसी पर स्वागत है।',
    loginSub: 'नेत्रा-स्क्रीन में आगे बढ़ने के लिए अपनी भूमिका चुनें।',
    loginRole: 'भूमिका',
    loginRoleHW: 'स्वास्थ्य कार्यकर्ता',
    loginRoleDoc: 'डॉक्टर',
    loginDemoAccount: 'त्वरित डेमो खाता',
    loginDemoPlaceholder: 'एक डेमो खाता चुनें…',
    loginUsername: 'यूज़रनेम',
    loginPassword: 'पासवर्ड',
    loginShow: 'दिखाएँ',
    loginHide: 'छिपाएँ',
    loginShowPassword: 'पासवर्ड दिखाएँ',
    loginHidePassword: 'पासवर्ड छिपाएँ',
    loginSubmit: 'साइन इन',
    loginSubmitting: 'साइन इन हो रहा है…',
    loginLoadingOverlay: 'साइन इन किया जा रहा है…',
    loginFailed: 'लॉगइन विवरण जाँचें और फिर प्रयास करें।',
    loginRoleError: 'यह खाता भूमिका समर्थित नहीं है। स्वास्थ्य कार्यकर्ता या डॉक्टर के रूप में साइन इन करें।',
    loginBackHome: '← सूचना पृष्ठ पर वापस जाएँ',

    casesTitle: 'मेरे केस',
    casesSubtitle: 'सभी स्क्रीनिंग, रेफ़रल और समीक्षाएँ एक ही स्थान पर।',
    newScreeningBtn: 'नई स्क्रीनिंग',
    caseSubmittedPrefix: 'केस सफलतापूर्वक भेजा गया।',
    caseForwardedPrefix: 'केस इन्हें फ़ॉरवर्ड किया गया:',
    openingCase: 'केस का विवरण खुल रहा है…',
    preparingPdf: 'PDF रिपोर्ट तैयार हो रही है…',
    fetchingCases: 'आपके केस लाए जा रहे हैं…',
    casesLoadErrorTitle: 'केस लोड नहीं हो सके',
    queueOverviewLabel: 'क्यू अवलोकन',
    metricSubmitted: 'भेजे गए केस',
    metricSubmittedNote: 'आपके सभी केस',
    metricPending: 'समीक्षा लंबित',
    metricPendingNote: 'नियुक्त डॉक्टर के पास',
    metricUrgent: 'अत्यावश्यक ध्यान',
    metricUrgentNote: 'अत्यावश्यक · समीक्षा बाकी',
    metricDone: 'समीक्षा पूर्ण',
    metricDoneNote: 'समीक्षित या रेफ़र किए गए',
    filterAriaLabel: 'केस फ़िल्टर करें',
    searchLabel: 'केस खोजें',
    searchPlaceholder: 'मरीज़ का नाम, केस ID या गाँव',
    sortLabel: 'क्रमबद्ध करें',
    sortPriority: 'अत्यावश्यक पहले',
    sortNewest: 'नए पहले',
    sortOldest: 'पुराने पहले',
    priorityLabel: 'प्राथमिकता',
    priorityAll: 'सभी प्राथमिकताएँ',
    priorityUrgentOnly: 'केवल अत्यावश्यक',
    priorityRoutineOnly: 'केवल सामान्य',
    statusLabel: 'स्थिति',
    statusAll: 'सभी स्थितियाँ',
    statusPending: 'लंबित',
    statusReviewed: 'समीक्षित',
    statusReferred: 'रेफ़र किया गया',
    dateFrom: 'प्रारंभ तिथि',
    dateTo: 'अंतिम तिथि',
    resetFilters: 'फ़िल्टर रीसेट',
    clearFilters: 'फ़िल्टर हटाएँ',
    dateRangeError: 'प्रारंभ तिथि अंतिम तिथि से पहले या बराबर होनी चाहिए।',
    casesCount: (v, total) => `${total} में से ${v} केस`,
    datesLocalHint: 'तिथियाँ आपके स्थानीय समय में दिखती हैं',
    noMatchingTitle: 'कोई मिलता केस नहीं',
    queueClearTitle: 'आपकी सूची खाली है',
    noMatchingDesc: 'दूसरी तारीख़, प्राथमिकता या खोज शब्द आज़माएँ।',
    queueClearDesc: 'पहला केस जोड़ने के लिए नई स्क्रीनिंग शुरू करें।',
    casePrefix: 'केस',
    badgeUrgent: 'अत्यावश्यक',
    badgePriorityReview: 'प्राथमिकता समीक्षा',
    badgeForwarded: 'स्वास्थ्य कार्यकर्ता द्वारा फ़ॉरवर्ड',
    badgeForwardedCount: n => `${n} बार फ़ॉरवर्ड`,
    badgeTransferredFrom: name => `${name} से स्थानांतरित`,
    badgeNotifyOn: 'सूचनाएँ चालू',
    badgeNotifyOff: 'बंद',
    badgeSimulated: 'सिम्युलेटेड',
    bothEyesSuffix: 'दोनों आँखें',
    singleEyeSuffix: side => `केवल ${side} आँख`,
    submittedPrefix: 'भेजा गया',
    aiAssessmentLabel: 'AI स्क्रीनिंग आकलन',
    placeholderAssessmentLabel: 'नमूना आकलन',
    uncertainPrediction: eyes => `अनिश्चित अनुमान · ${eyes}`,
    predictedGradeChip: (g, label) => `अनुमानित ग्रेड ${g} · ${label}`,
    noGradeAvailable: 'कोई ग्रेड उपलब्ध नहीं',
    confidenceCalibrated: pct => `${pct}% समायोजित विश्वास`,
    confidenceUncalibrated: pct => `${pct}% असमायोजित विश्वास`,
    confidenceDummy: pct => `${pct}% डमी विश्वास`,
    assignedTo: name => `नियुक्त डॉक्टर: ${name}`,
    awaitingAssignment: 'नियुक्ति की प्रतीक्षा',
    viewCase: 'केस देखें',

    grades: {
      0: 'कोई DR नहीं',
      1: 'हल्का NPDR',
      2: 'मध्यम NPDR',
      3: 'गंभीर NPDR',
      4: 'प्रोलिफ़ेरेटिव DR',
    },

    newTitle: 'नई स्क्रीनिंग',
    newSubtitle: 'मरीज़ का विवरण दर्ज करें और हर रेटिना फ़ोटो की जाँच करें।',
    patientIntakeTag: 'मरीज़ पंजीकरण',
    step1Title: 'मरीज़ का विवरण',
    step1Hint: '* से चिह्नित फ़ील्ड अनिवार्य हैं।',
    patientName: 'मरीज़ का नाम *',
    patientMobile: 'मोबाइल नंबर * (10 अंक)',
    patientEmail: 'मरीज़ ईमेल (वैकल्पिक)',
    patientEmailHint: 'मरीज़ को ईमेल पर स्थिति की जानकारी मिलेगी',
    patientEmailInvalid: 'बिना स्पेस के सही ईमेल दर्ज करें।',
    patientEmailConsent: 'मरीज़ ईमेल द्वारा इस स्क्रीनिंग के अपडेट लेने के लिए सहमत हैं',
    patientPlace: 'स्थान / गाँव *',
    patientPlacePlaceholder: 'उदा: राजकोट, सूरत, वारंगल…',
    useCurrentLocation: 'वर्तमान स्थान उपयोग करें',
    detectingLocation: 'पता लगा रहा है…',
    findingLocationName: 'वर्तमान स्थान का नाम खोज रहा है…',
    patientAge: 'उम्र *',
    diabetesDuration: 'मधुमेह अवधि (वर्ष) *',
    findVillageBtn: 'गाँव का स्थान खोजें',
    findingVillage: 'स्थान खोज रहा है…',
    selectMatchingLocation: 'मिलता हुआ स्थान चुनें:',
    osmAttribution: 'स्थान डेटा © OpenStreetMap एवं सत्यापित क्षेत्रीय केंद्र',
    locationConfirmed: '✓ नज़दीकी डॉक्टर नियुक्ति के लिए मरीज़ का स्थान पुष्ट हो गया।',
    step2Title: 'रेटिना फ़ोटो',
    step2Hint: 'सामने खड़े होने पर भी मरीज़ की दाईं और बाईं आँख सही पहचानें।',
    consentTitle: 'सहमति और सबमिशन',
    consentText: 'मैं पुष्टि करता/करती हूँ कि मरीज़ ने इस स्क्रीनिंग और नियुक्त डॉक्टर द्वारा डेटा समीक्षा के लिए सहमति दी है।',
    consentRequiredTag: '(अनिवार्य)',
    submitBtn: 'जमा करें और जाँचें ↗',
    submittingBtn: 'जमा और विश्लेषण हो रहा है…',
    submitNote: 'जमा करते समय फ़ोटो गुणवत्ता जाँच होती है। AI नतीजों की डॉक्टर समीक्षा अनिवार्य है।',
    loadingSteps: [
      'रेटिना फ़ोटो सुरक्षित रूप से अपलोड हो रही हैं…',
      'फ़ाइल और मरीज़ विवरण की जाँच हो रही है…',
      'फ़ोकस, रोशनी और रेटिना क्षेत्र की जाँच…',
      'AI मॉडल के लिए फ़ोटो तैयार हो रही है…',
      'डायबिटिक रेटिनोपैथी ग्रेड का अनुमान…',
      'Grad-CAM दृश्य तैयार हो रहा है…',
      'रिपोर्ट सहेजकर डॉक्टर को सौंपा जा रहा है…',
    ],

    errGeoUnsupported: 'आपका ब्राउज़र लोकेशन समर्थन नहीं करता। कृपया गाँव का नाम टाइप करें।',
    errGeoDenied: 'लोकेशन अनुमति अस्वीकार हुई। अनुमति दें या गाँव का नाम टाइप करें।',
    errGeoUnavailable: 'GPS स्थान उपलब्ध नहीं है। कृपया गाँव का नाम टाइप करें।',
    errGeoTimeout: 'लोकेशन अनुरोध का समय समाप्त हुआ। दोबारा प्रयास करें या गाँव का नाम लिखें।',
    errGeoGeneric: 'डिवाइस लोकेशन प्राप्त नहीं हो सकी।',
    errGeoLookupShort: 'पहले पूरा स्थान या गाँव का नाम दर्ज करें।',
    errGeoNoMatch: 'कोई मिलता स्थान नहीं मिला। ज़िला/राज्य जोड़कर फिर खोजें।',
    errGeoForbidden: 'अनुमति नहीं: यह सत्र स्वास्थ्य कार्यकर्ता खाता नहीं है। साइन आउट करके पुनः लॉगिन करें।',
    errGeoLookupFail: 'स्थान खोज विफल हुई।',
    errConsentRequired: 'मरीज़ की सहमति अनिवार्य है।',
    errPlaceRequired: 'जमा करने से पहले मरीज़ का गाँव खोजकर चुनें।',
    errEmailInvalid: 'बिना स्पेस के सही मरीज़ ईमेल दर्ज करें।',
    errEmailConsentRequired: 'ईमेल सहमति बॉक्स चुनें या ईमेल फ़ील्ड खाली करें।',
    errSubmitFailed: 'सबमिशन विफल हुआ।',
    errPdfFailed: 'PDF डाउनलोड विफल हुआ। कृपया पुनः प्रयास करें।',
    errCaseOpenFailed: 'केस नहीं खुल सका।',
    errLoadCases: 'केस लोड नहीं हो सके।',

    eyesCapturedLabel: 'ली गई आँखें',
    modeBoth: 'दोनों आँखें',
    modeRight: 'केवल दाईं आँख',
    modeLeft: 'केवल बाईं आँख',
    rightEyeLabel: 'दाईं आँख (OD)',
    leftEyeLabel: 'बाईं आँख (OS)',
    rightWord: 'दाईं',
    leftWord: 'बाईं',
    missingEyeReason: side => `${side} आँख की फ़ोटो क्यों नहीं है?`,
    photosSelected: (s, tot) => `${tot} में से ${s} फ़ोटो चुनी गईं। पुष्टि से पहले आँख का लेबल और मरीज़ जाँचें।`,
    chooseEyeAria: side => `${side} आँख की फ़ोटो चुनें`,
    processingPhoto: 'प्रोसेस हो रहा है…',
    replacePhoto: 'फ़ोटो बदलें',
    dropOrSelect: 'फ़ोटो डालें या चुनें',
    fileHint: 'JPEG या PNG, अधिकतम 15 MB',
    takePhoto: 'फ़ोटो लें',
    takeEyeAria: side => `${side} आँख की फ़ोटो लें`,
    enhanceImage: 'फ़ोटो बेहतर करें',
    useEnhancedLabel: 'मूल फ़ोटो के नीचे बेहतर की गई फ़ोटो का उपयोग करें। मूल फ़ोटो सुरक्षित रहेगी।',
    swapEyesBtn: 'दाईं और बाईं बदलें',
    filenameConflict: sidesText => `फ़ाइल नाम ${sidesText} आँख से मेल नहीं खाता। फ़ोटो बदलें या सत्यापन कारण लिखें।`,
    captureConfirmationNote: 'जमा करने या सहेजने से आप पुष्टि करते हैं कि आपने रिकॉर्ड से मरीज़ और आँख के लेबल की जाँच की है।',
    errFileFormat: '15 MB तक की JPEG या PNG फ़ोटो चुनें।',
    errDuplicateEye: 'यह फ़ोटो दूसरी आँख के स्लॉट में पहले से है। अलग फ़ोटो चुनें।',
    errCannotOpenImage: 'यह फ़ोटो नहीं खुल सकी।',
    errEnhanceFailed: 'फ़ोटो सुधार विफल हुआ।',
    errRetakeSuffix: 'इस फ़ोटो को दोबारा लें।',
    errConfirmEyesFirst: 'पहले मरीज़ और आँख के लेबल की पुष्टि करें।',
    errAddEyePhoto: side => `${side} आँख की फ़ोटो जोड़ें।`,

    caseDetailAria: 'केस विवरण',
    voiceAlertTitle: 'वॉइस ट्राइएज अलर्ट',
    voiceAlertUrgent: 'प्राथमिकता समीक्षा: स्क्रीनिंग ने यह मामला डॉक्टर की समीक्षा के लिए चिह्नित किया है।',
    voiceAlertUncertain: 'प्राथमिकता समीक्षा: AI विश्वास कम या अनिश्चित है। डॉक्टर को भेजा गया।',
    voiceAlertRoutine: 'सामान्य समीक्षा: मॉडल ने रेटिना में संभावित बदलाव चिह्नित किए हैं। डॉक्टर स्कैन की समीक्षा करेंगे।',
    voiceAlertNormal: 'सामान्य समीक्षा: स्कैन जाँच के लिए डॉक्टर को भेजा गया है।',
    modelScoreLabel: 'मॉडल स्कोर',
    placeholderScoreLabel: 'उदाहरण स्कोर',
    realModelNotice: () => 'AI स्क्रीनिंग सहायता — डॉक्टर समीक्षा आवश्यक; यह निदान नहीं है।',
    legacyModelNotice: 'पुराना नमूना आउटपुट। ये नैदानिक अनुमान नहीं हैं।',
    selectRetinalImageAria: 'रेटिना छवि चुनें',
    singleEyeNote: r => `केवल एक आँख। ${r}`,
    overrideNote: r => `ऑपरेटर लेबल जाँच — ${r}`,
    simulatedNoPhoto: 'सिम्युलेटेड केस। कोई फ़ोटो या गुणवत्ता जाँच नहीं हुई।',
    enhancedForInference: v => `विश्लेषण हेतु बेहतर फ़ोटो · ${v}`,
    originalForInference: 'विश्लेषण हेतु मूल फ़ोटो',
    immutableOriginal: 'मूल फ़ोटो · ऑडिट के लिए सुरक्षित',
    preparingAttention: 'AI ध्यान दृश्य तैयार हो रहा है…',
    gradcamLegendAria: 'Grad-CAM प्रभाव संकेत',
    gradcamHighest: 'सर्वाधिक',
    gradcamHigh: 'उच्च',
    gradcamSupporting: 'सहायक',
    gradcamLegacyStrong: 'प्रबल प्रभाव',
    gradcamCaptionTitle: 'अनुमानित-ग्रेड ध्यान',
    gradcamCaptionTiered: 'रंग केवल सापेक्ष प्रभाव दिखाते हैं, रोग की गंभीरता नहीं।',
    gradcamCaptionLegacy: 'रेखा प्रबल प्रभाव दिखाती है, रोग की गंभीरता नहीं।',
    gradcamGuideTitle: 'सत्यापन मार्गदर्शिका',
    gradcamGuideText: 'देखें कि ध्यान रेटिना के भीतर है या नहीं। मूल फ़ोटो और डॉक्टर आकलन से तुलना करें।',
    legacyHeatmapCaption: 'पुराना चित्र · रोग प्रमाण नहीं',
    predictedGradeKicker: 'मॉडल-अनुमानित स्क्रीनिंग ग्रेड',
    placeholderGradeKicker: 'नमूना ग्रेड',
    gradeWord: g => `ग्रेड ${g}`,
    modelConfidenceLabel: cal => `मॉडल विश्वास${cal ? ' (समायोजित)' : ' (असमायोजित)'}`,
    dummyConfidenceLabel: 'डमी विश्वास',
    lesionAwareActive: v => `लीज़न-अवेयर ग्रेडिंग: सक्रिय (${v})`,
    lesionAwareInactive: 'लीज़न-अवेयर ग्रेडिंग: सक्रिय नहीं; Grad-CAM ग्रेड नहीं निकालता',
    doctorDecision: 'डॉक्टर निर्णय',
    mobileField: 'मोबाइल',
    emailField: 'मरीज़ ईमेल',
    notSet: 'सेट नहीं',
    addEmail: 'ईमेल जोड़ें',
    yearsShort: n => `${n} वर्ष`,
    assignedDoctor: 'नियुक्त डॉक्टर',
    forwardedField: 'फ़ॉरवर्ड',
    forwardedCountText: n => `${n} बार फ़ॉरवर्ड किया गया`,
    forwardedSingleText: 'स्वास्थ्य कार्यकर्ता द्वारा फ़ॉरवर्ड',
    transferredField: 'स्थानांतरित',
    transferredFromText: name => `${name} से स्थानांतरित`,
    routingField: 'रूटिंग',
    distanceField: 'नियुक्ति दूरी',
    distanceValue: km => `मरीज़ के स्थान से ${km} किमी`,
    imageLoading: 'चित्र लोड हो रहा है…',
    workspaceLoading: 'आपका कार्यक्षेत्र खुल रहा है…',
    workspaceError: 'आपका कार्यक्षेत्र नहीं खुल सका',
    historyEvents: {
      forwarded: 'आगे भेजा गया',
      transfer_requested: 'स्थानांतरण का अनुरोध',
      transfer_accepted: 'स्थानांतरण स्वीकार किया गया',
      transfer_declined: 'स्थानांतरण अस्वीकार किया गया',
      transfer_cancelled: 'स्थानांतरण रद्द किया गया',
      transfer_expired: 'स्थानांतरण की अवधि समाप्त',
      doctor_assigned: 'डॉक्टर नियुक्त',
      submitted: 'जमा किया गया',
      email_notification: 'ईमेल अपडेट',
      email_opt_out: 'ईमेल अपडेट बंद',
      patient_contact_updated: 'संपर्क विवरण बदला गया',
      second_opinion: 'दूसरी राय',
      specialist_needed: 'विशेषज्ञ की आवश्यकता',
      overloaded: 'कतार भरी हुई है',
      unavailable: 'अनुपलब्ध',
    },
    caseHistoryLabel: 'केस इतिहास · फ़ॉरवर्ड, स्थानांतरण व ईमेल',
    qcSummary: 'फ़ोटो गुणवत्ता जानकारी',
    qcBlur: 'ब्लर स्कोर',
    qcBrightness: 'चमक',
    qcCircle: 'वृत्त कवरेज',
    qcMessage: 'संदेश',
    clinicalNote: 'क्लिनिकल नोट',
    referralNote: 'रेफ़रल नोट',
    downloadPdfBtn: 'PDF रिपोर्ट डाउनलोड ↓',
    forwardCaseBtn: 'केस फ़ॉरवर्ड करें ↗',
    ageMeta: age => `उम्र ${age}`,
    uncertainShort: 'अनिश्चित',
    priorityShort: 'प्राथमिकता',
    doctorShort: 'डॉक्टर',
    aiShort: 'AI',

    scoreUncertainHeading: 'अनिश्चित अनुमान। स्वतंत्र रूप से समीक्षा करें।',
    scoreSummaryTitle: 'मॉडल कितना निश्चित है?',
    scoreCalibrated: 'IDRiD टेम्परेचर स्केलिंग',
    scoreUncalibrated: 'असमायोजित मॉडल',
    scoreRawPrefix: 'रॉ',
    scoreGap: pts => `शीर्ष ग्रेड के बीच अंतर · ${pts} प्रतिशत अंक`,
    scoreEntropy: val => `सामान्यीकृत एंट्रॉपी · ${val} / 1`,
    scoreDisclaimer: 'कम अंतर या अधिक एंट्रॉपी का अर्थ अधिक अनिश्चितता है। उच्च स्कोर भी गलत हो सकता है।',
    scoreReasons: {
      very_low_score: 'बहुत कम मॉडल विश्वास',
      low_score: 'कम मॉडल विश्वास',
      low_raw_score: 'स्केलिंग से पहले कम विश्वास',
      close_grades: 'दो ग्रेड के स्कोर बहुत पास',
      diffuse_probabilities: 'स्कोर कई ग्रेड में बंटे हैं',
    },

    forwardTitle: 'केस फ़ॉरवर्ड करें',
    forwardSubtitle: 'इस लंबित केस के लिए दूसरा डॉक्टर चुनें',
    forwardAria: 'डॉक्टर को केस फ़ॉरवर्ड करें',
    forwardPatient: 'मरीज़',
    forwardAiGrade: 'AI ग्रेड',
    forwardLocationMissing: 'मरीज़ का स्थान उपलब्ध नहीं — दूरी अनुपलब्ध है। डॉक्टर वर्णानुक्रम में सूचीबद्ध हैं।',
    forwardLoading: 'नज़दीकी डॉक्टर लोड हो रहे हैं…',
    forwardLoadError: 'डॉक्टर लोड नहीं हो सके।',
    forwardRecommended: 'अनुशंसित · सबसे नज़दीक',
    forwardCurrent: 'वर्तमान में नियुक्त',
    forwardBusy: 'व्यस्त',
    forwardDistanceUnavailable: 'दूरी उपलब्ध नहीं',
    forwardDistanceKm: km => `मरीज़ से ${km} किमी`,
    forwardPendingCount: n => `${n} लंबित`,
    forwardReasonLabel: 'कारण (वैकल्पिक)',
    forwardReasonPlaceholder: 'आप यह केस क्यों फ़ॉरवर्ड कर रहे हैं?',
    forwardConfirmBtn: 'फ़ॉरवर्ड की पुष्टि करें',
    forwardConfirming: 'फ़ॉरवर्ड हो रहा है…',
    forwardFailed: 'फ़ॉरवर्ड विफल हुआ।',

    profileTitle: 'मेरी प्रोफ़ाइल',
    profileSubtitle: 'आपके केंद्र का विवरण और स्थान केस को सही डॉक्टर तक पहुँचाता है।',
    profileTag: 'केंद्र व स्थान',
    profileSaving: 'प्रोफ़ाइल सहेजी जा रही है…',
    profileLocating: 'वर्तमान स्थान खोजा जा रहा है…',
    profileCentreLegend: 'केंद्र विवरण',
    profileFullName: 'पूरा नाम *',
    profileClinic: 'प्राथमिक स्वास्थ्य केंद्र / क्लिनिक *',
    profileCity: 'शहर *',
    profileRegion: 'राज्य / क्षेत्र *',
    profileDesignation: 'पद / भूमिका',
    profileDesignationPlaceholder: 'उदा: प्राथमिक देखभाल, सामुदायिक स्वास्थ्य',
    profilePhone: 'संपर्क फ़ोन',
    profileLocationLegend: 'केस रूटिंग हेतु केंद्र स्थान',
    profileLocationExplain: 'आपके केंद्र से जमा नए केस इन निर्देशांकों के आधार पर नज़दीकी अस्पतालों के डॉक्टरों को सौंपे जाते हैं।',
    profileLat: 'अक्षांश (Latitude) *',
    profileLon: 'देशांतर (Longitude) *',
    profileUseLocation: 'मेरा वर्तमान स्थान उपयोग करें',
    profileFindingLocation: 'स्थान खोज रहा है…',
    profileLocationNote: 'इसका उपयोग केवल स्वास्थ्य केंद्र पर रहते हुए करें।',
    profileSaved: 'प्रोफ़ाइल सहेजी गई। नई स्क्रीनिंग आपके अपडेट स्थान का उपयोग करेंगी।',
    profileSaveBtn: 'प्रोफ़ाइल सहेजें',
    profileSavingBtn: 'सहेज रहा है…',
    profileSaveNote: 'पुराने केस के पिछले रेफ़रल रिकॉर्ड सुरक्षित रहते हैं।',
    profileErrSave: 'प्रोफ़ाइल सहेजी नहीं जा सकी।',
    profileErrGeoUnavailable: 'लोकेशन उपलब्ध नहीं है। निर्देशांक स्वयं दर्ज करें।',
    profileErrGeoFailed: 'लोकेशन नहीं मिल सकी। अनुमति दें या निर्देशांक स्वयं दर्ज करें।',

    a11yCardLegend: 'भाषा, आवाज़ और त्वरित गाइड',
    a11yCardExplain: 'अंग्रेज़ी, तेलुगु और हिन्दी के बीच बदलें। वॉइस अलर्ट से फ़ोटो गुणवत्ता और नतीजों को आसानी से सुना जा सकता है।',
    a11yLanguageHeading: 'ऐप भाषा',
    a11yVoiceHeading: 'वॉइस गाइडेंस (Text-to-Speech)',
    a11yVoiceStatusLabel: 'सक्रिय वॉइस इंजन',
    a11yPreviewHeading: 'वॉइस अलर्ट जाँचें',
    a11yPreviewPhrases: [
      { id: 'qc_blur', label: 'धुंधली फ़ोटो' },
      { id: 'qc_dark', label: 'अंधेरी फ़ोटो' },
      { id: 'net_offline', label: 'ऑफ़लाइन अलर्ट' },
      { id: 'result_urgent', label: 'अत्यावश्यक DR' },
      { id: 'result_uncertain', label: 'अनिश्चित अलर्ट' },
      { id: 'result_normal', label: 'सामान्य परिणाम' },
    ],
    a11yOnboardingHeading: 'त्वरित ऑनबोर्डिंग गाइड',
    a11yOnboardingDesc: 'अपनी चुनी हुई भाषा में 5-चरणीय गाइड को कभी भी दोबारा देखें।',

    onboardingAria: 'त्वरित ऑनबोर्डिंग गाइड',
    referralSlip: 'रेफ़रल पर्ची डाउनलोड करें',
    referralDestination: 'सीधी दूरी के अनुसार सूची का सबसे नज़दीकी नेत्र अस्पताल',
    referralSlipError: 'रेफ़रल पर्ची डाउनलोड नहीं हुई। फिर से प्रयास करें।',
    onboardingStepCounter: (c, tot) => `चरण ${c} / ${tot}`,
    onboardingSkip: 'गाइड छोड़ें',
    onboardingBack: 'पीछे',
    onboardingNext: 'अगला चरण',
    onboardingFinish: 'स्क्रीनिंग शुरू करें',
    onboardingSteps: [
      {
        phraseId: 'onboarding_1',
        icon: '🌐',
        title: 'अपनी भाषा और आवाज़ चुनें',
        body: 'कभी भी हिन्दी, तेलुगु या अंग्रेज़ी में बदलें। गुणवत्ता चेतावनी या स्क्रीनिंग अलर्ट सुनने के लिए सुनें दबाएँ।',
        tip: 'आपकी पसंद इस फ़ोन पर अपने-आप सहेजी जाती है।',
      },
      {
        phraseId: 'onboarding_2',
        icon: '📍',
        title: 'मरीज़ का विवरण व गाँव दर्ज करें',
        body: 'नाम, मोबाइल, उम्र और मधुमेह अवधि भरें। “वर्तमान स्थान” दबाएँ या गाँव खोजें।',
        tip: 'इससे नज़दीकी नेत्र डॉक्टर अपने-आप नियुक्त हो जाता है।',
      },
      {
        phraseId: 'onboarding_3',
        icon: '👁️',
        title: 'दाईं (OD) और बाईं (OS) आँख की फ़ोटो लें',
        body: 'पीछे के कैमरे से साफ़ JPEG/PNG फ़ोटो (15 MB तक) लें और दोनों आँख के लेबल ध्यान से जाँचें।',
        tip: 'सामने खड़े होने पर भी मरीज़ की दाईं और बाईं आँख ही चुनें।',
      },
      {
        phraseId: 'onboarding_4',
        icon: '🔊',
        title: 'फ़ोटो गुणवत्ता चेतावनियाँ सुनें',
        body: 'धुंधली, अंधेरी या कटी फ़ोटो दोबारा लेने के लिए स्क्रीन पर दिए निर्देश देखें। चेतावनी सुनने के लिए सुनें दबाएँ।',
        tip: 'धुंधली फ़ोटो हमेशा दोबारा लेनी चाहिए।',
      },
      {
        phraseId: 'onboarding_5',
        icon: '✅',
        title: 'जमा करें, सुनें और फ़ॉलो-अप करें',
        body: 'मरीज़ सहमति पुष्ट करके जमा करें। वॉइस ट्राइएज सुनें, PDF डाउनलोड करें या दूसरे डॉक्टर को फ़ॉरवर्ड करें।',
        tip: 'याद रखें: यह स्क्रीनिंग सहायता है। अंतिम निर्णय डॉक्टर का होता है।',
      },
    ],
  },
};
