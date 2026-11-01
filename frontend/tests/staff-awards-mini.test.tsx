import {expect,test,vi} from 'vitest';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {runInNewContext} from 'node:vm';
import ts from 'typescript';
const compiled=ts.transpileModule(readFileSync(resolve(process.cwd(),'../miniprogram/pages/staff-awards/staff-awards.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText;
const players=[{id:1,nickname:'玩家甲',member_code:'A001'}];
class RequestError extends Error {constructor(message:string,public statusCode:number){super(message)}}
function page(post=async(_body:any)=>({id:7}),storage=new Map<string,any>()){
 let config:any;const modal=vi.fn(async(_options:any)=>({confirm:true}));
 const request=vi.fn(async(path:string,method?:string,body?:any)=>path==='/users'?players:post(body));
 runInNewContext(compiled,{exports:{},require:()=>({staffRequest:request,errorMessage:(e:Error)=>e.message,RequestError}),Page:(p:any)=>config=p,wx:{getStorageSync:(k:string)=>storage.get(k),setStorageSync:(k:string,v:any)=>storage.set(k,structuredClone(v)),removeStorageSync:(k:string)=>storage.delete(k),showModal:modal,redirectTo:vi.fn()}});
 const controller={...config,data:structuredClone(config.data),setData(v:any){Object.assign(this.data,v)}};
 return {controller,request,modal,storage};
}
test('独立鱿鱼奖励按数量确认并提交，完成后清空输入',async()=>{
 const {controller,request,modal,storage}=page();await controller.load();
 controller.choose();controller.searchInput({detail:{value:'A001'}});expect(controller.data.filtered).toHaveLength(1);
 controller.select({currentTarget:{dataset:{id:1}}});controller.kindChange({detail:{value:'1'}});controller.quantityInput({detail:{value:'3'}});
 await controller.confirm();expect(request.mock.calls.find(([,m])=>m==='POST')?.[2]).toMatchObject({kind:'squid',quantity:3,user_id:1});
 expect(modal.mock.calls[0][0].content).toContain('共加 3 分');expect(controller.data.player).toBeNull();expect(storage.size).toBe(0);
});
test('27收池独立提交赛事类型，不创建比赛名次',async()=>{
 const {controller,request}=page();await controller.load();controller.data.player=players[0];controller.typeChange({detail:{value:'1'}});await controller.confirm();
 expect(request.mock.calls.find(([,m])=>m==='POST')?.[2]).toMatchObject({kind:'pool27',event_type:'gto',quantity:1});
 expect(request.mock.calls.find(([,m])=>m==='POST')?.[0]).toBe('/special-awards');
});
test('缺少玩家和无效数量不会提交',async()=>{
 const {controller,request}=page();await controller.load();await controller.confirm();expect(controller.data.error).toBe('请选择玩家');controller.data.player=players[0];
 for(const quantity of ['0','21','1.5','']){controller.data.quantity=quantity;await controller.confirm();expect(controller.data.error).toContain('整数')}
 expect(request.mock.calls.filter(([,m])=>m==='POST')).toHaveLength(0);
});
test('响应丢失后跨页面重试复用原请求，重复点击不会并行发放',async()=>{
 let fail=true;const bodies:any[]=[];
 const post=async(body:any)=>{bodies.push(body);if(fail)throw Error('网络异常');return {id:8}};
 const {controller,storage}=page(post);await controller.load();controller.data.player=players[0];await controller.confirm();expect(storage.size).toBe(1);
 fail=false;const next=page(post,storage);await next.controller.load();await next.controller.retry();expect(bodies[1]).toEqual(bodies[0]);expect(storage.size).toBe(0);
});
test('库存不足清除待确认状态，保留输入供更正',async()=>{
 const {controller,storage}=page(async()=>{throw new RequestError('库存不足',409)});await controller.load();controller.data.player=players[0];await controller.confirm();expect(storage.size).toBe(0);expect(controller.data.player.id).toBe(1);expect(controller.data.error).toBe('库存不足');
});
