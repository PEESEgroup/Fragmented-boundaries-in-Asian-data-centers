"""D189 isolated evidence-based refresh, fixed native phases and D188 engine."""
from pathlib import Path
from collections import defaultdict,Counter
import csv,json,copy,hashlib,html,zipfile
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
import build_water_energy_delivery as base
import build_water_energy_integrated as parent
R=Path(__file__).resolve().parents[1];D=R/'data/water_energy_evidence_v1';O=R/'outputs/water_energy_evidence_v1'
def read(p):return parent.read(p)
def write(name,rows):
 keys=list(dict.fromkeys(k for r in rows for k in r)) or ['status']
 with open(D/(name+'.csv'),'w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
  for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()})
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def parameters(phases,s):
 pp=copy.deepcopy(phases)
 for p in pp:
  if s['stack_update'] and p['project_id']=='BXT-JH-004':
   p['WUE']=[.03,.1,.3];p['WUE_basis']='D189 STACK campus air-cooled design;analyst whole-site envelope';p['outdoor_heat_rejection']='air-cooledchillerdesign;actualWUEunmetered';p['sources']+=['evidence:STACKAIR']
  if s['tm_update'] and p['project_id']=='JHP015':p['PUE']=[1.25,1.3,1.5];p['PUE_basis']='D189 Johor full-load design target;unmetered partial-load envelope';p['sources']+=['evidence:TM13']
  if s.get('stt_later_wet') and p['project_id']=='JHP014' and p['phase_id']!='AUDP-JHP014-00':p['WUE']=[1.8]*3;p['sources']+=['evidence:STTAIR']
  if s.get('stack_wet') and p['project_id']=='BXT-JH-004':p['WUE']=[1.8]*3
 return pp
class Model(base.Model):
 def __init__(self,p,old,cfg,s):
  super().__init__(p,old,cfg)
  for k in ['NONGSA_SWRO','KABIL_SWRO']:
   self.assets[k]['reference_COD']=s.get('swro_date',2028.)
 def bat_capacity(self,t,s):
  if not s['generation_update']:return super().bat_capacity(t,s)
  supply=s['batam_base_available_MW'];g=s['generation_shift']
  assets=[(s['tanjung_COD'],150,s['tanjung_batam_share']),(s['tanjung_COD']+.25,150,s['tanjung_batam_share']),(s['sagulung_COD'],150,1),(s['kabil_generation_COD'],s.get('batam2_MW',150),1),(s.get('batam1_COD',2028.75),s.get('batam1_MW',120),1)]
  for cod,mw,share in assets:
   if t+1e-9>=cod+g:supply+=mw*share*s['batam_new_availability']
  other=(s['batam_base_peak_MW']-self.base_ref_dc_bat)*(1+s['batam_other_growth'])**max(0,t-2026)
  return max(0.,supply/(1+s['batam_reserve'])-other),supply,other
 def constraints(self,t,s,stable):
  rows=super().constraints(t,s,stable)
  for c in rows:
   if c['constraint_id']=='YTL_POWER' and s['ytl_update']:
    c['cap']=c['physical_cap']=600+(s.get('ytl_extra',600) if self.active('YTL_POWER_UPGRADE',t,s) else 0)
    c['basis']='D189management600utility+600discussionconditional2028;notfirm1200'
   if c['constraint_id']=='COMP_WATER' and s.get('comp_feed8') and t>=2028+s['water_shift']:
    c['cap']=c['physical_cap']=8*s['reuse_recovery']*(1-s['reclaimed_derating']);c['basis']='D189two4MLDfeedsassignedtoCompassumption;processingexpands2028hypothesis;parent12unchanged'
   if c['constraint_id']=='KABIL_SWRO' and s.get('kabil700'):
    if self.active('KABIL_SWRO',t,s):
     c['cap']=c['physical_cap']=700*.0864*s['swro_share']*s['network_delivery']*(s['swro_recovery'] if s['water_delivery_basis']=='feed' else 1)*(1-s['swro_derating']);c['basis']='Kabil700productionalternative;Nongsaold400allocationretainedasindependentassumption,total1100notreportedcombined'
   if c['constraint_id']=='BATAM_REGIONAL_POWER' and s['generation_update']:
    dates=[t,2031-1e-8]
    for cod in [s['tanjung_COD'],s['tanjung_COD']+.25,s['sagulung_COD'],s['kabil_generation_COD'],s.get('batam1_COD',2028.75)]:
     v=cod+s['generation_shift']
     if t<v<2031:dates.append(v-1e-7)
    c['cap']=min(self.bat_capacity(z,s)[0] for z in dates);c['physical_cap']=self.bat_capacity(t,s)[0];c['basis']='D189 staged300+new120conditional;availability/reserve/nonDCfuturefloor;SWROoffsitepowerseparate'
  return rows
def cases(cfg,old):
 ss=base.scenarios(cfg,old)
 for s in ss:s.update(stack_update=True,tm_update=True,ytl_update=True,generation_update=True,batam1_MW=120,batam1_COD=2028.75,batam2_MW=150,ytl_extra=600,swro_date=2028.)
 ref=ss[0]
 def add(name,label,family,**kw):ss.append({**ref,**kw,'scenario':name,'label':label,'family':family})
 add('D188_reference','旧版参考独立重现','',stack_update=False,tm_update=False,ytl_update=False,generation_update=False)
 for flag,title in [('stack_update','仅STACK干冷参数'),('tm_update','仅TM本地PUE'),('ytl_update','仅YTL600+600边界'),('generation_update','仅Batam电源证据')]:
  flags=dict(stack_update=False,tm_update=False,ytl_update=False,generation_update=False);flags[flag]=True
  add('only_'+flag,title,'单项证据归因',**flags)
 add('ytl_no_extra','YTL新增600未落实','YTL新增电力落实',ytl_extra=0)
 add('batam1_absent','Batam#1暂不落实','Batam#1投运',batam1_MW=0)
 add('batam1_early','Batam#1按3月目标提前','Batam#1投运',batam1_COD=2028.25)
 add('batam1_late','Batam#1晚一年','Batam#1投运',batam1_COD=2029.75)
 add('batam2_not_separate','不把旧Kabil150视为独立#2','Batam电源身份',batam2_MW=0)
 add('comp_feed8','Computility两STP原料/扩建匹配','Computility扩建原料',comp_feed8=True)
 add('swro_fast','SWRO按一年建设目标','SWRO工期版本',swro_date=2027.75)
 add('swro_slow','SWRO按三年建设目标','SWRO工期版本',swro_date=2029.75)
 add('swro1200_fast','1200L/s方案且一年目标','SWRO竞争方案',swro_scale=1200/750,swro_date=2027.75)
 add('kabil700_candidate','Kabil700＋Nongsa400假设','SWRO竞争方案',kabil700=True,swro_date=2027.75)
 add('stt_later_wet','STT后续150MW未延续风冷','冷却证据覆盖',stt_later_wet=True)
 add('stack_future_wet','STACK客户改用高补水散热','冷却证据覆盖',stack_wet=True)
 return ss
def main():
 cfg=json.load(open(R/'data/water_energy_delivery_v1/decisions.json'));old=json.load(open(R/'data/water_energy_integrated_v1/decisions.json'));ev=json.load(open(D/'decisions.json'))
 native=read(R/'data/water_energy_base_v1/phase_base.csv');pp,_,_,_=parent.make_parameters(native,old);ss=cases(cfg,old)
 annual=[];births=[];usage=[];regional=[];power=[];param=[]
 for s in ss:
  p=parameters(pp,s);model=Model(p,old,cfg,s);ar,br,ur,st=model.run(s,detail=s['scenario'] in ['reference','D188_reference','comp_feed8','batam1_absent','swro_slow'])
  # Replace generic lineage with exact evidence sources used in this scenario.
  for r in ar:
   ids=['evidence:YTL600','evidence:YTLPLUS'] if s['ytl_update'] and r['project_id']=='JHP009' else []
   if s['generation_update'] and r['region']=='BATAM':ids+=['evidence:BAT120EPC','evidence:BAT150EPC','evidence:TSPBP','evidence:TSP150']
   r['source_keys']=';'.join(dict.fromkeys(r['source_keys'].split(';')+ids));r['evidence_boundary']='D189 conditional evidence-informed calculation;notobservedRFSormeteredCY2026'
  annual+=ar;births+=br;usage+=ur;regional+=st
  for y in range(2026,2031):
   b,supply,other=model.bat_capacity(y+1-1e-8,s);power.append(dict(scenario=s['scenario'],year=y,available_supply_MW=supply,nonDC_peak_proxy_MW=other,reserve_fraction=s['batam_reserve'],end_DC_power_budget_MW=b,boundary='availablepowernotnameplate;working90%newavailability;nonDCgrowth3%reference'))
  if s['scenario']=='reference':
   for z in p:
    a={k:v for k,v in z.items() if k not in ['PUE','WUE','sources']};a['source_keys']=';'.join(z['sources'])
    for metric in ['PUE','WUE']:
     for mode,val in zip(['low','reference','high'],z[metric]):a[metric+'_'+mode]=val
    a['D189_cooling_scope']='datasheet16.5MWmappedtonativefirst16MW;later150MWdrydesigntransferassumption' if z['project_id']=='JHP014' else 'STACKcampusaircooleddesign;WUEanalystproxy' if z['project_id']=='BXT-JH-004' else z.get('outdoor_heat_rejection','');param.append(a)
  print(s['scenario'],'complete',flush=True)
 reg=base.group(annual,['scenario','region','year']);projects=base.group(annual,['scenario','region','project_id','year']);shared=base.group([r for r in annual if r['shared_system']],['scenario','shared_system','year'])
 metrics=[]
 for s in ss:
  rr=[r for r in reg if r['scenario']==s['scenario']];end=[r for r in rr if r['year']==2030]
  metrics.append(dict(scenario=s['scenario'],label=s['label'],family=s['family'],waiting2027_2030_MW_year=sum(r['waiting_IT_MW_year'] for r in rr if r['year']>=2027),waiting2030_IT_MW=sum(r['waiting_end_IT_MW'] for r in end),commissioned2030_IT_MW=sum(r['commissioned_end_IT_MW'] for r in end),facility2030_TWh=sum(r['facility_electricity_GWh'] for r in end)/1000,water2030_MLD=sum(r['annual_mean_water_MLD'] for r in end),curtailment2027_2030_MW_year=sum(r['curtailed_IT_MW_year'] for r in rr if r['year']>=2027)))
 ref=metrics[0];ranks=[]
 for metric in ['waiting2027_2030_MW_year','facility2030_TWh','water2030_MLD']:
  fam=defaultdict(list)
  for m in metrics:
   if m['family'] and m['family']!='单项证据归因':fam[m['family']].append(m)
  rr=[]
  for f,rows in fam.items():
   vals=rows+[ref];lo=min(vals,key=lambda x:x[metric]);hi=max(vals,key=lambda x:x[metric]);rr.append(dict(metric=metric,family=f,low=lo[metric],high=hi[metric],span=hi[metric]-lo[metric],low_case=lo['scenario'],high_case=hi['scenario'],range_type='deterministic_envelope_notCI_orcausalranking'))
  for i,r in enumerate(sorted(rr,key=lambda x:-x['span'])):r['rank']=i+1;ranks.append(r)
 oldmap={(r['region'],r['year']):r for r in reg if r['scenario']=='D188_reference'}
 deltas=[]
 for r in reg:
  if r['scenario']!='reference':continue
  q=oldmap[(r['region'],r['year'])];d=dict(region=r['region'],year=r['year'])
  for f in ['commissioned_end_IT_MW','waiting_end_IT_MW','facility_electricity_GWh','annual_mean_water_MLD','waiting_IT_MW_year']:d['D188_'+f]=q[f];d['D189_'+f]=r[f];d['delta_'+f]=r[f]-q[f]
  d['boundary']='evidence_parameter_delivery_and_ramp_change;notobservedgrowthorsavings';deltas.append(d)
 writes=dict(phase_parameters=param,annual_phase=annual,annual_region=reg,annual_project=projects,shared_annual=shared,commissioning_cohorts=births,constraint_usage=usage,regional_intervals=regional,regional_power=power,scenario_parameters=ss,scenario_metrics=metrics,sensitivity_ranking=ranks,annual_delta=deltas)
 for k,v in writes.items():write(k,v)
 dump(D/'scenario_metrics.json',metrics)
 publish(writes,ev)
 inputs=[R/'data/water_energy_base_v1/phase_base.csv',R/'data/water_energy_integrated_v1/decisions.json',R/'data/water_energy_integrated_v1/shared_assets.csv',R/'data/water_energy_delivery_v1/decisions.json',R/'data/water_energy_delivery_v1/annual_region.csv',D/'decisions.json',R/'WATER_ENERGY_RESEARCH_POLICY.md',R/'src/assemble_water_energy_evidence.py',R/'src/build_water_energy_evidence.py',R/'src/check_water_energy_evidence.py',R/'src/build_water_energy_delivery.py',R/'src/build_water_energy_integrated.py']
 dump(D/'manifest.json',dict(decision_id='D189',status='BUILT_PENDING_VALIDATION',as_of='2026-10-08',counts={k:len(v) for k,v in writes.items()},research_counts={k:len(read(D/(k+'.csv'))) for k in ['sources','claims','proxy_revisions','gap_disposition','project_reviews','search_log','conflicts']},inputs=[dict(path=str(p.relative_to(R)),sha256=base.sha(p)) for p in inputs if p.exists()],raw_captures=[dict(path=str(p.relative_to(R)),sha256=base.sha(p)) for p in sorted((D/'raw').glob('*')) if p.is_file()],outputs=[dict(path=str(p.relative_to(R)),sha256=base.sha(p)) for p in list(D.glob('*.csv'))+list(O.glob('*')) if p.is_file() and p.suffix!='.zip'],primary_keys=dict(phase_parameters=['phase_id'],annual_phase=['scenario','phase_id','year'],annual_region=['scenario','region','year'],claims=['claim_id'],sources=['source_key'],gap_disposition=['site_id','missing_field'],scenario_parameters=['scenario']),denominators='229disjointnativeleaves/125scopes;2026cutoffstockfull-year-equivalentnotcalendaractual;365days8760h;2027-30waitingcapacity-year',filters='all229leavesall62cases;sourcefactsandanalystproxyseparate;retainoriginal417queuefields',exclusions='notbook90rentalor2070programme;100MarchCODembedded;noadditionofSWROcompetingversions;nodoublecount300TanjungorKabil150;noITcapacityrevision',time_order='decimalyearmonthlyplusnativeCOD/resourceCOD/commissioningageevents',preservation=ev['preservation']))
def publish(tab,ev):
 O.mkdir(exist_ok=True);sources=read(D/'sources.csv');claims=read(D/'claims.csv');queue=read(D/'gap_disposition.csv');reviews=read(D/'project_reviews.csv');logs=read(D/'search_log.csv');proxies=read(D/'proxy_revisions.csv');conflicts=read(D/'conflicts.csv')
 counts=Counter(q['D189_status'] for q in queue);priority=[r for r in reviews if r['priority']=='first_batch'];targeted=sum(r['research_status']=='targeted_sources_this_round' for r in priority)
 batch_count=len(list((D/'raw').glob('web*.json')));targeted_count=sum(r['research_status']=='targeted_sources_this_round' for r in reviews)
 summary=[dict(topic='范围',description='原229分期/125项目IT-Phase不动；417补查原字段保留；设计、合同、目标、类比和假设分列'),dict(topic='研究',description=f'{len(logs)}搜索/打开/查找动作，{len(sources)}来源，其中{ev["new_source_entries"]}首次入册；{len(claims)}证据摘录及{len(proxies)}代理决策；初批35项目中{targeted}有本轮相关来源'),dict(topic='事实缺口',description=f'{counts["project_evidence_strengthened"]}条项目字段获得补强；不是关闭事实缺口，实际送电/净产水/运行负荷尚未全确认'),dict(topic='模型',description=f'{len(tab["scenario_parameters"])}情景；旧D188独立重现＋新版参考＋原敏感性及新证据情景；62不是来源数'),dict(topic='年份',description='2026为截点存量全年等效，非实际全年运营；2027–2030为条件推演；工期版本非概率区间'),dict(topic='范围',description='STT手册16.5MW风冷设计匹配原首16MW，其余150MW设计延续假设；STACK WUE0.1是分析值非披露值；TM1.3是满载设计目标'),dict(topic='SWRO',description='750/1000/1200为不同方案；400/350仅工作分池；700Kabil+400Nongsa情景总1100是额外组合假设，未披露联合1100方案'),dict(topic='电源',description='Batam#1 120新增条件参考2028.75；#2 150沿用旧Kabil代理节点身份候选；用排除#2情景检验重复风险')]
 write('readme',summary)
 sheets=[('00_读法',summary),('01_项目复核',reviews),('02_证据摘录',claims),('03_来源登记',sources),('04_代理修订',proxies),('05_补查队列',queue),('06_冲突与范围',conflicts),('07_搜索日志',logs),('08_年度区域',tab['annual_region']),('09_年度变化',tab['annual_delta']),('10_敏感性排序',tab['sensitivity_ranking']),('11_情景结果',tab['scenario_metrics']),('12_情景参数',tab['scenario_parameters']),('13_分期参数',tab['phase_parameters']),('14_年度分期参考',[r for r in tab['annual_phase'] if r['scenario'] in ['reference','D188_reference']]),('15_年度项目参考',[r for r in tab['annual_project'] if r['scenario'] in ['reference','D188_reference']]),('16_共享系统',tab['shared_annual']),('17_区域供电',tab['regional_power']),('18_约束参考',[{k:v for k,v in r.items() if k!='coefficients'} for r in tab['constraint_usage'] if r['scenario']=='reference']),('19_条件开业参考',[r for r in tab['commissioning_cohorts'] if r['scenario']=='reference'])]
 wb=Workbook();wb.remove(wb.active)
 # Rank research follow-ups by conditional waiting and sensitivity under current gates.
 by_project=defaultdict(list)
 for row in tab['annual_project']:by_project[row['project_id']].append(row)
 priorities=[]
 for review in reviews:
  rows=by_project[review['project_id']];rr=[r for r in rows if r['scenario']=='reference'];end=next(r for r in rr if int(r['year'])==2030)
  ww=[float(r['annual_mean_water_MLD']) for r in rows if int(r['year'])==2030 and r['scenario'] in ['reference','wue_low','wue_high']]
  priorities.append(dict(project_id=review['project_id'],project_name=review['project_name'],region=review['region'],waiting2027_2030_MW_year=sum(float(r['waiting_IT_MW_year']) for r in rr if int(r['year'])>=2027),waiting2030_IT_MW=float(end['waiting_end_IT_MW']),conditional_water_WUE_envelope_MLD=max(ww)-min(ww),research_status=review['research_status'],remaining=review['remaining'],source_keys=review['source_keys'],priority_basis='conditional_waiting_then_constrained_water_range;notprobability;waterenvelopeincludesadmissionchange'))
 priorities.sort(key=lambda r:(-r['waiting2027_2030_MW_year'],-r['conditional_water_WUE_envelope_MLD']))
 for i,r in enumerate(priorities,1):r['priority_rank']=i
 write('project_priority',priorities)
 sheets.append(('20_新版项目优先级',priorities))
 for title,rows in sheets:
  ws=wb.create_sheet(title);keys=list(dict.fromkeys(k for r in rows for k in r));ws.append(keys)
  for r in rows:
   vals=[]
   for k in keys:
    v=r.get(k,'');v=json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v
    if isinstance(v,str) and v[:1] in ['=','+','-','@']:v="'"+v
    vals.append(v)
   ws.append(vals)
  ws.freeze_panes='C2';ws.auto_filter.ref=ws.dimensions;ws.row_dimensions[1].height=28
  for cell in ws[1]:cell.font=Font(color='FFFFFF',bold=True);cell.fill=PatternFill('solid',fgColor='264653');cell.alignment=Alignment(wrap_text=True)
  for i,k in enumerate(keys,1):ws.column_dimensions[ws.cell(1,i).column_letter].width=52 if any(x in k.lower() for x in ['finding','gap','boundary','description','url','applicability','source_keys']) else 24
  for row in ws.iter_rows(min_row=2):
   for c in row:
    c.alignment=Alignment(vertical='top',wrap_text=True)
    if isinstance(c.value,(int,float)):c.number_format='0.000'
   if title=='03_来源登记':
    c=row[keys.index('url')];c.hyperlink=c.value;c.style='Hyperlink'
  if title in ['00_读法','01_项目复核','02_证据摘录','04_代理修订','06_冲突与范围']:
   for i in range(2,ws.max_row+1):ws.row_dimensions[i].height=80
 wb.save(O/'SG_JOHOR_BATAM_WATER_ENERGY_EVIDENCE.xlsx')
 ref=next(r for r in tab['scenario_metrics'] if r['scenario']=='reference');old=next(r for r in tab['scenario_metrics'] if r['scenario']=='D188_reference');end=[r for r in tab['annual_delta'] if r['year']==2030]
 text='# 水电补查扩展：证据补强、代理修订与年度变化\n\n'
 text+=f'本轮完成{len(logs)}次搜索/打开/查找动作（原始工具返回共{batch_count}批，另归档3份可读PDF），登记{len(sources)}项有用来源，{ev["new_source_entries"]}项首次进入来源册；复核125个项目范围，{targeted_count}个取得本轮相关来源，其中初批35个大容量项目有{targeted}个。对417条补查保留原字段与事实状态，{counts["project_evidence_strengthened"]}条具体字段获得项目证据补强。**补强不等于现场交付已验证；其余条目明确区分区域背景、同项目其他字段和本轮未专项搜索。**\n\n'
 text+='原IT/Phase稿保持。模型沿用229条叶分期、125项目与原年龄爬坡，并独立重现D188参考；新版包含原45情景及17项新增证据/范围测试，共62情景。设计目标、施工进度、合同存在、分析推算与已运行计量分别阅读。2026是截点存量全年等效，不能当作实际全年运营。\n\n'
 text+='## 取得的关键补强\n\n'
 text+='1. **YTL Kulai：供电边界改为600MW现有披露＋600MW待谈判扩容。** 管理层600MW公用电力口径替代旧300MW起点；额外600MW取代缺乏新资料支持的1320MW扩容代理，2028仍是工作日期。总1200MW不是已生效全额送电。新CLS/线路是关键条件。[管理层采访](https://www.bernamabiz.com/news-bm.php?id=2486158/)、[扩容商谈](https://www.dagangnews.com/index.php/article/terkini/ytl-power-perlu-tambah-bekalan-elektrik-600mw-tampung-permintaan-tinggi-pusat-data-kata-cgsi-70570)。\n\n'
 text+='2. **Johor回用链：三座STP现在具名。** Pelangi Indah、Laman Setia、Nusa Bayu各4MLD原料，两座WRP共12MLD；MY07链条补入6.5km专管、MBR/过滤/RO及供应商技术访问的>90%回收表述。维持4×0.9=3.6MLD净产代理；Computility当前4MLD处理瓶颈不改，另测两STP合8MLD扩建分配，父级仍12MLD。[IWK演示稿镜像](https://www.scribd.com/document/1065523919/Water-Reuse-Initiatives-by-IWK-for-JPP-Sabah-060526)、[供应商访问](https://www.linkedin.com/posts/suntar-international-group_my07-waterreclamation-activity-7394670839952179200-i44j)。镜像版本、净产品计量与Computility逐管线映射仍未确认。\n\n'
 text+='3. **Batam电源：120MW项目已有融资、EPC及施工证据。** Batam#1在Kabil，参考按公开合同2028年9月后的2028.75计，3月目标为提前情景；150MW的Batam#2已有EPC招标，与旧Kabil150MW节点作候选匹配，不重复另加150MW。Tanjung Sauh一期300MW拆为2×150，参考分期日为工作假设。100MW租赁3月COD早于基准，90MW重复招标/2070MW程序总量均不新增入账。[PLN融资/EPC](https://www.plnbatam.com/pln-batam-resmikan-penandatanganan-perjanjian-epc-pltgu-120-mw-perkuat-ketahanan-energi-batam/)、[#2招标](https://www.petromindo.com/tenders/detail/pengadaan-epc-pltgu-batam-2-150mw)。\n\n'
 text+='4. **Batam项目/淡化水：明确合同存在，同时降低分池精度。** PLN官方确认Equator签PJBTL，但未披露MW；Altiva运营方明确NDP归属。750→1000、Kabil700、800＋400共1200L/s是不同日期方案，不能相加；旧Nongsa400/Kabil350仅保留为分析分池，而非已知两厂产水。建设窗口由一年内到2–3年并存，测试2027.75/2028/2029.75；私营KIE过渡水有依据，但项目净流量未知，不能任意解除水约束。[Equator合同](https://www.plnbatam.com/pln-batam-dan-equator-gate-system-perkuat-ekosistem-digital-melalui-pembangunan-data-center-di-batam/)、[政府750方案](https://bpbatam.go.id/bp-batam-dorong-data-center-bangun-infrastruktur-swro-pasokan-air-masyarakat-terjaga-melalui-waduk/)、[1200方案采访](https://batamnow.com/bp-batam-sebut-data-center-tak-disuplai-waduk-nongsa-dan-duriangkang/)。\n\n'
 text+='5. **冷却/效率：STACK可使用干冷低水代理，TM改用本项目PUE。** STACK216MW园区手册明确风冷冷水机组，WUE工作值由0.89降至0.10、范围0.03–0.30，均为分析数值，不是披露WUE；TM Johor由SG类比1.25改为当地满载设计目标1.30。STT风冷手册明确首栋16.5MW，工作匹配原清单首16MW；后150MW保留设计延续类比并另测湿式散热，原IT稿不改。Yondr供应商的干/蒸发双模式支持保留高温补水；液冷ready不代表零水。[STACK手册](https://cdn.baxtel.com/data-center/stack-johor-jhb01/files/Stack-JHB01-Campus-Brochure.pdf)、[TM目标](https://www.tm.com.my/news/nxera_topping_out_ceremony)、[Yondr别名项目供应商页](https://newark.com.sg/projects/y-data-center/)。\n\n'
 text+='6. **SG代理有了当前运营量级支持。** AWS披露SG2025 WUE1.57L/kWh、冷却使用NEWater，政府也说明多数DC采用NEWater。这支持湿冷WUE约1.5的量级，但不能把AWS数值写成Google/Meta站点实测；商业承诺比例仍不用于LF。[AWS披露](https://www.aboutamazon.sg/news/sustainability/amazons-data-centre-water-stewardship-in-southeast-asia-aws-wins-all-three-singapore-pub-water-awards-for-2026)、[MSE答复](https://www.mse.gov.sg/latest-news/written-reply-to-parliamentary-question-on-data-centres--use-of-fresh-water-supply/)。\n\n'
 text+='## 新版参考对年度总账的影响\n\n单位：条件投运/等待为MW IT，电为TWh/年，水为年均MLD。条件投运是约束模型结果，既非现场确认的RFS，也不代表预测概率。\n\n|地区|2030条件投运：旧→新|2030等待：旧→新|设施电：旧→新|直接水：旧→新|\n|---|---:|---:|---:|---:|\n'
 for r in end:text+=f'|{r["region"]}|{r["D188_commissioned_end_IT_MW"]:.1f}→{r["D189_commissioned_end_IT_MW"]:.1f}|{r["D188_waiting_end_IT_MW"]:.1f}→{r["D189_waiting_end_IT_MW"]:.1f}|{r["D188_facility_electricity_GWh"]/1000:.3f}→{r["D189_facility_electricity_GWh"]/1000:.3f}|{r["D188_annual_mean_water_MLD"]:.3f}→{r["D189_annual_mean_water_MLD"]:.3f}|\n'
 text+=f'\n三地2030设施电{old["facility2030_TWh"]:.3f}→{ref["facility2030_TWh"]:.3f}TWh，直接水{old["water2030_MLD"]:.3f}→{ref["water2030_MLD"]:.3f}MLD；2027–2030累计条件等待{old["waiting2027_2030_MW_year"]:.1f}→{ref["waiting2027_2030_MW_year"]:.1f}MW年。YTL初期600MW代理改善早期准入，而较低扩容上限在参考2030尚未新增约束；Batam电源提高条件投运，STACK低水参数降低其用水。净变化还受开业后爬坡影响，不能全部解释成技术节能节水。逐项证据反事实在11_情景结果。\n\n'
 text+='## 敏感性与下一批缺口\n\n|累计等待排序|敏感性组|本组测试跨度（MW年）|\n|---:|---|---:|\n'
 for r in tab['sensitivity_ranking']:
  if r['metric']=='waiting2027_2030_MW_year' and r['rank']<=8:text+=f'|{r["rank"]}|{r["family"]}|{r["span"]:.1f}|\n'
 text+='\n这是给定包络、准入顺序与参考模型下的确定性排序；不表示概率、因果重要性或独立变量贡献。\n\n'
 b26=next(r for r in tab['annual_region'] if r['scenario']=='reference' and r['region']=='BATAM' and int(r['year'])==2026)
 text+=f'2026基准服务边界也沿用旧版：Batam年末模型服务削减{float(b26["curtailed_end_IT_MW"]):.2f}MW，全年等效削减{float(b26["curtailed_IT_MW_year"]):.2f}MW年，由备用/非DC增长和可用电力代理产生；并非已观察到停供，亦不撤销既有投运容量。新版参考2027–2030没有模型服务削减，等待与削减分列。\n\n'
 text+='下一轮优先追踪：①YTL新增CLS/ESA、实际送电与Semangar末端管线；②MY07/Computility净产水计量和扩建原料分配、AirTrunk各WRP独立净能力；③SWRO业主/EPC/许可/进排水、两园区产水拆分与临时水净配额；④Batam#1/#2和Sagulung身份、燃气及机组并网，NDP/Altiva/Equator合同叠加关系；⑤MSFusion1.06MLD配额在何时实送，以及低补水设计能否成立。其他大容量项目的室外散热、同边界PUE/WUE和电气LF继续用带范围代理，尤其CURRENCY、Digital Edge、EdgeConneX与GDC Batam未得到公开净交付能力。\n\n'
 text+='Excel的05_补查队列逐条列新证据、残余缺口和本轮覆盖层级；03_来源登记提供可点击来源与阅读状态。全部情景年度分期/项目、约束系数及原始搜索返回在数据目录，Excel只选参考/旧参考的分期细表以便审阅。旧D188文件和IT/Phase保留，避免混用。\n'
 (O/'CONCLUSIONS.md').write_text(text)
 review='# D189 审阅与方法\n\n'+f'来源{len(sources)}（新增{ev["new_source_entries"]}、重复复核{len(sources)-ev["new_source_entries"]}）；项目证据{targeted_count}/125，初批{targeted}/35；全部125项目的review并不意味着逐个新增在线资料。搜索/打开/查找{len(logs)}动作、{batch_count}批。\n\n'+json.dumps(dict(counts),ensure_ascii=False,indent=2)+'\n\n'
 review+='规则：已有IT、阶段容量、原计划日期和实现比例不变；新增电源只条件入账；稳态水峰值为准入预留，实际水电按开业批次年龄爬坡积分。新增600MW讨论、新120MW施工/目标以及其他交付工作日期都保留条件性。Batam#2和Kabil150身份仍是候选匹配，另测去除该150节点；新120在2026不增加供给。\n\n'
 review+='全62情景含45个继承敏感性、旧参考重现、四个单项变化及12个新测试。敏感性组以新版参考为共同比较点；单项变化在旧参考上定义，只用于拆解，不纳入综合排名。默认模型按既有计划时间及phase_id顺序准入，容量可部分开启，未来电源投运前最低净预算进入稳定预留。\n\n'
 review+='WUE为现场直接用水工作口径，不能自动等同消费水、取水或冷却塔补水；不同运营商计量边界尚未全部统一。SWRO厂外电另列电网约束，不重复加到项目PUE。REC/光伏、签约率、液冷适配、封顶、FAT、反送电均不自动转换成firm MW/实际LF/零WUE/RFS。\n\n'
 review+='资料可靠性逐条登记：政府/运营商、作者为运营商的镜像、自评、承包商、采访、代理报告、招聘技术栈、别名匹配。IWK官方PDF超时、RRI403等失败保留；索引摘录不能说已获取全文。供应商/LinkedIn无可靠日期则记undated，检索日不是发表日。不同媒体同一采访与转载按source_family合并解读，来源数不是独立证据数。\n\n'
 review+='运行：python src/assemble_water_energy_evidence.py；python src/build_water_energy_evidence.py；python src/check_water_energy_evidence.py。manifest保存输入/代码/输出哈希、键、过滤、分母、时间顺序与旧文件保持结果。验证报告在data/water_energy_evidence_v1/validation.json。数据包包括全部CSV/JSON和搜索返回，不包含旧历史层。\n'
 (O/'REVIEW.md').write_text(review)
 (O/'INDEX.html').write_text('<!doctype html><html lang="zh"><meta charset="utf-8"><title>水电补查扩展 D189</title><body style="max-width:900px;margin:40px auto;font:17px/1.6 sans-serif"><h1>水电证据补强 D189</h1><p><a href="CONCLUSIONS.md">主要判断</a> · <a href="REVIEW.md">方法与限制</a> · <a href="SG_JOHOR_BATAM_WATER_ENERGY_EVIDENCE.xlsx">21页Excel</a> · <a href="DATA_AND_OUTPUTS.zip">完整数据包</a></p><p>固定229分期/125项目；70来源、18代理决策、417原补查行；条件分析与事实交付分开阅读。</p></body></html>')
def refresh_publication():
 """Refresh evidence metadata and rendering without repeating unchanged numerical runs."""
 names=['phase_parameters','annual_phase','annual_region','annual_project','shared_annual','commissioning_cohorts','constraint_usage','regional_intervals','regional_power','scenario_parameters','scenario_metrics','sensitivity_ranking','annual_delta']
 tab={name:read(D/(name+'.csv')) for name in names}
 for name in ['annual_phase','annual_region','annual_project','shared_annual','scenario_metrics','sensitivity_ranking','annual_delta']:
  for r in tab[name]:
   for k,v in list(r.items()):
    if k in ['year','rank','leaf_rows']:r[k]=int(float(v))
    elif k not in ['region','scenario','phase_id','project_id','shared_system','source_keys','load_age_boundary','adequacy_boundary','evidence_boundary','label','family','metric','low_case','high_case','range_type','boundary'] and v:
     try:r[k]=float(v)
     except ValueError:pass
 ev=json.load(open(D/'decisions.json'));publish(tab,ev);m=json.load(open(D/'manifest.json'));m['status']='BUILT_PENDING_VALIDATION'
 m['research_counts']={k:len(read(D/(k+'.csv'))) for k in ['sources','claims','proxy_revisions','gap_disposition','project_reviews','search_log','conflicts']}
 for x in m['inputs']:x['sha256']=base.sha(R/x['path'])
 m['raw_captures']=[dict(path=str(p.relative_to(R)),sha256=base.sha(p)) for p in sorted((D/'raw').glob('*')) if p.is_file()]
 m['outputs']=[dict(path=str(p.relative_to(R)),sha256=base.sha(p)) for p in list(D.glob('*.csv'))+list(O.glob('*')) if p.is_file() and p.suffix!='.zip']
 dump(D/'manifest.json',m)
if __name__=='__main__':
 import sys
 if '--publish-only' in sys.argv:refresh_publication()
 else:main()
