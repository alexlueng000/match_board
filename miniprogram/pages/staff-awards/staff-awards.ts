import {staffRequest,errorMessage,RequestError} from '../../services/api';
interface Player {id:number;nickname:string;member_code:string}
interface Payload {request_id:string;user_id:number;kind:'pool27'|'squid';date:string;quantity:number;event_type?:'regular'|'gto'}
interface Pending {body:Payload;summary:string}
const pendingKey='staff_award_pending';
Page({
 data:{date:new Date(Date.now()+8*3600000).toISOString().slice(0,10),kindIndex:0,kindLabels:['27收池','鱿鱼奖励'],
  typeIndex:0,typeLabels:['常规赛','GTO赛事'],quantity:'1',players:[] as Player[],filtered:[] as Player[],
  player:null as Player|null,editing:false,search:'',pending:null as Pending|null,loading:false,busy:false,error:'',notice:'',ready:false},
 submitting:false,
 onShow(){if(!this.data.busy)this.load()},
 async load(){
  this.setData({loading:true,ready:false,error:'',pending:wx.getStorageSync(pendingKey)||null});
  try{const players=await staffRequest<Player[]>('/users');this.setData({players,ready:true})}
  catch(e){this.setData({error:errorMessage(e)});if(e instanceof RequestError&&[401,403].includes(e.statusCode))wx.redirectTo({url:'/pages/staff/staff'})}
  finally{this.setData({loading:false})}
 },
 dateChange(e:WechatMiniprogram.CustomEvent<{value:string}>){if(!this.data.busy&&!this.data.pending)this.setData({date:e.detail.value})},
 kindChange(e:WechatMiniprogram.CustomEvent<{value:string}>){if(!this.data.busy&&!this.data.pending)this.setData({kindIndex:Number(e.detail.value)})},
 typeChange(e:WechatMiniprogram.CustomEvent<{value:string}>){if(!this.data.busy&&!this.data.pending)this.setData({typeIndex:Number(e.detail.value)})},
 quantityInput(e:WechatMiniprogram.Input){if(!this.data.busy&&!this.data.pending)this.setData({quantity:e.detail.value})},
 choose(){if(this.data.ready&&!this.data.busy&&!this.data.pending)this.setData({editing:true,search:'',filtered:this.data.players.slice(0,80)})},
 searchInput(e:WechatMiniprogram.Input){const q=e.detail.value.trim().toLowerCase();this.setData({search:e.detail.value,filtered:this.data.players.filter(p=>(p.nickname+' '+p.member_code).toLowerCase().includes(q)).slice(0,80)})},
 select(e:WechatMiniprogram.TouchEvent){this.setData({player:this.data.players.find(p=>p.id===Number(e.currentTarget.dataset.id))||null,editing:false})},
 close(){this.setData({editing:false})},stopTap(){},
 async confirm(){
  if(this.data.busy||this.data.loading||!this.data.ready||this.data.pending)return;
  const quantity=Number(this.data.quantity),player=this.data.player;
  if(!player){this.setData({error:'请选择玩家'});return}
  if(!/^\d+$/.test(this.data.quantity)||!Number.isInteger(quantity)||quantity<1||quantity>20){this.setData({error:'数量须为1至20的整数'});return}
  const body:Payload={request_id:'mini-award-'+Date.now()+'-'+Math.random().toString(36).slice(2,14),user_id:player.id,
   kind:this.data.kindIndex===0?'pool27':'squid',date:this.data.date,quantity};
  if(body.kind==='pool27')body.event_type=this.data.typeIndex===0?'regular':'gto';
  const summary=this.data.date+'\n'+player.nickname+' · '+player.member_code+'\n'+(body.kind==='squid'?'鱿鱼 '+quantity+' 个，共加 '+quantity+' 分':this.data.typeLabels[this.data.typeIndex]+' · 27收池 '+quantity+' 次，按后台奖品设置发放，不加积分');
  this.setData({busy:true,error:'',notice:''});
  try{const result=await wx.showModal({title:'确认发放独立奖励',content:summary,confirmText:'确认发放'});if(result.confirm)await this.send({body,summary})}
  catch(e){this.setData({error:errorMessage(e)})}finally{this.setData({busy:false})}
 },
 async retry(){if(this.data.pending&&!this.data.busy)await this.send(this.data.pending)},
 async send(pending:Pending){
  if(this.submitting)return;
  this.submitting=true;this.setData({busy:true,error:'',notice:''});
  try{
   wx.setStorageSync(pendingKey,pending);this.setData({pending});
   const result=await staffRequest<{id:number}>('/special-awards','POST',pending.body);
   wx.removeStorageSync(pendingKey);this.setData({pending:null,player:null,quantity:'1',notice:'奖励 #'+result.id+' 已发放'});
  }catch(e){
   if(e instanceof RequestError&&[400,403,404,409,422].includes(e.statusCode)){wx.removeStorageSync(pendingKey);this.setData({pending:null})}
   this.setData({error:errorMessage(e)});
   if(e instanceof RequestError&&[401,403].includes(e.statusCode))wx.redirectTo({url:'/pages/staff/staff'});
  }finally{this.submitting=false;this.setData({busy:false})}
 }
});
