import { createContext, useContext, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { lastAvailableStep, resumeStep, workflowHashes } from './domain';
import type { ScreeningCase } from './domain';
type Role = 'operator' | 'clinician' | 'patient';
type Store = { cases: ScreeningCase[]; current?: ScreeningCase; role: Role; setRole: (role: Role) => void; select: (id: string) => void; add: (c: ScreeningCase) => void; update: (id: string, patch: Partial<ScreeningCase>) => void; reset: () => void; storageError: string; step: number; go: (step: number) => void; newCase: () => void; busy: boolean; setBusy: (value: boolean) => void; notice: string; notify: (text: string) => void };
const Context = createContext<Store | null>(null);
function readCases(): ScreeningCase[] {
  try {
    const value = JSON.parse(localStorage.getItem('retina-demo-v2') || '[]');
    if (!Array.isArray(value)) return [];
    return value.filter(c => c && typeof c.id === 'string' && typeof c.patient === 'string' && typeof c.eye === 'string' && typeof c.centre === 'string' && typeof c.created === 'string' && typeof c.image === 'string' && c.image.startsWith('data:image/') && Array.isArray(c.audit) && (!c.prediction || (Number.isInteger(c.prediction.grade) && c.prediction.grade >= 0 && c.prediction.grade <= 4 && Array.isArray(c.prediction.probabilities) && c.prediction.probabilities.length === 5)) && (!c.review || (Number.isInteger(c.review.grade) && c.review.grade >= 0 && c.review.grade <= 4))).slice(0,12);
  } catch { return []; }
}
function savedSelection() { try { return sessionStorage.getItem('retina-selected') ?? undefined; } catch { return undefined; } }
export function DemoProvider({ children }: { children: ReactNode }) {
  const [cases,setCases] = useState(readCases);
  const [id,setId] = useState<string | undefined>(savedSelection);
  const [role,setRoleState] = useState<Role>('operator');
  const [step,setStep] = useState(0); const [busy,setBusy] = useState(false);
  const [storageError,setStorageError] = useState(''); const [notice,notify] = useState('');
  const current = id === '' ? undefined : cases.find(c => c.id === id) || cases[0];
  const currentRef = useRef(current); currentRef.current = current;
  useEffect(()=>{if(role!=='patient')setStep(previous=>Math.min(previous,lastAvailableStep(current)));},[current,role]);
  useEffect(()=>{if(role!=='patient')setStep(previous=>Math.min(previous,lastAvailableStep(current)));},[current,role]);
  useEffect(()=>{try{localStorage.setItem('retina-demo-v2',JSON.stringify(cases));setStorageError('');}catch{setStorageError('Changes are saved for this session only. Browser storage is unavailable or full; export your reports before closing.');}},[cases]);
  useEffect(()=>{try{if(id!==undefined)sessionStorage.setItem('retina-selected',id);}catch{/* Session persistence is optional. */}},[id]);
  useEffect(()=>{if(!notice)return;const timer=setTimeout(()=>notify(''),5000);return()=>clearTimeout(timer);},[notice]);
  useEffect(()=>{const handle=(event:Event)=>notify((event as CustomEvent<string>).detail);window.addEventListener('retina-notice',handle);return()=>window.removeEventListener('retina-notice',handle);},[]);
  const scrollToFlow = () => requestAnimationFrame(()=>{document.getElementById('workflow-top')?.scrollIntoView({behavior:'instant',block:'start'});document.getElementById('workflow-panel')?.focus({preventScroll:true});});
  const go = (requested:number) => { if(busy)return;const next=Math.min(requested,lastAvailableStep(current));setStep(next);if(next===3)setRoleState('clinician');history.pushState(null,'',`#${workflowHashes[next]}`);scrollToFlow(); };
  useEffect(()=>{const navigate=()=>{const requested=workflowHashes.indexOf(location.hash.slice(1));if(requested<0)return;const next=Math.min(requested,lastAvailableStep(currentRef.current));setStep(next);if(next!==requested){notify('Complete the current step to continue.');history.replaceState(null,'',`#${workflowHashes[next]}`);}requestAnimationFrame(()=>document.getElementById('workflow-top')?.scrollIntoView({behavior:'instant',block:'start'}));};navigate();window.addEventListener('hashchange',navigate);window.addEventListener('popstate',navigate);return()=>{window.removeEventListener('hashchange',navigate);window.removeEventListener('popstate',navigate);};},[]);
  return <Context.Provider value={{cases,current,role,step,go,busy,setBusy,notice,notify,storageError,
    setRole: value=>{if(busy)return;setRoleState(value);if(value==='patient'){const approved=cases.find(c=>c.review?.decision==='approved');setId(approved?.id||'');setStep(4);}else setStep(resumeStep(current));},
    select: key=>{if(busy)return;const selected=cases.find(c=>c.id===key);setId(key);setStep(role==='patient'?4:resumeStep(selected));history.replaceState(null,'',`#${workflowHashes[role==='patient'?4:resumeStep(selected)]}`);scrollToFlow();},
    add: c=>{setCases(old=>[c,...old].slice(0,12));setId(c.id);setStep(0);notify('Image loaded. Quality checks complete.');scrollToFlow();},
    update: (key,patch)=>setCases(old=>old.map(c=>c.id===key?{...c,...patch}:c)),
    newCase: ()=>{if(busy)return;setId('');setStep(0);setRoleState('operator');history.replaceState(null,'','#screening');scrollToFlow();},
    reset: ()=>{if(busy)return;setCases([]);setId('');setStep(0);setRoleState('operator');notify('Demo data cleared. Start a new screening.');}
  }}>{children}</Context.Provider>;
}
export function useDemo(){const context=useContext(Context);if(!context)throw new Error('DemoProvider is required.');return context;}

