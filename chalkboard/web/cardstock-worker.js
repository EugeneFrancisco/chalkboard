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

function shade(ctx,geometry,rgb,variation=10) {
  const color = delta => 'rgb('+rgb.map(c=>Math.round(c+delta)).join(',')+')';
  for (const {points,tone,spread} of geometry.facets) {
    const xs = points.map(p=>p.x), ys = points.map(p=>p.y);
    const gradient = ctx.createLinearGradient(Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys));
    gradient.addColorStop(0,color(variation*(tone+spread)));
    gradient.addColorStop(1,color(variation*(tone-spread)));
    ctx.fillStyle = gradient;
    ctx.beginPath();
    for (const p of points) ctx.lineTo(p.x,p.y);
    ctx.fill();
  }
  // Mountain highlights have zero intensity. The slope still shades both sides.
  for (const {a,b,sign,strength,wrinkle} of geometry.creases) {
    if (sign > 0) continue;
    const dx = b.x-a.x, dy = b.y-a.y, length = Math.hypot(dx,dy);
    const half = Math.min(.42*length,Math.max(.6,9*(.55+.45*Math.min(length/70,1))*(wrinkle ? .55 : 1)));
    const x = (a.x+b.x)/2, y = (a.y+b.y)/2, nx = -dy*half/length, ny = dx*half/length;
    const gradient = ctx.createLinearGradient(x-nx,y-ny,x+nx,y+ny);
    for (const [stop,opacity] of [[0,0],[.15,.035],[.3,.22],[.4,.65],[.5,1],[.6,.65],[.7,.22],[.85,.035],[1,0]]) {
      gradient.addColorStop(stop,'rgba(48,47,44,'+opacity*strength*.03+')');
    }
    ctx.beginPath();
    ctx.moveTo(a.x,a.y);
    ctx.quadraticCurveTo(x+2*nx,y+2*ny,b.x,b.y);
    ctx.quadraticCurveTo(x-2*nx,y-2*ny,a.x,a.y);
    ctx.fillStyle = gradient;
    ctx.fill();
  }
}

// Two octaves of gradient noise. Limit the lattice to resolvable frequencies
// even when a very large sheet has been rasterized at reduced resolution.
function noise(seed,w,h,frequency,period=0) {
  const out = new Float32Array(w*h);
  for (const gain of [1,.5]) {
    const f = Math.min(.5,frequency/gain);
    const columns = Math.ceil(w*f), rows = Math.ceil(h*f);
    const stride = columns+1;
    const size = stride*(rows+1);
    const u = new Float32Array(size), v = new Float32Array(size);
    for (let i=0; i<size; i++) {
      seed = (Math.imul(1664525,seed)+1013904223) >>> 0;
      const angle = seed*(2*Math.PI/4294967296);
      u[i] = Math.cos(angle);
      v[i] = Math.sin(angle);
    }
    if (period) {
      // Wrap gradients at the seams of the grain tile.
      for (const g of [u,v]) {
        if (w===period) for (let j=0; j<size; j+=stride) g[j+columns] = g[j];
        if (h===period) g.copyWithin(rows*stride,0,stride);
      }
    }
    for (let y=0; y<h; y++) {
      const row = Math.floor(y*f), dy = y*f-row, ty = dy*dy*(3-2*dy);
      for (let x=0; x<w; x++) {
        const col = Math.floor(x*f), dx = x*f-col, tx = dx*dx*(3-2*dx);
        const a = row*stride+col, b = a+stride;
        const top = (u[a]*dx+v[a]*dy)*(1-tx)+(u[a+1]*(dx-1)+v[a+1]*dy)*tx;
        const bottom = (u[b]*dx+v[b]*(dy-1))*(1-tx)+(u[b+1]*(dx-1)+v[b+1]*(dy-1))*tx;
        out[y*w+x] += gain*(top+(bottom-top)*ty);
      }
    }
  }
  return out;
}

function displace(image,seed,scale,curvature=28) {
  if (!curvature) return;
  const {width:w,height:h,data} = image;
  // The shortest wave is 20 px. Sample every fourth pixel and interpolate
  // both channels instead of evaluating four octaves for every output pixel.
  const step = Math.max(1,Math.round(4*scale));
  const cols = Math.ceil(w/step)+1, rows = Math.ceil(h/step)+1;
  const dx = noise(seed,cols,rows,.025*step/scale);
  const dy = noise(seed^0x93ab82c5,cols,rows,.025*step/scale);
  const original = data.slice();
  // Resample the whole sheet together. Clamp to the nearest edge so folds
  // continue through the bleed and no transparent gaps can appear.
  const offset = curvature*scale*.5;
  for (let y=0; y<h; y++) {
    const gridRow = Math.floor(y/step), t = y/step-gridRow;
    for (let x=0; x<w; x++) {
      const i = y*w+x;
      const col = Math.floor(x/step), u = x/step-col;
      const p = gridRow*cols+col, q = p+cols;
      const vx = (1-u)*((1-t)*dx[p]+t*dx[q])+u*((1-t)*dx[p+1]+t*dx[q+1]);
      const vy = (1-u)*((1-t)*dy[p]+t*dy[q])+u*((1-t)*dy[p+1]+t*dy[q+1]);
      const sx = Math.min(w-1,Math.max(0,x+offset*vx));
      const sy = Math.min(h-1,Math.max(0,y+offset*vy));
      const left = Math.floor(sx), top = Math.floor(sy), fx = sx-left, fy = sy-top;
      const a = (top*w+left)*4, b = a+(left<w-1 ? 4 : 0), row = top<h-1 ? w*4 : 0;
      for (let c=0; c<3; c++) {
        data[4*i+c] = (1-fy)*((1-fx)*original[a+c]+fx*original[b+c]) +
          fy*((1-fx)*original[a+row+c]+fx*original[b+row+c]);
      }
    }
  }
}

function grain(image,seed,scale,intensity) {
  if (!intensity) return;
  const {width,height,data} = image;
  // Only the fine grain repeats. Fold geometry and displacement span the full sheet.
  const period = 256, w = Math.min(width,period), h = Math.min(height,period);
  const frequency = Math.round(.17*period/scale)/period;
  const field = noise(seed^0x517cc1b7,w,h,frequency,period);
  for (let y=0; y<height; y++) {
    const row = (y%period)*w;
    for (let x=0; x<width; x++) {
      const delta = field[row+x%period]*127.5*intensity/100;
      const i = 4*(y*width+x);
      data[i] += delta;
      data[i+1] += delta;
      data[i+2] += delta;
    }
  }
}

function render({id,width,height,inset,shape,rounded,fill,paper_grain=12}) {
  const {seed,geometry} = sheet(id,width,height);
  const path = CardstockGeometry.outline(geometry,{shape,rounded},width,height,inset);
  const hex = fill.slice(1);
  const channels = hex.length===3 ? [...hex].map(c=>c+c) : hex.match(/../g);
  const [r,g,b,alpha=255] = channels.map(c=>parseInt(c,16));
  const scale = Math.min(1,1536/Math.max(width,height),Math.sqrt(524288/(width*height)));
  const w = Math.ceil(width*scale), h = Math.ceil(height*scale);
  const source = new OffscreenCanvas(w,h);
  const ctx = source.getContext('2d',{willReadFrequently:true});
  ctx.fillStyle = `rgb(${r},${g},${b})`;
  ctx.fillRect(0,0,w,h);
  ctx.scale(w/width,h/height);
  shade(ctx,geometry,[r,g,b]);
  const image = ctx.getImageData(0,0,w,h);
  displace(image,seed,scale);
  grain(image,seed,scale,paper_grain);
  ctx.putImageData(image,0,0);

  const output = new OffscreenCanvas(w+6,h+6);
  const target = output.getContext('2d');
  target.scale((w+6)/(width+6),(h+6)/(height+6));
  target.translate(3,3);
  target.clip(new Path2D(path));
  target.globalAlpha = alpha/255;
  target.drawImage(source,0,0,width,height);
  // Extend the four edge texels up to the displaced outline.
  target.drawImage(source,0,0,w,1,0,-3,width,3);
  target.drawImage(source,0,h-1,w,1,0,height,width,3);
  target.drawImage(source,0,0,1,h,-3,0,3,height);
  target.drawImage(source,w-1,0,1,h,width,0,3,height);
  return {path,bitmap:output.transferToImageBitmap()};
}

onmessage = ({data}) => {
  const {path,bitmap} = render(data);
  postMessage({key:data.key,path,bitmap},[bitmap]);
};
