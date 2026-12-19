import 'dart:async';
import 'dart:convert';
import 'package:flutter/widgets.dart';
import 'api.dart';

String uiWord(BuildContext context, String key) =>
    patientWords[Localizations.localeOf(context).languageCode]?[key] ??
    patientWords['en']?[key] ??
    key;

const patientWords = <String, Map<String, String>>{
  'en': {
    'home': 'Home',
    'eyes': 'Eye health',
    'records': 'Records',
    'activity': 'Activity',
    'profile': 'Profile',
    'home_title': 'Your care, clearly',
    'home_subtitle':
        'Doctor decisions and your own records stay clearly labelled.',
    'eyes_subtitle': 'Read your doctor’s eye decision',
    'records_subtitle': 'View and add observations',
    'activity_subtitle': 'View activity and step records',
    'profile_subtitle': 'Language, privacy and account',
    'plan_updated': 'Your plan was updated',
    'dismiss': 'Dismiss',
    'language': 'Language',
    'my_records': 'My records',
    'profile_title': 'Profile & privacy',
    'display_preferences': 'Display preferences',
    'import_steps': 'Import today from Health Connect',
    'steps_explanation':
        'To import steps, allow Activity Recognition and Health Connect read access to steps. Only today’s step total is read. Manual entries remain available.',
    'insufficient_information':
        'Insufficient information. Ask your doctor to decide.',
    'sign_in': 'Sign in',
    'activate': 'Activate',
    'reset_password': 'Reset password',
    'recover': 'Recover account',
    'email': 'Email address',
    'password': 'Password',
    'please_wait': 'Please wait…',
    'send_recovery': 'Send recovery link',
    'invitation': 'Have an invitation? Activate account',
    'forgot_password': 'Forgot password?',
    'back_to_sign_in': 'Back to sign in',
    'review_boundary':
        'Results appear only after a doctor completes the review.',
    'activation_token': 'Activation token from email',
    'reset_token': 'Reset token from email',
    'choose_password': 'Choose password (12+ characters)',
    'account_activated': 'Account activated. Sign in with your new password.',
    'password_changed': 'Password changed. Sign in with your new password.',
    'recovery_sent':
        'If your account exists, recovery instructions will be emailed.',
    'welcome': 'Your eye health and doctor approved care in one place.',
    'records_notice':
        'Your own notes and readings do not replace lab tests or advice from your doctor.',
    'activity_locked':
        'Ask your doctor which activity is safe. Your doctor has not given permission to exercise yet.',
    'last_sync': 'Last sync',
    'never_synced': 'Never synced from Health Connect',
    'save_entry': 'Save entry',
    'unit': 'Unit',
    'context': 'Context',
    'meal_type': 'Meal type',
    'notes': 'Notes (optional)',
    'source': 'Lab or source (required)',
    'text_size': 'Text size',
    'simple_screens': 'Simpler screens',
    'sign_out': 'Sign out',
    'latest_decision': 'Latest doctor decision',
    'no_review':
        'No doctor reviewed screening is linked yet. Ask your clinic about your invitation or case link.',
    'urgent_notice':
        'If you have new symptoms or urgent concerns, contact your care team. This app does not diagnose or change treatment.',
    'manage_reminders': 'Manage reminders',
    'doctor_plan': 'Doctor-approved plan',
    'screening_only': 'AI screening only',
    'eye_waiting':
        'Awaiting a doctor reviewed result. No AI result is shown as a diagnosis.',
    'doctor_activities': 'Activities your doctor approved',
    'activity_notice':
        'These are your own activity records. A step count does not mean an exercise is safe for you.',
    'glucose': 'Blood sugar',
    'hba1c': 'Average blood sugar (HbA1c)',
    'meal': 'Meal',
    'steps': 'Steps',
    'add': 'Add',
    'correct': 'Correct',
    'delete': 'Delete',
    'importing': 'Importing…',
    'step_count': 'Actual step count',
    'foods_portions': 'Foods and portions, comma separated',
    'measured_value': 'Measured value',
    'no_entries': 'No entries yet. Missing data is not a normal result.',
    'loading_records': 'Loading records…',
    'no_forms': 'No record forms are available in your current plan.',
    'watch_explanation': 'Watch your doctor’s explanation',
    'eye_reviewed': 'Reviewed by your doctor',
    'eye_referred': 'Referred for follow-up',
    'eye_doctor_grade': 'Doctor grade',
    'eye_review_details': 'Review details',
    'eye_retinal_photos': 'Retinal photos',
    'eye_loading': 'Loading eye health…',
    'eye_load_failed': 'Eye health could not be loaded',
    'walkthrough_title': 'Doctor’s explanation',
    'walkthrough_retry': 'Could not load explanation. Try again',
    'walkthrough_play': 'Play explanation',
    'walkthrough_pause': 'Pause explanation',
    'playback_speed': 'Speed',
    'walkthrough_doctor_video': 'Doctor video',
    'walkthrough_lipsync_ready': 'Lip-sync ready',
    'walkthrough_animated_photo': 'Animated photo',
    'walkthrough_animated_notice':
        'The photo moves with the doctor’s recorded voice. Mouth movements are approximate.',
    'walkthrough_video_preparing': 'Preparing video',
    'walkthrough_video_unavailable': 'Video unavailable',
    'walkthrough_voice_only': 'Voice + spots',
    'right_eye': 'Right eye',
    'left_eye': 'Left eye',
    'retinal_scan': 'Retinal scan',
    'walkthrough_video_notice':
        'The corner video uses AI lip-sync with the doctor’s consented photo and recorded voice. The doctor recorded the explanation and placed the markers.',
    'walkthrough_camera_notice':
        'Your doctor recorded this video and voice and placed the retinal markers. Tap the video to resize it or use the swap icon to move it.',
    'walkthrough_audio_notice':
        'Your doctor recorded the explanation and placed the retinal markers.',
  },
  'hi': {
    'home': 'होम',
    'eyes': 'आँखों का स्वास्थ्य',
    'records': 'रिकॉर्ड',
    'activity': 'गतिविधि',
    'profile': 'प्रोफ़ाइल',
    'home_title': 'आपकी देखभाल, स्पष्ट रूप से',
    'home_subtitle': 'डॉक्टर के निर्णय और आपके रिकॉर्ड अलग दिखते हैं।',
    'eyes_subtitle': 'डॉक्टर का आँखों संबंधी निर्णय पढ़ें',
    'records_subtitle': 'अपने माप देखें और दर्ज करें',
    'activity_subtitle': 'गतिविधि और कदम देखें',
    'profile_subtitle': 'भाषा, गोपनीयता और खाता',
    'plan_updated': 'आपकी योजना अपडेट हुई है',
    'dismiss': 'बंद करें',
    'language': 'भाषा',
    'my_records': 'मेरे रिकॉर्ड',
    'profile_title': 'प्रोफ़ाइल और गोपनीयता',
    'display_preferences': 'दिखाने की पसंद',
    'import_steps': 'Health Connect से आज के कदम लें',
    'steps_explanation':
        'कदम लेने के लिए गतिविधि पहचान और Health Connect में कदम पढ़ने की अनुमति दें। केवल आज का कुल पढ़ा जाता है। आप खुद भी दर्ज कर सकते हैं।',
    'insufficient_information':
        'पर्याप्त जानकारी नहीं है। अपने डॉक्टर से निर्णय लेने को कहें।',
    'sign_in': 'साइन इन',
    'activate': 'सक्रिय करें',
    'reset_password': 'पासवर्ड रीसेट',
    'recover': 'खाता वापस पाएँ',
    'email': 'ईमेल पता',
    'password': 'पासवर्ड',
    'please_wait': 'कृपया प्रतीक्षा करें…',
    'send_recovery': 'रिकवरी लिंक भेजें',
    'invitation': 'निमंत्रण मिला है? खाता सक्रिय करें',
    'forgot_password': 'पासवर्ड भूल गए?',
    'back_to_sign_in': 'साइन इन पर वापस जाएँ',
    'review_boundary':
        'डॉक्टर की समीक्षा पूरी होने के बाद ही परिणाम दिखते हैं।',
    'activation_token': 'ईमेल से सक्रियण कोड',
    'reset_token': 'ईमेल से रीसेट कोड',
    'choose_password': 'पासवर्ड चुनें (कम से कम 12 अक्षर)',
    'account_activated': 'खाता सक्रिय है। नए पासवर्ड से साइन इन करें।',
    'password_changed': 'पासवर्ड बदल गया। नए पासवर्ड से साइन इन करें।',
    'recovery_sent': 'खाता मौजूद होने पर रिकवरी निर्देश ईमेल किए जाएँगे।',
    'welcome':
        'आपकी आँखों का स्वास्थ्य और डॉक्टर द्वारा स्वीकृत देखभाल एक जगह।',
    'records_notice':
        'आपके दर्ज किए माप लैब जाँच या डॉक्टर के निर्णय का विकल्प नहीं हैं।',
    'activity_locked':
        'सुरक्षित गतिविधि के बारे में डॉक्टर से पूछें। गतिविधि की अनुमति दर्ज नहीं है।',
    'last_sync': 'पिछला सिंक',
    'never_synced': 'Health Connect से अभी सिंक नहीं हुआ',
    'save_entry': 'प्रविष्टि सहेजें',
    'unit': 'इकाई',
    'context': 'संदर्भ',
    'meal_type': 'भोजन का प्रकार',
    'notes': 'नोट (वैकल्पिक)',
    'source': 'लैब या स्रोत (आवश्यक)',
    'text_size': 'अक्षर आकार',
    'simple_screens': 'सरल स्क्रीन',
    'sign_out': 'साइन आउट',
    'latest_decision': 'डॉक्टर का नवीनतम निर्णय',
    'no_review':
        'डॉक्टर द्वारा समीक्षा की गई जाँच अभी नहीं जुड़ी है। निमंत्रण या केस लिंक के लिए क्लिनिक से पूछें।',
    'urgent_notice':
        'नए लक्षण या चिंता होने पर देखभाल टीम से संपर्क करें। यह ऐप निदान या उपचार नहीं बदलता।',
    'manage_reminders': 'अनुस्मारक प्रबंधित करें',
    'doctor_plan': 'डॉक्टर द्वारा स्वीकृत योजना',
    'screening_only': 'केवल AI जाँच',
    'eye_waiting':
        'डॉक्टर द्वारा समीक्षा किए गए परिणाम की प्रतीक्षा है। AI परिणाम निदान के रूप में नहीं दिखता।',
    'doctor_activities': 'डॉक्टर द्वारा स्वीकृत गतिविधियाँ',
    'activity_notice':
        'गतिविधि रिकॉर्ड आपके अवलोकन हैं। कदमों की संख्या चिकित्सा अनुमति नहीं है।',
    'glucose': 'ग्लूकोज़',
    'hba1c': 'लैब HbA1c',
    'meal': 'भोजन',
    'steps': 'कदम',
    'add': 'जोड़ें',
    'correct': 'सुधारें',
    'delete': 'हटाएँ',
    'importing': 'लिया जा रहा है…',
    'step_count': 'वास्तविक कदमों की संख्या',
    'foods_portions': 'खाद्य पदार्थ और मात्रा, अल्पविराम से अलग',
    'measured_value': 'मापा गया मान',
    'no_entries':
        'अभी कोई रिकॉर्ड नहीं है। जानकारी का न होना सामान्य परिणाम नहीं है।',
    'loading_records': 'रिकॉर्ड लोड हो रहे हैं…',
    'no_forms': 'मौजूदा योजना में रिकॉर्ड फॉर्म उपलब्ध नहीं हैं।',
  },
  'gu': {
    'home': 'હોમ',
    'eyes': 'આંખનું આરોગ્ય',
    'records': 'રેકોર્ડ',
    'activity': 'પ્રવૃત્તિ',
    'profile': 'પ્રોફાઇલ',
    'home_title': 'તમારી સંભાળ, સ્પષ્ટ રીતે',
    'home_subtitle': 'ડૉક્ટરના નિર્ણયો અને તમારા રેકોર્ડ અલગ દર્શાવાય છે.',
    'eyes_subtitle': 'ડૉક્ટરનો આંખનો નિર્ણય વાંચો',
    'records_subtitle': 'તમારા માપ જુઓ અને ઉમેરો',
    'activity_subtitle': 'પ્રવૃત્તિ અને પગલાં જુઓ',
    'profile_subtitle': 'ભાષા, ગોપનીયતા અને ખાતું',
    'plan_updated': 'તમારી યોજના અપડેટ થઈ છે',
    'dismiss': 'બંધ કરો',
    'language': 'ભાષા',
    'my_records': 'મારા રેકોર્ડ',
    'profile_title': 'પ્રોફાઇલ અને ગોપનીયતા',
    'display_preferences': 'ડિસ્પ્લે પસંદગીઓ',
    'import_steps': 'Health Connect માંથી આજનાં પગલાં લો',
    'steps_explanation':
        'પગલાં લેવા પ્રવૃત્તિ ઓળખ અને Health Connect માં પગલાં વાંચવાની મંજૂરી આપો. માત્ર આજનો કુલ આંક વાંચાય છે. જાતે પણ નોંધ કરી શકો છો.',
    'insufficient_information': 'પૂરતી માહિતી નથી. ડૉક્ટરને નિર્ણય લેવા કહો.',
    'sign_in': 'સાઇન ઇન',
    'activate': 'સક્રિય કરો',
    'reset_password': 'પાસવર્ડ રીસેટ',
    'recover': 'ખાતું પાછું મેળવો',
    'email': 'ઈમેલ સરનામું',
    'password': 'પાસવર્ડ',
    'please_wait': 'કૃપા કરીને રાહ જુઓ…',
    'send_recovery': 'રિકવરી લિંક મોકલો',
    'invitation': 'આમંત્રણ મળ્યું છે? ખાતું સક્રિય કરો',
    'forgot_password': 'પાસવર્ડ ભૂલી ગયા?',
    'back_to_sign_in': 'સાઇન ઇન પર પાછા જાઓ',
    'review_boundary': 'ડૉક્ટરની સમીક્ષા પછી જ પરિણામ બતાવવામાં આવે છે.',
    'activation_token': 'ઈમેલનો સક્રિયકરણ કોડ',
    'reset_token': 'ઈમેલનો રીસેટ કોડ',
    'choose_password': 'પાસવર્ડ પસંદ કરો (ઓછામાં ઓછા 12 અક્ષર)',
    'account_activated': 'ખાતું સક્રિય થયું. નવા પાસવર્ડથી સાઇન ઇન કરો.',
    'password_changed': 'પાસવર્ડ બદલાયો. નવા પાસવર્ડથી સાઇન ઇન કરો.',
    'recovery_sent': 'ખાતું હશે તો રિકવરી સૂચનાઓ ઈમેલ થશે.',
    'welcome': 'તમારી આંખનું આરોગ્ય અને ડૉક્ટરે મંજૂર કરેલી સંભાળ એક જગ્યાએ.',
    'records_notice': 'તમારી નોંધો લેબ તપાસ અથવા ડૉક્ટરના નિર્ણયનો વિકલ્પ નથી.',
    'activity_locked':
        'કઈ પ્રવૃત્તિ સુરક્ષિત છે તે ડૉક્ટરને પૂછો. મંજૂરી નોંધાઈ નથી.',
    'last_sync': 'છેલ્લું સિંક',
    'never_synced': 'Health Connect સાથે હજી સિંક નથી',
    'save_entry': 'નોંધ સાચવો',
    'unit': 'એકમ',
    'context': 'સંદર્ભ',
    'meal_type': 'ભોજનનો પ્રકાર',
    'notes': 'નોંધ (વૈકલ્પિક)',
    'source': 'લેબ અથવા સ્ત્રોત (જરૂરી)',
    'text_size': 'લખાણનું કદ',
    'simple_screens': 'સરળ સ્ક્રીન',
    'sign_out': 'સાઇન આઉટ',
    'latest_decision': 'ડૉક્ટરનો તાજેતરનો નિર્ણય',
    'no_review':
        'ડૉક્ટરે સમીક્ષા કરેલી તપાસ હજી જોડાઈ નથી. આમંત્રણ અથવા કેસ લિંક માટે ક્લિનિકને પૂછો.',
    'urgent_notice':
        'નવા લક્ષણો અથવા ચિંતા હોય તો સંભાળ ટીમનો સંપર્ક કરો. આ એપ નિદાન કે સારવાર બદલે નથી.',
    'manage_reminders': 'રિમાઇન્ડર સંચાલિત કરો',
    'doctor_plan': 'ડૉક્ટરે મંજૂર કરેલી યોજના',
    'screening_only': 'માત્ર AI તપાસ',
    'eye_waiting':
        'ડૉક્ટરે સમીક્ષા કરેલા પરિણામની રાહ છે. AI પરિણામ નિદાન તરીકે દર્શાવાતું નથી.',
    'doctor_activities': 'ડૉક્ટરે મંજૂર કરેલી પ્રવૃત્તિઓ',
    'activity_notice':
        'પ્રવૃત્તિ રેકોર્ડ તમારા અવલોકન છે. પગલાંની સંખ્યા તબીબી મંજૂરી નથી.',
    'glucose': 'ગ્લુકોઝ',
    'hba1c': 'લેબ HbA1c',
    'meal': 'ભોજન',
    'steps': 'પગલાં',
    'add': 'ઉમેરો',
    'correct': 'સુધારો',
    'delete': 'કાઢો',
    'importing': 'મેળવાઈ રહ્યું છે…',
    'step_count': 'વાસ્તવિક પગલાંની સંખ્યા',
    'foods_portions': 'ખોરાક અને માત્રા, અલ્પવિરામથી અલગ',
    'measured_value': 'માપેલું મૂલ્ય',
    'no_entries': 'હજી કોઈ નોંધ નથી. માહિતી ન હોવી સામાન્ય પરિણામ નથી.',
    'loading_records': 'રેકોર્ડ લોડ થઈ રહ્યા છે…',
    'no_forms': 'હાલની યોજનામાં નોંધના ફોર્મ ઉપલબ્ધ નથી.',
  },
  'te': {
    'home': 'హోమ్',
    'eyes': 'కంటి ఆరోగ్యం',
    'records': 'రికార్డులు',
    'activity': 'కార్యకలాపాలు',
    'profile': 'ప్రొఫైల్',
    'home_title': 'మీ ఆరోగ్య సంరక్షణ వివరాలు',
    'home_subtitle': 'డాక్టర్ నిర్ణయాలు, మీ రికార్డులు విడిగా కనిపిస్తాయి.',
    'eyes_subtitle': 'మీ కంటి పరీక్షపై వైద్యుడి నిర్ణయాన్ని చూడండి',
    'records_subtitle': 'మీ కొలతలను చూడండి లేదా నమోదు చేయండి',
    'activity_subtitle': 'కార్యకలాపాలు, అడుగుల రికార్డులు చూడండి',
    'profile_subtitle': 'భాష, గోప్యత, ఖాతా',
    'plan_updated': 'మీ సంరక్షణ ప్రణాళిక నవీకరించబడింది',
    'dismiss': 'మూసివేయండి',
    'language': 'భాష',
    'my_records': 'నా రికార్డులు',
    'profile_title': 'ప్రొఫైల్ మరియు గోప్యత',
    'display_preferences': 'ప్రదర్శన సెట్టింగ్‌లు',
    'import_steps': 'ఈరోజు అడుగులను Health Connect నుంచి తీసుకోండి',
    'steps_explanation':
        'అడుగులను తీసుకోవడానికి Activity Recognition, Health Connect అనుమతులు ఇవ్వండి. ఈరోజు మొత్తం అడుగుల సంఖ్య మాత్రమే చదువుతాము. మీరు అడుగులను స్వయంగా కూడా నమోదు చేయవచ్చు.',
    'insufficient_information':
        'సమాచారం సరిపోదు. నిర్ణయం కోసం మీ వైద్యుడిని అడగండి.',
    'sign_in': 'సైన్ ఇన్ చేయండి',
    'activate': 'ఖాతాను సక్రియం చేయండి',
    'reset_password': 'పాస్‌వర్డ్ మార్చండి',
    'recover': 'ఖాతాను తిరిగి పొందండి',
    'email': 'ఇమెయిల్ చిరునామా',
    'password': 'పాస్‌వర్డ్',
    'please_wait': 'దయచేసి వేచి ఉండండి…',
    'send_recovery': 'ఖాతా రికవరీ లింక్ పంపండి',
    'invitation': 'ఆహ్వానం ఉందా? ఖాతాను సక్రియం చేయండి',
    'forgot_password': 'పాస్‌వర్డ్ మర్చిపోయారా?',
    'back_to_sign_in': 'సైన్ ఇన్‌కు తిరిగి వెళ్లండి',
    'review_boundary':
        'వైద్యుడు సమీక్ష పూర్తి చేసిన తర్వాతే ఫలితాలు కనిపిస్తాయి.',
    'activation_token': 'ఇమెయిల్‌లోని యాక్టివేషన్ కోడ్',
    'reset_token': 'ఇమెయిల్‌లోని రీసెట్ కోడ్',
    'choose_password': 'పాస్‌వర్డ్ ఎంచుకోండి (కనీసం 12 అక్షరాలు)',
    'account_activated':
        'ఖాతా సక్రియమైంది. కొత్త పాస్‌వర్డ్‌తో సైన్ ఇన్ చేయండి.',
    'password_changed':
        'పాస్‌వర్డ్ మారింది. కొత్త పాస్‌వర్డ్‌తో సైన్ ఇన్ చేయండి.',
    'recovery_sent':
        'మీ ఖాతా ఉంటే, దాన్ని తిరిగి పొందే సూచనలు ఇమెయిల్‌కు వస్తాయి.',
    'welcome': 'మీ కంటి ఆరోగ్యం, వైద్యుడు ఆమోదించిన సంరక్షణ వివరాలు ఒకేచోట.',
    'records_notice':
        'మీ నోట్లు, కొలతలతో పాటు ప్రయోగశాల పరీక్షలు, వైద్యుడి సలహా అవసరం.',
    'activity_locked':
        'వ్యాయామానికి వైద్యుడి అనుమతి ఇంకా లేదు. మీకు ఏది సురక్షితమో అడగండి.',
    'last_sync': 'చివరిసారి సింక్ చేసిన సమయం',
    'never_synced': 'Health Connect నుంచి ఇంకా సింక్ కాలేదు',
    'save_entry': 'నమోదును సేవ్ చేయండి',
    'unit': 'కొలత ప్రమాణం',
    'context': 'సందర్భం',
    'meal_type': 'భోజనం రకం',
    'notes': 'గమనికలు (ఐచ్ఛికం)',
    'source': 'ప్రయోగశాల లేదా మూలం (తప్పనిసరి)',
    'text_size': 'అక్షరాల పరిమాణం',
    'simple_screens': 'సరళమైన స్క్రీన్లు',
    'sign_out': 'సైన్ అవుట్ చేయండి',
    'latest_decision': 'వైద్యుడి తాజా నిర్ణయం',
    'no_review':
        'మీ ఖాతాకు వైద్యుడు సమీక్షించిన పరీక్ష ఇంకా జత కాలేదు. ఆహ్వానం లేదా కేసు లింక్ కోసం క్లినిక్‌ను అడగండి.',
    'urgent_notice':
        'కొత్త లక్షణాలు లేదా అత్యవసర సమస్యలు ఉంటే మీ వైద్య బృందాన్ని సంప్రదించండి. ఈ యాప్ రోగ నిర్ధారణ చేయదు లేదా చికిత్సను మార్చదు.',
    'manage_reminders': 'గుర్తుచేసే సూచనలను నిర్వహించండి',
    'doctor_plan': 'వైద్యుడు ఆమోదించిన ప్రణాళిక',
    'screening_only': 'ఏఐ స్క్రీనింగ్ మాత్రమే',
    'eye_waiting':
        'వైద్యుడు సమీక్షించిన ఫలితం కోసం వేచి ఉన్నాం. ఏఐ ఫలితం రోగ నిర్ధారణ కాదు.',
    'doctor_activities': 'వైద్యుడు ఆమోదించిన కార్యకలాపాలు',
    'activity_notice':
        'ఇవి మీ కార్యకలాపాల రికార్డులు. వ్యాయామం సురక్షితమో కాదో అడుగుల సంఖ్యతో నిర్ణయించలేం.',
    'glucose': 'రక్తంలో చక్కెర',
    'hba1c': 'రక్తంలో సగటు చక్కెర (HbA1c)',
    'meal': 'భోజనం',
    'steps': 'అడుగులు',
    'add': 'జోడించండి',
    'correct': 'సరిచేయండి',
    'delete': 'తొలగించండి',
    'importing': 'డేటా తీసుకుంటున్నాం…',
    'step_count': 'నడిచిన అడుగుల సంఖ్య',
    'foods_portions': 'ఆహార పదార్థాలు, పరిమాణాలను కామాలతో విడదీసి నమోదు చేయండి',
    'measured_value': 'కొలిచిన విలువ',
    'no_entries':
        'ఇంకా నమోదులు లేవు. డేటా లేకపోవడం అంటే ఫలితం సాధారణంగా ఉందని కాదు.',
    'loading_records': 'రికార్డులు తెరుస్తున్నాం…',
    'no_forms': 'మీ ప్రస్తుత ప్రణాళికలో నమోదు ఫారమ్‌లు లేవు.',
    'watch_explanation': 'మీ వైద్యుడి వివరణను చూడండి',
    'eye_reviewed': 'వైద్యుడు సమీక్షించారు',
    'eye_referred': 'తదుపరి పరీక్షకు పంపించారు',
    'eye_doctor_grade': 'వైద్యుడి గ్రేడ్',
    'eye_review_details': 'సమీక్ష వివరాలు',
    'eye_retinal_photos': 'రెటీనా చిత్రాలు',
    'eye_loading': 'కంటి ఆరోగ్య వివరాలు తెరుస్తున్నాం…',
    'eye_load_failed': 'కంటి ఆరోగ్య వివరాలు తెరవలేకపోయాం',
    'walkthrough_title': 'వైద్యుడి వివరణ',
    'walkthrough_retry': 'వివరణ తెరవలేకపోయాం. మళ్లీ ప్రయత్నించండి',
    'walkthrough_play': 'వివరణను ప్లే చేయండి',
    'walkthrough_pause': 'వివరణను పాజ్ చేయండి',
    'playback_speed': 'వేగం',
    'walkthrough_doctor_video': 'వైద్యుడి వీడియో',
    'walkthrough_lipsync_ready': 'లిప్‌సింక్ సిద్ధం',
    'walkthrough_animated_photo': 'యానిమేటెడ్ ఫోటో',
    'walkthrough_animated_notice':
        'వైద్యుడి రికార్డు చేసిన స్వరానికి అనుగుణంగా ఫోటోలో పెదవులు కదులుతాయి. ఈ కదలికలు అంచనా మాత్రమే.',
    'walkthrough_video_preparing': 'వీడియో సిద్ధమవుతోంది',
    'walkthrough_video_unavailable': 'వీడియో అందుబాటులో లేదు',
    'walkthrough_voice_only': 'స్వరం, గుర్తులు',
    'right_eye': 'కుడి కన్ను',
    'left_eye': 'ఎడమ కన్ను',
    'retinal_scan': 'రెటీనా స్కాన్',
    'walkthrough_video_notice':
        'మూలలోని వీడియోను వైద్యుడి అనుమతితో వారి ఫోటో, రికార్డ్ చేసిన స్వరంతో ఏఐ రూపొందించింది. వైద్యుడే వివరణను రికార్డ్ చేసి గుర్తులు పెట్టారు.',
    'walkthrough_camera_notice':
        'మీ వైద్యుడే ఈ వీడియోను, స్వరాన్ని రికార్డ్ చేసి రెటీనాపై గుర్తులు పెట్టారు. వీడియో పరిమాణం మార్చడానికి దాన్ని తాకండి. మరో మూలకు మార్చడానికి బాణాల గుర్తును తాకండి.',
    'walkthrough_audio_notice':
        'మీ వైద్యుడే వివరణను రికార్డ్ చేసి రెటీనాపై గుర్తులు పెట్టారు.',
  },
};

const safePatientConfig = <String, dynamic>{
  'schema_version': 1,
  'features': {
    'exercise': false,
    'meal_logging': true,
    'glucose_logging': true,
    'hba1c_logging': true,
    'steps': true,
    'assistant': false,
    'reminders': false,
  },
  'exercise': {
    'allowed_activities': <String>[],
    'requires_doctor_clearance': true,
    'max_session_seconds': null,
    'videos': <String, dynamic>{},
    'review_needed': false,
  },
  'monitoring': {
    'glucose_frequency': {'per_day': 0, 'contexts': <String>[]},
    'hba1c_interval_days': null,
    'steps_goal_source': 'care_plan',
    'steps_goal_default': null,
  },
  'follow_up': {
    'interval_days': null,
    'reminder_lead_days': <int>[],
    'overdue_escalation_days': null,
  },
  'alerts': {
    'urgency_level': 'routine',
    'banner_key': '',
    'warning_sign_keys': <String>[],
  },
  'content': {'message_keys': <String>[]},
  'ui': {
    'tab_order': ['home', 'eyes', 'records', 'activity', 'profile'],
    'hidden_tabs': <String>[],
  },
  'profile': {
    'preferred_language': 'en',
    'text_scale': 1.0,
    'simplified_mode': false,
    'literacy_support': false,
    'treatment_type': 'unspecified',
  },
  'doctor_plan': <String, dynamic>{},
};

class ConfigRepository extends ChangeNotifier {
  ConfigRepository(this.api, {this.onVersionChanged});
  final PatientApi api;
  final Future<void> Function(Map<String, dynamic>)? onVersionChanged;
  Map<String, dynamic> config =
      jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
  Map<String, String> messages = {};
  String? version;
  bool updatedNotice = false;
  String? _localLanguage;
  Map<String, dynamic> _localDisplay = {};
  bool preferencesPending = false;
  Future<void> _preferenceQueue = Future.value();
  Future<void>? _refreshing;
  DateTime? _lastRefresh;
  bool exerciseConfigCurrent = false;
  void requireFreshExerciseConfig() {
    exerciseConfigCurrent = false;
    notifyListeners();
  }

  String get language {
    final value = _localLanguage ?? section('profile')['preferred_language'];
    return patientWords.containsKey(value) ? value as String : 'en';
  }

  String tr(String key) =>
      patientWords[language]?[key] ??
      messages[key] ??
      patientWords['en']?[key] ??
      key;

  Map<String, dynamic> section(String key) => {
    if (config[key] is Map) ...Map<String, dynamic>.from(config[key] as Map),
    if (key == 'profile') ..._localDisplay,
  };
  bool enabled(String key) => section('features')[key] == true;
  bool get simplified => section('profile')['simplified_mode'] == true;
  int get glucoseCount {
    final frequency = section('monitoring')['glucose_frequency'];
    final count = frequency is Map ? frequency['per_day'] : null;
    return count is int && count >= 0 && count <= 12 ? count : 0;
  }

  double get textScale {
    final value = section('profile')['text_scale'];
    return value is num && value >= 0.8 && value <= 1.8
        ? value.toDouble()
        : 1.0;
  }

  String label(String key, String fallback) => messages[key] ?? fallback;
  List<String> get tabs {
    const known = {'home', 'eyes', 'records', 'activity', 'profile'};
    final ui = section('ui');
    final hidden = (ui['hidden_tabs'] as List? ?? [])
        .whereType<String>()
        .toSet();
    final requested = (ui['tab_order'] as List? ?? known.toList())
        .whereType<String>();
    // Activity is always discoverable; starting an exercise still requires the
    // approved feature and activities. A hidden tab is not a safety permission.
    final visible = [...requested, ...known]
        .where(
          (key) =>
              known.contains(key) &&
              (!hidden.contains(key) || key == 'activity'),
        )
        .toSet()
        .toList();
    if (!visible.contains('profile')) visible.add('profile');
    return visible;
  }

  static Map<String, dynamic>? parse(String? raw) {
    if (raw == null) return null;
    try {
      final value = jsonDecode(raw);
      if (value is! Map ||
          value['schema_version'] != 1 ||
          value['features'] is! Map ||
          value['ui'] is! Map ||
          value['profile'] is! Map) {
        return null;
      }
      final features = value['features'] as Map;
      if (features['exercise'] is! bool ||
          features['glucose_logging'] is! bool) {
        return null;
      }
      final next =
          jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
      for (final key in next.keys) {
        if (value[key] is Map && next[key] is Map) {
          final allowed = next[key] as Map;
          for (final entry in (value[key] as Map).entries) {
            if (allowed.containsKey(entry.key)) {
              allowed[entry.key] = entry.value;
            }
          }
        }
      }
      // The fallback has no doctor plan, but valid server-authored fields must
      // survive parsing rather than being discarded by that empty allowlist.
      const planFields = {
        'activity_clearance',
        'activity_restrictions',
        'step_goal',
        'follow_up_date',
        'follow_up_interval',
        'glucose_instructions',
        'glucose_targets',
        'nutrition_guidance',
        'prescription',
        'medication_schedule',
      };
      final doctorPlan = value['doctor_plan'];
      if (doctorPlan is Map) {
        for (final entry in doctorPlan.entries) {
          if (!planFields.contains(entry.key) || entry.value == null) continue;
          if (entry.key == 'step_goal') {
            if (entry.value is! int || entry.value < 1 || entry.value > 50000) {
              return null;
            }
          } else if (entry.key == 'glucose_targets') {
            if (entry.value is! Map ||
                (entry.value as Map).values.any(
                  (target) => target is! String,
                )) {
              return null;
            }
          } else if (entry.value is! String) {
            return null;
          }
          (next['doctor_plan'] as Map)[entry.key] = entry.value;
        }
      }
      if ((next['features'] as Map).values.any((item) => item is! bool)) {
        return null;
      }
      final exercise = next['exercise'] as Map;
      if (exercise['allowed_activities'] is! List ||
          (exercise['allowed_activities'] as List).any(
            (item) => item is! String,
          )) {
        return null;
      }
      if (exercise['review_needed'] is! bool || exercise['videos'] is! Map) {
        return null;
      }
      final videos = exercise['videos'] as Map;
      final allowedNames = (exercise['allowed_activities'] as List).toSet();
      if (videos.keys.any(
            (key) => key is! String || !allowedNames.contains(key),
          ) ||
          videos.values.any(
            (value) =>
                value is! Map ||
                value['exercise_id'] is! String ||
                value['title'] is! String ||
                value['source'] is! String ||
                value['language'] is! String ||
                value['demonstrated_movement'] is! String ||
                value['cautions'] is! String ||
                value['url'] is! String ||
                !RegExp(
                  r'^https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}$',
                ).hasMatch(value['url']),
          )) {
        return null;
      }
      final ui = next['ui'] as Map;
      for (final key in ['tab_order', 'hidden_tabs']) {
        if (ui[key] is! List ||
            (ui[key] as List).any((item) => item is! String)) {
          return null;
        }
      }
      final profile = next['profile'] as Map;
      final scale = profile['text_scale'];
      if (scale is! num ||
          scale < 0.8 ||
          scale > 1.8 ||
          profile['simplified_mode'] is! bool) {
        return null;
      }
      return next;
    } catch (_) {
      return null;
    }
  }

  Future<String> _prefix() async =>
      'patient_config_${await api.patientId ?? 'anonymous'}';
  Future<void> loadCached() async {
    if (exerciseConfigCurrent) requireFreshExerciseConfig();
    final savedLanguage = await api.storage.read(key: 'patient_ui_language');
    if (patientWords.containsKey(savedLanguage)) _localLanguage = savedLanguage;
    final prefix = await _prefix();
    try {
      final rawDisplay = await api.storage.read(key: '${prefix}_display');
      final display = rawDisplay == null ? null : jsonDecode(rawDisplay);
      if (display is Map) {
        _localDisplay = {
          if (display['simplified_mode'] is bool)
            'simplified_mode': display['simplified_mode'],
          if (display['text_scale'] is num &&
              display['text_scale'] >= 0.8 &&
              display['text_scale'] <= 1.8)
            'text_scale': display['text_scale'],
        };
      }
      preferencesPending =
          await api.storage.read(key: '${prefix}_preferences_pending') ==
          'true';
    } catch (_) {
      _localDisplay = {};
    }
    final cached = parse(await api.storage.read(key: '${prefix}_data'));
    if (cached != null) {
      config = cached;
      // Older APKs cached a parsed payload with doctor fields discarded while
      // retaining its ETag. Do not let a 304 keep that incomplete payload forever.
      final cacheFormat = await api.storage.read(key: '${prefix}_format');
      version = cacheFormat == '2'
          ? await api.storage.read(key: '${prefix}_version')
          : null;
      notifyListeners();
    }
    await _loadCatalogCache();
  }

  Future<void> refresh({bool force = false}) async {
    if (_refreshing != null) return _refreshing;
    if (!force &&
        _lastRefresh != null &&
        DateTime.now().difference(_lastRefresh!).inSeconds < 30) {
      return;
    }
    requireFreshExerciseConfig();
    final task = _refresh();
    _refreshing = task;
    try {
      await task;
    } finally {
      _refreshing = null;
    }
  }

  Future<void> _refresh() async {
    final prefix = await _prefix();
    try {
      final token = await api.token;
      if (token == null) return;
      if (preferencesPending) {
        _preferenceQueue = _preferenceQueue.catchError((_) {}).then((_) async {
          if (preferencesPending) await _syncPreferences();
        });
        unawaited(_preferenceQueue.catchError((_) {}));
      }
      final response = await api.client
          .get(
            Uri.parse('${api.baseUrl}/api/v1/patient/config'),
            headers: {
              'Authorization': 'Bearer $token',
              if (version != null) 'If-None-Match': '"$version"',
            },
          )
          .timeout(const Duration(seconds: 20));
      if (response.statusCode == 304) {
        exerciseConfigCurrent = true;
        _lastRefresh = DateTime.now();
        notifyListeners();
        return;
      }
      if (response.statusCode != 200) {
        requireFreshExerciseConfig();
        return;
      }
      final payload = jsonDecode(response.body);
      if (payload is! Map || payload['config_version'] is! String) return;
      final parsed = parse(jsonEncode(payload['config']));
      if (parsed == null) return;
      final nextVersion = payload['config_version'] as String;
      final firstSync = version == null;
      final changed = version != nextVersion;
      config = parsed;
      exerciseConfigCurrent = true;
      version = nextVersion;
      updatedNotice = !firstSync && changed;
      _lastRefresh = DateTime.now();
      await api.storage.write(key: '${prefix}_data', value: jsonEncode(parsed));
      await api.storage.write(key: '${prefix}_version', value: nextVersion);
      await api.storage.write(key: '${prefix}_format', value: '2');
      notifyListeners();
      if (changed) await onVersionChanged?.call(parsed);
      await _refreshCatalog();
    } catch (_) {
      requireFreshExerciseConfig();
    }
  }

  Future<void> _loadCatalogCache() async {
    final raw = await api.storage.read(key: '${await _prefix()}_catalog');
    try {
      if (raw != null) {
        messages = Map<String, String>.from(jsonDecode(raw) as Map);
      }
    } catch (_) {
      messages = {};
    }
    notifyListeners();
  }

  Future<void> _refreshCatalog() async {
    try {
      final language =
          section('profile')['preferred_language'] as String? ?? 'en';
      final payload = await api.request(
        'GET',
        '/patient/catalog?language=$language',
      );
      messages = Map<String, String>.from(payload['messages'] as Map);
      await api.storage.write(
        key: '${await _prefix()}_catalog',
        value: jsonEncode(messages),
      );
      notifyListeners();
    } catch (_) {
      /* Keep reviewed cached wording. */
    }
  }

  Future<void> savePreferences({
    String? language,
    double? textScale,
    bool? simplified,
  }) async {
    if (language != null) {
      await chooseLanguage(language);
    }
    if (textScale != null) _localDisplay['text_scale'] = textScale;
    if (simplified != null) _localDisplay['simplified_mode'] = simplified;
    preferencesPending = true;
    notifyListeners();
    final prefix = await _prefix();
    // Sign-in can save the language before the patient's display cache loads.
    if (textScale != null || simplified != null) {
      await api.storage.write(
        key: '${prefix}_display',
        value: jsonEncode(_localDisplay),
      );
    }
    await api.storage.write(
      key: '${prefix}_preferences_pending',
      value: 'true',
    );
    _preferenceQueue = _preferenceQueue
        .catchError((_) {})
        .then((_) => _syncPreferences());
    await _preferenceQueue;
  }

  Future<void> _syncPreferences() async {
    final snapshot = jsonEncode(_localDisplay);
    final languageAtSave = language;
    try {
      await api.request(
        'PUT',
        '/patient/profile',
        body: {..._localDisplay, 'preferred_language': languageAtSave},
      );
      if (jsonEncode(_localDisplay) == snapshot && language == languageAtSave) {
        preferencesPending = false;
        await api.storage.write(
          key: '${await _prefix()}_preferences_pending',
          value: 'false',
        );
      }
    } on ApiException catch (e) {
      if (e.status == 401) rethrow;
      // Display-only preferences remain usable locally; clinical permissions
      // never come from this queue and are never changed by it.
    }
    notifyListeners();
  }

  Future<void> chooseLanguage(String value) async {
    if (!patientWords.containsKey(value)) return;
    _localLanguage = value;
    await api.storage.write(key: 'patient_ui_language', value: value);
    notifyListeners();
  }

  void dismissNotice() {
    updatedNotice = false;
    notifyListeners();
  }

  void reset() {
    exerciseConfigCurrent = false;
    _localDisplay = {};
    preferencesPending = false;
    _lastRefresh = null;
    config = jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
    version = null;
    updatedNotice = false;
    messages = {};
    notifyListeners();
  }
}
