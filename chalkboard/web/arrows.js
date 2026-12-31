'use strict';
// Live counterpart of arrows.py. Route vertices, offsets and locks use world units.
window.Arrows = (() => {
  const sides = {left:[0,-1], right:[0,1], top:[1,-1], bottom:[1,1]};
  const ends = ['start','end'], EPS = 1e-7, UNIT = 24;
  const distance = (p,q) => Math.hypot(q[0]-p[0],q[1]-p[1]);
  const poles = n => n.shape==='ellipse' || n.shape==='diamond';
  function anchor(lock,n) {
    const [axis,sign] = sides[lock.side], edge = (sign+1)/2;
    if (poles(n) || lock.offset===undefined) lock.offset = .5;
    const pos=[n.width*(axis?lock.offset:edge),n.height*(axis?edge:lock.offset)];
    if(n.rounded){
      const short=Math.min(n.width,n.height);
      const radius=.15*short+Math.min((n.stroke_width??2)/48,short/4);
      const length=axis?n.width:n.height, along=pos[1-axis];
      const delta=Math.min(radius/Math.SQRT2,radius-Math.min(along,length-along));
      if(delta>0){
        pos[1-axis]=along<length/2?radius-delta:length-radius+delta;
        pos[axis]-=sign*(radius-Math.sqrt(radius**2-delta**2));
      }
    }
    return {x:n.x+pos[0],y:n.y+pos[1],lock};
  }
  function snap(nodes,point,zoom) {
    let best = point, limit = 12/(UNIT*zoom);
    for (let i=nodes.length-1;i>=0;i--) {
      const n = nodes[i];
      if (n.type==='arrow' || point.x<n.x-limit || point.x>n.x+n.width+limit ||
          point.y<n.y-limit || point.y>n.y+n.height+limit) continue;
      for (const [side,[axis]] of Object.entries(sides)) {
        const fraction = axis ? (point.x-n.x)/n.width : (point.y-n.y)/n.height;
        const candidate = anchor({id:n.id,side,offset:Math.min(1,Math.max(0,fraction))},n);
        const d = Math.hypot(point.x-candidate.x,point.y-candidate.y);
        if (d<limit) {best=candidate; limit=d;}
      }
    }
    return best;
  }
  function directions({start,end}) {
    const dx=end.x-start.x, dy=end.y-start.y, axis=Number(Math.abs(dy)>Math.abs(dx));
    const sign=(axis?dy:dx)>=0?1:-1;
    return [start.lock?sides[start.lock.side]:[axis,sign],end.lock?sides[end.lock.side]:[axis,-sign]];
  }
  function protectTip(points,axis,sign,gap) {
    const [tip,corner,following]=points;
    if((corner[axis]-tip[axis])*sign>=gap-EPS)return;
    const lead=tip.slice();
    lead[axis]+=sign*gap;
    const turn=lead.slice(), delta=following[1-axis]-tip[1-axis];
    turn[1-axis]+=delta?Math.max(-gap,Math.min(gap,delta/3)):gap;
    corner[1-axis]=turn[1-axis];
    points.splice(1,0,lead,turn);
  }
  function route(n,index) {
    const [a,b]=ends.map(key=>[n[key].x,n[key].y]);
    if (!n.snake || (!distance(a,b) && !n.start.lock && !n.end.lock)) return [a,b];
    const [[axis,sign],[last,back]]=directions(n);
    const attached=ends.map(key=>n[key].lock?.id);
    const boxes=new Map();
    for(const id of attached)if(id){
      const t=index.get(id);
      boxes.set(id,[[t.x,t.x+t.width],[t.y,t.y+t.height]]);
    }
    let gap=boxes.size ? .85 : .4;
    const span=(b[axis]-a[axis])*sign;
    if (span>0 && (!boxes.size || (axis===last && sign!==back && span>=1))) gap=Math.min(gap,span/2);

    for(const box of boxes.values()){
      for(const [tip,i,direction] of [[a,axis,sign],[b,last,back]]){
        const clearance=(box[i][direction>0?0:1]-tip[i])*direction;
        if(clearance>EPS && clearance<gap*2 && box[1-i][0]<=tip[1-i] && tip[1-i]<=box[1-i][1])gap=clearance/2;
      }
    }
    for(const [id,box] of boxes){
      if([a,b].some((p,j)=>attached[j]!==id && box.every(([lo,hi],i)=>p[i]>lo+EPS && p[i]<hi-EPS)))boxes.delete(id);
    }
    function path(lines) {
      const points=[a];
      for(const [i,value] of [...lines,b[(axis+lines.length)%2]].entries()){
        const p=points.at(-1).slice();
        p[(axis+i)%2]=value;
        points.push(p);
      }
      points.push(b);
      return points;
    }
    let best=null,cost=Infinity;
    function consider(points) {
      if ((points[1][axis]-a[axis])*sign<gap-EPS || (points.at(-2)[last]-b[last])*back<gap-EPS) return false;
      let collisions=0, score=.65*(points.length-1);
      for(let j=1;j<points.length;j++){
        const p=points[j-1], q=points[j], length=distance(p,q);
        if (length<EPS) return false;
        score+=length;
        for(const [id,box] of boxes){
          if((j===1 && id===attached[0]) || (j===points.length-1 && id===attached[1]))continue;
          const crosses=pad=>box.every(([lo,hi],i)=>Math.max(p[i],q[i])>lo+EPS-pad && Math.min(p[i],q[i])<hi-EPS+pad);
          if(crosses(0))collisions++;
          if(j>1 && j<points.length-1 && crosses(Math.min(.35,gap)))score+=1e7;
        }
      }
      score+=collisions*1e9;
      if(score<cost-EPS){best=points;cost=score;}
      return !collisions;
    }
    const bends=n.bends;
    if(bends.length && (axis+bends.length+1)%2===last){
      const manual=path(bends.map((v,i)=>a[(axis+i)%2]+v));
      // Allow deliberate crossings. Keep a short lead at a locked tip
      // even when the dragged segment passes behind it.
      protectTip(manual,axis,sign,gap);
      protectTip(manual.reverse(),last,back,gap);
      return manual.reverse();
    }
    if(axis===last && a[1-axis]===b[1-axis] && consider([a,b]))return best;
    if(axis!==last && consider(path([])))return best;

    // Search midpoint, terminal clearances and lanes outside attached boxes.
    const lanes=[0,1].map(i=>{
      const values=[(a[i]+b[i])/2];
      if(axis===i)values.push(a[i]+sign*gap);
      if(last===i)values.push(b[i]+back*gap);
      for(const box of boxes.values())values.push(box[i][0]-.85,box[i][1]+.85);
      values.push(Math.min(a[i],b[i])-.85,Math.max(a[i],b[i])+.85);
      return [...new Set(values)];
    });
    function search(count,lines) {
      if(lines.length===count){
        consider(path(lines));
        return;
      }
      for(const v of lanes[(axis+lines.length)%2]){
        if(!lines.length && (v-a[axis])*sign<gap-EPS)continue;
        if(lines.length===count-1 && (v-b[last])*back<gap-EPS)continue;
        search(count,[...lines,v]);
      }
    }
    for(const count of axis===last?[1,3,5]:[2,4]){
      search(count,[]);
      if(cost<1e7)break;
    }
    return best||[a,b];
  }
  // Ordinary drags only affect the moving nodes and their connectors.
  const routes=new WeakMap(), drawings=new WeakMap();
  function layout(n,index) {
    const targets=[];
    for(const key of ends){
      const lock=n[key].lock;
      if(!lock)continue;
      const target=index.get(lock.id);
      if(target){
        n[key]=anchor(lock,target);
        targets.push([target.x,target.y,target.width,target.height]);
      }
      else delete n[key].lock;
    }
    const signature=JSON.stringify([n.snake,n.start,n.end,n.bends,targets]);
    const previous=routes.get(n);
    if(previous?.signature===signature && n.points===previous.points)return;
    n.points=route(n,index);
    routes.set(n,{signature,points:n.points});
    for(const [i,coord,size] of [[0,'x','width'],[1,'y','height']]){
      const values=n.points.map(p=>p[i]);
      n[coord]=Math.min(...values);
      n[size]=Math.max(.01,Math.max(...values)-n[coord]);
    }
  }
  function refresh(nodes) {
    const index=new Map(nodes.map(n=>[n.id,n]));
    for(const n of nodes)if(n.type==='arrow')layout(n,index);
  }
  function transform(n,box) {
    const axis=directions(n)[0][0];
    for(const [i,coord,size] of [[0,'x','width'],[1,'y','height']]){
      const scale=(box[size]??n[size])/n[size];
      for(const key of ends)if(!n[key].lock)n[key][coord]=(box[coord]??n[coord])+(n[key][coord]-n[coord])*scale;
      for(let j=Number(i!==axis);j<n.bends.length;j+=2)n.bends[j]*=scale;
    }
  }
  function dragSegment(n,segment,point) {
    const p=n.points, axis=directions(n)[0][0], i=(axis+segment)%2;
    const v=(i?point.x:point.y)-p[0][1-i];
    // An end run needs a pair of extra turns to leave its tip fixed.
    const offsets=p.slice(1,-2).map((q,j)=>q[(axis+j)%2]-p[0][(axis+j)%2]);
    const stub=(a,b)=>a[i]+Math.sign(b[i]-a[i])*Math.min(1,distance(a,b)*.34)-p[0][i];
    if(p.length===2)return [stub(p[0],p[1]),v,stub(p[1],p[0])];
    if(segment===0)return [stub(p[0],p[1]),v,...offsets];
    if(segment===p.length-2)return [...offsets,v,stub(p.at(-1),p.at(-2))];
    offsets[segment-1]=v;
    return offsets;
  }
  function style(n={}) {
    return {heads:n.heads??(n.double_headed?'both':'end'),head:n.head??'solid',snake:n.snake??false};
  }
  function draw(element,n) {
    const {heads}=style(n);
    const signature=JSON.stringify([n.points,n.color,n.stroke_width,heads,n.head]);
    if(drawings.get(element)===signature)return;
    drawings.set(element,signature);
    const points=n.points.map(([x,y])=>[(x-n.x)*UNIT,(y-n.y)*UNIT]);
    const towards=(p,q,d)=>p.map((v,i)=>v+(q[i]-v)*d/Math.max(EPS,distance(p,q)));
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('stroke',n.color);
    svg.setAttribute('stroke-width',n.stroke_width);
    function path(d,cls,radius=0) {
      const el=document.createElementNS(svg.namespaceURI,'path');
      el.setAttribute('d',d);el.setAttribute('class',cls);
      if(radius){
        el.setAttribute('fill',n.color);
        el.setAttribute('stroke-width',2*radius);
      }
      svg.append(el);
    }
    function head(tip,neighbor) {
      const length=Math.min(11,distance(tip,neighbor)*(points.length===2&&heads==='both' ? .42 : .72));
      // Inset the triangle by its round stroke radius so the tip still
      // touches the anchor, just as the play button rounds its corners.
      const solid=n.head==='solid',radius=solid?length*.11:0;
      const vertex=towards(tip,neighbor,radius),[x,y]=towards(tip,neighbor,length-radius);
      const dx=(x-vertex[0])*.52,dy=(y-vertex[1])*.52;
      path(`M${x-dy} ${y+dx} L${vertex} L${x+dy} ${y-dx}${solid?' Z':''}`,'arrow-head',radius);
      return towards(tip,neighbor,solid?length*.8:0);
    }
    const start=heads!=='end'?head(points[0],points[1]):points[0];
    const end=heads!=='start'?head(points.at(-1),points.at(-2)):points.at(-1);
    let curves='';
    for(let i=1;i<points.length-1;i++){
      const prev=points[i-1],p=points[i],next=points[i+1];
      const r=Math.min(10,distance(prev,p)*(i===1 ? .26 : .5),distance(next,p)*(i===points.length-2 ? .26 : .5));
      curves+=` L${towards(p,prev,r)} Q${p} ${towards(p,next,r)}`;
    }
    path(`M${start}${curves} L${end}`,'arrow-line');
    path(`M${points[0]}${curves} L${points.at(-1)}`,'arrow-hit');
    element.replaceChildren(svg);
  }
  function handles(world,n) {
    function handle(x,y,key,cursor,locked=false) {
      const el=document.createElement('div');
      el.className='arrow-handle'+(locked?' locked':'');
      el.dataset.arrow=key;
      Object.assign(el.style,{left:`${x*UNIT}px`,top:`${y*UNIT}px`,cursor});
      world.append(el);
    }
    if(n.snake)n.points.slice(1).forEach((p,i)=>{
      const q=n.points[i], vertical=p[0]===q[0];
      if((i===0 || i===n.points.length-2) && (n.bends.length>=30 || distance(p,q)<(n.start.lock||n.end.lock?2.5:1.2)))return;
      handle((p[0]+q[0])/2,(p[1]+q[1])/2,i,vertical?'ew-resize':'ns-resize');
    });
    for(const key of ends)handle(n[key].x,n[key].y,key,'crosshair',!!n[key].lock);
  }
  return {ends,style,snap,layout,refresh,transform,dragSegment,draw,handles};
})();
