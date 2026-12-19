import { useEffect, useState } from 'react';
import { useI18n } from '../i18n/I18nContext';

const unavailable = {
  en: 'Speech is unavailable in the selected language on this device.',
  te: 'ఈ పరికరంలో ఎంచుకున్న భాషకు స్వరం అందుబాటులో లేదు.',
  hi: 'इस डिवाइस पर चुनी हुई भाषा में आवाज़ उपलब्ध नहीं है।',
};

export function ListenToAlert({ message }: { message: string }) {
  const { t, lang, bcp47 } = useI18n();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
    return () => window.speechSynthesis?.cancel();
  }, [bcp47, message]);

  function speak() {
    const speech = window.speechSynthesis;
    if (!speech || !window.SpeechSynthesisUtterance) {
      setFailed(true);
      return;
    }
    const voices = speech.getVoices();
    const voice = voices.find(item => item.lang.toLowerCase() === bcp47.toLowerCase())
      ?? voices.find(item => item.lang.toLowerCase().split('-')[0] === lang);
    if (voices.length > 0 && !voice) {
      setFailed(true);
      return;
    }
    speech.cancel();
    const utterance = new SpeechSynthesisUtterance(message);
    utterance.lang = bcp47;
    if (voice) utterance.voice = voice;
    utterance.onerror = event => {
      if (event.error !== 'canceled' && event.error !== 'interrupted') setFailed(true);
    };
    setFailed(false);
    speech.speak(utterance);
  }

  return <>
    <button type="button" className="r5-listen-btn" onClick={speak}>{t.voiceListen}</button>
    {failed && <p role="status">{unavailable[lang]}</p>}
  </>;
}
