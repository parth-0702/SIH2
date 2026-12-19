import { useI18n } from './I18nContext';
import type { Lang } from './translations';

export interface R1Strings {
  // Pseudonymous ID
  pseudoIdLabel: string;
  pseudoIdHint: string;
  generateIdBtn: string;
  generateIdAria: string;

  // Offline capture panel
  offlineTitle: string;
  offlineYouAreOffline: string;
  offlineReadyMsg: string;
  offlineSetupPrompt: string;
  offlineRefreshBtn: string;
  offlineEnableBtn: string;
  offlineModalTitle: string;
  offlineModalDesc: string;
  offlineDownloading: string;
  offlineDownloadBtn: string;
  savedCapturesTitle: (count: number) => string;
  needsAttention: string;
  pendingSync: string;
  reviewCaptureBtn: string;
  syncNowBtn: string;
  syncingBtn: string;
  saveForSyncBtn: string;
  closeQueuedBtn: string;
  offlineVillageNote: string;
  offlineSubmitNote: string;
  offlineEnableFirstErr: string;
  offlineRetakeErr: string;
  offlineSavedMsg: string;
  offlineSyncedMsg: (count: number) => string;
  offlineRetryMsg: string;
  offlineQueueErr: string;
  offlineCheckBeforeSync: string;
  offlineSetupFailed: string;

  // Quality feedback
  qcPassOnDevice: string;
  qcIssuesMap: Record<string, string>;

  // Live camera viewfinder
  openLiveCamBtn: string;
  liveCamTitle: (eyeLabel: string) => string;
  liveCamHint: string;
  liveCamStarting: string;
  liveCamChecking: string;
  liveCamFocus: string;
  liveCamBrightness: string;
  liveCamField: string;
  liveCamReady: string;
  liveCamCapture: string;
  liveCamClose: string;
  liveCamDenied: string;
  liveCamUnavailable: string;
}

export const R1_STRINGS: Record<Lang, R1Strings> = {
  en: {
    pseudoIdLabel: 'Pseudonymous Patient ID *',
    pseudoIdHint: 'Use an assigned or generated code, without a name, phone number, or Aadhaar.',
    generateIdBtn: 'Generate ID',
    generateIdAria: 'Generate random pseudonymous patient ID',

    offlineTitle: 'Offline capture',
    offlineYouAreOffline: 'You’re offline.',
    offlineReadyMsg: 'Ready for offline capture.',
    offlineSetupPrompt: 'Set up this browser to capture and check images offline.',
    offlineRefreshBtn: 'Refresh offline files',
    offlineEnableBtn: 'Enable offline capture',
    offlineModalTitle: 'Enable offline capture on this device',
    offlineModalDesc: 'Download the capture screen and image-quality checks. Pending screenings stay in this browser until uploaded.',
    offlineDownloading: 'Downloading…',
    offlineDownloadBtn: 'Download offline files',
    savedCapturesTitle: n => `Saved captures (${n})`,
    needsAttention: 'Needs attention',
    pendingSync: 'Pending sync',
    reviewCaptureBtn: 'Review capture',
    syncNowBtn: 'Sync now',
    syncingBtn: 'Syncing…',
    saveForSyncBtn: 'Save for sync',
    closeQueuedBtn: 'Close queued capture',
    offlineVillageNote: 'Enter the village name. The app will look it up when syncing.',
    offlineSubmitNote: 'Capture quality is checked on this device. Grading and doctor review happen after upload.',
    offlineEnableFirstErr: 'Enable offline capture while connected first.',
    offlineRetakeErr: 'Retake any photos that failed the on-device quality checks before saving offline.',
    offlineSavedMsg: 'Capture saved on this device. It will upload when the server is reachable.',
    offlineSyncedMsg: n => `${n} ${n === 1 ? 'capture synced' : 'captures synced'}.`,
    offlineRetryMsg: 'Upload will retry when the server is reachable.',
    offlineQueueErr: 'Could not access the offline queue. Try again from this browser.',
    offlineCheckBeforeSync: 'Check this capture before syncing.',
    offlineSetupFailed: 'Offline setup failed.',

    qcPassOnDevice: 'Passes on-device focus, lighting and field checks.',
    qcIssuesMap: {
      'Capture at least 128 × 128 pixels.': 'Capture at least 128 × 128 pixels.',
      'Too blurry. Refocus the camera and hold it steady.': 'Too blurry. Refocus the camera and hold it steady.',
      'Too dark. Adjust the illumination.': 'Too dark. Adjust the illumination.',
      'Too bright or too much glare. Reduce the illumination.': 'Too bright or too much glare. Reduce the illumination.',
      'Too little of the retinal field is visible. Centre and capture the full field.': 'Too little of the retinal field is visible. Centre and capture the full field.',
    },

    openLiveCamBtn: 'Open live camera',
    liveCamTitle: eye => `Live camera — ${eye}`,
    liveCamHint: 'Centre the retina inside the circle and wait until all checks turn green.',
    liveCamStarting: 'Starting camera…',
    liveCamChecking: 'Checking focus, brightness and field…',
    liveCamFocus: 'Focus',
    liveCamBrightness: 'Brightness',
    liveCamField: 'Field',
    liveCamReady: 'Good quality — ready to capture.',
    liveCamCapture: 'Capture photo',
    liveCamClose: 'Use file upload instead',
    liveCamDenied: 'Camera permission was denied. Allow camera access or use Take photo / file upload.',
    liveCamUnavailable: 'Live camera is unavailable in this browser. Use Take photo or file upload instead.',
  },

  te: {
    pseudoIdLabel: 'రోగి కోడ్ (Pseudonymous Patient ID) *',
    pseudoIdHint: 'పేరు, ఫోన్ నంబర్ లేదా ఆధార్ లేకుండా కేటాయించిన లేదా రూపొందించిన కోడ్‌ను వాడండి.',
    generateIdBtn: 'కోడ్ రూపొందించు',
    generateIdAria: 'యాదృచ్ఛిక రోగి కోడ్ రూపొందించండి',

    offlineTitle: 'ఆఫ్‌లైన్ క్యాప్చర్',
    offlineYouAreOffline: 'మీరు ఆఫ్‌లైన్‌లో ఉన్నారు.',
    offlineReadyMsg: 'ఆఫ్‌లైన్ క్యాప్చర్‌కు సిద్ధంగా ఉంది.',
    offlineSetupPrompt: 'ఆఫ్‌లైన్‌లో ఫోటోలు తీయడానికి మరియు నాణ్యత తనిఖీ చేయడానికి ఈ బ్రౌజర్‌ను సిద్ధం చేయండి.',
    offlineRefreshBtn: 'ఆఫ్‌లైన్ ఫైళ్ళు రిఫ్రెష్ చేయి',
    offlineEnableBtn: 'ఆఫ్‌లైన్ క్యాప్చర్ ప్రారంభించు',
    offlineModalTitle: 'ఈ పరికరంలో ఆఫ్‌లైన్ క్యాప్చర్‌ను ప్రారంభించండి',
    offlineModalDesc: 'క్యాప్చర్ స్క్రీన్ మరియు నాణ్యత తనిఖీలను డౌన్‌లోడ్ చేయండి. పెండింగ్ కేసులు అప్‌లోడ్ అయ్యే వరకు ఈ బ్రౌజర్‌లోనే ఉంటాయి.',
    offlineDownloading: 'డౌన్‌లోడ్ అవుతోంది…',
    offlineDownloadBtn: 'ఆఫ్‌లైన్ ఫైళ్ళను డౌన్‌లోడ్ చేయి',
    savedCapturesTitle: n => `సేవ్ చేసిన క్యాప్చర్లు (${n})`,
    needsAttention: 'తనిఖీ అవసరం',
    pendingSync: 'సింక్ పెండింగ్',
    reviewCaptureBtn: 'క్యాప్చర్ సరిచూడండి',
    syncNowBtn: 'ఇప్పుడు సింక్ చేయి',
    syncingBtn: 'సింక్ అవుతోంది…',
    saveForSyncBtn: 'సింక్ కోసం సేవ్ చేయి',
    closeQueuedBtn: 'క్యూ క్యాప్చర్ మూసివేయి',
    offlineVillageNote: 'గ్రామం పేరు నమోదు చేయండి. సింక్ చేసేటప్పుడు యాప్ స్థానాన్ని వెతుకుతుంది.',
    offlineSubmitNote: 'ఫోటో నాణ్యత ఈ పరికరంలో తనిఖీ చేయబడుతుంది. గ్రేడింగ్ మరియు డాక్టర్ సమీక్ష అప్‌లోడ్ తర్వాత జరుగుతాయి.',
    offlineEnableFirstErr: 'ముందుగా ఇంటర్నెట్ ఉన్నప్పుడు ఆఫ్‌లైన్ క్యాప్చర్‌ను ప్రారంభించండి.',
    offlineRetakeErr: 'ఆఫ్‌లైన్‌లో సేవ్ చేసే ముందు నాణ్యత తనిఖీలో విఫలమైన ఫోటోలను మళ్ళీ తీయండి.',
    offlineSavedMsg: 'క్యాప్చర్ ఈ పరికరంలో సేవ్ చేయబడింది. సర్వర్ అందుబాటులోకి వచ్చినప్పుడు అప్‌లోడ్ అవుతుంది.',
    offlineSyncedMsg: n => `${n} క్యాప్చర్${n === 1 ? '' : 'లు'} సింక్ చేయబడ్డాయి.`,
    offlineRetryMsg: 'సర్వర్ అందుబాటులోకి వచ్చినప్పుడు అప్‌లోడ్ మళ్ళీ ప్రయత్నిస్తుంది.',
    offlineQueueErr: 'ఆఫ్‌లైన్ క్యూను తెరవలేకపోయాము. మళ్ళీ ప్రయత్నించండి.',
    offlineCheckBeforeSync: 'సింక్ చేసే ముందు ఈ క్యాప్చర్‌ను సరిచూడండి.',
    offlineSetupFailed: 'ఆఫ్‌లైన్ సెటప్ విఫలమైంది.',

    qcPassOnDevice: 'ఫోకస్, వెలుతురు మరియు రెటీనా పరిధి తనిఖీలు పాస్ అయ్యాయి.',
    qcIssuesMap: {
      'Capture at least 128 × 128 pixels.': 'కనీసం 128 × 128 పిక్సెల్స్ ఉన్న ఫోటోను తీయండి.',
      'Too blurry. Refocus the camera and hold it steady.': 'ఫోటో మసకగా ఉంది. కెమెరాను స్థిరంగా పట్టుకుని మళ్ళీ తీయండి.',
      'Too dark. Adjust the illumination.': 'ఫోటో చాలా చీకటిగా ఉంది. వెలుతురు పెంచి మళ్ళీ తీయండి.',
      'Too bright or too much glare. Reduce the illumination.': 'ఫోటో చాలా ప్రకాశవంతంగా ఉంది. వెలుతురు తగ్గించి మళ్ళీ తీయండి.',
      'Too little of the retinal field is visible. Centre and capture the full field.': 'రెటీనా పూర్తిగా కనిపించడం లేదు. మధ్యలో ఉంచి మళ్ళీ తీయండి.',
    },

    openLiveCamBtn: 'లైవ్ కెమెరా తెరవండి',
    liveCamTitle: eye => `లైవ్ కెమెరా — ${eye}`,
    liveCamHint: 'రెటీనాను వృత్తం మధ్యలో ఉంచి, అన్ని సూచికలు ఆకుపచ్చగా మారే వరకు ఆగండి.',
    liveCamStarting: 'కెమెరా ప్రారంభమవుతోంది…',
    liveCamChecking: 'ఫోకస్, వెలుతురు మరియు పరిధిని తనిఖీ చేస్తోంది…',
    liveCamFocus: 'ఫోకస్',
    liveCamBrightness: 'వెలుతురు',
    liveCamField: 'పరిధి',
    liveCamReady: 'నాణ్యత బాగుంది — ఫోటో తీయడానికి సిద్ధం.',
    liveCamCapture: 'ఫోటో తీయండి',
    liveCamClose: 'ఫైల్ అప్‌లోడ్ వాడండి',
    liveCamDenied: 'కెమెరా అనుమతి నిరాకరించబడింది. అనుమతి ఇవ్వండి లేదా ఫైల్ అప్‌లోడ్ వాడండి.',
    liveCamUnavailable: 'ఈ బ్రౌజర్‌లో లైవ్ కెమెరా అందుబాటులో లేదు. ఫోటో తీయండి లేదా ఫైల్ అప్‌లోడ్ వాడండి.',
  },

  hi: {
    pseudoIdLabel: 'मरीज़ कोड (Pseudonymous Patient ID) *',
    pseudoIdHint: 'नाम, फ़ोन नंबर या आधार के बिना असाइन किया हुआ या जनरेट किया हुआ कोड दर्ज करें।',
    generateIdBtn: 'कोड बनाएँ',
    generateIdAria: 'यादृच्छिक मरीज़ कोड बनाएँ',

    offlineTitle: 'ऑफ़लाइन कैप्चर',
    offlineYouAreOffline: 'आप ऑफ़लाइन हैं।',
    offlineReadyMsg: 'ऑफ़लाइन कैप्चर के लिए तैयार है।',
    offlineSetupPrompt: 'ऑफ़लाइन फ़ोटो लेने और गुणवत्ता जाँचने के लिए इस ब्राउज़र को सेटअप करें।',
    offlineRefreshBtn: 'ऑफ़लाइन फ़ाइलें रीफ़्रेश करें',
    offlineEnableBtn: 'ऑफ़लाइन कैप्चर चालू करें',
    offlineModalTitle: 'इस डिवाइस पर ऑफ़लाइन कैप्चर चालू करें',
    offlineModalDesc: 'कैप्चर स्क्रीन और गुणवत्ता जाँच डाउनलोड करें। लंबित स्क्रीनिंग अपलोड होने तक इसी ब्राउज़र में रहेंगी।',
    offlineDownloading: 'डाउनलोड हो रहा है…',
    offlineDownloadBtn: 'ऑफ़लाइन फ़ाइलें डाउनलोड करें',
    savedCapturesTitle: n => `सहेजे गए कैप्चर (${n})`,
    needsAttention: 'ध्यान आवश्यक',
    pendingSync: 'सिंक लंबित',
    reviewCaptureBtn: 'कैप्चर देखें',
    syncNowBtn: 'अभी सिंक करें',
    syncingBtn: 'सिंक हो रहा है…',
    saveForSyncBtn: 'सिंक के लिए सहेजें',
    closeQueuedBtn: 'कतार कैप्चर बंद करें',
    offlineVillageNote: 'गाँव का नाम लिखें। सिंक करते समय ऐप स्थान खोज लेगा।',
    offlineSubmitNote: 'फ़ोटो गुणवत्ता इसी डिवाइस पर जाँची जाती है। ग्रेडिंग और डॉक्टर समीक्षा अपलोड के बाद होगी।',
    offlineEnableFirstErr: 'पहले इंटरनेट चालू रहते हुए ऑफ़लाइन कैप्चर चालू करें।',
    offlineRetakeErr: 'ऑफ़लाइन सहेजने से पहले गुणवत्ता जाँच में असफल फ़ोटो दोबारा लें।',
    offlineSavedMsg: 'कैप्चर इस डिवाइस पर सहेजा गया। सर्वर उपलब्ध होने पर अपलोड होगा।',
    offlineSyncedMsg: n => `${n} कैप्चर सिंक हो ${n === 1 ? 'गया' : 'गए'}।`,
    offlineRetryMsg: 'सर्वर उपलब्ध होने पर अपलोड फिर से प्रयास करेगा।',
    offlineQueueErr: 'ऑफ़लाइन कतार खुल नहीं सकी। इस ब्राउज़र में फिर कोशिश करें।',
    offlineCheckBeforeSync: 'सिंक से पहले इस कैप्चर को जाँचें।',
    offlineSetupFailed: 'ऑफ़लाइन सेटअप विफल हुआ।',

    qcPassOnDevice: 'फ़ोकस, रोशनी और रेटिना क्षेत्र की जाँच सफल।',
    qcIssuesMap: {
      'Capture at least 128 × 128 pixels.': 'कम से कम 128 × 128 पिक्सेल की फ़ोटो लें।',
      'Too blurry. Refocus the camera and hold it steady.': 'फ़ोटो धुंधली है। कैमरा स्थिर रखकर दोबारा फ़ोटो लें।',
      'Too dark. Adjust the illumination.': 'फ़ोटो बहुत अंधेरी है। रोशनी बढ़ाकर दोबारा लें।',
      'Too bright or too much glare. Reduce the illumination.': 'फ़ोटो बहुत चमकदार है। रोशनी कम करके दोबारा लें।',
      'Too little of the retinal field is visible. Centre and capture the full field.': 'रेटिना पूरा नहीं दिख रहा है। केंद्र में रखकर दोबारा फ़ोटो लें।',
    },

    openLiveCamBtn: 'लाइव कैमरा खोलें',
    liveCamTitle: eye => `लाइव कैमरा — ${eye}`,
    liveCamHint: 'रेटिना को गोले के बीच में रखें और सभी संकेतक हरे होने तक स्थिर रहें।',
    liveCamStarting: 'कैमरा शुरू हो रहा है…',
    liveCamChecking: 'फ़ोकस, रोशनी और क्षेत्र की जाँच…',
    liveCamFocus: 'फ़ोकस',
    liveCamBrightness: 'रोशनी',
    liveCamField: 'क्षेत्र',
    liveCamReady: 'गुणवत्ता अच्छी है — फ़ोटो लेने के लिए तैयार।',
    liveCamCapture: 'फ़ोटो लें',
    liveCamClose: 'फ़ाइल अपलोड का उपयोग करें',
    liveCamDenied: 'कैमरा अनुमति अस्वीकार हुई। अनुमति दें या फ़ाइल अपलोड का उपयोग करें।',
    liveCamUnavailable: 'इस ब्राउज़र में लाइव कैमरा उपलब्ध नहीं है। फ़ोटो लें या फ़ाइल अपलोड उपयोग करें।',
  },
};

export function useR1Strings(): R1Strings {
  const { lang } = useI18n();
  return R1_STRINGS[lang];
}
