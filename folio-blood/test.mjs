import assert from 'node:assert/strict'
import fs from 'node:fs'
const wasm=(await WebAssembly.instantiate(fs.readFileSync('folio.wasm'))).instance.exports
wasm.__wasm_call_ctors?.()
function run(code,words){
 const size=words.length*4,ptr=wasm.blood_alloc(size,16)>>>0
 assert(ptr)
 try{
  new Uint32Array(wasm.memory.buffer,ptr,words.length).set(words)
  const result=wasm.folio_run(code,ptr,words.length)
  return [result,...new Uint32Array(wasm.memory.buffer,ptr,words.length)]
 }finally{wasm.blood_free(ptr,size)}
}
const rows=[0,2,1,2,0,0,0,20, 1,1,1,1,1,0,0,50, 2,2,1,0,2,1,5,10]
assert.deepEqual(run(1,[0,0,...rows]).slice(0,7),[3,2,50,1,0,0,0])
assert.deepEqual(run(1,[1,0,...rows]).slice(0,3),[1,1,0])
assert.deepEqual(run(1,[2,1,...rows]).slice(0,5),[2,2,50,0,0])
assert.equal(run(1,[0,0])[0],0)
const history=[0,1,0,0,0,0,0,0,60000,3,60000,1,120000,2,12000,0]
assert.deepEqual(run(2,history).slice(0,6),[1,3,3,2,3,3])
assert.equal(run(2,[...history,0,0])[1],0)
assert.equal(run(2,[...history,0,0,61000,2])[1],1)
assert.equal(run(2,[1,...history.slice(1)])[13],4)
assert.equal(run(3,[1000,0,1,1999,0])[0],0)
assert.equal(run(3,[1000,0,1,2000,0])[0],1)
assert.equal(run(3,[1000,0,1,2000,1])[0],0)
for(const sample of [[5001,0,1],[1000,120000,1],[1000,0,0]])assert.equal(run(3,[...sample,2000,0])[1],0)
assert.equal(run(4,[1,2,0,1,0])[1],1)
assert.equal(run(4,[1,10,0,3,90])[1],10)
assert.equal(run(4,[1,10,0,5,0,120])[3],130)
assert.equal(run(4,[1,10,2,6,0])[3],0)
assert.deepEqual(run(5,[3,0,1,2,3,9]).slice(0,3),[1,2,1])
assert.deepEqual(run(5,[4,0,1,2,3,9]).slice(0,3),[1,3,0])
assert.deepEqual(run(6,[400,560,1200,700,2]).slice(0,3),[1,500,700])
for(let i=0;i<1000;i++) assert.equal(run(1,[0,i%4,...rows])[0],3)
console.log('Shelf, history, dwell, navigation, bookmarks, dimensions and allocation checks passed.')
