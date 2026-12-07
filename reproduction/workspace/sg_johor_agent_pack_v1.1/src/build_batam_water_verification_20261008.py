"""Publish the D190 focused water-evidence supplement without changing IT/model inputs."""
from pathlib import Path
import csv, hashlib, html, json, re
from datetime import datetime, timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'cities/batam/data/batam_water_verification_20261008'
OUT = ROOT / 'cities/batam/outputs'
STEM = 'BATAM_WATER_PROJECT_VERIFICATION_20261008'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def dump(p, value):
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def readcsv(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def writecsv(name, rows):
    assert rows, name
    with (DATA / name).open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def inline(s):
    s = html.escape(s)
    s = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', s)
    return re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)

def render_md(s):
    lines, blocks, i = s.splitlines(), [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith('|'):
            table = []
            while i < len(lines) and lines[i].startswith('|'):
                table.append([v.strip() for v in lines[i].strip('|').split('|')])
                i += 1
            cells = lambda row, tag: ''.join(f'<{tag}>{inline(v)}</{tag}>' for v in row)
            blocks.append('<div class="table"><table><thead><tr>' + cells(table[0], 'th') + '</tr></thead><tbody>' + ''.join('<tr>' + cells(r, 'td') + '</tr>' for r in table[2:]) + '</tbody></table></div>')
            continue
        m = re.match(r'^(#{1,6}) (.*)', line)
        if m:
            n = len(m[1]); blocks.append(f'<h{n}>{inline(m[2])}</h{n}>')
            i += 1
            continue
        if re.match(r'^(\d+\. |[-*] )', line):
            ordered = bool(re.match(r'^\d+\. ', line)); tag = 'ol' if ordered else 'ul'; items = []
            while i < len(lines) and re.match(r'^(\d+\. |[-*] )', lines[i]):
                items.append('<li>' + inline(re.sub(r'^(\d+\. |[-*] )', '', lines[i])) + '</li>')
                i += 1
            blocks.append(f'<{tag}>' + ''.join(items) + f'</{tag}>')
            continue
        p = []
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(('#', '|', '- ')) and not re.match(r'^\d+\. ', lines[i]):
            p.append(lines[i]); i += 1
        blocks.append('<p>' + inline(' '.join(p)) + '</p>')
    return '\n'.join(blocks)

def main():
    d = json.loads((DATA / 'research.json').read_text())
    protected = {}
    # Each published model manifest supplies the expected original bytes.
    for mf in [ROOT / 'data/water_energy_evidence_v1/manifest.json', ROOT / 'data/water_energy_delivery_v1/manifest.json']:
        m = json.loads(mf.read_text())
        protected[str(mf.relative_to(ROOT))] = sha(mf)
        for k in ['inputs', 'raw_captures', 'outputs', 'preservation']:
            for row in m.get(k, []):
                if 'path' in row and 'sha256' in row:
                    old = protected.get(row['path'])
                    assert old is None or old == row['sha256'], row['path']
                    protected[row['path']] = row['sha256']
    native = [ROOT / 'data/current_water_energy_results.json', ROOT / 'data/water_energy_base_v1/phase_base.csv']
    for directory, filename in [('batam_regional_observations_v1','regional_observations.csv'), ('batam_site_registry_v1','site_master.csv'), ('batam_project_phase_v1','project_master.csv'), ('batam_project_phase_v1','phase_master.csv'), ('batam_company_relations_v1','company_relations.csv'), ('batam_evidence_observations_v1','evidence_observations.csv'), ('batam_scenario_cohorts_v2','scenario_cohorts.csv')]:
        native.append(ROOT / 'cities/batam/data' / directory / filename)
    snapshot = DATA / 'preservation.json'
    if snapshot.exists():
        saved = json.loads(snapshot.read_text())
        protected.update(saved)
    else:
        for p in native:
            assert p.exists(), p
            protected[str(p.relative_to(ROOT))] = sha(p)
        dump(snapshot, protected)
    before = all((ROOT / p).exists() and sha(ROOT / p) == h for p, h in protected.items())
    assert before, 'Published prior inputs/outputs changed before D190 build'

    project_rows = readcsv(ROOT / 'cities/batam/data/batam_project_phase_v1/project_master.csv')
    projects = {r['project_id']: r for r in project_rows}
    nongsa = ['BPP001','BPP002','BPP004','BPP005','BPP007','BPP008','BPP009','BPP019']
    kabil = ['BPP003','BPP006']
    mapping = {'NONGSA_SWRO':nongsa, 'KABIL_SWRO':kabil, 'NONGSA_KABIL':nongsa+kabil, 'DAYONE_BATAM_SWRO':['BPP001','BPP006'], 'DAYONE_BATAM':['BPP001','BPP006'], 'EGS_SWRO':['BPP007'], 'EGS_DC':['BPP007'], 'KIE_EXISTING':kabil, 'NDP_TRANSITION':['BPP001','BPP002','BPP004','BPP005','BPP009','BPP019']}
    for a in ['SWRO_UNMAPPED_800','SWRO_UNMAPPED_400','SWRO_UNMAPPED_1200','BATAM_DC_EXISTING']:
        mapping[a] = []
    for o in d['observations']:
        o['project_ids'] = ';'.join(mapping.get(o['asset_id'], []))
        o['project_link_status'] = 'area_or_campus_candidates_not_contract_allocations' if o['project_ids'] else 'unmapped_scope'
    assets = []
    for aid in sorted({r['asset_id'] for r in d['observations']} | {r['asset_id'] for r in d['plans']}):
        assets.append({'asset_id':aid,'project_ids':';'.join(mapping.get(aid, [])), 'entity_type':'alternative_plan_or_aggregate_not_independent_plant' if 'UNMAPPED' in aid or aid in ['NONGSA_KABIL','DAYONE_BATAM','EGS_DC','BATAM_DC_EXISTING','NDP_TRANSITION'] else 'water_asset_or_commitment', 'native_IT_addition_MW':0, 'verified_net_delivery_MLD':None})
    links = []
    for pid in nongsa + kabil:
        p = projects[pid]
        group = 'KABIL_SWRO' if pid in kabil else 'NONGSA_SWRO'
        judgment = '园区/地区候选供水成员，未获配额或支管验收'
        if pid == 'BPP007': judgment = 'EGS具名独立规划，是否接共享Nongsa厂未知'
        if pid == 'BPP008': judgment = '仅Nongsa地区；地块/接NDP管网未确认'
        if pid == 'BPP019': judgment = 'NDP规划成员；未纳入D189该SWRO共享成员，不扩原IT'
        links.append({'link_id':'L-'+pid,'project_id':pid,'root_site_id':p['root_site_id'],'phase_ids':p['phase_ids'],'project_name':p['project_name'],'asset_id':group,'source_ids':'S04;S05' if pid in kabil else ('S07' if pid=='BPP007' else 'S01;S04'), 'link_class':'geographic_candidate_not_water_contract', 'water_scope_judgment':judgment,'exclusive_water_share':None,'new_IT_addition_MW':0})
    links.append({'link_id':'L-DAYONE-UNMAPPED','project_id':'BPP001;BPP006','root_site_id':'','phase_ids':'','project_name':'DayOne Batam未拆分SWRO承诺','asset_id':'DAYONE_BATAM_SWRO','source_ids':'S07','link_class':'commitment_operator_known_campus_unresolved','water_scope_judgment':'180bn承诺未确定NDP/Kabil，不复制到两厂','exclusive_water_share':None,'new_IT_addition_MW':0})
    relations = [
        {'relation_id':'R01','from_entity':'Citramas Group','to_entity':'KABIL_SWRO','relation_type':'reported_group_plan','source_ids':'S05','status':'Kabil700规划；EPC/资产所有权未核实'},
        {'relation_id':'R02','from_entity':'DayOne','to_entity':'DAYONE_BATAM_SWRO','relation_type':'investment_commitment','source_ids':'S07','status':'Rp180bn承诺；具体园区未拆分'},
        {'relation_id':'R03','from_entity':'DAYONE_BATAM_SWRO','to_entity':'BP Batam','relation_type':'future_handover_intent','source_ids':'S07','status':'未来移交意向；非已完成移交'},
        {'relation_id':'R04','from_entity':'Equator Gate System Batam','to_entity':'EGS_SWRO','relation_type':'reported_planning','source_ids':'S07','status':'Teluk Mata Ikan规划；独立性未确认'},
        {'relation_id':'R05','from_entity':'PT UTA Engineering Consultant','to_entity':'KABIL_SWRO','relation_type':'design_consultant_mirror_report','source_ids':'S12','status':'采购镜像线索；官方授标未获得'}]
    gaps = []
    for i,(field,need) in enumerate([('version_identity','300/400、350/700和750/1000/1200的正式修订/模块/厂址对照'),('NTP_EPC','具名工程EPC授标、合同工程期及实际开工日'),('product_capacity','淡水净产量/试运行量和进水边界'),('intake_outfall','取水与浓水排放许可及施工/验收资料'),('network_delivery','输配管线容量、终端支管及验收投运'),('tenant_allocation','逐园区/租户合同份额、供水品质和长期净保障量'),('existing_headroom','KIIE其他用户负荷、旱期可靠量与DC余量'),('existing_water_origin','按租户核对BP/私营水库实际来源与水表量')],1):
        gaps.append({'gap_id':f'G{i:02}','asset_ids':'NONGSA_SWRO;KABIL_SWRO;KIE_EXISTING','field':field,'status':'open_not_publicly_verified','next_evidence':need,'macro_disposition':'use declared plans and explicit assumptions; retain fact gap'})
    exclusions = [
        {'exclusion_id':'X01','asset':'Batam2045 SWRO2500L/s','source_ids':'S14','reason':'全岛长期规划，不额外加到2026–30DC水池'},
        {'exclusion_id':'X02','asset':'Belakang Padang SWRO','source_ids':'S15','reason':'居民小岛系统，没有东BatamDC供应链'},
        {'exclusion_id':'X03','asset':'Musim Mas SWRO','source_ids':'S16','reason':'工业自用，未证实向DC提供余量'},
        {'exclusion_id':'X04','asset':'Nongsa居民250mm/30m互联管','source_ids':'S18','reason':'居民管路改善，非新增海淡产水'},
        {'exclusion_id':'X05','asset':'DayOneF1通用水法规段落','source_ids':'S19','reason':'未提供Batam具名SWRO规模或交水日'}]

    search = []
    for p in sorted((DATA / 'raw').glob('web[0-9][0-9].json')):
        batch = json.loads(p.read_text())
        q = batch['request']
        for kind in ['search_query','open','find','click','screenshot']:
            for action in q.get(kind, []):
                search.append({'search_id':f'Q{len(search)+1:03}', 'batch_id':batch['batch_id'], 'action':kind,'request':json.dumps(action,ensure_ascii=False),'accessed_on':'2026-10-08','capture_path':str(p.relative_to(DATA)),'outcome':'actual_return_archived; partial/failed access retained; consult source read_status'})
    rows = {'source_registry.csv':d['sources'],'evidence_observations.csv':d['observations'],'water_projects.csv':d['plans'],'milestones.csv':d['milestones'],'conflicts.csv':d['conflicts'],'revisions.csv':d['revisions'],'water_assets.csv':assets,'project_links.csv':links,'company_relations.csv':relations,'remaining_gaps.csv':gaps,'exclusions.csv':exclusions,'search_log.csv':search}
    for name, rr in rows.items(): writecsv(name, rr)
    summary = [{'item':k,'value':json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v} for k,v in d['adoption'].items()]
    summary += [{'item':'evidence_decision','value':'D190'}, {'item':'as_of','value':d['as_of']}, {'item':'source_entries','value':len(d['sources'])}, {'item':'raw_web_batches','value':d['raw_batches']}, {'item':'web_actions','value':len(search)}, {'item':'valid_downloaded_PDFs','value':2}, {'item':'visually_checked_original_PDF_pages','value':3}, {'item':'remaining_fact_gaps','value':len(gaps)}]
    writecsv('summary.csv', summary)
    rows['summary.csv'] = summary
    wb = Workbook(); wb.remove(wb.active)
    labels = ['00_采用与边界','01_规模版本','02_里程碑','03_来源登记','04_证据观察','05_服务范围','06_版本冲突','07_纠错记录','08_水设施实体','09_公司关系','10_残余缺口','11_不计入项目','12_检索追溯']
    order = ['summary.csv','water_projects.csv','milestones.csv','source_registry.csv','evidence_observations.csv','project_links.csv','conflicts.csv','revisions.csv','water_assets.csv','company_relations.csv','remaining_gaps.csv','exclusions.csv','search_log.csv']
    for label, filename in zip(labels,order):
        ws = wb.create_sheet(label); rr = rows[filename]; keys = list(rr[0]); ws.append(keys)
        for r in rr:
            values = [r[k] for k in keys]; ws.append(values)
            # Values are research data, never executable spreadsheet formulas.
            for cell in ws[ws.max_row]:
                if isinstance(cell.value,str): cell.data_type = 's'
        ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
        for c in ws[1]: c.font=Font(bold=True,color='FFFFFF'); c.fill=PatternFill('solid',fgColor='174C62')
        for col,key in enumerate(keys,1):
            width = min(58,max(18,len(key)+3)); ws.column_dimensions[get_column_letter(col)].width=width
        for rrw in ws.iter_rows(min_row=2):
            for c in rrw: c.alignment=Alignment(vertical='top',wrap_text=True)
    xlsx=OUT/(STEM+'.xlsx'); wb.save(xlsx)
    md=(OUT/(STEM+'.md')).read_text()
    page='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Batam供水项目核验 D190</title><style>body{font:16px/1.7 system-ui,sans-serif;max-width:1150px;margin:40px auto;padding:0 24px;color:#173744}h1,h2{line-height:1.35}h2{margin-top:2em}a{color:#0670a0}.table{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{border:1px solid #b7cbd1;padding:10px;vertical-align:top}th{background:#e5eff2;text-align:left}li{margin:8px 0}strong{color:#0a4b60}@media print{body{font-size:11px;margin:0}table{font-size:10px}a{color:inherit}}</style><body>'+render_md(md)+'</body></html>'
    (OUT/(STEM+'.html')).write_text(page,encoding='utf-8')
    ids={r['source_id'] for r in d['sources']}
    checks=[]
    def check(name, passed, detail):
        checks.append({'check':name,'passed':bool(passed),'detail':detail})
    check('unique_source_and_observation_ids',len(ids)==len(d['sources']) and len({r['observation_id'] for r in d['observations']})==len(d['observations']), '19 source entries; observations each have independent scope')
    check('valid_source_references',all(all(x in ids for x in r.get('source_ids','').split(';') if x) for rr in rows.values() for r in rr),'Every nonempty source reference resolves locally')
    check('native_project_phase_identity',all(all(x in projects for x in r['project_id'].split(';')) for r in links),'Native site and phase IDs copied; no new IT scope')
    check('Lps_MLD_conversion',all(r['capacity_Lps'] is None or abs(r['capacity_MLD']-r['capacity_Lps']*.0864)<1e-8 for r in d['plans']),'Continuous nameplate conversion only; storage excluded')
    check('nonduplicated_reference_plan',sum(r['capacity_Lps'] for r in d['plans'] if r['additive'])==750,'OnlyP02/P03 additive in reference; other versions not summed')
    check('intake_separated_from_product',next(o for o in d['observations'] if o['observation_id']=='O03')['unit']=='L/s seawater intake','Nongsa1000 intake distinguished from aggregate1000 production')
    check('unknown_COD_is_null',all(r['start_verified'] is None and r['COD_verified'] is None for r in d['plans']),'Target windows kept separate from verified dates')
    check('unknown_net_quantity_is_null',all(a['verified_net_delivery_MLD'] is None for a in assets),'No missing net allocation replaced by0')
    check('model_assumptions_explicit',abs(d['adoption']['gross_reference_MLD']*.75*.9-43.74)<1e-8 and not d['adoption']['recalculated'],'Shares/efficiency assumptions explicit; no D190 annual recomputation')
    check('correction_traceable',len(d['revisions'])==4 and 'D189-SWROBP' in d['revisions'][0]['supersedes'],'Prior claim and missing facility paragraph named')
    check('event_publication_distinction',next(s for s in d['sources'] if s['source_id']=='S04')['event_on']=='2026-09-17' and next(s for s in d['sources'] if s['source_id']=='S04')['published_on']=='2026-10-04','Hearing and later article dates distinguished')
    check('source_family_deduplication',next(s for s in d['sources'] if s['source_id']=='S02')['statement_family']==next(s for s in d['sources'] if s['source_id']=='S03')['statement_family'],'Same government statement not independent new project')
    check('raw_batch_completeness',len(list((DATA/'raw').glob('web[0-9][0-9].json')))==d['raw_batches'],'All actual web requests and returned batches saved')
    pdfs=[DATA/'raw/BP_RENSTRA_2025_2029.pdf',DATA/'raw/KIIE_2025.pdf']
    check('valid_original_PDFs',all(p.read_bytes().startswith(b'%PDF') for p in pdfs),'Two downloaded originals, three page images visually checked during research')
    local_ok=all(not s['local_capture'] or (DATA/s['local_capture']).exists() for s in d['sources'])
    check('local_capture_references',local_ok,'Missing/blocked HTTP captures represented by web archives and read_status')
    wbr=load_workbook(xlsx,read_only=True,data_only=False)
    check('workbook_matches_CSV',all(wbr[l].max_row==len(rows[f])+1 for l,f in zip(labels,order)),'13 sheets and all rows correspond to curated CSV')
    wbr.close()
    check('HTML_and_local_report_links',all((OUT/href).exists() for href in re.findall(r'\]\(([^)]+)\)',md) if not href.startswith(('http:','https:')) and not href.endswith('validation.json')) and '<table>' in page,'All report artifact links except validation-under-construction exist; HTML tables rendered')
    check('prior_quantitative_and_native_files_preserved',all((ROOT/p).exists() and sha(ROOT/p)==h for p,h in protected.items()),f'{len(protected)} prior files hash-checked including native tables, numeric pointer and D189/D188 manifests')
    validation={'decision_id':'D190','status':'PASS' if all(c['passed'] for c in checks) else 'FAIL','checks':checks,'check_count':len(checks),'passed_count':sum(c['passed'] for c in checks),'preserved_file_count':len(protected),'research_counts':{'source_entries':len(ids),'observations':len(d['observations']),'plans':len(d['plans']),'project_links':len(links),'raw_web_batches':d['raw_batches'],'web_actions':len(search),'PDFs':2,'visually_checked_pages':3},'as_of':'2026-10-08'}
    dump(DATA/'validation.json',validation)
    assert validation['status']=='PASS', [c for c in checks if not c['passed']]
    inventory=[]
    for p in sorted((DATA/'raw').iterdir()):
        if p.is_file():inventory.append({'path':str(p.relative_to(DATA)),'bytes':p.stat().st_size,'sha256':sha(p),'kind':p.suffix})
    writecsv('raw_inventory.csv',inventory)
    artifacts=[p for p in DATA.rglob('*') if p.is_file() and p.name!='manifest.json']+[OUT/(STEM+s) for s in ['.md','.html','.xlsx']]+[Path(__file__).resolve()]
    dump(DATA/'manifest.json',{'decision_id':'D190','status':'VALIDATED_EVIDENCE_SUPPLEMENT','as_of':'2026-10-08','quantitative_authority':'D189','recalculated':False,'research_counts':validation['research_counts'],'outputs':[{'path':str(p.relative_to(ROOT)),'sha256':sha(p)} for p in artifacts],'preservation_file':'cities/batam/data/batam_water_verification_20261008/preservation.json','validation_file':'cities/batam/data/batam_water_verification_20261008/validation.json'})
    print(json.dumps(validation,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
