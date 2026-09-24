import type { ReactNode } from 'react';
export function SceneTransition({ id, number, label, children, className='' }: { id:string;number:string;label:string;children:ReactNode;className?:string }) { return <section id={id} className={`scene ${className}`} data-scene><div className="scene-inner"><div className="scene-kicker"><span>{number}</span><i/>{label}</div>{children}</div></section>; }
