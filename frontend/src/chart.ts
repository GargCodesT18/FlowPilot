import * as THREE from 'three'
import type {Status,Workflow} from './types.js'

const colors = [0x158572,0x8067b5,0xe39c28,0x3074ae,0xc75738,0x788b91,0x9b6a43,0x699439,0xc54971]

// Draw only on input. The HTML controls remain the keyboard and text equivalent.
export function chart(button:HTMLElement, rows:Workflow[], labels:Record<Status,string>,
                      choose:(stage:string)=>void) {
  const renderer = new THREE.WebGLRenderer({alpha:true,antialias:true})
  renderer.setPixelRatio(Math.min(devicePixelRatio,1.5))
  renderer.setSize(250,195,false)
  const canvas=renderer.domElement
  canvas.setAttribute('aria-hidden','true')
  const scene=new THREE.Scene()
  const camera=new THREE.OrthographicCamera(-1.55,1.55,1.2,-1.2,0.1,20)
  camera.position.set(0,-3,5)
  camera.lookAt(0,0,0)
  const light=new THREE.DirectionalLight(0xffffff,2.2)
  light.position.set(-3,-2,5)
  scene.add(light,new THREE.AmbientLight(0xffffff,1.6))
  const pieces:THREE.Mesh<THREE.ExtrudeGeometry,THREE.MeshStandardMaterial>[]=[]
  let angle=0
  const controls=document.querySelectorAll<HTMLButtonElement>('[data-stage]')
  const caption=document.createElement('div')
  const keys:Status[]=[]
  const display=(index:number)=>{
    pieces.forEach((piece,i)=>{ piece.position.z=i===index?0.13:0 })
    caption.textContent=index<0?'Select a segment':labels[keys[index]]
    renderer.render(scene,camera)
  }
  controls.forEach((control,index)=>{
    const key=control.dataset.stage as Status
    keys.push(key)
    control.dataset.color=String(index)
    const size=2*Math.PI*rows.filter(w=>w.status===key).length/rows.length
    const gap=Math.min(0.017,size/6)
    const shape=new THREE.Shape()
    shape.absarc(0,0,1,angle+gap,angle+size-gap,false)
    shape.absarc(0,0,0.61,angle+size-gap,angle+gap,true)
    shape.closePath()
    const mesh=new THREE.Mesh(
      new THREE.ExtrudeGeometry(shape,{depth:0.16,bevelEnabled:false,curveSegments:64}),
      new THREE.MeshStandardMaterial({color:colors[index]})
    )
    scene.add(mesh)
    pieces.push(mesh)
    angle+=size
    control.onfocus=control.onpointerenter=()=>display(index)
    control.onblur=control.onpointerleave=()=>display(-1)
  })
  const ray=new THREE.Raycaster()
  function hit(e:MouseEvent) {
    const box=canvas.getBoundingClientRect()
    ray.setFromCamera(new THREE.Vector2(
      2*(e.clientX-box.left)/box.width-1,1-2*(e.clientY-box.top)/box.height
    ),camera)
    const target=ray.intersectObjects(pieces)[0]?.object
    return pieces.findIndex(piece=>piece===target)
  }
  canvas.onpointermove=e=>display(hit(e))
  canvas.onpointerleave=()=>display(-1)
  canvas.onclick=e=>{
    const index=hit(e)
    if(index>=0) choose(keys[index])
  }
  const figure=document.createElement('figure')
  figure.append(canvas,caption)
  button.replaceWith(figure)
  display(-1)
  return ()=>{
    for(const mesh of pieces){
      mesh.geometry.dispose()
      mesh.material.dispose()
    }
    renderer.dispose()
    renderer.forceContextLoss()
  }
}
