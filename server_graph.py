"""Build the monthly cost comparison from the reviewed experimental results (no API calls)."""
import csv
import math
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parent / 'results' / 'checkpoint3'
PILOT = 2000
CAPEX, LIFE = 4000, 36
HOURS, UTILIZATION = 160, 0.7
IDLE_KW, BUSY_KW, KWH_USD = 0.08, 0.45, 0.14
HOSTING, MAINTENANCE = 20, 40
LATENCY = 0.5 + 500/5000 + 800/150
OPEN_MODEL = 'openai/gpt-oss-20b'
NAMES = {'amazon/nova-micro-v1':'Nova Micro API', 'amazon/nova-lite-v1':'Nova Lite API', OPEN_MODEL:'GPT-OSS-20B API'}


def main():
    with (ROOT/'economics.csv').open(encoding='utf-8-sig', newline='') as f:
        data = {r['model']:r for r in csv.DictReader(f, delimiter=';')}
    prices = {m:float(data[m]['total_cost_usd'])/int(data[m]['solved']) for m in NAMES}
    solved_rate = int(data[OPEN_MODEL]['solved'])/int(data[OPEN_MODEL]['runs'])
    fixed = CAPEX/LIFE + HOSTING + MAINTENANCE + IDLE_KW*HOURS*KWH_USD
    variable = (BUSY_KW-IDLE_KW)*KWH_USD*LATENCY/3600/solved_rate
    capacity = math.floor(HOURS*3600*UTILIZATION/LATENCY*solved_rate)
    plans = [(NAMES[m],0,prices[m]) for m in NAMES] + [('GPT-OSS-20B свой сервер',fixed,variable)]
    with (ROOT/'monthly-costs.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w=csv.writer(f, delimiter=';')
        w.writerow(['variant','fixed_usd_month','variable_usd_solved','pilot_solved_month','pilot_total_usd_month','pilot_full_cost_per_solved_usd','server_capacity_solved_month','total_at_server_capacity_usd_month'])
        for name,a,b in plans:
            w.writerow([name,f'{a:.9f}',f'{b:.12f}',PILOT,f'{a+b*PILOT:.9f}',f'{a/PILOT+b:.12f}',capacity,f'{a+b*capacity:.9f}'])
    with (ROOT/'break-even.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=';'); w.writerow(['api_model','hypothetical_intersection_solved_month','within_server_capacity'])
        for m,p in prices.items():
            x=fixed/(p-variable) if p>variable else None
            w.writerow([m,f'{x:.2f}' if x is not None else 'none',str(x is not None and x<=capacity).lower()])
    fig,ax=plt.subplots(figsize=(11,6.6),layout='constrained')
    end=math.ceil(capacity/10000)*10000
    for m,p in prices.items():
        ax.plot([0,end],[0,p*end],label=NAMES[m],linewidth=2)
    ax.plot([0,capacity],[fixed,fixed+variable*capacity],label='GPT-OSS-20B — свой сервер',linewidth=2.8)
    ax.scatter([capacity],[fixed+variable*capacity],s=28,zorder=5)
    ax.axvline(PILOT,linestyle='--',linewidth=1.1,color='gray',label=f'Пилот: {PILOT:,}'.replace(',',' '))
    ax.axvline(capacity,linestyle=':',linewidth=1.5,color='black',label=f'Предел сервера: {capacity:,}'.replace(',',' '))
    ax.set(xlim=(0,end),ylim=(0,195),xlabel='Решённых задач в месяц',ylabel='Полные расходы, USD/месяц',title='NEXUS — сравнение API и собственного сервера')
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,pos:f'{x:,.0f}'.replace(',',' ')))
    ax.grid(alpha=.2); ax.legend(loc='center left',fontsize=9)
    inset=ax.inset_axes([.43,.31,.52,.33])
    for m,p in prices.items(): inset.plot([0,end],[0,p*end],linewidth=2)
    inset.axvline(PILOT,linestyle='--',linewidth=1,color='gray')
    inset.axvline(capacity,linestyle=':',linewidth=1,color='black')
    inset.set(xlim=(0,end),ylim=(0,max(prices.values())*end*1.1),title='API: увеличенный масштаб',ylabel='USD/мес.')
    inset.xaxis.set_major_formatter(FuncFormatter(lambda x,pos:f'{x/1000:.0f}k'))
    inset.grid(alpha=.2); inset.tick_params(labelsize=8)
    x=fixed/(prices[OPEN_MODEL]-variable) if prices[OPEN_MODEL]>variable else None
    message = ('Нет пересечений в пределах мощности сервера.' if not any(p>variable and fixed/(p-variable)<=capacity for p in prices.values()) else 'Проверьте таблицу точек пересечения.')
    if x is not None and x>capacity:
        message += f'\nПересечение с GPT-OSS API при экстраполяции: {x/1e6:.2f} млн задач/мес. (за пределом мощности).' 
    fig.text(.5,.015,message,ha='center',va='bottom',fontsize=9)
    # Explicit bottom margin keeps the annotation separate from the x-axis label.
    fig.set_layout_engine(None); fig.subplots_adjust(bottom=.18,top=.9,left=.11,right=.97)
    fig.savefig(ROOT/'cost-comparison.png',dpi=180)
    plt.close(fig)
    print(f'Pilot: {PILOT}; server capacity: {capacity}; fixed: ${fixed:.2f}; variable: ${variable:.9f}')
    print('Saved monthly-costs.csv, break-even.csv, cost-comparison.png')


if __name__=='__main__':
    main()
