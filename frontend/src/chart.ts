import * as THREE from 'three'
import {money} from './money.js'
import {timing,duration,reason} from './timeline.js'
import type {Status,Workflow} from './types.js'

const color:Record<Status,number>={
  PROPOSED:0xffbd66,APPROVED:0x70e1c1,EXECUTING:0x729aff,EXPIRED:0x8496b0,
  MOCK_DRAFT_CREATED:0x4dddd0,PROVIDER_DRAFT_CREATED:0x4dddd0,
  UNKNOWN:0xffb253,FAILED:0xf4788c,REJECTED:0xf4788c
}

// Each node represents a persisted event. The ordered buttons remain usable without a pointer.
export function chart(button:HTMLElement,rows:Workflow[],labels:Record<Status,string>,date:(at:number)=>string){
  const canvas=document.createElement('canvas')
  let renderer:THREE.WebGLRenderer|undefined
  if(!matchMedia('(prefers-reduced-motion: reduce)').matches && window.WebGL2RenderingContext){
    try { renderer=new THREE.WebGLRenderer({canvas,alpha:true,antialias:true}) }
    catch { /* The ordered event buttons provide the same inspection controls. */ }
  }
  canvas.setAttribute('aria-hidden','true')
  renderer?.setPixelRatio(Math.min(devicePixelRatio,1.5))
  const scene=new THREE.Scene()
  const camera=new THREE.OrthographicCamera(-5,5,1.65,-1.65,.1,40)
  const light=new THREE.DirectionalLight(0xffffff,2.6)
  light.position.set(-3,6,4)
  scene.add(light,new THREE.AmbientLight(0xd7e3ff,1.4))
  const group=new THREE.Group()
  scene.add(group)
  const marker=new THREE.Mesh(new THREE.TorusGeometry(.87,.035,8,64),
    new THREE.MeshBasicMaterial({color:0xbcd9ff}))
  marker.rotation.x=Math.PI/2
  scene.add(marker)
  const ray=new THREE.Raycaster()
  const figure=document.createElement('figure')
  const picker=document.createElement('select')
  picker.setAttribute('aria-label','Inspect workflow')
  const detail=document.createElement('a')
  detail.textContent='Full review ↗'
  const steps=document.createElement('div')
  steps.className='stages'
  const output=document.createElement('output')
  const tilt=document.createElement('input')
  tilt.type='range'
  tilt.min='1'
  tilt.max='10'
  tilt.value='5'
  const label=document.createElement('label')
  label.append('Tilt',tilt)
  const controls=document.createElement('div')
  controls.className='axis'
  controls.append(picker,detail)
  const stats=document.createElement('div')
  stats.className='traceStats'
  const notes=document.createElement('p')
  const operation=document.createElement('code')
  const mode=document.createElement('small')
  mode.textContent=renderer?'3D · Recorded path':'2D · Recorded path'
  label.hidden=!renderer
  canvas.hidden=!renderer
  canvas.addEventListener('webglcontextlost',()=>{
    label.hidden=canvas.hidden=true
    mode.textContent='2D · Recorded path'
  })
  controls.prepend(mode)
  figure.append(controls,stats,canvas,steps,output,notes,operation,label)
  const status=document.querySelector<HTMLSelectElement>('#status')!
  let nodes:THREE.Mesh[]=[]
  let workflow=rows[0]
  let active=0
  function draw(){
    camera.position.set(0,Number(tilt.value),10)
    camera.lookAt(0,0,0)
    renderer?.render(scene,camera)
  }
  function select(index:number){
    active=index
    nodes.forEach((node,i)=>{
      node.position.y = node.userData.level + (i === index ? 0.16 : 0)
      node.scale.setScalar(i===index?1.14:.9)
      steps.children[i].setAttribute('aria-pressed',String(index===i))
    })
    const [event,at]=workflow.events[index]
    marker.position.set(nodes[index].position.x,nodes[index].position.y+.16,0)
    const {gaps}=timing(workflow.events)
    notes.textContent=reason(event,workflow.http_status[index])+
      (index?' · '+duration(gaps[index])+' since previous event':'')
    output.textContent=[`Event ${index+1} of ${nodes.length}`,labels[event],date(at),money(workflow.total)+' USD'].join(' · ')
    draw()
  }
  function clear(){
    for(const mesh of group.children){
      if(mesh instanceof THREE.Mesh){
        mesh.geometry.dispose()
        mesh.material.dispose()
      }
    }
    group.clear()
    nodes=[]
    steps.replaceChildren()
  }
  function show(){
    clear()
    workflow=rows.find(w=>w.id===picker.value)!
    const {execution,elapsed,slowest,gaps}=timing(workflow.events)
    const delay=slowest<0?'No measurable gap':
      labels[workflow.events[slowest-1][0]]+' → '+labels[workflow.events[slowest][0]]+' · '+duration(gaps[slowest])
    stats.replaceChildren()
    for(const [key,value] of [['Current status',labels[workflow.status]],['Recorded span',elapsed],['Execution',execution],['Longest interval',delay]]){
      const cell=document.createElement('div')
      const title=document.createElement('small')
      title.textContent=key
      cell.append(title,value)
      stats.append(cell)
    }
    operation.textContent='Operation · '+workflow.operation.slice(0,10)+'…'
    detail.href='#detail/'+workflow.id
    const distance=8/Math.max(1,workflow.events.length-1)
    workflow.events.forEach(([event],index)=>{
      const x=(index-(workflow.events.length-1)/2)*distance
      const level=['REJECTED','FAILED','UNKNOWN','EXPIRED'].includes(event)?-.46:event==='APPROVED'?.3:0
      const node=new THREE.Mesh(new THREE.CylinderGeometry(.55,.55,.52,12),
        new THREE.MeshStandardMaterial({color:color[event],roughness:.46,metalness:.23}))
      node.position.x=x
      node.userData.level=level
      group.add(node)
      nodes.push(node)
      if(index){
        const previous=nodes[index-1].userData.level
        const link=new THREE.Mesh(new THREE.BoxGeometry(Math.hypot(distance,level-previous),.085,.12),new THREE.MeshStandardMaterial({color:index===slowest?0xffbd66:0x5878bb}))
        link.position.set(x-distance/2,(level+previous)/2,0)
        link.rotation.z=Math.atan2(level-previous,distance)
        group.add(link)
      }
      const step=document.createElement('button')
      step.className='secondary'
      step.textContent=(index+1)+' · '+labels[event]
      if(index===slowest)step.classList.add('longest')
      if(index===workflow.events.length-1)step.setAttribute('aria-current','step')
      step.onclick=()=>select(index)
      steps.append(step)
    })
    select(nodes.length-1)
  }
  function sync(){
    const matches=new Set(Array.from(document.querySelectorAll<HTMLElement>('tr[data-match=true]'),r=>Number(r.dataset.index)))
    const visible=rows.filter((_,i)=>matches.has(i))
    figure.hidden=!visible.length
    picker.replaceChildren(...visible.map(w=>new Option(w.invoice.customer_name+' · '+w.id.slice(0,8),w.id)))
    if(visible.length)show()
  }
  picker.onchange=show
  tilt.oninput=draw
  canvas.onclick=e=>{
    const box=canvas.getBoundingClientRect()
    ray.setFromCamera(new THREE.Vector2(2*(e.clientX-box.left)/box.width-1,1-2*(e.clientY-box.top)/box.height),camera)
    const hit=ray.intersectObjects(nodes)[0]
    if(hit)select(nodes.findIndex(node=>node===hit.object))
  }
  steps.onkeydown=e=>{
    if(!['ArrowLeft','ArrowRight'].includes(e.key))return
    e.preventDefault()
    select((active+(e.key==='ArrowLeft'?-1:1)+nodes.length)%nodes.length)
    ;(steps.children[active] as HTMLElement).focus()
  }
  button.replaceWith(figure)
  const search=document.querySelector<HTMLInputElement>('#search')!
  search.addEventListener('input',sync)
  const observer=new ResizeObserver(()=>{
    const width=figure.clientWidth
    if(!width)return
    const height=Math.min(260,width*.36)
    renderer?.setSize(width,height,false)
    camera.top=Math.max(1.3,5*height/width)
    camera.bottom=-camera.top
    camera.right=camera.top*width/height
    camera.left=-camera.right
    camera.updateProjectionMatrix()
    draw()
  })
  observer.observe(figure)
  status.addEventListener('change',sync)
  sync()
  picker.focus()
  return ()=>{
    observer.disconnect()
    search.removeEventListener('input',sync)
    status.removeEventListener('change',sync)
    clear()
    marker.geometry.dispose()
    marker.material.dispose()
    renderer?.dispose()
    renderer?.forceContextLoss()
  }
}
