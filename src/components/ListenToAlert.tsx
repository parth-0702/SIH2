import { useEffect, useRef, useState } from 'react';
import { useI18n } from '../i18n/I18nContext';

const unavailable = {
  en: 'Speech is unavailable in the selected language on this device.',
  te: 'ఈ పరికరంలో ఎంచుకున్న భాషకు స్వరం అందుబాటులో లేదు.',
  hi: 'इस डिवाइस पर चुनी हुई भाषा में आवाज़ उपलब्ध नहीं है।',
};

export function ListenToAlert({ message, clips }: { message: string; clips: string[] }) {
  const { t, lang, bcp47 } = useI18n();
  const [failed, setFailed] = useState(false);

  const player = useRef<HTMLAudioElement | null>(null);
  const run = useRef(0);

  function stop() {
    run.current++;
    player.current?.pause();
    player.current = null;
    window.speechSynthesis?.cancel();
  }

  useEffect(() => {
    setFailed(false);
    return stop;
  }, [bcp47, message]);

  function speak() {
    stop();
    setFailed(false);
    const id = run.current;

    function offline(index = 0) {
      if (id !== run.current) return;
      const audio = player.current ?? new Audio();
      player.current = audio;
      audio.onended = () => {
        if (index + 1 < clips.length) offline(index + 1);
      };
      audio.src = '/alerts/' + lang + '/' + clips[index] + '.mp3';
      audio.play().catch(() => { if (id === run.current) setFailed(true); });
    }

    const speech = window.speechSynthesis;
    if (!speech || !window.SpeechSynthesisUtterance) return offline();
    const voices = speech.getVoices();
    const voice = voices.find(item => item.lang.toLowerCase() === bcp47.toLowerCase())
      ?? voices.find(item => item.lang.toLowerCase().split(/[-_]/)[0] === lang);
    if (!voice) return offline();
    const utterance = new SpeechSynthesisUtterance(message);
    utterance.lang = bcp47;
    utterance.voice = voice;
    utterance.onerror = event => {
      if (event.error !== 'canceled' && event.error !== 'interrupted') offline();
    };
    speech.speak(utterance);
  }

  return <>
    <button type="button" className="r5-listen-btn" onClick={speak}>{t.voiceListen}</button>
    {failed && <p role="status">{unavailable[lang]}</p>}
  </>;
}
