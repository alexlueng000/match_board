import {staffRequest,errorMessage,RequestError,avatarSource} from '../../services/api';
import {Ticket,decorateTicket} from '../../services/commerce';
interface StaffTicket extends Ticket {nickname:string;member_code:string;avatar_url:string|null;redeemed_by_name:string|null}
Page({
 data:{busy:false,error:'',notice:'',authenticated:false,ticket:null as (StaffTicket&ReturnType<typeof decorateTicket>&{avatarUrl:string})|null},token:'',
 async onShow(){if(this.data.busy)return;this.setData({error:'',ticket:null});this.token='';try{await staffRequest('/mini/staff/me');this.setData({authenticated:true})}catch(e){this.setData({authenticated:false,error:errorMessage(e)})}},
 login(){wx.navigateTo({url:'/pages/staff/staff'})},
 scan(){if(this.data.busy||!this.data.authenticated)return;this.token='';this.setData({busy:true,error:'',notice:'',ticket:null});wx.scanCode({onlyFromCamera:true,scanType:['qrCode'],success:r=>this.lookup(r.result),fail:e=>this.setData({busy:false,error:e.errMsg.includes('cancel')?'':'扫码失败，请检查相机权限'})})},
 async lookup(value:string){const match=/^NUTS:PAID:([A-Za-z0-9_-]{43})$/.exec(value);if(!match){this.setData({busy:false,error:'请扫描用户“我的门票”中的购票二维码，奖励票请使用原核销入口'});return}this.token=match[1];try{const t=await staffRequest<StaffTicket>('/commerce/tickets/lookup','POST',{token:this.token});this.setData({ticket:{...t,...decorateTicket(t),avatarUrl:avatarSource(t.avatar_url)}})}catch(e){this.token='';this.setData({ticket:null,error:errorMessage(e),authenticated:!(e instanceof RequestError&&(e.statusCode===401||e.statusCode===403))})}finally{this.setData({busy:false})}},
 async redeem(){const ticket=this.data.ticket;if(this.data.busy||ticket?.status!=='unused'||!this.token)return;this.setData({busy:true,error:'',notice:''});const token=this.token;try{
  const confirmed=await new Promise<boolean>((resolve,reject)=>wx.showModal({title:'确认核销',content:ticket.nickname+' · '+ticket.member_code+'\n'+ticket.product_name+'\n'+ticket.ticket_no,success:r=>resolve(r.confirm),fail:reject}));if(!confirmed)return;
  await staffRequest('/commerce/tickets/redeem','POST',{token});this.token='';this.setData({ticket:null,notice:'核销成功：'+ticket.nickname+' · '+ticket.product_name});
 }catch(e){this.token='';this.setData({ticket:null,error:errorMessage(e)+'；请重新扫码核实最新状态'})}finally{this.setData({busy:false})}}
});
