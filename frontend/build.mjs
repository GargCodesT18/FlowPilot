import {copyFileSync,readFileSync,writeFileSync} from 'node:fs'

// Resolve the one bare module specifier without an inline import map or runtime CDN.
const chart=readFileSync('dist/chart.js','utf8')
if (!/from ['"]three['"]/.test(chart)) throw Error('Unexpected Three.js import')
writeFileSync('dist/chart.js',chart.replace(/from ['"]three['"]/, "from './three.module.js'"))
for (const file of ['three.module.js','three.core.js']) {
  copyFileSync('node_modules/three/build/'+file,'dist/'+file)
}
copyFileSync('node_modules/three/LICENSE','dist/three-license.txt')
