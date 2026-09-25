import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { Navigation, ScrollProgress, FloatingAnnotation, Loader, chapters } from './components/Chrome';
import { SceneTransition } from './components/SceneTransition';
import { Screening, AIAnalysis } from './components/Screening';
import { DemoProvider, useDemo } from './demo/Store';
import { Workspace } from './demo/Workspace';
import { Validation } from './demo/Validation';
import { ExplainabilityViewer } from './components/ExplainabilityViewer';
import { ClinicalReview } from './components/ClinicalReview';
import { RuralNetwork, SimulationScene } from './components/RuralNetwork';
const Hero3DEye=lazy(()=>import('./components/Hero3DEye'));
gsap.registerPlugin(ScrollTrigger);
export default function App(){return <DemoProvider><Experience/></DemoProvider>;}
function Experience(){
 const {role}=useDemo();
 const root=useRef<HTMLDivElement>(null);const [active,setActive]=useState(0);const [reduced,setReduced]=useState(()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches);const [paused,setPaused]=useState(false);
 useEffect(()=>{const media=window.matchMedia('(prefers-reduced-motion: reduce)');const change=()=>setReduced(media.matches);media.addEventListener('change',change);return()=>media.removeEventListener('change',change);},[]);
 useEffect(()=>{const context=gsap.context(()=>{const scenes=gsap.utils.toArray<HTMLElement>('[data-scene]');scenes.forEach((scene,i)=>{ScrollTrigger.create({trigger:scene,start:'top 55%',end:'bottom 55%',onEnter:()=>setActive(i),onEnterBack:()=>setActive(i)});if(!reduced&&['eye','future'].includes(scene.id))gsap.fromTo(scene.querySelector('.scene-inner'),{opacity:.3,y:65},{opacity:1,y:0,ease:'none',scrollTrigger:{trigger:scene,start:'top 95%',end:'top 36%',scrub:1}});});if(!reduced){gsap.to('.hero-content',{y:-90,opacity:0,ease:'none',scrollTrigger:{trigger:'.hero',start:'top top',end:'bottom 25%',scrub:1}});gsap.to('.hero-annotations',{opacity:0,ease:'none',scrollTrigger:{trigger:'.hero',start:'35% top',end:'bottom top',scrub:1}});}ScrollTrigger.create({trigger:'#screening',start:'top 90%',endTrigger:'#future',end:'top 60%',onToggle:self=>root.current?.classList.toggle('inside-retina',self.isActive)});},root);return()=>context.revert();},[reduced]);
 useEffect(()=>{let frame=0;const observer=new ResizeObserver(()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>ScrollTrigger.refresh());});const main=root.current?.querySelector('main');if(main)observer.observe(main);return()=>{observer.disconnect();cancelAnimationFrame(frame);};},[]);
 return <div ref={root} className={`app ${paused||reduced?'motion-paused':''}`}><a className="skip-link" href="#screening">Skip to screening demo</a><Loader/><Navigation reduced={reduced} paused={paused||reduced} onPause={()=>setPaused(!paused)}/><Suspense fallback={<div className="canvas-loading"/>}><Hero3DEye paused={paused||reduced}/></Suspense><div className="atmosphere" aria-hidden="true"/><ScrollProgress active={active}/><main><section className="hero" id="top"><div className="hero-topline"><span>EXPLAINABLE INTELLIGENCE. HUMAN VISION.</span><span>RESEARCH PROTOTYPE / 2026</span></div><div className="hero-content"><div className="eyebrow"><span/>SIH 2026 <b>·</b> SIH26038</div><h1>See What<br/>AI <em>Sees.</em></h1><div className="hero-description"><h2>Explainable AI for<br/>Diabetic Retinopathy Screening</h2><p>Making retinal screening more accessible,<br className="desktop-break"/> interpretable and scalable.</p></div><div className="button-row"><a className="button primary" href="#screening">Explore screening <span>↗</span></a><a className="button understated" href="#eye">How it works <span>↓</span></a></div></div><div className="hero-annotations"><FloatingAnnotation className="annotation-one" title="RETINAL VISION" text="A closer look changes everything."/><FloatingAnnotation className="annotation-two" title="EXPLAINABILITY" text="Beyond the black box."/><div className="eye-spec"><span>FIG. 01 — THE HUMAN EYE</span><small>PROCEDURAL ANATOMICAL STUDY</small><div><i/> LIVE 3D RENDER</div></div></div><div className="hero-bottom"><a href="#eye" className="scroll-cue"><span>↓</span>SCROLL TO LOOK DEEPER</a><span className="hero-note">Designed to assist.<br/><strong>Never to replace.</strong></span><span className="hero-counter">01 <i>/</i> 08</span></div></section>
 <SceneTransition id="eye" number="01" label="THE EYE" className="eye-scene"><div className="eye-statement"><h2>Every diagnosis<br/>begins with what<br/>we can <em>see.</em></h2><p>Retinal images contain subtle visual signals<br/>that can indicate diabetic retinopathy.</p><a href="#screening" className="text-link">Enter the eye <span>↓</span></a></div><div className="eye-scene-caption"><span>LOOK CLOSER</span><p>A small field of view.<br/>A world of information.</p></div></SceneTransition>
 <SceneTransition id="screening" number="02" label="THE SCREENING"><Workspace/>{role!=='patient'&&<Screening/>}</SceneTransition>
 <SceneTransition id="analysis" number="03" label="THE AI">{role!=='patient'?<AIAnalysis/>:<p>Patient reports are available in the screening desk after approval.</p>}</SceneTransition>
 <SceneTransition id="explainability" number="04" label="THE EXPLANATION" className="explain-scene">{role!=='patient'&&<ExplainabilityViewer/>}</SceneTransition>
 <SceneTransition id="review" number="05" label="THE CLINICAL REVIEW">{role!=='patient'&&<ClinicalReview/>}</SceneTransition>
 <SceneTransition id="rural" number="06" label="THE RURAL SCALE"><RuralNetwork/></SceneTransition>
 <SceneTransition id="simulation" number="07" label="THE SIMULATION"><SimulationScene/><Validation/></SceneTransition>
 <SceneTransition id="future" number="08" label="THE FUTURE" className="future-scene"><div className="future-copy"><h2>See more.<br/>Understand more.<br/><em>Screen earlier.</em></h2><p>Explainable AI for accessible<br/>diabetic retinopathy screening.</p><a className="button primary" href="#screening">Explore the screening experience <span>↗</span></a></div><span className="future-stamp">SIH26038 · WORKING DEMO</span></SceneTransition>
 </main><footer><a href="#top" className="brand">RETINA<span>AI</span></a><p>Demonstration workspace. Sample AI outputs are simulated.<br/>Uploaded-image inference needs model weights. Not for clinical use.</p><a href="#top">BACK TO TOP ↑</a></footer><div className="bottom-status"><span>SIH26038 <i>/</i> WORKING DEMO</span><span>{String(active+1).padStart(2,'0')} — {chapters[active].toUpperCase()}</span><span>FOR DEMONSTRATION ONLY</span></div></div>;
}



