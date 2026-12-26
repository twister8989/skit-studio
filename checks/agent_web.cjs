// Run with node checks/agent_web.cjs after web/build.sh.
const fs = require('node:fs')
const assert = require('node:assert/strict')
const path = require('node:path')
const web = path.resolve(__dirname, '../web')
const js = fs.readFileSync(path.join(web, 'studio.js'), 'utf8')
const wrapper = js.slice(js.indexOf('function openCore('),js.indexOf('\n}',js.indexOf('function openCore('))+2)
const openCore = new Function('ImageData', wrapper+'\nreturn openCore')(class {
  constructor(data, width, height) { Object.assign(this, {data, width, height}) }
})
const bytes = fs.readFileSync(path.join(web, 'skit.wasm'))
const packed = fs.readFileSync(path.join(web, 'engine.js'), 'utf8').match(/SKIT_WASM="(.*?)"/)[1]
assert(require('node:zlib').gunzipSync(Buffer.from(packed,'base64')).equals(bytes), 'engine.js and skit.wasm must come from the same build')
const core = openCore(new WebAssembly.Instance(new WebAssembly.Module(bytes), {}).exports)
function tool(name, args, code=1) {
  const reply = core.tool(name,args)
  assert.equal(reply.code,code,reply.text)
  return reply
}
assert.equal(core.tools().length,8)
tool('apply',{commands:[{op:'add',shape:'box',name:'A',pos:[0,1,0]}]})
const saved = core.save()
const watch = {what:'verify', watch:'height'}
const verify = {frames:1, checks:[{kind:'height',object:'A',min:.9}]}
const first = tool('measure',{...watch,...verify})
assert.equal(JSON.parse(first.text).ok,true)
const change = {commands:[{op:'edit',object:'A',pos:[0,2,0]}]}
const branch = 'lift'
tool('history',{action:'fork',branch})
tool('apply',{...change,branch})
assert.equal(JSON.parse(tool('measure',{...watch,branch}).text).checks[0].min,2)
assert.equal(JSON.parse(tool('measure',watch).text).checks[0].min,1)
assert.equal(core.save(),saved)
const look = {focus:'A',width:96,height:64}
const merged = tool('history',{action:'merge',branch,verify:'height',look},2)
assert.equal(merged.img.width,96)
assert.equal(merged.img.data.length,96*64*4)
assert.equal(JSON.parse(tool('measure',watch).text).checks[0].min,2)
tool('apply',{commands:[{op:'edit',object:'A',pos:[0,-1,0]}],verify:'height',look},0)
assert.equal(JSON.parse(tool('measure',watch).text).checks[0].min,2)
assert(core.undo())
assert.equal(core.save(),saved)
assert(core.load(saved).ok)
tool('measure',watch,0)
const rack = {op:'parts',units:'mm',palette:[['#965431',0.54]],rows:[
  ['Fin','box',0,500,0,42,1000,64,0,3,null,{count:4,by:[67,0,0]}],
  ['Dial','cylinder',0,500,41,30,18,30,'steel',null,[90,0,0]]
]}
const ground = {frames:1, checks:[{kind:'min_y',object:'Fin 3',min:0}]}
tool('apply',{commands:[rack],compact:true,verify:ground})
assert.equal(JSON.parse(tool('measure',{what:'verify',...ground}).text).ok,true)
assert(core.undo())
assert.equal(core.save(),saved)
tool('apply',{commands:[{...rack,parent:4294967297}]},0)
assert.equal(core.save(),saved)
console.log('WASM bundle, watches, private drafts, merge preview, parts, rollback and undo passed')
