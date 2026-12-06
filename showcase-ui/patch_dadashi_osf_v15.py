#!/usr/bin/env python3
"""V14 — author-supplied site_fixes (1).PDF and research_programme_v2 (1).pdf.
Preserve existing layout, ORCID and DOI; reproduce supplied summaries verbatim.
OSF status comes from the author-supplied documents, not independent registry verification.
"""
from pathlib import Path
from bs4 import BeautifulSoup
import argparse
URL='https://doi.org/10.17559/TV-20250916002995'
EN=[
('Journal draft · protocol pre-registered on OSF','Six scoring agents and four assurance modules distinguish actionable decisions from insufficient evidence. A frozen 964-holding BUY/SELL paper portfolio across ten countries underpins a prospective evaluation registered before any outcome could be observed. The one-month results are being finalised: the evaluation run exactly as registered was affected by a vendor data error in a single holding, and it is reported both as registered and with that error corrected, clearly labelled. Longer-horizon and replication tests remain necessary.'),
('Manuscript · in preparation for submission','A systematic review and random-effects meta-analysis of AI-supported work, 2020–2026. AI raised speed and efficiency (g = .359, 95% CI .212 to .506), managerial performance (g = .422, 95% CI .121 to .723) and evaluated quality (g = .406, 95% CI .215 to .597). For objective decision quality the pooled estimate was small and imprecise (g = .125, 95% CI .013 to .238): it is not robust to removing individual studies, it is concentrated in unpublished working papers, and the peer-reviewed subset is near zero (g = −.077, k = 3). The Faster–Better Decision Gap motivates reliability-aware decision architectures.'),
('In preparation · protocol registered on OSF','The Risk Agent combines Altman, Ohlson, Zmijewski and interest-coverage signals and withholds classifications when required inputs are absent. The research summary reports descriptive coverage across approximately 7,600 companies and source checks in a 132-stock sample. Full cross-market validation is ongoing.'),
('In preparation · protocol registered on OSF','The Performance Agent combines DuPont decomposition, cash-flow quality and trend signals to assess absolute and sector-relative operating performance. Relationships with Risk Agent classifications are descriptive, not independent outcome validation.'),
('Manuscript · human double-coding in progress','MIA-R evaluates management integration, PTA-R gates non-comparable performance data, and ECA checks evidence and assurance scope. Coordinator v2 preserves disagreement and routes uncertainty to human review. A corrected 50-case engineering test reported no runtime or safety-invariant failures; these are design-validation results, not audited corporate judgments.')
]
FA=[
('پیش‌نویس مقاله · پروتکل پیش‌ثبت‌شده در OSF','شش عامل امتیازدهی و چهار ماژول اطمینان‌بخشی، تصمیم‌های قابل اقدام را از شواهد ناکافی جدا می‌کنند. یک سبد کاغذی منجمد با ۹۶۴ سهم خرید و فروش در ده کشور، پایه‌ی ارزیابی آینده‌نگری است که پیش از مشاهده‌ی هر نتیجه ثبت شد. نتایج یک‌ماهه در حال نهایی شدن است: ارزیابی اجراشده دقیقاً طبق ثبت، تحت‌تأثیر خطای داده‌ی منبع در یک سهم بود و هم به‌صورت ثبت‌شده و هم با اصلاح آن خطا، با برچسب روشن گزارش می‌شود. آزمون‌های افق بلندتر و تکرار همچنان لازم است.'),
('دست‌نوشته · در حال آماده‌سازی برای ارسال','مرور نظام‌مند و متاآنالیز اثرات تصادفی پژوهش‌های ۲۰۲۰ تا ۲۰۲۶. هوش مصنوعی سرعت و کارایی (g = 0.359؛ فاصله اطمینان ۹۵٪: 0.212 تا 0.506)، عملکرد مدیریتی (g = 0.422؛ 0.121 تا 0.723) و کیفیت ارزیابی‌شده (g = 0.406؛ 0.215 تا 0.597) را بهبود داد. برای کیفیت عینی تصمیم، برآورد کلی کوچک و نادقیق بود (g = 0.125؛ 0.013 تا 0.238): این برآورد با حذف مطالعه‌های منفرد پایدار نیست، بیشتر به پیش‌نویس‌های منتشرنشده تکیه دارد و زیرگروه داوری‌شده نزدیک صفر است (g = −0.077، k = 3). شکاف «سریع‌تر–بهتر» انگیزه‌ی طراحی معماری‌هایی است که قابلیت اتکا را می‌سنجند.'),
('در دست تهیه · پروتکل ثبت‌شده در OSF',None),
('در دست تهیه · پروتکل ثبت‌شده در OSF',None),
('دست‌نوشته · کدگذاری دوگانه انسانی در جریان',None)
]
NOTE_EN='The authors report OSF protocol registrations for the empirical studies. Project records are private; registration identifiers have not been independently verified. Results are preliminary or descriptive unless otherwise stated.'
NOTE_FA='بنا بر اطلاعات پژوهشگران، پروتکل مطالعات تجربی در OSF ثبت شده است. پروژه‌ها خصوصی‌اند و شناسه‌های پیش‌ثبت مستقلاً بررسی نشده‌اند. نتایج مقدماتی یا توصیفی‌اند.'
T_FA='۲۰۲۶ · پیش‌بینی عوامل مؤثر بر تأخیر واکنش قیمت سهام: رویکردی تلفیقی بر پایه‌ی مدل‌یابی معادلات ساختاری و شبکه‌ی عصبی مصنوعی'
C_FA='خورسند، تشکری، طالب‌زاده، زارعی، گلشن آرانی و داداشی · Tehnički vjesnik – Technical Gazette، ۳۳(۴) · DOI: '
def web(src):
    s=BeautifulSoup(src,'html.parser')
    assert 'dadashi-academic-v13' in src and 'dadashi-academic-v14' not in src
    for m in s.select('main'):
        fa=m.get('data-lang')=='fa';data=FA if fa else EN
        papers=m.select('.working-papers .paper');assert len(papers)==5
        for a,(status,desc) in zip(papers,data):
            a.select_one('.paper-status').string=status
            if desc is not None:a.find('p').string=desc
        head=m.select_one('.working-papers .section-head > div')
        lead=head.select_one('.lead')
        lead.string=NOTE_FA if fa else NOTE_EN
        for p in head.select('.research-notice'):p.decompose()
        if fa:
            for a in m.select('.editorial-publications article'):
                if a.select_one('a[href="'+URL+'"]'):
                    a.h3.string=T_FA
                    p=a.find('p');p.clear();p.append(C_FA);l=s.new_tag('a',href=URL);l.string='10.17559/TV-20250916002995';p.append(l)
        assert len(m.select('.paper'))==5
    marker=s.new_tag('meta',attrs={'name':'dadashi-release','content':'dadashi-academic-v14'});s.head.append(marker)
    assert len(s.select('a.orcid-link'))==5
    return str(s)
def research(src):
    s=BeautifulSoup(src,'html.parser')
    a=s.select('article');assert len(a)==5
    for p,(status,desc) in zip(a,EN):
        p.select_one('.sub').string=status;p.find_all('p')[-1].string=desc
    intro=[p for p in s.body.find_all('p',recursive=False)]
    assert len(intro)>=3
    intro[0].string='Nasrin Dadashi, PhD · Accounting, finance and AI · dadashi.no'
    intro[1].string='Evidence-gated decision systems in finance and accounting. Co-author: Khabat Setaei.'
    intro[2].string='The authors report OSF protocol registrations for the empirical studies. Private project records are available on request; registration identifiers have not been independently verified.'
    assert s.footer
    s.footer.string='Research tool, not investment advice. Preliminary research; not a claim of peer-reviewed acceptance.'
    return str(s)
def cv(src):
    s=BeautifulSoup(src,'html.parser')
    found=0
    for a in s.select('article'):
        h=a.find('h3')
        if not h:continue
        for i,k in enumerate(['From Abstention to Action','AI Improvement in Managerial Performance and Decision Quality','Risk: explainable solvency','Performance: multi-agent evaluation','A human-supervised three-agent architecture']):
            if k in h.get_text():
                a.find('p').string=EN[i][0];found+=1;break
    assert found==5,found
    return str(s)

# V15 public project overview and visual theme.
OSF='https://osf.io/j38qr/'
CSS=r"""
/* dadashi-osf-v15 */
:root,html,body{color-scheme:only light!important;background:#0b1120!important;color:#f2f5fc!important}
header{background:#0b1120!important;color:#f2f5fc!important;border-color:#263249!important}
header .bar .brand{color:#fff!important}header .bar .brand small,.foot .wrap{color:#c4cddd!important}
header .profile-open,header .menu-toggle,header .lang{background:#19243a!important;color:#f2f5fc!important;border-color:#3a4b67!important}
header .lang button{color:#e2e8f4!important}
.menu-drawer,.profile-dialog,.profile-panel{background:#fff!important;color:#151c2a!important}
main,.section.wrap.editorial-section,.editorial-section .editorial-frame{background:transparent!important;box-shadow:none!important;border:0!important}
.editorial-section .section-head h2,.editorial-section .lead,.editorial-section .section-number{color:#edf3ff!important}
.editorial-section .grid .card{background:#fff!important;border:1px solid #e1e6ed!important;border-radius:20px!important;overflow:hidden!important;box-shadow:0 6px 20px #0002!important;align-self:stretch}
.editorial-section .grid .card .card-body{background:#fff!important;padding:14px!important}
.editorial-section .grid .card-art,.editorial-section .grid .card-art.art-blue,.editorial-section .grid .card-art.art-aqua,.editorial-section .grid .card-art.art-violet,.editorial-section .grid .card-art.art-ink{background:#fff!important;border:0!important;border-radius:0!important;box-shadow:none!important}
.editorial-section .grid .card h3,.editorial-section .grid .card h3 a,.working-papers .paper h3{color:#151c2a!important}
.editorial-section .grid .card p,.working-papers .paper p{color:#425068!important}
.editorial-section .grid{grid-template-columns:repeat(2,minmax(0,1fr))!important}
.hero.editorial-hero,.hero-aurora,.editorial-research .feature{background:#fff!important;color:#151c2a!important}
.working-papers .paper{background:#fff!important;color:#151c2a!important}
.working-papers .research-notice{color:#e0e9fa!important}
.foot{background:#0b1120!important;border-color:#253249!important}
.tunnel-section{background:transparent!important;color:#f4f7ff!important}
.tunnel-pin{background:radial-gradient(ellipse at 75% 55%,#26164d 0%,transparent 65%),#080e20!important;border:1px solid #263451!important;color:#edf4ff!important}
.tunnel-head h2,.tunnel-detail h3{color:#b4f2f2!important;-webkit-text-fill-color:currentColor!important}
.tunnel-head p,.tunnel-detail p,.tunnel-nav{color:#c3cee4!important}
.tunnel-card{background:linear-gradient(145deg,color-mix(in srgb,var(--c,#315bdc) 55%,#070d24),#090e25 90%)!important;border:1px solid color-mix(in srgb,var(--c,#315bdc) 60%,#293651)!important;color:#eff7ff!important;box-shadow:0 7px 22px #0005,inset 0 1px 0 #ffffff36!important}
.tunnel-card small,.tunnel-card strong,.tunnel-card svg{color:#e1efff!important;-webkit-text-fill-color:currentColor!important}
.tunnel-card.is-selected{outline:2px solid #60d9df!important;box-shadow:0 0 20px #29c8f34d!important}
.tunnel-nav a,.tunnel-nav button{background:#192640!important;color:#f2f6ff!important;border-color:#425579!important}
.tunnel-progress{background:#28334d!important}
.osf-overview .osf-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:stretch}
.osf-overview .osf-card{background:#fff;color:#152239;border:1px solid #e2e7ef;border-radius:19px;padding:20px;min-width:0;box-shadow:0 5px 20px #0002}
.osf-overview .osf-card:first-child{grid-column:span 2}
.osf-overview .osf-card h3{font-size:clamp(17px,2vw,24px);line-height:1.4;margin:8px 0 10px;color:#152239}
.osf-overview .osf-card p{color:#45546b;font-size:14px;line-height:1.65;margin:8px 0}
.osf-overview .osf-label{font-size:11px;font-weight:800;letter-spacing:.035em;color:#2056a9}
.osf-overview .osf-card a{color:#1854b8;font-weight:700;overflow-wrap:anywhere}
.osf-overview .osf-notice{color:#c6d2e7;font-size:14px;line-height:1.7;margin:16px 0}
@media(max-width:600px){.editorial-section .grid .card .card-body{padding:10px!important}.editorial-section .grid .card-art{aspect-ratio:1.9!important}.osf-overview .osf-grid{gap:12px}.osf-overview .osf-card{padding:13px}.osf-overview .osf-card h3{font-size:15px}.osf-overview .osf-card p{font-size:12px}}
"""
def overview(s,m):
    fa=m.get('data-lang')=='fa';pre='fa-' if fa else ''
    sec=s.new_tag('section',attrs={'class':'section wrap editorial-section osf-overview','id':pre+'osf-research'})
    frame=s.new_tag('div',attrs={'class':'editorial-frame'});sec.append(frame)
    head=s.new_tag('div',attrs={'class':'section-head'});frame.append(head);inner=s.new_tag('div');head.append(inner)
    h=s.new_tag('h2');h.string='پروژه‌های پژوهشی در OSF' if fa else 'OSF research projects';inner.append(h)
    p=s.new_tag('p',attrs={'class':'lead'});p.string='معرفی عمومی طرح‌های پژوهشی؛ پرونده‌ها و داده‌های خصوصی در OSF محفوظ می‌مانند.' if fa else 'Public research overview. Private project files and data remain protected on the Open Science Framework.';inner.append(p)
    g=s.new_tag('div',attrs={'class':'osf-grid'});frame.append(g)
    projects=[
      ('ارزیابی آینده‌نگر BIAP Global در ده بازار ملی' if fa else 'Prospective evaluation of BIAP Global across ten national markets',
       'پروژه خصوصی · j38qr · ایجاد ۲۲ اکتبر ۲۰۲۶' if fa else 'Private project · j38qr · created 22 October 2026',
       'پژوهشگران: نسرین داداشی و خبات ستایی. طرح ارزیابی آینده‌نگر ۹۶۴ سهم خرید و فروش در ده کشور؛ نتایج یک‌ماهه در حال نهایی شدن است.' if fa else 'Contributors: Nasrin Dadashi and Khabat Setaei. Prospective evaluation of a frozen 964-holding BUY/SELL paper portfolio across ten countries; one-month results are being finalised.'),
      ('پیش‌بینی ریسک مالی با هوش مصنوعی' if fa else 'AI-based forecasting of financial risk',
       'پروژه خصوصی · ثبت پروتکل به گزارش پژوهشگران' if fa else 'Private project · protocol registration reported by authors',
       'ارزیابی توانگری مالی، کیفیت سود و پوشش بهره با کنترل کفایت شواهد.' if fa else 'Explainable solvency, earnings quality and interest-coverage assessment with evidence checks.'),
      ('ارزیابی چندعاملی عملکرد' if fa else 'Multi-agent performance evaluation',
       'پروژه خصوصی · ثبت پروتکل به گزارش پژوهشگران' if fa else 'Private project · protocol registration reported by authors',
       'تحلیل عملکرد عملیاتی، دوپونت و کیفیت جریان نقدی؛ اعتبارسنجی در جریان است.' if fa else 'Operating performance, DuPont decomposition and cash-flow quality; validation is ongoing.'),
      ('معماری سه‌عاملی ESRS' if fa else 'Three-agent ESRS materiality-to-performance architecture',
       'پروژه خصوصی · دست‌نوشته پژوهشی' if fa else 'Private project · research manuscript',
       'ارزیابی اهمیت، عملکرد و سازگاری شواهد تحت نظارت انسان.' if fa else 'Human-supervised materiality, performance and evidence consistency assessment.')
    ]
    for i,(title,status,desc) in enumerate(projects):
        a=s.new_tag('article',attrs={'class':'osf-card'});g.append(a)
        l=s.new_tag('div',attrs={'class':'osf-label'});l.string=status;a.append(l)
        h=s.new_tag('h3');h.string=title;a.append(h)
        p=s.new_tag('p');p.string=desc;a.append(p)
        if i==0:
            l=s.new_tag('a',href=OSF,attrs={'rel':'noopener','target':'_blank'});l.string='OSF: j38qr ('+('نیازمند دسترسی' if fa else 'access required')+')';a.append(l)
    p=s.new_tag('p',attrs={'class':'osf-notice'});p.string='پروژه خصوصی با ثبت رسمی یکسان نیست. اطلاعات پروتکل‌ها بر اساس گزارش پژوهشگران است؛ شناسه ثبت مستقل در دسترس نیست. برای مشاهده مستندات با پژوهشگران تماس بگیرید.' if fa else 'A private project is not itself a formal registration. Protocol registration status is author-reported; independent registration IDs are not available here. Academic access to supporting documents may be requested from the researchers.';frame.append(p)
    p=s.new_tag('p',attrs={'class':'paper-downloads'});frame.append(p)
    for href,label in [('/research-programme.pdf?v=15','دانلود برنامه پژوهشی (PDF)' if fa else 'Research programme (PDF)'),('#'+pre+'contact','درخواست دسترسی پژوهشی' if fa else 'Request academic access')]:
        l=s.new_tag('a',href=href);l.string=label;p.append(l)
    m.select_one('.working-papers').insert_after(sec)
    nav=s.select_one('nav[data-lang="'+('fa' if fa else 'en')+'"]')
    l=s.new_tag('a',href='#'+pre+'osf-research');l.string='پروژه‌های OSF' if fa else 'OSF projects'
    nav.select_one('a[href="#'+pre+'working-papers"]').insert_after(l)
def web15(src):
    src=web(src) if 'dadashi-academic-v14' not in src else src
    s=BeautifulSoup(src,'html.parser')
    assert not s.select('.osf-overview')
    for m in s.select('main'):overview(s,m)
    style=s.new_tag('style');style.string=CSS;s.head.append(style)
    marker=s.new_tag('meta',attrs={'name':'dadashi-osf-release','content':'dadashi-osf-v15'});s.head.append(marker)
    for m in s.select('main'):
        assert len(m.select('.paper'))==5 and len(m.select('.osf-card'))==4 and len(m.select('.tunnel-card'))==18
    assert len(s.select('a.orcid-link'))==5
    return str(s)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for x in ['input','research','cv','outdir']:a.add_argument('--'+x,type=Path,required=True)
    x=a.parse_args();x.outdir.mkdir(parents=True,exist_ok=True)
    for name,fn,src in [('index',web15,x.input),('research',research,x.research),('cv',cv,x.cv)]:
        result=fn(src.read_text())
        assert '10.5 percentage points' not in result and 'g = 0.542' not in result
        (x.outdir/(name+'.html')).write_text(result)
    print('V15 candidates: OSF overview, V14 research corrections and dark/white theme')
