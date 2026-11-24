import {afterEach,expect,test,vi} from 'vitest';
import {cleanup,render,screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import CommerceDesk from '../app/CommerceDesk';
afterEach(()=>{cleanup();sessionStorage.clear()});
test('admin can inspect transaction tabs and issue a coupon only after confirmation',async()=>{
 const user=userEvent.setup();const api=vi.fn(async(p:string,b?:Record<string,any>)=>b?{id:1}:{items:[],next_cursor:null});
 render(<CommerceDesk api={api} userId={7} players={[]}/>);
 await screen.findByText('暂无对应交易记录');
 await user.click(screen.getByRole('button',{name:'优惠券'}));
 await user.type(screen.getByLabelText('发放原因'),'比赛奖励');await user.click(screen.getByRole('button',{name:'预览发放'}));
 expect(api.mock.calls.some(([p,b])=>p==='/commerce/coupons'&&b)).toBe(false);
 await user.click(screen.getByRole('button',{name:'确认发放 / 重试原请求'}));await screen.findByText('优惠券已发放');
 expect(api.mock.calls.find(([p,b])=>p==='/commerce/coupons'&&b)?.[1]).toMatchObject({user_id:7,coupon_type:'REGULAR_50_OFF',reason:'比赛奖励'});
 expect(sessionStorage.getItem('nuts_coupon_issue_pending')).toBeNull();
});
test('coupon revocation requires a reason and refreshes status',async()=>{
 const user=userEvent.setup();let cancelled=false;
 const api=vi.fn(async(p:string,b?:Record<string,any>)=>{if(p==='/commerce/coupons/9/cancel'){cancelled=true;return {}};return {items:p.startsWith('/commerce/coupons')?[{id:9,user_id:7,nickname:'会员',member_code:'A007',name:'常规赛六折券',status:cancelled?'cancelled':'unused',fixed_pay_price:3000,issued_at:'2026-11-25T12:00:00',remark:'奖励'}]:[],next_cursor:null}});
 render(<CommerceDesk api={api} userId={7} players={[]}/>);await user.click(screen.getByRole('button',{name:'优惠券'}));
 await user.click(await screen.findByRole('button',{name:'撤销'}));expect((screen.getByRole('button',{name:'确认撤销'}) as HTMLButtonElement).disabled).toBe(true);
 await user.type(screen.getByLabelText('撤销原因'),'重复发放');await user.click(screen.getByRole('button',{name:'确认撤销'}));
 await screen.findByText('优惠券已撤销');expect(cancelled).toBe(true);expect(api).toHaveBeenCalledWith('/commerce/coupons/9/cancel',{reason:'重复发放'});
});
