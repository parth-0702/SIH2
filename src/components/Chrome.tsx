import { useEffect, useState } from 'react';
export const chapters = ['The eye', 'Screening', 'AI analysis', 'Explainability', 'Clinical review', 'Rural scale', 'Simulation', 'The future'];
export const ids = ['eye', 'screening', 'analysis', 'explainability', 'review', 'rural', 'simulation', 'future'];
export function DemoBadge() { return <span className="demo-badge"><i /> DEMO MODE</span>; }
export function Navigation({ paused, onPause, reduced = false }: { paused: boolean; onPause: () => void; reduced?: boolean }) {
 const [menu, setMenu] = useState(false);
 return <header className="navigation"><a href="#top" className="brand" aria-label="Retina AI home"><svg viewBox="0 0 32 24" aria-hidden="true"><path d="M2 12Q16-5 30 12Q16 29 2 12Z"/><circle cx="16" cy="12" r="5"/></svg>RETINA<span>AI</span></a><nav aria-label="Main navigation" className={menu ? 'open' : ''}>{[['SCREENING','screening'],['EXPLAINABILITY','explainability'],['SIMULATION','simulation'],['ABOUT','future']].map(([label,id])=><a key={id} href={`#${id}`} onClick={()=>setMenu(false)}>{label}</a>)}</nav><div className="nav-right"><button className="motion-toggle" disabled={reduced} onClick={onPause} aria-label={reduced ? 'Reduced motion enabled' : paused ? 'Resume ambient motion' : 'Pause ambient motion'} title={reduced ? 'Reduced motion enabled by your device settings' : paused ? 'Resume motion' : 'Pause motion'}>{paused ? '▷' : 'Ⅱ'}</button><DemoBadge/><button className="menu-toggle" aria-label="Toggle navigation" aria-expanded={menu} onClick={()=>setMenu(!menu)}>☰</button></div></header>;
}
export function ScrollProgress({ active }: { active: number }) { return <aside className="chapter-nav" aria-label="Story chapters"><span className="vertical-label">A JOURNEY INTO VISION</span>{ids.map((id,i)=><a href={`#${id}`} key={id} aria-label={`Scene ${i+1}: ${chapters[i]}`} aria-current={active===i?'step':undefined} className={active===i?'active':''}><span>{String(i+1).padStart(2,'0')}</span><i/></a>)}<span className="chapter-end">08</span></aside>; }
export function FloatingAnnotation({ title, text, className = '' }: { title: string; text: string; className?: string }) { return <div className={`annotation ${className}`}><span className="annotation-dot"/><div><span>{title}</span><small>{text}</small></div></div>; }
export function Loader() {
 const [step,setStep]=useState(0);
 useEffect(()=>{const a=setTimeout(()=>setStep(1),450);const b=setTimeout(()=>setStep(2),1000);const c=setTimeout(()=>setStep(3),1450);return()=>{clearTimeout(a);clearTimeout(b);clearTimeout(c);};},[]);
 return <div className={`loader ${step===3?'loaded':''}`} aria-hidden={step===3}><div className="loader-orbit"><span/></div><p role="status">{['INITIALIZING RETINAL VISION…','LOADING VISUAL SYSTEM…','READY','READY'][step]}</p><small>RETINAAI / SIH 2026</small></div>;
}

