// Verify both startup modes over stdio. Optional fixture is only read.
// node checks/scene_defaults.cjs ./skit-mcp [examples/robot-1.skit]
const assert = require('node:assert/strict')
const {spawnSync} = require('node:child_process')
const path = require('node:path')
const [binary = './skit-mcp', fixture] = process.argv.slice(2)

function run(summary) {
    const batch = []
    function rpc(method, params = {}) {
        const id = batch.length + 1
        batch.push(JSON.stringify({jsonrpc:'2.0', id, method, params}))
        return id
    }
    const scene = args => rpc('tools/call', {name:'scene', arguments:args})
    const intro = rpc('initialize')
    const schema = rpc('tools/list')
    rpc('tools/call', fixture
        ? {name:'file', arguments:{action:'load', path:path.resolve(fixture)}}
        : {name:'apply', arguments:{commands:[{op:'add', shape:'box', name:'Cube'}]}})
    const plain = scene({})
    const short = scene({summary:true})
    const overrides = [{detail:1}, {summary:false}, {depth:0}, {help:'team'},
        {limit:1}, {fields:['name']}, {since:2}].map(scene)
    const missing = summary && scene()
    const signed = summary && scene({who:'Camera', time:1})
    const reference = summary && scene({who:'Camera', time:1, summary:true})
    const server = spawnSync(path.resolve(binary), summary ? ['--scene-summary'] : [], {
        input:batch.join('\n')+'\n', encoding:'utf8', maxBuffer:32<<20, timeout:30000
    })
    assert.equal(server.status, 0, server.error || server.stderr)
    const replies = new Map(server.stdout.trim().split('\n').map(line => {
        const {id, result, error} = JSON.parse(line)
        assert(!error, JSON.stringify(error))
        assert(!result.isError, result.content?.[0]?.text)
        return [id,result]
    }))
    assert.equal(replies.size, batch.length)
    const props = replies.get(schema).tools.find(t => t.name === 'scene').inputSchema.properties
    // A client applying schema defaults must never select row mode implicitly.
    assert(!Object.hasOwn(props.limit, 'default'))
    assert.equal(replies.get(intro).instructions.includes('JSON summary'), summary)
    const text = id => replies.get(id).content[0].text
    const outline = text(overrides[0])
    assert(outline.startsWith('Revision '))
    assert(text(overrides[1]) === outline)
    assert(text(plain) === (summary ? text(short) : outline))
    if (summary) {
        assert(text(missing) === text(short))
        assert(text(signed) === text(reference))
        assert.equal(JSON.parse(text(signed)).time, 1)
    }
    return {plain:text(plain), short:text(short), overrides:overrides.map(text)}
}
const legacy = run(false), enabled = run(true)
assert.equal(enabled.short, legacy.short)
assert.deepEqual(enabled.overrides, legacy.overrides)
const counts = {visible:JSON.parse(enabled.plain).objects,
    utf8Bytes:[legacy, enabled].map(r => Buffer.byteLength(r.plain))}
if (fixture) {
    const enc = require('js-tiktoken').getEncoding('o200k_base')
    counts.replyTokens = [legacy, enabled].map(r => enc.encode(r.plain, [], []).length)
}
console.log(JSON.stringify(counts))
