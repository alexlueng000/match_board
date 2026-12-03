import {request,loggedIn,goLogin,errorMessage} from '../../services/api';
import {Ticket,decorateTicket} from '../../services/commerce';
Page({
 data:{id:0,ticket:null as ReturnType<typeof decorateTicket>|null,error:'',hasLogin:false,qrSize:Math.min(210,wx.getSystemInfoSync().windowWidth-64)},
 onLoad(options:{id?:string}){this.setData({id:Number(options.id)||0})},
 onShow(){this.load()},onPullDownRefresh(){this.load().finally(()=>wx.stopPullDownRefresh())},
 async load(){this.setData({hasLogin:loggedIn(),ticket:null,error:''});if(!loggedIn())return;try{const ticket=await request<Ticket>('/tickets/'+this.data.id);const qrSize=ticket.qr_matrix?Math.floor(Math.min(210,wx.getSystemInfoSync().windowWidth-64)/ticket.qr_matrix.length)*ticket.qr_matrix.length:this.data.qrSize;this.setData({ticket:decorateTicket(ticket),qrSize},()=>this.draw())}catch(e){this.setData({error:errorMessage(e)})}},
 draw(){const matrix=this.data.ticket?.qr_matrix;if(!matrix)return;const size=this.data.qrSize,cell=Math.floor(size/matrix.length),offset=Math.floor((size-cell*matrix.length)/2),ctx=wx.createCanvasContext('purchased-qr',this);ctx.setFillStyle('#f1e6d0');ctx.fillRect(0,0,size,size);ctx.setFillStyle('#000');matrix.forEach((row,y)=>row.forEach((v,x)=>{if(v)ctx.fillRect(offset+x*cell,offset+y*cell,cell,cell)}));ctx.draw()},login:goLogin
});
