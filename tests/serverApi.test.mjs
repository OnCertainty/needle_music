import assert from 'node:assert/strict';
import {diffRecords,isUuid} from '../src/data/serverApi.mjs';

const U1='0b6c2a7e-3f1d-4b8e-9c2a-1d3e5f7a9b0c',U2='5e1f9a2b-7c3d-4e5f-8a9b-0c1d2e3f4a5b';
const log=(id,text='좋다',date='2026-11-25T12:00:00.000Z')=>({id,albumId:'al1',text,date});
assert(isUuid(U1));assert(!isUuid('demo1'));
assert.deepEqual(diffRecords({ratings:{a:4},logs:[log(U1)]},{ratings:{a:4},logs:[log(U1)]}),[],'no change → no request');
assert.deepEqual(diffRecords({ratings:{a:4,b:2}},{ratings:{a:4.5,c:1}}),[
 {kind:'putRating',albumId:'a',score:4.5},{kind:'putRating',albumId:'c',score:1},{kind:'deleteRating',albumId:'b'}]);
const ops=diffRecords({logs:[log(U1),log(U2),log('demo1')]},{logs:[log(U1,'더 좋다'),log('new-local')]});
assert.deepEqual(ops.map(o=>o.kind),['patchReview','createReview','deleteReview'],'patch changed, create new, delete removed');
assert.equal(ops[2].id,U2,'non-UUID local ids are never sent as deletes');
assert.deepEqual(diffRecords({ratings:{a:3}},{ratings:{a:0}}),[{kind:'deleteRating',albumId:'a'}],'zero score = removed');
console.log('PASS serverApi: diff of ratings (put/delete) and reviews (create/patch/delete), UUID guard.');
