import test from 'node:test';
import assert from 'node:assert/strict';
import {effectiveTheme,normalizeTheme,readTheme,writeTheme,mountTheme} from '../theme.mjs';
test('sistema acompanha SO; escolha explícita prevalece',()=>{
 assert.equal(effectiveTheme('system',true),'dark');assert.equal(effectiveTheme('system',false),'light');
 assert.equal(effectiveTheme('light',true),'light');assert.equal(effectiveTheme('dark',false),'dark');
 assert.equal(normalizeTheme('inválido'),'system');
});
test('armazenamento falho não bloqueia e inválido volta a sistema',()=>{
 const broken={getItem(){throw Error()},setItem(){throw Error()}};
 assert.equal(readTheme(broken),'system');assert.equal(writeTheme(broken,'dark'),false);
 assert.equal(readTheme({getItem:()=> 'inválido'}),'system');
 let saved;assert.equal(writeTheme({setItem:(k,v)=>saved=[k,v]},'dark'),true);assert.deepEqual(saved,['base-theme','dark']);
});
test('troca SO só afeta Sistema; restaura escolha e desmonta listeners',()=>{
 const make=()=>({listeners:{},addEventListener(k,f){this.listeners[k]=f},removeEventListener(k){delete this.listeners[k]}});
 const select=make(),media=Object.assign(make(),{matches:true});let dark;
 const body={classList:{toggle:(k,v)=>dark=v},style:{}};
 const storage={getItem:()=> 'system',setItem(){}};
 const dispose=mountTheme(select,body,media,storage);assert.equal(dark,true);assert.equal(body.style.colorScheme,'dark');
 select.value='light';select.listeners.change();media.matches=false;media.listeners.change();media.matches=true;media.listeners.change();assert.equal(dark,false);
 select.value='system';select.listeners.change();assert.equal(dark,true);
 dispose();assert.deepEqual(select.listeners,{});assert.deepEqual(media.listeners,{});
});
