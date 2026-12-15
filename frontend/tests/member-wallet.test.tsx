import {afterEach,expect,test,vi} from 'vitest';
import {cleanup,render,screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import MemberWallet from '../app/MemberWallet';
afterEach(()=>{cleanup();sessionStorage.clear()});
function apiMock(){return vi.fn(async(path:string,body?:Record<string,any>)=>path.endsWith('/transactions')?{items:[],next_cursor:null}:{cash_balance:50000,bonus_balance:10000,total_balance:60000})}
test('wallet adjustment previews exact cents and confirms before sending',async()=>{
 const api=apiMock(),user=userEvent.setup();render(<MemberWallet userId={7} api={api}/>);
 expect((await screen.findByText('¥500.00')).parentElement?.textContent).toBe('现金余额¥500.00');
 await user.type(screen.getByLabelText('调整金额'),'123.45');await user.type(screen.getByLabelText('调整原因'),'线下补录');
 await user.click(screen.getByRole('button',{name:'预览余额调整'}));
 expect(api.mock.calls.some(([p])=>p.endsWith('/adjust'))).toBe(false);
 await user.click(screen.getByRole('button',{name:'确认调整 / 重试原请求'}));
 expect(await screen.findByText('余额已调整，流水已保存')).toBeTruthy();
 const request=api.mock.calls.find(([p])=>p.endsWith('/adjust'))!;
 expect(request[1]).toMatchObject({cash_change:12345,bonus_change:0,reason:'线下补录'});
 expect(sessionStorage.getItem('nuts_wallet_adjust_7')).toBeNull();
});
test('lost adjustment response persists original request across reopening',async()=>{
 const user=userEvent.setup(),base=apiMock();let attempts=0;const api=vi.fn(async(p:string,b?:Record<string,any>)=>{if(p.endsWith('/adjust')&&attempts++===0)throw Error('网络失败');return base(p,b)});
 const view=render(<MemberWallet userId={7} api={api}/>);expect((await screen.findByText('¥500.00')).parentElement?.textContent).toBe('现金余额¥500.00');
 await user.selectOptions(screen.getByLabelText('余额类型'),'bonus');await user.type(screen.getByLabelText('调整金额'),'-1.05');await user.type(screen.getByLabelText('调整原因'),'赠送纠正');
 await user.click(screen.getByRole('button',{name:'预览余额调整'}));await user.click(screen.getByRole('button',{name:'确认调整 / 重试原请求'}));
 expect(await screen.findByRole('alert')).toHaveProperty('textContent','网络失败');
 const first=api.mock.calls.find(([p])=>p.endsWith('/adjust'))![1];view.unmount();
 render(<MemberWallet userId={7} api={api}/>);await screen.findByText(/有一笔待确认调整/);
 await user.click(screen.getByRole('button',{name:'确认调整 / 重试原请求'}));await screen.findByText('余额已调整，流水已保存');
 expect(api.mock.calls.filter(([p])=>p.endsWith('/adjust'))[1][1]).toEqual(first);
 expect(first).toMatchObject({cash_change:0,bonus_change:-105});
});

test('definitive server rejection permits correction while network uncertainty preserves the request',async()=>{
 const user=userEvent.setup(),base=apiMock();const api=vi.fn(async(p:string,b?:Record<string,any>)=>{if(p.endsWith('/adjust'))throw Object.assign(Error('余额不足'),{status:409});return base(p,b)});
 render(<MemberWallet userId={7} api={api}/>);expect((await screen.findByText('¥500.00')).parentElement?.textContent).toBe('现金余额¥500.00');
 await user.type(screen.getByLabelText('调整金额'),'-1000');await user.type(screen.getByLabelText('调整原因'),'错误扣减');
 await user.click(screen.getByRole('button',{name:'预览余额调整'}));await user.click(screen.getByRole('button',{name:'确认调整 / 重试原请求'}));
 await screen.findByText('余额不足');expect(sessionStorage.getItem('nuts_wallet_adjust_7')).toBeNull();
 await user.click(screen.getByRole('button',{name:'返回修改'}));expect((screen.getByLabelText('调整金额') as HTMLInputElement).disabled).toBe(false);
});
