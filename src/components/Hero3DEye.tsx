import { Suspense, useEffect, useMemo, useRef, useState, Component } from 'react';
import type { ReactNode } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import * as THREE from 'three';

// Original procedural asset: replace EyeModel with a local GLTF without changing the story rig.
function irisTexture() {
 const canvas=document.createElement('canvas'); canvas.width=1024;canvas.height=1024;const ctx=canvas.getContext('2d')!;
 const bg=ctx.createRadialGradient(512,512,100,512,512,500);bg.addColorStop(0,'#050c12');bg.addColorStop(.27,'#204456');bg.addColorStop(.5,'#80b2bf');bg.addColorStop(.75,'#416c7d');bg.addColorStop(.94,'#1b3542');bg.addColorStop(1,'#091118');ctx.fillStyle=bg;ctx.fillRect(0,0,1024,1024);
 let seed=37;const rand=()=>{seed=(seed*16807)%2147483647;return seed/2147483647;};
 for(let i=0;i<2400;i++){const a=rand()*Math.PI*2,r=130+rand()*75,end=380+rand()*110;ctx.beginPath();ctx.moveTo(512+Math.cos(a)*r,512+Math.sin(a)*r);ctx.quadraticCurveTo(512+Math.cos(a+.02)*300,512+Math.sin(a+.02)*300,512+Math.cos(a)*end,512+Math.sin(a)*end);ctx.strokeStyle=`rgba(${100+rand()*110},${150+rand()*95},${165+rand()*85},${.07+rand()*.3})`;ctx.lineWidth=.5+rand()*2;ctx.stroke();}
 for(let i=0;i<100;i++){const a=i/100*Math.PI*2;ctx.beginPath();ctx.arc(512,512,175+rand()*35,a,a+.04);ctx.strokeStyle='#a1b8ab66';ctx.lineWidth=3;ctx.stroke();}
 const pupil=ctx.createRadialGradient(512,512,118,512,512,158);pupil.addColorStop(0,'#010307');pupil.addColorStop(.8,'#010409');pupil.addColorStop(1,'#10232a00');ctx.fillStyle=pupil;ctx.beginPath();ctx.arc(512,512,159,0,Math.PI*2);ctx.fill();
 const texture=new THREE.CanvasTexture(canvas);texture.colorSpace=THREE.SRGBColorSpace;return texture;
}
function EyeModel({ paused }: {paused:boolean}) {
 const root=useRef<THREE.Group>(null);const shell=useRef<THREE.MeshPhysicalMaterial>(null);const scan=useRef<THREE.Mesh>(null);const texture=useMemo(irisTexture,[]);const elapsed=useRef(0);
 useEffect(()=>()=>texture.dispose(),[texture]);
 useFrame((state,dt)=>{if(!root.current)return; if(!paused)elapsed.current+=Math.min(dt,.04);const t=elapsed.current; const h=window.innerHeight;const scroll=window.scrollY/h;const mobile=window.innerWidth<760;const entry=Math.min(Math.max(scroll-.65,0),1.2);const finale=scroll>7.3;
 const targetScale=(finale?1.15:scroll<2?1+entry*.65:.85)*(mobile?.53:1);const scale=THREE.MathUtils.damp(root.current.scale.x,targetScale,3,dt);root.current.scale.setScalar(scale);
 root.current.rotation.y=THREE.MathUtils.damp(root.current.rotation.y,Math.sin(t*.18)*.1+(finale?0:-.28)+Math.min(scroll,.9)*.15,3,dt);root.current.rotation.x=Math.sin(t*.23)*.045+.08;root.current.rotation.z=Math.sin(t*.13)*.025;
 root.current.position.x=THREE.MathUtils.damp(root.current.position.x,mobile?0:finale?.5:scroll<2?1.05:-.5,3,dt);root.current.position.y= (mobile?1.25:.08)+Math.sin(t*.55)*.045;
 if(shell.current)shell.current.opacity=THREE.MathUtils.damp(shell.current.opacity,scroll>1.4&&!finale?.16:.94,3,dt);
 if(scan.current)scan.current.position.y=Math.sin(t*.45)*1.4;
 state.camera.position.x=THREE.MathUtils.damp(state.camera.position.x,paused?0:state.pointer.x*.1,2,dt);state.camera.position.z=THREE.MathUtils.damp(state.camera.position.z,scroll>1&&scroll<2.3?5.8:7,2,dt);state.camera.lookAt(0,0,0);
 });
 return <group ref={root}>
 <mesh><sphereGeometry args={[1.48,80,64]}/><meshPhysicalMaterial ref={shell} color="#adc4d0" roughness={.24} metalness={.18} transparent opacity={.94} clearcoat={1} clearcoatRoughness={.12}/></mesh>
 <mesh position={[0,0,1.49]}><circleGeometry args={[.69,128]}/><meshStandardMaterial map={texture} roughness={.43} metalness={.15}/></mesh>
 <mesh position={[0,0,1.49]} scale={[1,1,.29]}><sphereGeometry args={[.705,64,32,0,Math.PI*2,0,Math.PI/2]}/><meshPhysicalMaterial color="#80bbd1" transparent opacity={.075} roughness={.08} metalness={.5} side={THREE.DoubleSide}/></mesh>
 <mesh position={[-.18,.28,1.515]} rotation={[0,0,-.3]}><planeGeometry args={[.22,.045]}/><meshBasicMaterial color="#e8f9ff" transparent opacity={.75}/></mesh>
 <mesh rotation={[Math.PI/2.1,.25,.2]}><torusGeometry args={[1.85,.004,8,160]}/><meshBasicMaterial color="#63899c" transparent opacity={.4}/></mesh>
 <mesh rotation={[.4,.65,-.35]}><torusGeometry args={[1.98,.003,8,160]}/><meshBasicMaterial color="#63899c" transparent opacity={.22}/></mesh>
 <mesh ref={scan} position={[0,0,1.52]}><planeGeometry args={[2.4,.008]}/><meshBasicMaterial color="#9addff" transparent opacity={.22} depthWrite={false}/></mesh>
 </group>;
}
function Particles({paused}:{paused:boolean}){const points=useRef<THREE.Points>(null);const positions=useMemo(()=>{const p=new Float32Array(75*3);for(let i=0;i<p.length;i++)p[i]=Math.sin(i*79.31)*9;return p;},[]);useFrame((_,dt)=>{if(points.current&&!paused)points.current.rotation.y+=dt*.012;});return <points ref={points}><bufferGeometry><bufferAttribute attach="attributes-position" args={[positions,3]}/></bufferGeometry><pointsMaterial size={.012} color="#91b9d4" transparent opacity={.5} sizeAttenuation/></points>;}
class EyeBoundary extends Component<{children:ReactNode;onReady:()=>void},{error:boolean}>{state={error:false};componentDidCatch(){this.props.onReady();}static getDerivedStateFromError(){return{error:true};}render(){return this.state.error?<div className="eye-fallback"><span>◎</span><small>RETINAL VISION / 3D PREVIEW UNAVAILABLE</small></div>:this.props.children;}}
export default function Hero3DEye({paused,onReady}:{paused:boolean;onReady:()=>void}) {
 const [supported,setSupported]=useState(true);useEffect(()=>{const c=document.createElement('canvas');setSupported(Boolean(c.getContext('webgl2')));},[]);
 useEffect(()=>{if(!supported)onReady();},[supported,onReady]);
 return <div className="eye-stage" aria-hidden="true"><EyeBoundary onReady={onReady}>{supported?<Canvas onCreated={onReady} dpr={[1,1.5]} camera={{position:[0,0,7],fov:39}} gl={{antialias:true,alpha:true,powerPreference:'high-performance'}}><ambientLight intensity={.45}/><directionalLight position={[-3,4,5]} intensity={2.5} color="#d6eeff"/><directionalLight position={[4,-1,1]} intensity={1.2} color="#3876a1"/><pointLight position={[0,2,-3]} intensity={9} color="#9bdcff"/><Suspense fallback={null}><EyeModel paused={paused}/><Particles paused={paused}/></Suspense></Canvas>:<div className="eye-fallback"><span>◎</span><small>RETINAL VISION / SIMPLIFIED VIEW</small></div>}</EyeBoundary></div>;
}


