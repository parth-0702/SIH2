import { LogoLoader } from './components/LogoLoader';
import { Brand } from './components/Brand';
import './landing-polish.css';
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { Navigation, Workflow } from './components/Chrome';

const Hero3DEye = lazy(() => import('./components/Hero3DEye'));

export default function App() {
  const [reduced, setReduced] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const eye = useRef<HTMLDivElement>(null);
  const [visualReady, setVisualReady] = useState(false);
  const onVisualReady = useCallback(() => setVisualReady(true), []);

  useEffect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    const change = () => setReduced(media.matches);
    media.addEventListener('change', change);
    return () => media.removeEventListener('change', change);
  }, []);

  return (
    <div className="app">
      {!visualReady && <LogoLoader fullscreen label="Preparing your visual experience…" />}
      <Navigation />
      <div className="travel-eye" ref={eye} aria-hidden="true">
        <Suspense fallback={null}>
          <Hero3DEye onReady={onVisualReady} />
        </Suspense>
      </div>
      <div className="atmosphere" aria-hidden="true" />

      <main>
        {/* Hero Section */}
        <section className="hero" id="top">
          <div className="eye-origin" aria-hidden="true" />
          <div className="hero-content">
            <div className="eyebrow">
              <span />
              DIABETIC RETINOPATHY SCREENING
            </div>
            <h1>
              A case.<br />
              A doctor. <em>A decision.</em>
            </h1>
            <div className="hero-description">
              <p>Follow a retinal screening from a village health centre to a patient’s phone.</p>
            </div>
          </div>
          <a className="scroll-cue" href="#eye">
            <span aria-hidden="true">↓</span>EXPLORE THE FIVE STEPS
          </a>
        </section>
        <Workflow eye={eye} reduced={reduced} />
      </main>

      <footer>
        <Brand />
        <p>Clinical decisions belong to the reviewing doctor.</p>
        <a href="#top">Back to top ↑</a>
      </footer>
    </div>
  );
}
