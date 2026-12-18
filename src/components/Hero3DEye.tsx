import { Suspense, useEffect, useMemo, useState, Component } from 'react';
import type { ReactNode } from 'react';
import { Canvas } from '@react-three/fiber';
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
function EyeModel() {
 const texture = useMemo(irisTexture, []);
 useEffect(() => () => texture.dispose(), [texture]);
 return <group rotation={[0.06, -0.12, 0]}>
 <mesh><sphereGeometry args={[1.48,80,64]}/><meshPhysicalMaterial color="#adc4d0" roughness={.24} metalness={.18} transparent opacity={.94} clearcoat={1} clearcoatRoughness={.12}/></mesh>
 <mesh position={[0,0,1.49]}><circleGeometry args={[.69,128]}/><meshStandardMaterial map={texture} roughness={.43} metalness={.15}/></mesh>
 <mesh position={[0,0,1.49]} scale={[1,1,.29]}><sphereGeometry args={[.705,64,32,0,Math.PI*2,0,Math.PI/2]}/><meshPhysicalMaterial color="#80bbd1" transparent opacity={.075} roughness={.08} metalness={.5} side={THREE.DoubleSide}/></mesh>
 <mesh position={[-.18,.28,1.515]} rotation={[0,0,-.3]}><planeGeometry args={[.22,.045]}/><meshBasicMaterial color="#e8f9ff" transparent opacity={.75}/></mesh>
 <mesh rotation={[Math.PI/2.1,.25,.2]}><torusGeometry args={[1.85,.004,8,160]}/><meshBasicMaterial color="#63899c" transparent opacity={.4}/></mesh>
 <mesh rotation={[.4,.65,-.35]}><torusGeometry args={[1.98,.003,8,160]}/><meshBasicMaterial color="#63899c" transparent opacity={.22}/></mesh>
 <mesh position={[0,0,1.52]}><planeGeometry args={[2.4,.008]}/><meshBasicMaterial color="#9addff" transparent opacity={.22} depthWrite={false}/></mesh>
 </group>;
}

function EyeFallback() {
  return <div className="static-iris" />;
}

class EyeBoundary extends Component<{children: ReactNode; onReady: () => void}, {error: boolean}> {
  state = {error: false};
  componentDidCatch() { this.props.onReady(); }
  static getDerivedStateFromError() { return {error: true}; }
  render() { return this.state.error ? <EyeFallback /> : this.props.children; }
}

export default function Hero3DEye({onReady}: {onReady: () => void}) {
  const [supported] = useState(() => Boolean(document.createElement('canvas').getContext('webgl2')));
  useEffect(() => {
    if (!supported) onReady();
  }, [supported, onReady]);

  return <EyeBoundary onReady={onReady}>
    {supported ? (
      <Canvas onCreated={onReady} frameloop="demand" resize={{offsetSize: true}} dpr={[1, 1.5]}
        camera={{position: [0, 0, 7], fov: 34}} gl={{antialias: true, alpha: true}}>
        <ambientLight intensity={0.68} />
        <directionalLight position={[-3,4,5]} intensity={2.5} color="#d6eeff" />
        <directionalLight position={[4,-1,1]} intensity={1.2} color="#3876a1" />
        <pointLight position={[0,2,-3]} intensity={9} color="#9bdcff" />
        <Suspense fallback={null}><EyeModel /></Suspense>
      </Canvas>
    ) : <EyeFallback />}
  </EyeBoundary>;
}
