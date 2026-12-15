import {BRAND_BACKGROUND,Board,Rank,Member,request,loggedIn,errorMessage,avatarSource} from '../../services/api';

type MonthlyBoard = Board & {selected_month?:string};

Page({
 data:{
  background:BRAND_BACKGROUND,scope:'monthly',month:'',currentMonth:'',
  rows:[] as Rank[],podium:[] as Rank[],own:null as Rank|null,error:'',loading:false
 },
 requestId:0,
 onShow(){this.load()},
 onPullDownRefresh(){this.load().finally(()=>wx.stopPullDownRefresh())},
 async load(){
  const id=++this.requestId;
  const {scope,currentMonth,month}=this.data;
  const query=scope==='monthly' && month && month!==currentMonth ? '&month='+month : '';
  this.setData({error:'',loading:true,own:null,rows:[],podium:[]});
  try{
   const board=await request<MonthlyBoard>('/rankings?scope='+scope+query);
   if(id!==this.requestId)return;
   if(scope==='monthly'){
    if(query && board.selected_month!==month){
     this.setData({error:'服务器暂不支持历史月榜，请切回本月'});
     return;
    }
    this.setData({month:board.selected_month||board.current_month,currentMonth:board.current_month});
   }
   const ranked=board.rows.map(row=>({...row,avatarUrl:avatarSource(row.avatar_url)}));
   const top=ranked.slice(0,3);
   this.setData({rows:ranked.slice(3),podium:top.length===3?[top[1],top[0],top[2]]:top});
   if(loggedIn()){
    const member=await request<Member>('/me');
    if(id===this.requestId)this.setData({own:ranked.find(r=>r.member_code===member.member_code)||null});
   }
  }catch(e){
   if(id===this.requestId)this.setData({error:errorMessage(e)});
  }finally{
   if(id===this.requestId)this.setData({loading:false});
  }
 },
 changeMonth(e:WechatMiniprogram.CustomEvent<{value:string}>){
  const month=e.detail.value;
  if(!month||month===this.data.month)return;
  this.setData({month});
  this.load();
 },
 changeScope(e:WechatMiniprogram.TouchEvent){
  this.setData({scope:e.currentTarget.dataset.scope});
  this.load();
 }
});
