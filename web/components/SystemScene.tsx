'use client';
import {useEffect,useRef} from 'react';
import * as THREE from 'three';

type Props={mode:string;onMode:(mode:string)=>void};
const nodes=[{name:'DEMAND',mode:'Demand',p:[0,2.0,0] as [number,number,number],color:0xc8f27a},{name:'CAPITAL',mode:'Capital',p:[1.8,0,0.4] as [number,number,number],color:0x74c9a0},{name:'INVENTORY',mode:'Inventory',p:[0,-1.8,0.6] as [number,number,number],color:0x91a8ff},{name:'RISK',mode:'Risk',p:[-1.8,0,-0.3] as [number,number,number],color:0xe7a96d}];
export default function SystemScene({mode,onMode}:Props){
 const host=useRef<HTMLDivElement>(null);\n const modeRef=useRef(mode);modeRef.current=mode;
 useEffect(()=>{
  const el=host.current;if(!el)return;
  const scene=new THREE.Scene();
  const camera=new THREE.PerspectiveCamera(38,1,.1,100);camera.position.set(0,0,10);
  const renderer=new THREE.WebGLRenderer({antialias:true,alpha:true});renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));renderer.setSize(el.clientWidth,el.clientHeight);renderer.setClearColor(0x000000,0);el.appendChild(renderer.domElement);
  scene.add(new THREE.AmbientLight(0x9ab89e,1.6));
  const key=new THREE.PointLight(0xc8f27a,42,18);key.position.set(3,4,5);scene.add(key);
  const group=new THREE.Group();scene.add(group);
  const coreMat=new THREE.MeshPhysicalMaterial({color:0x172c20,metalness:.72,roughness:.22,clearcoat:1,emissive:0x24452b,emissiveIntensity:.6});
  const core=new THREE.Mesh(new THREE.IcosahedronGeometry(1.03,5),coreMat);group.add(core);
  const wire=new THREE.Mesh(new THREE.IcosahedronGeometry(1.08,2),new THREE.MeshBasicMaterial({color:0xc8f27a,wireframe:true,transparent:true,opacity:.28}));group.add(wire);
  const knot=new THREE.Mesh(new THREE.TorusKnotGeometry(.56,.035,180,12,2,5),new THREE.MeshStandardMaterial({color:0xc8f27a,metalness:.8,roughness:.2,emissive:0x547b35,emissiveIntensity:.5}));group.add(knot);
  const ringMat=new THREE.MeshBasicMaterial({color:0x7d9d80,transparent:true,opacity:.35});
  [[2.05,.012,Math.PI/2.7],[2.5,.009,-Math.PI/3],[1.72,.008,Math.PI/2]].forEach(([r,t,rot],i)=>{const ring=new THREE.Mesh(new THREE.TorusGeometry(r,t,8,160),ringMat);ring.rotation.set(.8+i*.35,rot, i*.7);group.add(ring);});
  const nodeObjects:THREE.Mesh[]=[];
  nodes.forEach(n=>{const obj=new THREE.Mesh(new THREE.SphereGeometry(.105,24,24),new THREE.MeshStandardMaterial({color:n.color,emissive:n.color,emissiveIntensity:1.4,metalness:.3,roughness:.2}));obj.position.set(...n.p);group.add(obj);nodeObjects.push(obj);
   const pts=[new THREE.Vector3(0,0,0),new THREE.Vector3(...n.p)];const line=new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),new THREE.LineBasicMaterial({color:n.color,transparent:true,opacity:.38}));group.add(line);
  });
  const particleGeo=new THREE.BufferGeometry();const particleCount=650;const positions=new Float32Array(particleCount*3);
  for(let i=0;i<particleCount;i++){const radius=2.8+Math.random()*1.5,theta=Math.random()*Math.PI*2,phi=Math.acos(2*Math.random()-1);positions[i*3]=radius*Math.sin(phi)*Math.cos(theta);positions[i*3+1]=radius*Math.cos(phi);positions[i*3+2]=radius*Math.sin(phi)*Math.sin(theta);}
  particleGeo.setAttribute('position',new THREE.BufferAttribute(positions,3));const particles=new THREE.Points(particleGeo,new THREE.PointsMaterial({color:0x9dbd91,size:.018,transparent:true,opacity:.55}));group.add(particles);
  let down=false,px=0,py=0,rx=0,ry=0,frame=0;
  const pointerDown=(e:PointerEvent)=>{down=true;px=e.clientX;py=e.clientY;el.setPointerCapture(e.pointerId);};
  const pointerMove=(e:PointerEvent)=>{if(!down)return;ry+=(e.clientX-px)*.006;rx+=(e.clientY-py)*.006;px=e.clientX;py=e.clientY;};
  const pointerUp=()=>{down=false;};
  el.addEventListener('pointerdown',pointerDown);el.addEventListener('pointermove',pointerMove);el.addEventListener('pointerup',pointerUp);el.addEventListener('pointercancel',pointerUp);
  const resize=new ResizeObserver(()=>{if(!el.clientWidth||!el.clientHeight)return;camera.aspect=el.clientWidth/el.clientHeight;camera.updateProjectionMatrix();renderer.setSize(el.clientWidth,el.clientHeight);});resize.observe(el);
  const clock=new THREE.Clock();
  const animate=()=>{frame=requestAnimationFrame(animate);const t=clock.getElapsedTime();if(!down){ry+=.0018;rx+=(0-rx)*.012;}group.rotation.set(rx,ry,0);core.rotation.y=t*.12;wire.rotation.y=-t*.08;knot.rotation.x=t*.2;knot.rotation.y=t*.28;particles.rotation.y=-t*.012;nodeObjects.forEach((o,i)=>{const focused=nodes[i].mode===modeRef.current;o.scale.setScalar((focused?1.65:1)+Math.sin(t*1.6+i)*.12);const material=o.material as THREE.MeshStandardMaterial;material.emissiveIntensity=focused?2.8:1.1;});renderer.render(scene,camera);};animate();
  return()=>{cancelAnimationFrame(frame);resize.disconnect();el.removeEventListener('pointerdown',pointerDown);el.removeEventListener('pointermove',pointerMove);el.removeEventListener('pointerup',pointerUp);el.removeEventListener('pointercancel',pointerUp);scene.traverse(o=>{if(o instanceof THREE.Mesh||o instanceof THREE.Points||o instanceof THREE.Line){o.geometry.dispose();const m=o.material;if(Array.isArray(m))m.forEach(x=>x.dispose());else m.dispose();}});renderer.dispose();renderer.domElement.remove();};
 },[]);
 return <div className="scene-wrap">
  <div ref={host} className="scene-canvas" aria-label="Interactive 3D inventory system. Drag to rotate."/>
  <div className="scene-label scene-label-top"><i/> DEMAND FIELD <b>μ / σ²</b></div>
  <div className="scene-label scene-label-right"><i/> CAPITAL FLOW <b>C → q</b></div>
  <div className="scene-label scene-label-bottom"><i/> INVENTORY STATE <b>Iₜ₊₁</b></div>
  <div className="scene-label scene-label-left"><i/> POLICY ENGINE <b>π*</b></div>
  <div className="scene-hint">DRAG TO ROTATE · LIVE MODEL GEOMETRY</div>
  <div className="scene-controls">{nodes.map(n=><button key={n.mode} onClick={()=>onMode(n.mode)} className={mode===n.mode?'scene-chip selected':'scene-chip'}><span style={{background:'#'+n.color.toString(16).padStart(6,'0')}}/>{n.mode}</button>)}</div>
 </div>;
}
