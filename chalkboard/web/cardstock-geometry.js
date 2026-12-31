'use strict';

// All coordinates are board pixels at 1×. Camera and paint settings never enter the subdivision.
const CardstockGeometry = (() => {
  const distance = (a,b) => Math.hypot(b.x-a.x,b.y-a.y);
  const mix = (a,b,t) => ({x:a.x+(b.x-a.x)*t, y:a.y+(b.y-a.y)*t});

  function facet(points,hotspots) {
    let area = 0, x = 0, y = 0, prev = points.at(-1);
    for (const p of points) {
      area += prev.x*p.y - prev.y*p.x;
      x += p.x;
      y += p.y;
      prev = p;
    }
    area = Math.abs(area)/2;
    x /= points.length;
    y /= points.length;
    // A facet keeps its sampling weight until it splits.
    let density = 0;
    for (const h of hotspots) density += Math.exp(-((x-h.x)**2+(y-h.y)**2)/(2*h.sigma**2));
    const weight = area < 42 ? 0 : area**.72 * (1 + 5*.8*density**2);
    return {points,area,center:{x,y},weight,gx:0,gy:0};
  }

  function split(points,nx,ny,random) {
    const projections = points.map(p => p.x*nx + p.y*ny);
    const low = Math.min(...projections), high = Math.max(...projections);
    const offset = low + (high-low)*(.18+.64*random());
    const positive = [], negative = [], hits = [];
    for (let i = 0; i < points.length; i++) {
      const j = (i+1)%points.length;
      const d = projections[i]-offset, next = projections[j]-offset;
      (d > 0 ? positive : negative).push(points[i]);
      if ((d > 0) !== (next > 0)) {
        const hit = mix(points[i],points[j],d/(d-next));
        positive.push(hit);
        negative.push(hit);
        hits.push(hit);
      }
    }
    return {positive,negative,hits};
  }

  function generate(seed,width,height) {
    function random() {
      seed = (Math.imul(1664525,seed) + 1013904223) >>> 0;
      return seed / 4294967296;
    }
    const randomSign = () => random() < .5 ? -1 : 1;
    const hotspots = Array.from({length:4}, () => ({x:width*random(),y:height*random(),sigma:40+65*random()}));
    const sheet = [{x:0,y:0},{x:width,y:0},{x:width,y:height},{x:0,y:height}];
    const facets = [facet(sheet,hotspots)], creases = [];
    // Scale with the geometric mean of the dimensions and bound work for oversize boards.
    const count = Math.min(384,Math.round(105*Math.sqrt(width*height/(240*180))));
    for (let attempt = 0; attempt < count*5 && creases.length < count; attempt++) {
      const total = facets.reduce((sum,f) => sum+f.weight,0);
      if (!total) break;
      let ticket = random()*total, index = 0;
      while (index < facets.length-1 && ticket >= facets[index].weight) {
        ticket -= facets[index].weight;
        index++;
      }
      const parent = facets[index];
      const theta = parent.sign && random() < .38 ? parent.theta+.55+2.04*random() : Math.PI*random();
      const nx = Math.cos(theta), ny = Math.sin(theta);
      const {positive,negative,hits} = split(parent.points,nx,ny,random);
      if (positive.length < 3 || negative.length < 3 || hits.length !== 2) continue;
      const plus = facet(positive,hotspots), minus = facet(negative,hotspots);
      if (Math.min(plus.area,minus.area) < Math.max(8,.035*parent.area)) continue;
      const [a,b] = hits;
      const sign = parent.sign && random() < .63 ? -parent.sign : randomSign();
      const strength = (.4+.6*random())*(.78+.22*Math.min(distance(a,b)/90,1));
      creases.push({a,b,sign,strength,wrinkle:false});
      for (const child of [plus,minus]) {
        const slope = (child === plus ? -sign : sign)*strength;
        child.gx = parent.gx + slope*nx;
        child.gy = parent.gy + slope*ny;
        child.sign = sign;
        child.theta = theta;
      }
      facets[index] = plus;
      facets.push(minus);
    }
    for (const {points,area,center} of facets) {
      if (area <= 100 || random() >= .16) continue;
      const i = Math.floor(points.length*random());
      const a = mix(points[i],points[(i+1)%points.length],.25+.5*random());
      const b = mix(a,center,.45+.42*random());
      if (distance(a,b) >= 3) creases.push({a,b,sign:randomSign(),strength:.18+.22*random(),wrinkle:true});
    }
    return {creases,facets:facets.map(({points,gx,gy}) => ({
      points,tone:.8*Math.tanh(.75*gx+.75*gy)+.85*(random()-.5),spread:.1+.24*random()
    }))};
  }

  // Keep the corners and poles fixed. Move each fold's border crossing by at most
  // two pixels in either direction, tapering the offset where crossings crowd together.
  function outline({creases},node,width,height,inset) {
    const x = width/2, y = height/2, w = x-inset, h = y-inset;
    const left = inset, right = width-inset, top = inset, bottom = height-inset;
    const limit = Math.min(2,.1*w,.1*h);
    const xy = p => p.x.toFixed(3)+' '+p.y.toFixed(3);
    function displace(hits) {
      hits.sort((a,b) => a.t-b.t);
      return hits.map((p,i) => {
        if (!p.fold) return p;
        const gap = Math.min(distance(p,hits[i-1]),distance(p,hits[i+1]));
        // Avoid crossing the opposite edge near a very narrow diamond tip.
        const room = node.shape === 'diamond' ? .5*Math.min(Math.abs(p.x-x),Math.abs(p.y-y)) : limit;
        const offset = p.fold.sign*p.fold.strength*Math.min(limit,room,.18*gap);
        return {...p,x:p.x+p.nx*offset,y:p.y+p.ny*offset};
      });
    }
    let path = '';
    function line(start,end) {
      const dx = end.x-start.x, dy = end.y-start.y, length = distance(start,end);
      if (!length) return;
      const hits = [{...start,t:0},{...end,t:1}];
      for (const fold of creases) {
        const {a,b} = fold, vx = b.x-a.x, vy = b.y-a.y;
        const ax = a.x-start.x, ay = a.y-start.y, det = dx*vy-dy*vx;
        if (!det) continue;
        const t = (ax*vy-ay*vx)/det, u = (ax*dy-ay*dx)/det;
        if (t > 0 && t < 1 && u >= -1e-8 && u <= 1+1e-8) {
          hits.push({...mix(start,end,t),t,fold,nx:dy/length,ny:-dx/length});
        }
      }
      for (const p of displace(hits).slice(1)) path += 'L'+xy(p);
    }
    // Intersect each crease with a quarter ellipse in unit-circle coordinates.
    // Cubic handles follow the original tangents at the displaced endpoints.
    function arc(cx,cy,rx,ry,angle) {
      if (!rx || !ry) return;
      function point(t,fold) {
        const nx = Math.cos(angle+t), ny = Math.sin(angle+t);
        return {x:cx+rx*nx,y:cy+ry*ny,nx,ny,t,fold};
      }
      const hits = [point(0),point(Math.PI/2)];
      for (const fold of creases) {
        const {a,b} = fold, ax = (a.x-cx)/rx, ay = (a.y-cy)/ry;
        const vx = (b.x-a.x)/rx, vy = (b.y-a.y)/ry;
        const dot = ax*vx+ay*vy, length2 = vx*vx+vy*vy;
        const disc = dot*dot-length2*(ax*ax+ay*ay-1);
        if (disc <= 0) continue;
        const root = Math.sqrt(disc);
        for (const u of [(-dot-root)/length2,(-dot+root)/length2]) {
          if (u < -1e-8 || u > 1+1e-8) continue;
          const t = (Math.atan2(ay+vy*u,ax+vx*u)-angle+2*Math.PI)%(2*Math.PI);
          if (t > 0 && t < Math.PI/2) hits.push(point(t,fold));
        }
      }
      const [start,...rest] = displace(hits);
      let prev = start;
      for (const p of rest) {
        const k = 4/3*Math.tan((p.t-prev.t)/4);
        const c1 = {x:prev.x-k*rx*prev.ny,y:prev.y+k*ry*prev.nx};
        const c2 = {x:p.x+k*rx*p.ny,y:p.y-k*ry*p.nx};
        path += 'C'+xy(c1)+' '+xy(c2)+' '+xy(p);
        prev = p;
      }
    }
    if (node.shape === 'diamond') {
      const corners = [{x,y:top},{x:right,y},{x,y:bottom},{x:left,y}];
      path = 'M'+xy(corners[0]);
      corners.forEach((p,i) => line(p,corners[(i+1)%4]));
    } else {
      const radius = node.rounded ? .15*Math.min(width,height) : 0;
      const rx = node.shape === 'ellipse' ? w : radius, ry = node.shape === 'ellipse' ? h : radius;
      const start = {x:right-rx,y:top};
      path = 'M'+xy(start);
      arc(right-rx,top+ry,rx,ry,-Math.PI/2);
      line({x:right,y:top+ry},{x:right,y:bottom-ry});
      arc(right-rx,bottom-ry,rx,ry,0);
      line({x:right-rx,y:bottom},{x:left+rx,y:bottom});
      arc(left+rx,bottom-ry,rx,ry,Math.PI/2);
      line({x:left,y:bottom-ry},{x:left,y:top+ry});
      arc(left+rx,top+ry,rx,ry,Math.PI);
      line({x:left+rx,y:top},start);
    }
    return path+'Z';
  }

  return {generate,outline};
})();
