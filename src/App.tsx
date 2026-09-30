import { LogoLoader } from './components/LogoLoader';
import { Brand } from './components/Brand';
import './landing-polish.css';
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { Navigation, ScrollProgress, FloatingAnnotation, chapters } from './components/Chrome';
import { SceneTransition } from './components/SceneTransition';
import { ProcessExplainer } from './components/ProcessExplainer';
import { RuralNetwork } from './components/RuralNetwork';
import { CapacityExplainer } from './components/CapacityExplainer';

const Hero3DEye = lazy(() => import('./components/Hero3DEye'));
gsap.registerPlugin(ScrollTrigger);

export default function App() {
  return <Experience />;
}

function Experience() {
  const root = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(0);
  const [reduced, setReduced] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const paused = true;
  const [visualReady, setVisualReady] = useState(false);
  const onVisualReady = useCallback(() => setVisualReady(true), []);

  useEffect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    const change = () => setReduced(media.matches);
    media.addEventListener('change', change);
    return () => media.removeEventListener('change', change);
  }, []);

  useEffect(() => {
    const context = gsap.context(() => {
      const scenes = gsap.utils.toArray<HTMLElement>('[data-scene]');
      scenes.forEach((scene, i) => {
        ScrollTrigger.create({
          trigger: scene,
          start: 'top 55%',
          end: 'bottom 55%',
          onEnter: () => setActive(i),
          onEnterBack: () => setActive(i),
        });
        if (!reduced && scene.id === 'eye') {
          gsap.fromTo(
            scene.querySelector('.scene-inner'),
            { opacity: 0.3, y: 65 },
            {
              opacity: 1,
              y: 0,
              ease: 'none',
              scrollTrigger: { trigger: scene, start: 'top 95%', end: 'top 36%', scrub: 1 },
            }
          );
        }
      });
      if (!reduced) {
        gsap.to('.hero-content', {
          y: -90,
          opacity: 0,
          ease: 'none',
          scrollTrigger: { trigger: '.hero', start: 'top top', end: 'bottom 25%', scrub: 1 },
        });
        gsap.to('.hero-annotations', {
          opacity: 0,
          ease: 'none',
          scrollTrigger: { trigger: '.hero', start: '35% top', end: 'bottom top', scrub: 1 },
        });
      }
      ScrollTrigger.create({
        trigger: '#screening',
        start: 'top 90%',
        endTrigger: 'footer',
        end: 'bottom bottom',
        onToggle: self => root.current?.classList.toggle('inside-retina', self.isActive),
      });
    }, root);
    return () => context.revert();
  }, [reduced]);

  useEffect(() => {
    let frame = 0;
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => ScrollTrigger.refresh());
    });
    const main = root.current?.querySelector('main');
    if (main) observer.observe(main);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div ref={root} className={`app ${paused || reduced ? 'motion-paused' : ''}`}>
      {!visualReady && <LogoLoader fullscreen dark label="Preparing your visual experience…" />}
      <Navigation />
      <Suspense fallback={<div className="canvas-loading" />}>
        <Hero3DEye onReady={onVisualReady} paused={paused || reduced} />
      </Suspense>
      <div className="atmosphere" aria-hidden="true" />
      <ScrollProgress active={active} />

      <main>
        {/* Hero Section */}
        <section className="hero" id="top">
          <div className="hero-topline">
            <span>CONNECTED SCREENING & REVIEW</span>
            <span>HEALTH WORKERS · DOCTORS</span>
          </div>
          <div className="hero-content">
            <div className="eyebrow">
              <span />
              CLINICIAN-LED CARE
            </div>
            <h1>
              A case.<br />
              A doctor. <em>A decision.</em>
            </h1>
            <div className="hero-description">
              <h2>
                A connected workflow for{' '}<br />
                Diabetic Retinopathy Screening
              </h2>
              <p>
                From retinal image to assigned doctor, review and report.<br className="desktop-break" />
                Keep every step of the screening process in one workspace.
              </p>
            </div>
          </div>
          <div className="hero-annotations">
            <FloatingAnnotation
              className="annotation-one"
              title="RETINAL VISION"
              text="A closer look changes everything."
            />
            <FloatingAnnotation
              className="annotation-two"
              title="ANATOMICAL ILLUSTRATION"
              text="Illustrations are not clinical evidence."
            />
            <div className="eye-spec">
              <span>FIG. 01 — THE HUMAN EYE</span>
              <small>PROCEDURAL ANATOMICAL STUDY</small>
              <div><i /> LIVE 3D RENDER</div>
            </div>
          </div>
          <div className="hero-bottom">
            <span className="scroll-cue">
              <span>↓</span>SCROLL TO EXPLORE
            </span>
            <span className="hero-note">
              Designed to assist.<br />
              <strong>Never to replace.</strong>
            </span>
            <span className="hero-counter">01 <i>/</i> 05</span>
          </div>
        </section>

        {/* Scene 01: The Eye */}
        <SceneTransition id="eye" number="01" label="THE EYE" className="eye-scene">
          <div className="eye-statement">
            <h2>
              Every review<br />
              begins with what<br />
              we can <em>see.</em>
            </h2>
            <p>
              A retinal photo is the starting point.<br />
              A clinician interprets the findings and records the decision.
            </p>
          </div>
          <div className="eye-scene-caption">
            <span>LOOK CLOSER</span>
            <p>
              A small field of view.<br />
              A world of information.
            </p>
          </div>
        </SceneTransition>

        {/* Scene 02: How It Works */}
        <SceneTransition id="screening" number="02" label="HOW IT WORKS" className="workspace-scene">
          <ProcessExplainer />
        </SceneTransition>

        {/* Scene 03: The Rural Scale */}
        <SceneTransition id="rural" number="03" label="DOCTOR ASSIGNMENT">
          <RuralNetwork />
        </SceneTransition>

        {/* Scene 04: System Capacity */}
        <SceneTransition id="simulation" number="04" label="WORKSPACE FEATURES">
          <CapacityExplainer />
        </SceneTransition>

        {/* Scene 05: About & Project Statement */}
        <SceneTransition id="future" number="05" label="ABOUT" className="future-scene">
          <div className="future-copy">
            <span className="micro">ONE CONNECTED WORKSPACE</span>
            <h2>
              A clear path from<br />
              screening to<br />
              <em>doctor review.</em>
            </h2>
            <p>
              Bring patient details, retinal images, case assignment and doctor decisions together.
              Health workers submit cases; assigned doctors review them and record the next step.
            </p>
            <a href="/login" className="workspace-entry">Open your workspace <span aria-hidden="true">↗</span></a>
          </div>
          <aside className="workspace-summary" aria-label="Your screening workflow">
            <span className="micro">FROM SUBMISSION TO REPORT</span>
            <ol>
              <li><span>01</span><div><strong>Capture & submit</strong><p>Record consent, patient details and a retinal image.</p></div></li>
              <li><span>02</span><div><strong>Assign & review</strong><p>Route the case and record the assigned doctor’s assessment.</p></div></li>
              <li><span>03</span><div><strong>Document the next step</strong><p>Save review or referral notes and download the case report.</p></div></li>
            </ol>
          </aside>
            <div className="about-details">
              <div className="about-item">
                <small>WORKFLOW</small>
                <strong>Screening and referral workflow</strong>
              </div>
              <div className="about-item">
                <small>DESIGNED FOR</small>
                <strong>Village Health Centres & District Hospitals</strong>
              </div>
              <div className="about-item">
                <small>CLINICAL OVERSIGHT</small>
                <strong>Doctor-reviewed decisions</strong>
              </div>
            </div>
          <span className="future-stamp">NETRA-SCREEN · SCREENING & REVIEW</span>
        </SceneTransition>
      </main>

      <footer>
        <span className="brand">
          <Brand />
        </span>
        <p>
          Netra-Screen · Screening and referral management.<br />
          Designed to support clinical decisions, never to replace medical professionals.
        </p>
        <span>HEALTH WORKERS · DOCTORS</span>
      </footer>

      <div className="bottom-status">
        <span>NETRA-SCREEN <i>/</i> SCREENING & REVIEW</span>
        <span>{String(active + 1).padStart(2, '0')} — {chapters[active].toUpperCase()}</span>
        <span>CLINICIAN REVIEW REQUIRED</span>
      </div>
    </div>
  );
}
