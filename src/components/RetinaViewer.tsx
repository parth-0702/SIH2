import { useEffect, useRef } from 'react';
export type RetinaLayer = 'original' | 'attention' | 'evidence';
// Deterministic synthetic illustration, never a patient photograph or inference input.
export function drawRetina(canvas: HTMLCanvasElement, layer: RetinaLayer, grade = 2) {
 const c=canvas.getContext('2d')!;const s=900;canvas.width=s;canvas.height=s; c.clearRect(0,0,s,s);c.save();c.beginPath();c.arc(450,450,435,0,Math.PI*2);c.clip();
 let seed=208;const random=()=>{seed=(seed*16807)%2147483647;return seed/2147483647;};
 const bg=c.createRadialGradient(570,400,30,450,450,450);bg.addColorStop(0,'#e18042');bg.addColorStop(.38,'#a74528');bg.addColorStop(.75,'#722b24');bg.addColorStop(1,'#180e14');c.fillStyle=bg;c.fillRect(0,0,s,s);
 for(let i=0;i<23000;i++){const x=random()*s,y=random()*s;c.fillStyle=`rgba(${random()>.5?'244,154,91':'30,8,13'},${random()*.07})`;c.beginPath();c.arc(x,y,random()*4+.5,0,Math.PI*2);c.fill();}
 const disc=c.createRadialGradient(592,430,0,592,430,55);disc.addColorStop(0,'#ffeab0');disc.addColorStop(.45,'#f3b369');disc.addColorStop(1,'#d4824300');c.fillStyle=disc;c.fillRect(530,370,125,125);
 function vessel(x:number,y:number,angle:number,length:number,width:number,depth:number){if(depth<0)return;const ex=x+Math.cos(angle)*length,ey=y+Math.sin(angle)*length;const bend=(random()-.5)*length*.6;c.beginPath();c.moveTo(x,y);c.quadraticCurveTo((x+ex)/2+Math.cos(angle+Math.PI/2)*bend,(y+ey)/2+Math.sin(angle+Math.PI/2)*bend,ex,ey);c.strokeStyle=layer==='evidence'?'rgba(99,198,213,.65)':'rgba(51,12,21,.7)';c.lineWidth=width;c.lineCap='round';c.stroke();if(depth>0){vessel(ex,ey,angle+(random()-.5)*.5,length*.7,width*.67,depth-1);vessel(ex,ey,angle+(random()>.5?1:-1)*(.4+random()*.5),length*.55,width*.5,depth-1);}}
 for(let i=0;i<9;i++)vessel(592,430,i/9*Math.PI*2+.4,95+random()*55,6+random()*3,5);
 const macula=c.createRadialGradient(365,460,0,365,460,65);macula.addColorStop(0,'#26172077');macula.addColorStop(1,'#26172000');c.fillStyle=macula;c.fillRect(290,385,150,150);
 const lesions=[[300,285],[410,570],[610,600],[340,320],[640,310]];
 lesions.slice(0, grade === 0 ? 0 : grade === 1 ? 1 : 5).forEach(([x,y],i)=>{c.fillStyle=i<3?'#4a1722':'#e9b968';for(let j=0;j<grade*3;j++){c.beginPath();c.ellipse(x+random()*35,y+random()*32,random()*grade+2,random()*grade+1,0,0,Math.PI*2);c.fill();}});
 if(grade===4)for(let i=0;i<8;i++)vessel(420,330,i/8*Math.PI*2,50,2,4);
 if(layer==='attention'){[lesions[0],lesions[1],lesions[3]].forEach(([x,y])=>{const g=c.createRadialGradient(x,y,2,x,y,100);g.addColorStop(0,'#fff3a9c9');g.addColorStop(.25,'#ffbb3a99');g.addColorStop(.55,'#e7463644');g.addColorStop(1,'#e7463600');c.fillStyle=g;c.fillRect(x-100,y-100,200,200);});}
 if(layer==='evidence'){[lesions[0],lesions[1],lesions[3]].forEach(([x,y],i)=>{c.beginPath();c.arc(x+8,y+8,32,0,Math.PI*2);c.strokeStyle='#eadca2';c.setLineDash([5,5]);c.lineWidth=2;c.stroke();c.setLineDash([]);c.fillStyle='#fff4ca';c.font='24px sans-serif';c.fillText(`0${i+1}`,x+45,y);});}
 c.restore();
}
export function AIScanAnimation({active}:{active:boolean}) {return active?<div className="scan-beam" aria-hidden="true"/>:null;}
export function RetinaViewer({layer='original',scanning=false,compact=false}:{layer?:RetinaLayer;scanning?:boolean;compact?:boolean}) {const ref=useRef<HTMLCanvasElement>(null);useEffect(()=>{if(ref.current)drawRetina(ref.current,layer);},[layer]);return <div className={`retina-viewer ${compact?'compact':''}`}><div className="retina-crosshair"/><canvas ref={ref} role="img" aria-label={`Synthetic retinal illustration, ${layer} layer; not a patient image`}/><AIScanAnimation active={scanning}/><span className="retina-coordinate top">OD / DEMO–001</span><span className="retina-coordinate bottom">SYNTHETIC FUNDUS · 45° FIELD</span></div>;}

