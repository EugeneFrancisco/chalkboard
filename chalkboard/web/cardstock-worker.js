'use strict';
importScripts('/cardstock-geometry.js');

const geometryCache = new Map();
function sheet(id,width,height) {
  const key = [id,width,height].join(':');
  let entry = geometryCache.get(key);
  if (!entry) {
    // The immutable node ID survives edits, undo and restarts.
    let seed = 2166136261;
    for (const c of id) seed = Math.imul(seed ^ c.charCodeAt(0),16777619) >>> 0;
    entry = {seed,geometry:CardstockGeometry.generate(seed,width,height)};
  }
  geometryCache.delete(key);
  geometryCache.set(key,entry);
  if (geometryCache.size > 64) geometryCache.delete(geometryCache.keys().next().value);
  return entry;
}

// Sample two octaves at curve points in board coordinates. This keeps the
// cost proportional to the fold network, independent of zoom or display DPI.
function displacement(seed,width,height) {
  function value(x,y,channel) {
    let n = seed ^ Math.imul(x,374761393) ^ Math.imul(y,668265263) ^ channel;
    n = Math.imul(n ^ (n>>>13),1274126177);
    return ((n ^ (n>>>16))>>>0)/4294967296-.5;
  }
  function noise(x,y,channel) {
    const i = Math.floor(x), j = Math.floor(y);
    const dx = x-i, dy = y-j;
    const u = dx*dx*(3-2*dx), v = dy*dy*(3-2*dy);
    const top = (1-u)*value(i,j,channel)+u*value(i+1,j,channel);
    const bottom = (1-u)*value(i,j+1,channel)+u*value(i+1,j+1,channel);
    return (1-v)*top+v*bottom;
  }
  return ({x,y}) => {
    // Leave room for the slightly irregular outline, keeping outer edges
    // straight and damping the warp close to the sheet boundary.
    const edge = Math.min(x,y,width-x,height-y);
    const amount = 28*.5*Math.min(1,edge/18);
    const offset = c => amount*(noise(x/40,y/40,c)+.5*noise(x/20,y/20,c+1));
    return {x:x*(1+6/width)-3+offset(0),y:y*(1+6/height)-3+offset(2)};
  };
}

const fmt = n => Math.round(n*100)/100;
const xy = p => fmt(p.x)+' '+fmt(p.y);

// Every segment uses the same samples in both directions. Fit a quadratic
// through each displaced midpoint so the edges remain smooth at 400%.
function curve(a,b,warp) {
  const count = Math.min(64,Math.ceil(Math.hypot(b.x-a.x,b.y-a.y)/8));
  const at = t => warp({x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t});
  let from = warp(a), path = '';
  for (let i=0; i<count; i++) {
    const mid = at((i+.5)/count), to = at((i+1)/count);
    const control = {x:2*mid.x-(from.x+to.x)/2,y:2*mid.y-(from.y+to.y)/2};
    path += 'Q'+xy(control)+' '+xy(to);
    from = to;
  }
  return path;
}

function facetPath(points,junctions,warp) {
  let a = points.at(-1), path = 'M'+xy(warp(a));
  for (const b of points) {
    // Later splits can end halfway along a neighboring facet's longer
    // edge. Break both sides at those same junctions before curving them.
    const dx = b.x-a.x, dy = b.y-a.y, length2 = dx*dx+dy*dy;
    const hits = [];
    for (const p of junctions) {
      const x = p.x-a.x, y = p.y-a.y;
      if (Math.abs(x*dy-y*dx)>1e-8) continue;
      const t = x*dx+y*dy;
      if (t>0 && t<length2) hits.push({p,t});
    }
    hits.sort((u,v)=>u.t-v.t);
    for (const {p} of hits) {
      path += curve(a,p,warp);
      a = p;
    }
    path += curve(a,b,warp);
    a = b;
  }
  return path+'Z';
}

function shade({facets,creases},warp,rgb) {
  const color = delta => 'rgb('+rgb.map(c=>Math.round(c+delta)).join(',')+')';
  const junctions = creases.filter(c=>!c.wrinkle).flatMap(c=>[c.a,c.b]);
  let svg = '';
  for (const [i,{points,tone,spread}] of facets.entries()) {
    const path = facetPath(points,junctions,warp);
    svg += `<linearGradient id="f${i}" x2="1" y2="1">
      <stop stop-color="${color(10*(tone+spread))}"/>
      <stop offset="1" stop-color="${color(10*(tone-spread))}"/>
    </linearGradient><path fill="url(#f${i})" d="${path}"/>`;
  }
  // Use one shared opacity ramp for tapered shadows. Mountains contribute
  // to the facet slopes but have zero additional highlight by default.
  svg += '<linearGradient id="shadow">'+
    [[0,0],[.15,.035],[.3,.22],[.4,.65],[.5,1],[.6,.65],[.7,.22],[.85,.035],[1,0]]
      .map(([stop,opacity])=>`<stop offset="${stop}" stop-color="#302f2c" stop-opacity="${opacity}"/>`).join('')+
    '</linearGradient>';
  for (const [i,{a,b,sign,strength,wrinkle}] of creases.entries()) {
    if (sign>0) continue;
    const dx = b.x-a.x, dy = b.y-a.y, length = Math.hypot(dx,dy);
    const half = Math.min(.42*length,Math.max(.6,9*(.55+.45*Math.min(length/70,1))*(wrinkle ? .55 : 1)));
    const nx = -dy*half/length, ny = dx*half/length;
    const mid = warp({x:(a.x+b.x)/2,y:(a.y+b.y)/2});
    const side = direction => p => {
      const t = ((p.x-a.x)*dx+(p.y-a.y)*dy)/(length*length);
      const w = direction*4*t*(1-t), q = warp(p);
      return {x:q.x+nx*w,y:q.y+ny*w};
    };
    const path = 'M'+xy(warp(a))+curve(a,b,side(1))+curve(b,a,side(-1))+'Z';
    svg += `<linearGradient id="v${i}" href="#shadow" gradientUnits="userSpaceOnUse"
      x1="${fmt(mid.x-nx)}" y1="${fmt(mid.y-ny)}" x2="${fmt(mid.x+nx)}" y2="${fmt(mid.y+ny)}"/>
      <path fill="url(#v${i})" opacity="${(strength*.03).toFixed(4)}" d="${path}"/>`;
  }
  return svg;
}

function render({id,width,height,inset,shape,rounded,fill}) {
  const {seed,geometry} = sheet(id,width,height);
  const path = CardstockGeometry.outline(geometry,{shape,rounded},width,height,inset);
  const hex = fill.slice(1);
  const channels = hex.length===3 ? [...hex].map(c=>c+c) : hex.match(/../g);
  const [r,g,b,alpha=255] = channels.map(c=>parseInt(c,16));
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-3 -3 ${width+6} ${height+6}" preserveAspectRatio="none">
    <clipPath id="edge"><path d="${path}"/></clipPath>
    <g clip-path="url(#edge)" opacity="${alpha/255}">
      <rect x="-3" y="-3" width="100%" height="100%" fill="rgb(${r},${g},${b})"/>
      ${shade(geometry,displacement(seed,width,height),[r,g,b])}
    </g></svg>`;
  return {path,src:'data:image/svg+xml;base64,'+btoa(svg)};
}

onmessage = ({data}) => postMessage({key:data.key,...render(data)});
