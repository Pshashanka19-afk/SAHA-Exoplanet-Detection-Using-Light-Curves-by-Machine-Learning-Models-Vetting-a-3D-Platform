(function(){
var $=function(i){return document.getElementById(i)};
var glCanvas=$('gl'),title=$('title'),main=$('main'),bar=$('bar'),moonBtn=$('moonBtn'),menu=$('menu'),panel=$('panel'),pin=$('pin'),cardEl=$('card');
var bootId=window.__APP_BOOT_ID__||'';
var introKey='exoscope_intro_boot_id';
function hasSeenIntro(){try{return Boolean(bootId&&sessionStorage.getItem(introKey)===bootId)}catch(e){return false}}
function markIntroSeen(){if(bootId){try{sessionStorage.setItem(introKey,bootId)}catch(e){}}}
(function initSoulQuote(){
 var sq=$('soul-quote');
 if(!sq)return;
 var idx=0;
 sq.querySelectorAll('.soul-line').forEach(function(line){
  var txt=line.getAttribute('data-text')||'';
  line.textContent='';
  for(var i=0;i<txt.length;i++){
   var ch=txt[i];
   var sp=document.createElement('span');
   if(ch===' '){
    sp.className='ch sp';
    sp.innerHTML='&nbsp;';
   }else{
    sp.className='ch '+(idx%2===0?'alt-a':'alt-b');
    sp.textContent=ch;
    idx++;
   }
   line.appendChild(sp);
  }
 });
})();
if(typeof THREE==='undefined'){
 markIntroSeen();
 title.className='show dock';main.className='on';$('skip').style.display='none';moonBtn.style.display='flex';
 bar.onclick=function(e){e.preventDefault();window.location.assign('/habitat')};
 return;
}
var W=innerWidth,H=innerHeight,t0=performance.now(),flags={},stage=0,sysA=0,menuOn=false,picked=null;
var camAz=0.35,camEl=0.46,camDist=46,targetZoom=46,dragging=false,dragMoved=false,lastX=0,lastY=0;
var reduce=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;

var P=[
 ["Mercury",0.387,0.383,0.088,"#b5b0a8",5.5,0.28],
 ["Venus",  0.723,0.949,0.76, "#e6c98f",8.2,0.44],
 ["Earth",  1.000,1.000,0.30, "#5b9bff",11.2,0.52],
 ["Mars",   1.524,0.532,0.25, "#d9714a",14.2,0.36],
 ["Jupiter",5.203,11.20,0.34, "#d8b48a",19.0,1.25],
 ["Saturn", 9.537,9.450,0.34, "#e3d3a1",24.2,1.08],
 ["Uranus", 19.19,4.000,0.30, "#9fe0e6",29.0,0.70],
 ["Neptune",30.07,3.880,0.29, "#5876ff",33.5,0.68]
];
P.forEach(function(p,i){p.a0=i*0.95+0.4;p.t=Math.round(278.6*Math.pow(1-p[3],.25)/Math.sqrt(p[1]));p.hz=p[1]>=.95&&p[1]<=1.37});

// Procedural textures (same deterministic fbm aesthetic, higher resolution for 3D)
function mix(a,b,t){t=Math.max(0,Math.min(1,t));return[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t]}
function hs(a,b,s){var n=Math.sin(a*127.1+b*311.7+s*74.7)*43758.5453;return n-Math.floor(n)}
function fbm(u,v,oc,s,sy){sy=sy||1;var t=0,a=.5,f=1,w=0;for(var o=0;o<oc;o++){var gx=4*f,gy=2*f*sy,X=u*gx,Y=v*gy,x0=Math.floor(X),y0=Math.floor(Y),fx=X-x0,fy=Y-y0;fx=fx*fx*(3-2*fx);fy=fy*fy*(3-2*fy);var xa=((x0%gx)+gx)%gx,xb=(xa+1)%gx,q=hs(xa,y0,s+o),q2=hs(xb,y0,s+o),q3=hs(xa,y0+1,s+o),q4=hs(xb,y0+1,s+o),tp=q+(q2-q)*fx,bt=q3+(q4-q3)*fx;t+=a*(tp+(bt-tp)*fy);w+=a;a*=.5;f*=2}return t/w}
var TF={
 Mercury:function(u,v){var n=fbm(u,v,5,1),k=85+120*n,c=fbm(u,v,3,9)>.62?-28:0;return[k+c,k*.95+c,k*.9+c]},
 Venus:function(u,v){return mix([238,208,142],[198,148,88],fbm(u,v,4,2,3))},
 Earth:function(u,v){var n=fbm(u,v,5,3),pl=Math.abs(v-.5)*2,c;if(n>.53){var m=fbm(u,v,3,4);c=mix([52,135,62],[175,146,92],(m-.45)*4)}else c=mix([12,46,128],[34,102,198],n*1.65);if(pl>.89)c=[242,246,252];return c},
 Mars:function(u,v){var n=fbm(u,v,5,6),c=mix([208,112,66],[118,60,42],(n-.45)*2.4);if(Math.abs(v-.5)*2>.92)c=[240,238,235];return c},
 Jupiter:function(u,v){var n=fbm(u,v,4,7,4),b=Math.sin(v*6.2832*7+n*3)*.5+.5,c=mix([234,210,172],[166,110,78],b),dx=(u-.3)*14,dy=(v-.63)*14,d=dx*dx*.5+dy*dy*1.4;if(d<1)c=mix(c,[192,72,50],(1-d)*.9);return c},
 Saturn:function(u,v){var n=fbm(u,v,3,10,4),b=Math.sin(v*6.2832*9+n*2)*.5+.5;return mix([238,218,168],[206,181,126],b)},
 Uranus:function(u,v){return mix([168,224,232],[138,204,218],fbm(u,v,3,11,3))},
 Neptune:function(u,v){var n=fbm(u,v,4,12,3),b=Math.sin(v*6.2832*5+n*2)*.5+.5,c=mix([40,80,222],[72,122,247],b),dx=(u-.6)*12,dy=(v-.42)*12,d=dx*dx*.6+dy*dy*1.5;if(d<1)c=mix(c,[18,32,118],(1-d)*.8);return c}
};
function makePlanetTex(name){
 var w=name==='Earth'?512:256,h=name==='Earth'?256:128,cv=document.createElement('canvas');cv.width=w;cv.height=h;
 var g=cv.getContext('2d'),im=g.createImageData(w,h),fn=TF[name];
 for(var y=0;y<h;y++)for(var x=0;x<w;x++){var c=fn(x/w,y/h),k=(y*w+x)*4;im.data[k]=c[0];im.data[k+1]=c[1];im.data[k+2]=c[2];im.data[k+3]=255}
 g.putImageData(im,0,0);var tx=new THREE.CanvasTexture(cv);tx.wrapS=THREE.RepeatWrapping;return tx;
}
function makeCloudTex(){
 var w=512,h=256,cv=document.createElement('canvas');cv.width=w;cv.height=h;
 var g=cv.getContext('2d'),im=g.createImageData(w,h);
 for(var y=0;y<h;y++)for(var x=0;x<w;x++){var cl=fbm(x/w,y/h,4,5,2),a=cl>0.54?Math.min(220,(cl-0.54)*620):0,k=(y*w+x)*4;im.data[k]=250;im.data[k+1]=252;im.data[k+2]=255;im.data[k+3]=a}
 g.putImageData(im,0,0);var tx=new THREE.CanvasTexture(cv);tx.wrapS=THREE.RepeatWrapping;return tx;
}
function makeGlowTex(inner,mid){
 var cv=document.createElement('canvas');cv.width=256;cv.height=256;var g=cv.getContext('2d'),rg=g.createRadialGradient(128,128,0,128,128,128);
 rg.addColorStop(0,'rgba(255,255,255,1)');rg.addColorStop(.2,inner);rg.addColorStop(.55,mid);rg.addColorStop(1,'rgba(0,0,0,0)');
 g.fillStyle=rg;g.fillRect(0,0,256,256);return new THREE.CanvasTexture(cv);
}

// Three.js Scene Setup
var renderer=new THREE.WebGLRenderer({canvas:glCanvas,antialias:true,powerPreference:'high-performance'});
renderer.setPixelRatio(Math.min(devicePixelRatio||1,2));
renderer.setSize(W,H);
renderer.outputEncoding=THREE.sRGBEncoding;
renderer.toneMapping=THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure=1.15;

var scene=new THREE.Scene();
scene.background=new THREE.Color(0x02030a);
var camera=new THREE.PerspectiveCamera(45,W/H,0.1,1000);

// 3D Starfield
var starGeo=new THREE.BufferGeometry(),sPos=[],sCol=[];
for(var i=0;i<2200;i++){
 var rad=160+Math.random()*220,th=Math.random()*Math.PI*2,ph=Math.acos(2*Math.random()-1);
 sPos.push(rad*Math.sin(ph)*Math.cos(th),rad*Math.sin(ph)*Math.sin(th),rad*Math.cos(ph));
 var tint=Math.random(),cr=tint<.3?0.78:1,cg=tint<.3?0.86:0.95,cb=tint>.7?0.78:1;
 sCol.push(cr,cg,cb);
}
starGeo.setAttribute('position',new THREE.Float32BufferAttribute(sPos,3));
starGeo.setAttribute('color',new THREE.Float32BufferAttribute(sCol,3));
var starField=new THREE.Points(starGeo,new THREE.PointsMaterial({size:0.75,vertexColors:true,transparent:true,opacity:0.85}));
scene.add(starField);

// Intro Group (Binary Stars + Shockwave + Debris)
var introGrp=new THREE.Group();
scene.add(introGrp);
var starA=new THREE.Sprite(new THREE.SpriteMaterial({map:makeGlowTex('rgba(120,175,255,.9)','rgba(60,110,255,.25)'),blending:THREE.AdditiveBlending}));
var starB=new THREE.Sprite(new THREE.SpriteMaterial({map:makeGlowTex('rgba(255,170,95,.9)','rgba(255,100,40,.25)'),blending:THREE.AdditiveBlending}));
var flashSp=new THREE.Sprite(new THREE.SpriteMaterial({map:makeGlowTex('rgba(255,255,255,1)','rgba(190,215,255,.5)'),blending:THREE.AdditiveBlending,transparent:true,opacity:0}));
starA.scale.set(4,4,1);starB.scale.set(3.5,3.5,1);flashSp.scale.set(0.1,0.1,1);
introGrp.add(starA,starB,flashSp);
var shockMesh=new THREE.Mesh(new THREE.RingGeometry(0.95,1.05,64),new THREE.MeshBasicMaterial({color:0xb8d0ff,side:THREE.DoubleSide,transparent:true,opacity:0,blending:THREE.AdditiveBlending}));
introGrp.add(shockMesh);
var debGeo=new THREE.BufferGeometry(),dPos=new Float32Array(180*3),dVel=[];
for(var d=0;d<180;d++){var a1=Math.random()*Math.PI*2,a2=(Math.random()-.5)*0.6,sp=6+Math.random()*18;dVel.push([Math.cos(a1)*Math.cos(a2)*sp,Math.sin(a2)*sp,Math.sin(a1)*Math.cos(a2)*sp])}
debGeo.setAttribute('position',new THREE.BufferAttribute(dPos,3));
var debPts=new THREE.Points(debGeo,new THREE.PointsMaterial({color:0xffe4c4,size:0.25,transparent:true,opacity:0,blending:THREE.AdditiveBlending}));
introGrp.add(debPts);

// Solar System Group
var sysGrp=new THREE.Group();
sysGrp.visible=false;
scene.add(sysGrp);

// Lighting: Sun PointLight casts true 3D directional sunshine across Earth & planets
var sunLight=new THREE.PointLight(0xfff5e0,2.8,0,0);
sysGrp.add(sunLight);
var ambLight=new THREE.AmbientLight(0x162038,0.45);
sysGrp.add(ambLight);

// 3D Sun + Corona Sprite
var sunMesh=new THREE.Mesh(new THREE.SphereGeometry(2.1,48,32),new THREE.MeshBasicMaterial({color:0xfff1cc}));
var sunCorona=new THREE.Sprite(new THREE.SpriteMaterial({map:makeGlowTex('rgba(255,215,130,.92)','rgba(255,150,55,.28)'),blending:THREE.AdditiveBlending,depthWrite:false}));
sunCorona.scale.set(11.5,11.5,1);
sysGrp.add(sunMesh,sunCorona);

// Planets, Orbits, Earth Clouds + Atmosphere + 23.4 deg Axis
var planetObjs=[],orbitLines=[],earthClouds=null,earthAxis=null,earthAtmo=null;
P.forEach(function(p,idx){
 var orbitR=p[5],pr=p[6];
 // Orbit ring
 var pts=[];for(var k=0;k<=128;k++){var ang=k/128*Math.PI*2;pts.push(new THREE.Vector3(Math.cos(ang)*orbitR,0,Math.sin(ang)*orbitR))}
 var oMat=new THREE.LineBasicMaterial({color:p.hz?0x6ec896:0x6e7fa6,transparent:true,opacity:p.hz?0.52:0.24});
 var oLine=new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(pts),oMat);
 sysGrp.add(oLine);orbitLines.push(oLine);

 var holder=new THREE.Group();
 var mat=new THREE.MeshStandardMaterial({color:p[4],roughness:0.82,metalness:0.05});
 var mesh=new THREE.Mesh(new THREE.SphereGeometry(pr,48,32),mat);
 mesh.userData={idx:idx};

 if(p[0]==='Earth'){
  // Tilt Earth's spin group by 23.4 degrees!
  var tiltGrp=new THREE.Group();
  tiltGrp.rotation.z=23.4*Math.PI/180;
  tiltGrp.add(mesh);

  earthClouds=new THREE.Mesh(
   new THREE.SphereGeometry(pr*1.018,48,32),
   new THREE.MeshStandardMaterial({color:0xffffff,transparent:true,opacity:0,depthWrite:false,roughness:0.9})
  );
  tiltGrp.add(earthClouds);

  // Subtle Fresnel atmosphere glow
  earthAtmo=new THREE.Mesh(
   new THREE.SphereGeometry(pr*1.08,48,32),
   new THREE.ShaderMaterial({
    transparent:true,side:THREE.BackSide,blending:THREE.AdditiveBlending,depthWrite:false,
    uniforms:{uFade:{value:0}},
    vertexShader:'varying vec3 vN,vV;void main(){vN=normalize(normalMatrix*normal);vec4 mv=modelViewMatrix*vec4(position,1.0);vV=normalize(-mv.xyz);gl_Position=projectionMatrix*mv;}',
    fragmentShader:'varying vec3 vN,vV;uniform float uFade;void main(){float f=pow(0.7-dot(vN,vV),3.0);gl_FragColor=vec4(0.35,0.68,1.0,clamp(f,0.0,1.0)*(0.55+0.45*uFade));}'
   })
  );
  tiltGrp.add(earthAtmo);

  // 23.4 deg Axis pole line (visible as camera zooms onto Earth)
  var axPts=[new THREE.Vector3(0,-pr*1.48,0),new THREE.Vector3(0,pr*1.48,0)];
  earthAxis=new THREE.Line(
   new THREE.BufferGeometry().setFromPoints(axPts),
   new THREE.LineBasicMaterial({color:0x9fd0ff,transparent:true,opacity:0})
  );
  tiltGrp.add(earthAxis);
  holder.add(tiltGrp);
 }else{
  holder.add(mesh);
 }

 if(p[0]==='Saturn'){
  var ringGeo=new THREE.RingGeometry(pr*1.4,pr*2.35,64);
  var ringMat=new THREE.MeshBasicMaterial({color:0xd8c494,side:THREE.DoubleSide,transparent:true,opacity:0.72});
  var ringMesh=new THREE.Mesh(ringGeo,ringMat);
  ringMesh.rotation.x=Math.PI/2-0.32;
  holder.add(ringMesh);
 }

 sysGrp.add(holder);
 planetObjs.push({holder:holder,mesh:mesh,mat:mat,orbitR:orbitR,r:pr,p:p});
});

// Build procedural planet & cloud textures asynchronously so the intro + SAHA logo start at t=0 immediately
function buildPlanetTexturesAsync(idx){
 if(idx<planetObjs.length){
  var obj=planetObjs[idx];
  obj.mat.map=makePlanetTex(obj.p[0]);
  obj.mat.color.setHex(0xffffff);
  obj.mat.needsUpdate=true;
  setTimeout(function(){buildPlanetTexturesAsync(idx+1)},60);
 }else if(earthClouds){
  earthClouds.material.map=makeCloudTex();
  earthClouds.material.opacity=0.88;
  earthClouds.material.needsUpdate=true;
 }
}
setTimeout(function(){buildPlanetTexturesAsync(0)},400);

function ss(a,b,t){var v=Math.max(0,Math.min(1,(t-a)/(b-a)));return v*v*(3-2*v)}
function reveal(immediate){
 if(flags.rev)return;flags.rev=1;stage=1;
 markIntroSeen();
 if(immediate){
  title.style.transition='none';
  main.style.transition='none';
 }
 $('skip').style.display='none';
 title.className='show dock';
 main.className='on';
 moonBtn.style.display='flex';
 introGrp.visible=false;
 sysGrp.visible=true;
 if(immediate){
  camera.position.set(
   camDist*Math.cos(camEl)*Math.sin(camAz),
   camDist*Math.sin(camEl),
   camDist*Math.cos(camEl)*Math.cos(camAz)
  );
  camera.lookAt(0,0,0);
  void title.offsetWidth;
  title.style.transition='';
  main.style.transition='';
 }
}
function enter(){
 stage=2;
 bar.className='gone';
}

var ray=new THREE.Raycaster(),mouse=new THREE.Vector2();
function pickPlanet(ev){
 if(stage<1||dragMoved)return;
 mouse.x=(ev.clientX/W)*2-1;mouse.y=-(ev.clientY/H)*2+1;
 ray.setFromCamera(mouse,camera);
 var meshes=planetObjs.map(function(o){return o.mesh});
 var hits=ray.intersectObjects(meshes,false);
 if(hits.length){
  picked=hits[0].object.userData.idx;
  showCard(picked);
 }else{
  picked=null;cardEl.style.display='none';
 }
}

var lookTarget=new THREE.Vector3(0,0,0),camPosTarget=new THREE.Vector3();
function animate(now){
 requestAnimationFrame(animate);
 var t=(now-t0)/1000;
 starField.rotation.y+=0.00018;

 if(stage===0){
  camera.position.set(0,6,26);camera.lookAt(0,0,0);
  var T=4.0;
  if(t<T){
   var k=t/T,rad=9.5*(1-k*k)+0.2,ang=5.2*t+1.6*t*t;
   starA.position.set(Math.cos(ang)*rad,Math.sin(ang)*0.6,Math.sin(ang)*rad);
   starB.position.set(-Math.cos(ang)*rad,-Math.sin(ang)*0.6,-Math.sin(ang)*rad);
  }else{
   starA.visible=false;starB.visible=false;
   var d=t-T;
   var fl=Math.max(0,1-d/0.85);
   flashSp.material.opacity=fl;
   flashSp.scale.setScalar(2+fl*26);
   shockMesh.scale.setScalar(1+d*12);
   shockMesh.material.opacity=Math.max(0,0.85-d*0.42);
   shockMesh.rotation.x=Math.PI/2.4;
   debPts.material.opacity=Math.max(0,1-d/2.8);
   var arr=debGeo.attributes.position.array;
   for(var i=0;i<180;i++){var factor=1-Math.exp(-d*1.3);arr[i*3]=dVel[i][0]*factor;arr[i*3+1]=dVel[i][1]*factor;arr[i*3+2]=dVel[i][2]*factor}
   debGeo.attributes.position.needsUpdate=true;
  }
  if(t>4.3&&!flags.show){flags.show=1;title.className='show'}
  if(t>7.2&&!flags.dock){flags.dock=1;title.className='show dock'}
  if(t>9.2)reveal();
 }else{
  var maxSc=Math.max(1,main.scrollHeight-main.clientHeight),u=Math.max(0,Math.min(1,main.scrollTop/maxSc));
  var lockE=ss(0.14,0.56,u),ef=ss(0.45,0.82,u),endCredit=ss(0.76,0.98,u);
  // Slow down Earth's orbital revolution when zoomed close so camera rides gracefully with Earth
  sysA+=0.012*(1-0.88*lockE);
  planetObjs.forEach(function(o,idx){
   var ang=o.p.a0+sysA/Math.pow(o.p[1],1.5)*0.22;
   o.holder.position.set(Math.cos(ang)*o.orbitR,0,Math.sin(ang)*o.orbitR);
   o.mesh.rotation.y+=idx===2?(0.003+ef*0.007):0.004;
  });
  if(earthClouds)earthClouds.rotation.y+=0.0038+ef*0.0085;

  // Fade outer orbits & non-Earth planets smoothly as we focus on Earth
  orbitLines.forEach(function(ol,idx){
   ol.material.opacity=(P[idx].hz?0.52:0.24)*(1-ef);
  });
  if(earthAxis)earthAxis.material.opacity=ef*0.72*(1-endCredit);
  if(earthAtmo)earthAtmo.material.uniforms.uFade.value=ef;

  // Smooth zoom & camera flight: Solar System -> inner system -> Earth's sunlit side -> centered Gravity-style finale
  camDist+=(targetZoom-camDist)*0.08;
  var ePos=planetObjs[2].holder.position;
  // Direction from Sun (0,0,0) to Earth
  var dirSun=ePos.clone().normalize();
  // Position camera on Earth's side-lit angle so half of Earth glows with warm sunshine and half is crisp night!
  var sideVec=new THREE.Vector3(-dirSun.z,0,dirSun.x).normalize();
  var earthCamOffset=sideVec.clone().multiplyScalar(1.9).add(dirSun.clone().multiplyScalar(-0.75)).add(new THREE.Vector3(0,0.45,0)).multiplyScalar(1+0.35*endCredit);
  var earthCamPos=ePos.clone().add(earthCamOffset);

  // Shift look target slightly left of Earth on wide screens, then glide back to center for the final end-credit slide
  var rightShift=W>780?sideVec.clone().multiplyScalar(-0.34*ef*(1-endCredit)):new THREE.Vector3();
  var solarCamPos=new THREE.Vector3(
   camDist*Math.cos(camEl)*Math.sin(camAz),
   camDist*Math.sin(camEl),
   camDist*Math.cos(camEl)*Math.cos(camAz)
  );
  // Intermediate zoom-in towards Sun/inner system before locking on Earth
  var zoomMid=ss(0,0.45,u);
  var zoomedSolar=solarCamPos.clone().multiplyScalar(1-0.65*zoomMid);
  camPosTarget.copy(zoomedSolar).lerp(earthCamPos,lockE);
  lookTarget.set(0,0,0).lerp(ePos.clone().add(rightShift),lockE);

  camera.position.lerp(camPosTarget,0.12);
  camera.lookAt(lookTarget);
 }
 renderer.render(scene,camera);
}
t0=performance.now();
requestAnimationFrame(animate);

// Resize
addEventListener('resize',function(){
 W=innerWidth;H=innerHeight;camera.aspect=W/H;camera.updateProjectionMatrix();renderer.setSize(W,H);
});

// Planet Info Card
var D={"Mercury":[0.330,3.7,4879,"176 Earth days","88 days",0,167,"Almost none (a thin exosphere)","The closest planet to the Sun, yet Venus is hotter."],"Venus":[4.87,8.9,12104,"117 Earth days","225 days",0,464,"Very thick carbon dioxide","The hottest planet, because of a runaway greenhouse effect."],"Earth":[5.97,9.8,12756,"24 hours","365.2 days",1,15,"Nitrogen and oxygen","The only world known to support life, with liquid water on its surface."],"Mars":[0.642,3.7,6792,"24.7 hours","687 days",2,-65,"Thin carbon dioxide","Has the tallest volcano in the solar system, Olympus Mons."],"Jupiter":[1898,23.1,142984,"9.9 hours","11.9 years","90+",-110,"Hydrogen and helium","More massive than all the other planets combined."],"Saturn":[568,9.0,120536,"10.7 hours","29.4 years","140+",-140,"Hydrogen and helium","Its rings are mostly water ice. It is less dense than water."],"Uranus":[86.8,8.7,51118,"17.2 hours","84 years",28,-195,"Hydrogen, helium and methane","Spins tilted on its side, at about 98 degrees."],"Neptune":[102,11.0,49528,"16.1 hours","164.8 years",16,-200,"Hydrogen, helium and methane","Has the fastest winds of any planet, over 2,000 km/h."]};
function showCard(i){
 var p=P[i],d=D[p[0]],au=p[1],mkm=Math.round(au*149.6),wt=Math.round(60*d[1]);
 var rows=[["Distance from Sun",au+" AU ("+mkm.toLocaleString()+" million km)"],["Mass",d[0]+" × 10²⁴ kg ("+(d[0]/5.97).toFixed(2)+" Earth)"],["Diameter",d[2].toLocaleString()+" km ("+p[2]+" Earth)"],["Gravity",d[1]+" m/s² ("+(d[1]/9.8).toFixed(2)+" g)"],["Weight of a 60 kg person",wt+" N (feels like "+(wt/9.8).toFixed(0)+" kg)"],["Mean temperature",d[6]+" °C"],["Equilibrium (calculated)",p.t+" K ("+(p.t-273)+" °C)"],["Day length",d[3]],["Year length",d[4]],["Moons",d[5]],["Atmosphere",d[7]],["Habitable zone",p.hz?"Inside":"Outside"]];
 cardEl.innerHTML='<span class="x">×</span><h3>'+p[0]+'</h3><div class="sub">PLANET '+(i+1)+' FROM THE SUN</div>'+rows.map(function(r){return'<div class="r"><span>'+r[0]+'</span><span>'+r[1]+'</span></div>'}).join('')+'<p>'+d[8]+'</p>';
 cardEl.style.display='block';cardEl.scrollTop=0;
}
cardEl.onclick=function(e){if(e.target.className==='x'){cardEl.style.display='none';picked=null}};

// Hero 3D Orbit Drag, Pinch/Ctrl-Wheel Zoom & Planet Click
var hero=$('hero');
bar.onclick=function(e){e.preventDefault();e.stopPropagation();if(stage===1)window.location.assign('/habitat')};
$('skip').onclick=function(){reveal()};
hero.addEventListener('pointerdown',function(e){if(stage<1||e.target===bar)return;dragging=true;dragMoved=false;lastX=e.clientX;lastY=e.clientY});
hero.addEventListener('pointermove',function(e){
 if(!dragging)return;
 var dx=e.clientX-lastX,dy=e.clientY-lastY;
 if(Math.abs(dx)>3||Math.abs(dy)>3)dragMoved=true;
 camAz-=dx*0.006;camEl=Math.max(0.08,Math.min(1.45,camEl+dy*0.005));
 lastX=e.clientX;lastY=e.clientY;
});
['pointerup','pointercancel','pointerleave'].forEach(function(ev){hero.addEventListener(ev,function(){dragging=false})});
hero.addEventListener('click',function(e){if(e.target!==bar)pickPlanet(e)});
main.addEventListener('wheel',function(e){
 if(stage>=1&&(e.ctrlKey||e.metaKey)){e.preventDefault();targetZoom=Math.max(8,Math.min(90,targetZoom+e.deltaY*0.05))}
},{passive:false});

// Moon Menu with Different Types of Stars
var menuItems=[
 {name:"Guide",       star:"❂", color:"#9ae6b4", tip:"How to Use SAHA × EXO-SCOPE"},
 {name:"Calculation", star:"✦", color:"#8ab8ff", tip:"O/B Blue Supergiant"},
 {name:"Datasets",    star:"✧", color:"#ffd97d", tip:"G-Type Yellow Dwarf"},
 {name:"Exoplanet Lab",star:"✸",color:"#7ef5e8", tip:"Pulsar / Neutron Star"},
 {name:"About",       star:"★", color:"#ff9a6c", tip:"K/M Red-Orange Star"}
];
menuItems.forEach(function(it){
 var d=document.createElement('div');d.className='mitem';d.title=it.tip;
 d.innerHTML='<span class="star" style="color:'+it.color+';text-shadow:0 0 8px '+it.color+'">'+it.star+'</span><span>'+it.name+'</span>';
 d.onclick=function(){menuOn=false;menu.style.display='none';openPanel(it.name)};
 menu.appendChild(d);
});
moonBtn.onclick=function(e){e.stopPropagation();menuOn=!menuOn;menu.style.display=menuOn?'block':'none'};
document.addEventListener('click',function(e){if(menuOn&&!menu.contains(e.target)&&!moonBtn.contains(e.target)){menuOn=false;menu.style.display='none'}});

// Backend-Connected Panels (Datasets & Exoplanet Lab)
var cachedDatasets=null,missionFilter='all';
function clsBadge(c){if(c==='Confirmed Planet')return'<span class="badge ok">Confirmed</span>';if(c==='False Positive')return'<span class="badge fp">False Positive</span>';return'<span class="badge pc">Candidate</span>'}
async function ensureDatasets(){if(cachedDatasets)return cachedDatasets;var r=await fetch('/api/datasets');if(!r.ok)throw new Error('Failed loading datasets');cachedDatasets=await r.json();return cachedDatasets}
function renderDatasetsPanel(data){
 var s=data.summary,list=data.targets.filter(function(t){return missionFilter==='all'||t.mission===missionFilter});
 var catalogs=data.catalogs||[],models=(data.model_comparison||{}).models||[],plots=(data.model_comparison||{}).plots||[];
 var catalogCards=catalogs.map(function(c){return'<div class="box"><h3>'+c.title+'</h3><p>'+c.description+'</p><p class="draft">'+(c.available?Number(c.rows).toLocaleString()+' rows · '+c.columns+' columns':'Not available')+'</p>'+(c.download_url?'<a class="btn sm" href="'+c.download_url+'" download>Download CSV</a>':'')+'</div>'}).join('');
 var metricKeys=models.length?Object.keys(models[0]).filter(function(k){return k!=='model'}):[];
 var metricsTable='<p class="draft">Saved evaluation scores and plots are shown as supplied. Live light-curve analysis uses the available EXO-SCOPE model.</p>'+(models.length?'<div class="tw"><table><tr><th>MODEL</th>'+metricKeys.map(function(k){return'<th>'+k.toUpperCase()+'</th>'}).join('')+'</tr>'+models.map(function(m){return'<tr><td>'+m.model+'</td>'+metricKeys.map(function(k){return'<td>'+((typeof m[k]==='number')?m[k].toFixed(3):(m[k]||'—'))+'</td>'}).join('')+'</tr>'}).join('')+'</table></div>':'<p class="draft">Model comparison metrics are not available.</p>');
 var plotCards=plots.map(function(p){return'<a class="box" href="'+p.url+'" target="_blank" rel="noopener"><h3>'+p.title+'</h3><img loading="lazy" src="'+p.url+'" alt="'+p.title+'" style="width:100%;height:auto;border-radius:8px"></a>'}).join('');
 pin.innerHTML='<h2>EXO-SCOPE Light-Curve Datasets</h2><div class="pills">'+
 '<span class="pill">Total Targets: '+s.total_targets+'</span>'+
 '<span class="pill">Kepler: '+s.by_mission.kepler+'</span>'+
 '<span class="pill">K2: '+s.by_mission.k2+'</span>'+
 '<span class="pill">TESS: '+s.by_mission.tess+'</span>'+
 '<span class="pill">Observations: '+s.total_observations+'</span>'+
 '<span class="pill">Data Points: '+s.total_data_points.toLocaleString()+'</span></div>'+
 '<div class="pills">'+['all','kepler','k2','tess'].map(function(m){return'<button class="btn sm '+(missionFilter===m?'active':'')+'" data-m="'+m+'">'+m.toUpperCase()+'</button>'}).join('')+'</div>'+
 '<div class="tw"><table><tr><th>MISSION</th><th>TARGET ID</th><th>NAME</th><th>CLASS</th><th>PERIOD (d)</th><th>OBS</th><th>ACTION</th></tr>'+
 list.map(function(t){return'<tr><td>'+t.mission.toUpperCase()+'</td><td>'+t.target_id+'</td><td>'+t.target_name+'</td><td>'+clsBadge(t.classification)+'</td><td>'+(t.catalog_period_d?Number(t.catalog_period_d).toFixed(3):'—')+'</td><td>'+t.observations+'</td><td><button class="btn sm analyze-btn" data-m="'+t.mission+'" data-id="'+t.target_id+'">Analyze</button></td></tr>'}).join('')+
 '</table></div>'+ '<h2>Organized Planet and Stellar Catalogs</h2><div class="grid2">'+catalogCards+'</div>'+ '<h2>Saved Model Evaluation</h2>'+metricsTable+'<div class="grid2">'+plotCards+'</div>';
 pin.querySelectorAll('[data-m]:not(.analyze-btn)').forEach(function(b){b.onclick=function(){missionFilter=b.dataset.m;renderDatasetsPanel(data)}});
 pin.querySelectorAll('.analyze-btn').forEach(function(b){b.onclick=function(){openLab(b.dataset.m,b.dataset.id)}});
}
function rowHtml(k,v){return'<div class="r"><span>'+k+'</span><span>'+v+'</span></div>'}
function renderAnalysisResult(res){
 var d=res.detection,p=res.physics,o=res.observational,a=o.artifacts,isPlanet=d.classification.indexOf('Planet')===0;
 $('out').innerHTML='<div class="pills" style="margin-top:16px"><span class="badge '+(isPlanet?'ok':'fp')+'">'+d.classification+' ('+(d.probability*100).toFixed(1)+'%)</span><span class="pill">'+o.nasa_cross_match+'</span></div>'+
 '<div class="grid2"><div class="box"><h3>A. Transit Detection & ML Vetting</h3>'+
 rowHtml('Orbital Period',d.period_days+' d ('+d.period_hours+' h)')+
 rowHtml('Transit Depth',d.depth_ppm+' ppm ('+d.depth_pct+'%)')+
 rowHtml('Transit Duration',d.duration_hours+' h')+
 rowHtml('Confidence (SDE / SNR)',d.sde+' / '+d.snr)+
 rowHtml('Odd-Even Discrepancy',d.odd_even_sigma+' σ'+(d.harmonic_corrected?' (2P Corrected)':''))+
 rowHtml('U-Shape Flatness',d.u_shape_flatness)+
 '</div><div class="box"><h3>B. Physical Planet & Habitability</h3>'+
 rowHtml('Planetary Radius',p.radius_earth+' R⊕ ('+p.radius_jupiter+' R_J, '+Number(p.radius_km).toLocaleString()+' km)')+
 rowHtml('Distance from Star',p.semi_major_axis_au+' AU ('+p.semi_major_axis_mkm+' M km)')+
 rowHtml('Estimated Mass',p.mass_earth+' M⊕ ('+p.mass_jupiter+' M_J)')+
 rowHtml('Density & Type',p.density_g_cm3+' g/cm³ — '+p.composition)+
 rowHtml('Surface Gravity',p.surface_gravity_ms2+' m/s² ('+p.surface_gravity_g+' g)')+
 rowHtml('70 kg Explorer Weight',p.human_weight_70kg_kg+' kg')+
 rowHtml('Host Star',p.star_teff_k+' K (Type '+p.star_spectral_type+')')+
 rowHtml('Distance from Earth',p.distance_display)+
 rowHtml('Climate & HZ',p.equilibrium_temp_k+' K ('+p.equilibrium_temp_c+' °C) — '+p.habitable_zone_status)+
 rowHtml('ESI & Tidal Locking','ESI '+p.earth_similarity_index+' | '+p.tidal_locking_status)+
 rowHtml('JWST Feasibility','H = '+o.scale_height_km+' km | TSM = '+o.jwst_tsm+' ('+o.jwst_priority+')')+
 '</div></div>'+
 '<div class="pills" style="margin-top:14px">'+
 '<a class="btn sm" href="'+a.folded_csv+'" download>Download Folded CSV</a>'+
 '<a class="btn sm" href="'+a.discovery_dossier+'" download>Download Discovery Dossier (.txt)</a>'+
 '</div><div class="plots"><img src="'+a.three_panel_plot+'" alt="3-Panel Transit"><img src="'+a.orbit_map_plot+'" alt="2D Orbit Map"></div>';
}
async function openLabLegacy(preMission,preId){
 panel.style.display='block';$('close').style.display='block';panel.scrollTop=0;
 pin.innerHTML='<h2>Exoplanet Lab</h2><p class="draft">Loading target catalog...</p>';
 try{
  var data=await ensureDatasets();
  var opts=data.targets.map(function(t){return'<option value="'+t.mission+'|'+t.target_id+'"'+(preMission===t.mission&&preId===t.target_id?' selected':'')+'>'+t.mission.toUpperCase()+' · '+t.target_id+' — '+t.target_name+'</option>'}).join('');
  pin.innerHTML='<h2>Exoplanet Lab (Time + Flux → 21 Outputs)</h2>'+
  '<div class="grid2"><div class="box"><h3>1. Analyze Collected NASA Target</h3>'+
  '<div class="form-row"><label style="flex:1">Target Star<select id="selT">'+opts+'</select></label></div>'+
  '<div class="form-row"><label>Min P (d)<input id="minP" type="number" step="0.1" value="0.4" style="width:85px"></label><label>Max P (d)<input id="maxP" type="number" step="0.5" value="15.0" style="width:85px"></label><button class="btn sm" id="runTarget">Analyze Target</button></div></div>'+
  '<div class="box"><h3>2. Or Upload Custom Time + Flux CSV</h3>'+
  '<div class="form-row"><label style="flex:1">CSV File (TIME, FLUX)<input id="csvFile" type="file" accept=".csv"></label></div>'+
  '<div class="form-row"><label>Star Teff (K)<input id="sTeff" type="number" value="5778" style="width:85px"></label><label>Star R (R☉)<input id="sRad" type="number" step="0.1" value="1.0" style="width:75px"></label><label>Star M (M☉)<input id="sMass" type="number" step="0.1" value="1.0" style="width:75px"></label><button class="btn sm" id="runCsv">Analyze CSV</button></div></div></div>'+
  '<div id="out"></div>';
  async function runTarget(){
   var parts=$('selT').value.split('|');$('out').innerHTML='<p class="draft">Running Tukey biweight detrending, BLS periodogram, ML vetting, and physics...</p>';
   var r=await fetch('/api/analyze/target',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mission:parts[0],target_id:parts[1],min_period:+$('minP').value,max_period:+$('maxP').value})});
   var j=await r.json();if(!r.ok){$('out').innerHTML='<p style="color:#feb2b2">'+j.detail+'</p>';return}renderAnalysisResult(j);
  }
  $('runTarget').onclick=runTarget;
  $('runCsv').onclick=async function(){
   var f=$('csvFile').files[0];if(!f){alert('Choose a CSV file first');return}
   $('out').innerHTML='<p class="draft">Analyzing uploaded light curve...</p>';
   var fd=new FormData();fd.append('file',f);fd.append('min_period',$('minP').value);fd.append('max_period',$('maxP').value);fd.append('star_teff',$('sTeff').value);fd.append('star_rad',$('sRad').value);fd.append('star_mass',$('sMass').value);
   var r=await fetch('/api/analyze/csv',{method:'POST',body:fd});var j=await r.json();
   if(!r.ok){$('out').innerHTML='<p style="color:#feb2b2">'+j.detail+'</p>';return}renderAnalysisResult(j);
  };
  if(preMission&&preId)runTarget();
 }catch(err){pin.innerHTML='<h2>Exoplanet Lab</h2><p style="color:#feb2b2">'+err.message+'</p>'}
}
function openLab(preMission,preId){
 var url='/habitat';
 if(preMission&&preId){url+='?'+new URLSearchParams({mission:preMission,target_id:preId}).toString()}
 window.location.assign(url);
}
var HTMLS={
 "Guide":`<h2>How to Use SAHA × EXO-SCOPE</h2>
 <p>Everything you need to explore the 3D Solar System, scan real NASA starlight records, and understand every planet profile.</p>
 <div class="grid2">
  <div class="box"><h3>1. Exploring the 3D Solar System (/)</h3>
   <p>• <strong>Drag</strong> anywhere on space to orbit around the Sun.</p>
   <p>• <strong>Ctrl / Cmd + Scroll</strong> to zoom in and out.</p>
   <p>• <strong>Click any planet</strong> to open its live comparison card.</p>
   <p>• <strong>Scroll down</strong> to fly smoothly in toward Earth’s sunlit side.</p>
   <p>• Click <strong>Let’s Find Our Habitat</strong> or open <strong>Exoplanet Lab</strong> in the Moon menu to start scanning real exoplanets.</p>
  </div>
  <div class="box"><h3>2. One-Click Auto-Scan (/habitat)</h3>
   <p>• Click <strong>Discover New World (Auto-Scan)</strong> for the fastest experience.</p>
   <p>• Each click samples 10 fresh datasets across <strong>Kepler, K2, and TESS</strong>, cleans stellar variability, runs Box Least Squares transit search, checks odd/even &amp; secondary eclipses, and scores them with our Random Forest model.</p>
   <p>• An unvisited <strong>Planet Candidate or Binary False Positive</strong> from the batch opens automatically in 3D alongside 4 plain-English cards.</p>
  </div>
  <div class="box"><h3>3. Using the 3D Discovery Stage</h3>
   <p>• <strong>3D World &amp; Orbit:</strong> Drag to rotate around the host star and orbiting exoplanet (colored by temperature &amp; composition).</p>
   <p>• <strong>Far From Home (Milky Way):</strong> Zooms out to show Earth &amp; Sun at 0 ly, the glowing light-beam distance in Light-Years, and the star’s real direction inside our Milky Way Galaxy.</p>
  </div>
  <div class="box"><h3>4. Allowed Input Ranges (Min / Max)</h3>
   <p>• <strong>Minimum Period:</strong> <code>0.2</code> to <code>30.0 days</code> (recommended: <code>0.4</code>)</p>
   <p>• <strong>Maximum Period:</strong> <code>0.7</code> to <code>365.0 days</code> (recommended: <code>15.0</code>; at least 0.5 d above Min)</p>
   <p>• <strong>Star Temperature:</strong> <code>2,300</code> to <code>30,000 K</code> (Sun = <code>5,778 K</code>)</p>
   <p>• <strong>Star Radius:</strong> <code>0.08</code> to <code>25.0 R☉</code> (Sun = <code>1.0</code>)</p>
   <p>• <strong>Star Mass:</strong> <code>0.08</code> to <code>15.0 M☉</code> (Sun = <code>1.0</code>)</p>
   <p>• <strong>Custom CSV:</strong> Max <code>25 MB</code>, ≥ <code>60</code> rows with <code>TIME</code> &amp; <code>FLUX</code> columns.</p>
  </div>
 </div>
 <h3>Understanding the 4 Result Cards</h3>
 <p><strong>1. Signal &amp; Detection Confidence:</strong> Orbital period, dimming depth in ppm, duration, ML probability &amp; SDE strength, plus binary-star vetting.</p>
 <p><strong>2. Planet vs. Earth Comparison:</strong> Size, mass, surface gravity (and what a 70 kg explorer weighs), orbital distance &amp; speed, climate, Habitable Zone, and Earth Similarity Index (0–1).</p>
 <p><strong>3. Host Star &amp; Distance from Home:</strong> Star temperature &amp; spectral class, size/luminosity vs Sun, distance in Light-Years &amp; Parsecs, and Milky Way sky direction.</p>
 <p><strong>4. NASA Verification &amp; JWST Follow-Up:</strong> Archive match, JWST Transmission Spectroscopy Metric (TSM ≥ 40 = High Priority), and downloadable dossier &amp; folded CSV.</p>`,
 "Calculation":`<h2>Calculation Reference</h2>
 <p>Equations supplied for the EXO-SCOPE detection, vetting, planetary properties, habitability, follow-up, and ephemeris calculations. Periods are in days unless stated otherwise.</p>
 <h3>Signal Detection and Vetting</h3>
 <code>Signal Detection Efficiency (SDE)<br>SDE = (P_peak − mean(P)) / std(P)</code>
 <code>Detection gate from the supplied reference<br>Candidate passes the detection gate if SDE ≥ 6.0, or SNR ≥ 8.0, or detected transits ≥ 3</code>
 <code>Phase folding<br>phase = ((time − T0 + 0.5 × period) mod period) / period − 0.5</code>
 <code>Transit box depth and uncertainty<br>depth = median(flux_out) − median(flux_in)<br>sigma_in = MAD(flux_out) / sqrt(N_in)<br>SNR = depth / sigma_in</code>
 <code>Odd/even vetting<br>odd_even_sigma = |depth_odd − depth_even| / sqrt(sigma_odd² + sigma_even²)<br>odd_even_relative = |depth_odd − depth_even| / (0.5 × (|depth_odd| + |depth_even|))<br>Flag mismatch when sigma ≥ 5 and relative difference ≥ 0.30</code>
 <code>Duty cycle<br>duty_cycle = transit_duration / period<br>Long-duty-cycle flag when duty_cycle ≥ 0.18</code>
 <h3>Planetary and Stellar Properties (IAU 2015 Nominal)</h3>
 <code>Planet radius from transit depth (approximate; neglects limb darkening &amp; dilution)<br>R_Sun = 695,700 km · R_Earth (eq.) = 6,378.1 km · R_Jup (eq.) = 71,492 km<br>R_earth = sqrt(depth) × R_star × 109.076<br>R_jupiter = R_earth / 11.209<br>Deep-eclipse binary guard: R_p ≥ 22.42 R_earth (2 R_J) when R_star is valid; else depth ≥ 0.04</code>
 <code>Semi-major axis (Kepler’s third law)<br>a_AU = [M_star × (period_days / 365.256363)²]^(1/3)<br>a_km = a_AU × 149,597,870.7</code>
 <code>Orbital velocity<br>v_orbital = 2 × pi × a_km / (period_days × 86,400) km/s<br>Earth velocity ratio = v_orbital / 29.78</code>
 <code>Distance from parallax<br>distance_pc = 1,000 / parallax_mas<br>distance_ly = distance_pc × 3.26156</code>
 <code>Planet mass (live analysis)<br>Use a matching measured radial-velocity catalog mass when available; otherwise Chen &amp; Kipping (2017) continuous relations (flagged as estimated):<br>• Terran (R &lt; 1.23): R = 1.008 × M^0.279 ⇒ M = (R / 1.008)^(1 / 0.279)<br>• Neptunian (1.23 ≤ R &lt; 14.3): R = 0.808 × M^0.589 ⇒ M = (R / 0.808)^(1 / 0.589)<br>• Degenerate Jovian (R ≥ 14.3): mass nearly degenerate (S = −0.044); uses 1 M_J (317.83 M_E) ref<br>M_jupiter = M_earth / 317.83</code>
 <code>Density, gravity, human weight, and escape velocity<br>density = 5.51 × M_earth / R_earth³ g/cm³<br>g_relative = M_earth / R_earth² · g = g_relative × 9.80665 m/s²<br>70 kg reference weight = 70 × g_relative kg-equivalent<br>v_escape = 11.186 × sqrt(M_earth / R_earth) km/s</code>
 <code>Equilibrium temperature &amp; luminosity (IAU T_eff_Sun = 5,772 K)<br>L_star = R_star² × (T_eff / 5,772)⁴ · R_star / a = (R_star × 0.00465047) / a_AU<br>T_eq = T_eff × sqrt(R_star / a) × [0.25 × (1 − A)]^(1/4)<br>• TSM uses A = 0 (Kempton+2018 convention; Earth T_eq = 278.3 K)<br>• Climate &amp; ESI use assumed A = 0.30 (Earth T_eq = 254.6 K)<br>S_earth = L_star / a_AU² · S_W/m² = S_earth × 1,361</code>
 <code>Conservative Habitable Zone (Kopparapu et al. 2013/2014, valid 2,600 ≤ T_eff ≤ 7,200 K)<br>T_* = T_eff − 5,780 · S_eff = S_eff⊙ + a·T_* + b·T_*² + c·T_*³ + d·T_*⁴<br>d_in (Runaway Greenhouse) = sqrt(L_star / S_eff_rg)<br>d_out (Maximum Greenhouse) = sqrt(L_star / S_eff_mg)</code>
 <code>Earth Similarity Index (Schulze-Makuch+2011, 4 parameters)<br>ESI_x = [1 − |(x − x0) / (x + x0)|]^(w / 4) · ESI = ∏ ESI_x<br>Refs &amp; weights: R (1.0, 0.57), rho (5.51, 1.07), v_esc (11.186, 0.70), T_eq (288 K, 5.58)<br>Interior ESI = sqrt(ESI_R × ESI_rho) · Surface ESI = sqrt(ESI_v × ESI_T)</code>
 <h3>Atmosphere, JWST &amp; Ephemeris</h3>
 <code>Atmospheric scale height (approx.; assumed mu &amp; A = 0.30)<br>mu = 18 (R &lt; 1.5), 4 (1.5 ≤ R &lt; 2.75), or 2.3 (R ≥ 2.75) g/mol<br>H = 8.31446 × T_eq / (mu × g) km</code>
 <code>JWST Transmission Spectroscopy Metric (Kempton et al. 2018, Eq. 1)<br>TSM = S × (R_earth³ × T_eq(A=0)) / (M_earth × R_star²) × 10^(−m_J / 5)<br>S = 0.190 (R &lt; 1.5; cutoff TSM &gt; 10), 1.26 (1.5–2.75; &gt; 90), 1.28 (2.75–4.0; &gt; 90), 1.15 (4.0–10.0; &gt; 90)<br>R ≥ 10 R_earth flagged outside calibration; missing J-mag flagged brightness-uncalibrated</code>
 <code>Forward transit ephemeris (Mission time + BJD conversion)<br>T_mid(i) = T0 + i × period<br>BJD = BKJD + 2,454,833.0 (Kepler/K2) · BJD = BTJD + 2,457,000.0 (TESS)</code>
 <code>NASA archive period-match error (checks fundamental and half-period aliases)<br>error_percent = min(|P_detected − P_NASA| / P_NASA,<br>                     |P_detected − 0.5 × P_NASA| / (0.5 × P_NASA)) × 100</code>`,
 "About":'<h2>About</h2><p>SAHA × EXO-SCOPE combines an interactive 3D Three.js solar-system habitat model with real photometric light-curve datasets from NASA Kepler, K2, and TESS and an evidence-driven ML transit detection & vetting backend.</p>'
};
async function openPanel(n){
 if(n==='Exoplanet Lab'){openLab();return}
 panel.style.display='block';$('close').style.display='block';panel.scrollTop=0;
 if(n==='Datasets'){
  pin.innerHTML='<h2>Datasets</h2><p class="draft">Loading Kepler, K2, and TESS manifests...</p>';
  try{renderDatasetsPanel(await ensureDatasets())}catch(e){pin.innerHTML='<h2>Datasets</h2><p style="color:#feb2b2">'+e.message+'</p>'}
  return;
 }
 pin.innerHTML=HTMLS[n];
}
$('close').onclick=function(){panel.style.display='none';$('close').style.display='none'};
if(hasSeenIntro()||reduce)reveal(true);
})();
