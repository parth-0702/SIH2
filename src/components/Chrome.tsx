import { Brand } from './Brand';

import { useLayoutEffect, useState, type RefObject } from 'react';

export function Navigation() {
  return (
    <header className="navigation liquid-navigation">
      <div className="navigation-glass" aria-hidden="true"><span className="glass-current glass-current-one"/><span className="glass-current glass-current-two"/></div>
      <a href="/" className="brand" aria-label="NetraScreen home"><Brand /></a>
      <div className="nav-right"><a href="/login" className="nav-login-link">Login <span aria-hidden="true">↗</span></a></div>
    </header>
  );
}

const steps = [
  {
    id: 'eye', label: 'Intake', title: 'Start with', focus: 'the patient.',
    detail: 'A health worker records the patient’s details and consent, then matches each retinal photograph to the correct eye.',
    visual: <div className="capture-pair">
      {['Right eye', 'Left eye'].map(eye => <div key={eye}>
        <div className="capture-frame"><span /></div>
        <strong>{eye}</strong><small>Photo attached</small>
      </div>)}
    </div>,
  },
  {
    id: 'screening', label: 'Screening', title: 'Check the', focus: 'image quality.',
    detail: 'A failed check prompts a retake. For images that pass, the research model produces a screening grade and an attention map for the doctor.',
    note: 'The model lacks clinical validation. Its output requires a doctor’s assessment.',
    visual: <dl className="case-lines">
      {['Sharpness', 'Brightness', 'Retinal coverage'].map(check =>
        <div key={check}><dt>{check}</dt><dd className="check-pass">✓ Pass</dd></div>
      )}
    </dl>,
  },
  {
    id: 'rural', label: 'Assignment', title: 'Find an available', focus: 'doctor.',
    detail: 'Netra-Screen checks the nearest doctor first. If their queue is full, it checks the next closest doctor. When all queues are full, the shortest queue wins.',
    visual: <ol className="assignment-route">
      <li><strong>Health centre</strong><small>Case submitted</small></li>
      <li><strong>Clinic A · 4 km</strong><small>Queue full</small></li>
      <li><strong>Clinic B · 7 km</strong><small>Doctor assigned</small></li>
    </ol>,
  },
  {
    id: 'simulation', label: 'Review', title: 'Record the', focus: 'decision.',
    detail: 'The assigned doctor examines each eye, records a grade and adds clinical notes. They can complete the review or refer the patient for further care.',
    visual: <dl className="case-lines">
      <div><dt>Right eye</dt><dd>Grade 1</dd></div>
      <div><dt>Left eye</dt><dd>Grade 0</dd></div>
      <div><dt>Doctor’s decision</dt><dd>Reviewed</dd></div>
      <div><dt>Case report</dt><dd>PDF ready</dd></div>
    </dl>,
  },
  {
    id: 'future', label: 'Follow-up', title: 'Bring the plan', focus: 'home.',
    detail: 'Patients who agree to email receive a private invitation. They can activate their account on Android, read the care plan and set reminders for their next visit.',
    visual: <div className="plan-preview">
      <small>Eye follow-up</small>
      <strong>12 February</strong>
      <div>Visit reminder <span>Day before</span></div>
      <div>Care plan <span>Available</span></div>
    </div>,
  },
];

function smooth(value: number) {
  const t = Math.min(1, Math.max(0, value));
  return t * t * (3 - 2 * t);
}

function mix(start: number, end: number, t: number) {
  return start + (end - start) * t;
}

export function Workflow({ eye, reduced }: {
  eye: RefObject<HTMLDivElement | null>;
  reduced: boolean;
}) {
  const [active, setActive] = useState(-1);

  useLayoutEffect(() => {
    const globe = eye.current!;
    const origin = document.querySelector<HTMLElement>('.eye-origin')!;
    const hero = document.querySelector<HTMLElement>('.hero')!;
    const copy = hero.querySelector<HTMLElement>('.hero-content')!;
    const cue = hero.querySelector<HTMLElement>('.scroll-cue')!;
    const drops = Array.from(document.querySelectorAll<HTMLElement>('.step-drop'));
    const sections = steps.map(step => document.getElementById(step.id)!);
    const walkthrough = document.querySelector<HTMLElement>('.case-walkthrough')!;
    let frame = 0;
    let displayed = -1;
    let opacity = 1;
    let previousTime = 0;

    function positionEye(time: number) {
      frame = 0;
      const elapsed = Math.min(40, Math.max(0, time - previousTime));
      previousTime = time;
      const start = origin.getBoundingClientRect();
      const heroBox = hero.getBoundingClientRect();
      const height = window.innerHeight;
      const scroll = Math.max(0, -heroBox.top);
      const first = drops[0].getBoundingClientRect();
      const diameter = drops[0].offsetWidth;
      const landing = Math.max(1, walkthrough.getBoundingClientRect().top - heroBox.top - height * 0.25);
      const progress = scroll / landing;
      const mobile = window.innerWidth <= 760;
      const fade = smooth(progress / (mobile ? 0.3 : 0.55));
      copy.style.opacity = String(1 - fade);
      copy.style.transform = reduced ? '' : `translateY(${mobile ? scroll : -60 * fade}px)`;
      cue.style.opacity = String(1 - smooth(progress / 0.34));
      cue.style.visibility = progress >= 0.34 ? 'hidden' : 'visible';
      // Leave a pause at full size before settling into the first drop.
      const growth = reduced ? 0 : smooth(progress / 0.54);
      const dock = reduced ? Number(progress >= 1) : smooth((progress - 0.64) / 0.36);
      const startX = start.left + start.width / 2;
      const startY = start.top - heroBox.top + start.height / 2;
      const expandedSize = Math.min(start.width * 1.48, height * 1.08);
      const size = mix(mix(start.width, expandedSize, growth), diameter * 0.94, dock);
      let x = mix(startX, first.left + first.width / 2, dock);
      let y = mix(startY, first.top + first.height / 2, dock);
      let current = dock >= 0.9 ? 0 : -1;

      if (dock === 1) {
        for (let i = 1; i < sections.length; i++) {
          if (sections[i].getBoundingClientRect().top > height * 0.45) break;
          current = i;
        }
      }

      // Move only while invisible. Finish the fade even if scrolling stops.
      if (reduced || dock < 1 || displayed < 0) {
        displayed = current;
        opacity = 1;
      } else if (current !== displayed) {
        opacity = Math.max(0, opacity - elapsed / 140);
        if (opacity === 0) displayed = current;
      } else {
        opacity = Math.min(1, opacity + elapsed / 180);
      }
      if (dock === 1) {
        const target = drops[displayed].getBoundingClientRect();
        x = target.left + target.width / 2;
        y = target.top + target.height / 2;
      }
      globe.style.opacity = String(smooth(opacity));
      globe.style.transform = `translate3d(${x}px, ${y}px, 0) translate(-50%, -50%) scale(${size / globe.offsetWidth})`;
      setActive(displayed);
      if (opacity < 1 || displayed !== current) schedule();
    }

    function schedule() {
      if (!frame) frame = requestAnimationFrame(positionEye);
    }
    const observer = new ResizeObserver(schedule);
    [hero, ...sections, ...drops].forEach(element => observer.observe(element));
    positionEye(performance.now());
    window.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', schedule);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener('scroll', schedule);
      window.removeEventListener('resize', schedule);
    };
  }, [eye, reduced]);

  return <div className="case-walkthrough">
    <nav className="step-menu" aria-label="Screening steps">
      {steps.map((step, index) => (
        <a key={step.id} href={'#' + step.id} aria-current={index === active ? 'step' : undefined}>
          <span className="step-drop"><span>0{index + 1}</span></span>{step.label}
        </a>
      ))}
    </nav>
    {steps.map((step, index) => (
      <section className="case-stage" id={step.id} key={step.id} aria-labelledby={step.id + '-heading'}>
        <div className="stage-copy">
          <h2 id={step.id + '-heading'}>{step.title} <em>{step.focus}</em></h2>
          <p>{step.detail}</p>
          {'note' in step && <small>{step.note}</small>}
          {index === steps.length - 1 &&
            <a className="open-workspace" href="/login">Open your workspace <span aria-hidden="true">↗</span></a>}
        </div>
        <figure className="case-example">
          <figcaption>Sample case <span>NS–024</span></figcaption>
          {step.visual}
        </figure>
      </section>
    ))}
  </div>;
}
