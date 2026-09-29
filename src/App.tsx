import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { Navigation, ScrollProgress, FloatingAnnotation, Loader, chapters } from './components/Chrome';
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
        if (!reduced && ['eye', 'future'].includes(scene.id)) {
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
        endTrigger: '#future',
        end: 'top 60%',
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
      <Loader />
      <Navigation />
      <Suspense fallback={<div className="canvas-loading" />}>
        <Hero3DEye paused={paused || reduced} />
      </Suspense>
      <div className="atmosphere" aria-hidden="true" />
      <ScrollProgress active={active} />

      <main>
        {/* Hero Section */}
        <section className="hero" id="top">
          <div className="hero-topline">
            <span>SCREENING WORKFLOW PROTOTYPE.</span>
            <span>DEMONSTRATION ONLY</span>
          </div>
          <div className="hero-content">
            <div className="eyebrow">
              <span />
              PLACEHOLDER MODEL
            </div>
            <h1>
              A case.<br />
              A doctor. <em>A decision.</em>
            </h1>
            <div className="hero-description">
              <h2>
                A workflow prototype for<br />
                Diabetic Retinopathy Screening
              </h2>
              <p>
                Submit an image, route a case, and record a doctor review.<br className="desktop-break" />
                Model outputs are dummy values, not clinical predictions.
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
              title="PROTOTYPE"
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
              This prototype does not diagnose disease.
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
        <SceneTransition id="rural" number="03" label="THE RURAL SCALE">
          <RuralNetwork />
        </SceneTransition>

        {/* Scene 04: System Capacity */}
        <SceneTransition id="simulation" number="04" label="PROTOTYPE STATUS">
          <CapacityExplainer />
        </SceneTransition>

        {/* Scene 05: About & Project Statement */}
        <SceneTransition id="future" number="05" label="ABOUT" className="future-scene">
          <div className="future-copy">
            <span className="micro">DEMONSTRATION PROJECT</span>
            <h2>
              Submit.<br />
              Review.<br />
              <em>Record the decision.</em>
            </h2>
            <p>
              Netra-Screen demonstrates a screening and referral workflow. No trained model,
              clinical evaluation, or patient outcome evidence is supplied. Doctor review
              decisions are stored separately from placeholder model outputs.
            </p>
            <div className="about-details">
              <div className="about-item">
                <small>PROJECT SCOPE</small>
                <strong>Screening and referral workflow</strong>
              </div>
              <div className="about-item">
                <small>TARGET POPULATION</small>
                <strong>Village Health Centres & District Hospitals</strong>
              </div>
              <div className="about-item">
                <small>DEVELOPMENT STAGE</small>
                <strong>Prototype · Model not trained</strong>
              </div>
            </div>
          </div>
          <span className="future-stamp">NETRA-SCREEN · DEMONSTRATION PROTOTYPE</span>
        </SceneTransition>
      </main>

      <footer>
        <span className="brand">
          NETRA<span>SCREEN</span>
        </span>
        <p>
          Netra-Screen · Screening workflow prototype.<br />
          Designed to support clinical decisions, never to replace medical professionals.
        </p>
        <span>DEMONSTRATION ONLY</span>
      </footer>

      <div className="bottom-status">
        <span>NETRA-SCREEN <i>/</i> PROTOTYPE</span>
        <span>{String(active + 1).padStart(2, '0')} — {chapters[active].toUpperCase()}</span>
        <span>FOR DEMONSTRATION & RESEARCH</span>
      </div>
    </div>
  );
}
