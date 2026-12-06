#!/usr/bin/env python3
"""V13: correct academic summaries and bibliographic record; no unverified registration claims."""
from pathlib import Path
from bs4 import BeautifulSoup
import argparse
DOI='https://doi.org/10.17559/TV-20250916002995'
AUTHORS='Khorsand, M.-S., Tashakkori, A., Talebzadeh, H., Zarei, E., Golshan Arani, G., & Dadashi, N. (2026). Tehnički vjesnik – Technical Gazette, 33(4).'
TITLE='Prediction of the influential factors on stock price reaction delay: An integrated approach based on structural equation modelling and artificial neural network'
BIAP_EN='Six scoring agents and four assurance modules distinguish actionable decisions from insufficient evidence. A frozen BUY/SELL paper portfolio across ten countries underpins the prospective evaluation. Following identification of a data error in the November evaluation, the originally recorded result and the corrected result will be reported separately, alongside the planned H1–H3 tests and Benjamini–Hochberg adjustment. No performance conclusion is claimed while these analyses are incomplete.'
BIAP_FA='شش عامل امتیازدهی و چهار ماژول اطمینان‌بخشی تصمیم‌های قابل اقدام را از موارد فاقد شواهد کافی جدا می‌کنند. پرتفوی کاغذی ثابت BUY/SELL در ده کشور مبنای ارزیابی آینده‌نگر است. پس از شناسایی خطای داده در ارزیابی نوامبر، نتیجه اولیه ثبت‌شده و نتیجه اصلاح‌شده جداگانه، همراه با آزمون‌های H1 تا H3 و تصحیح بنجامینی–هوچبرگ گزارش خواهند شد. تا تکمیل تحلیل‌ها نتیجه‌گیری درباره عملکرد ارائه نمی‌شود.'
META_EN='A systematic review and random-effects meta-analysis of AI-supported work, 2020–2026. Version 24 reports positive effects on speed and efficiency (g = 0.359; 95% CI 0.212–0.506), managerial performance (g = 0.422; 95% CI 0.121–0.723), and evaluated quality (g = 0.406; 95% CI 0.215–0.597). Objective decision quality shows a small positive pooled effect (g = 0.125; 95% CI 0.013–0.238), but it is sensitive to removal of one influential study. These findings motivate the Faster–Better Decision Gap and reliability-aware decision architectures.'
META_FA='مرور نظام‌مند و متاآنالیز اثرات تصادفی پژوهش‌های ۲۰۲۰ تا ۲۰۲۶. نسخه ۲۴ اثر مثبت بر سرعت و کارایی (g = 0.359؛ فاصله اطمینان ۹۵٪: 0.212–0.506)، عملکرد مدیریتی (g = 0.422؛ 0.121–0.723) و کیفیت ارزیابی‌شده (g = 0.406؛ 0.215–0.597) گزارش می‌کند. اثر تجمیعی کیفیت عینی تصمیم کوچک و مثبت است (g = 0.125؛ 0.013–0.238)، اما به حذف یک مطالعه اثرگذار حساس است. این یافته‌ها مبنای مفهوم شکاف سریع‌تر–بهتر و معماری تصمیم‌گیری قابل ارزیابی هستند.'
NOTE_EN='Pre-registered research and OSF: registration details and links will be listed where verified. The working manuscripts below are not all established as pre-registered.'
NOTE_FA='پژوهش‌های پیش‌ثبت‌شده (pre-registered) و OSF: مشخصات و لینک ثبت پس از تأیید درج می‌شوند. پیش‌ثبت همه دست‌نوشته‌های زیر احراز نشده است.'
def replace_publication(s):
    n=0
    for a in s.select('article'):
        h=a.find('h3')
        if h and ('stock price reaction delay' in h.get_text().lower() or 'تأخیر واکنش قیمت سهام' in h.get_text()):
            if '2026' in h.get_text():h.string='2026 · '+TITLE
            p=a.find('p');p.clear();p.append(AUTHORS+' DOI: ')
            l=s.new_tag('a',href=DOI);l.string=DOI.rsplit('/',1)[1] if False else '10.17559/TV-20250916002995';p.append(l);n+=1
    return n
def web(src):
    s=BeautifulSoup(src,'html.parser')
    assert 'dadashi-orcid-v12' in src and 'dadashi-academic-v13' not in src
    assert replace_publication(s)==2
    for m in s.select('main'):
        fa=m.get('data-lang')=='fa';papers=m.select('.working-papers .paper');assert len(papers)==5
        for a,status,desc in [(papers[0],'پیش‌نویس · تحلیل در جریان' if fa else 'Manuscript · analysis ongoing',BIAP_FA if fa else BIAP_EN),(papers[1],'دست‌نوشته · نسخه ۲۴' if fa else 'Manuscript · version 24',META_FA if fa else META_EN)]:
            a.select_one('.paper-status').string=status;a.find('p').string=desc
        note=s.new_tag('p',attrs={'class':'research-notice'});note.string=NOTE_FA if fa else NOTE_EN
        m.select_one('.working-papers .section-head > div').append(note)
    style=s.new_tag('style');style.string='/* dadashi-academic-v13 */ .editorial-publications a[href^="https://doi.org/"]{color:#1854b8;overflow-wrap:anywhere}';s.head.append(style)
    assert len(s.select('a.orcid-link'))==5
    return str(s)
def research(src):
    s=BeautifulSoup(src,'html.parser');a=s.select('article');assert len(a)==5
    for p,status,desc in [(a[0],'Manuscript · analysis ongoing',BIAP_EN),(a[1],'Manuscript · version 24',META_EN)]:
        p.select_one('.sub').string=status;p.find_all('p')[-1].string=desc
    note=s.new_tag('p');note.string=NOTE_EN;s.select_one('article').insert_before(note)
    return str(s)
def cv(src):
    s=BeautifulSoup(src,'html.parser');assert replace_publication(s)==1
    for a in s.select('article'):
        h=a.find('h3')
        if h and 'AI Improvement in Managerial Performance and Decision Quality' in h.get_text():a.find('p').string='Manuscript · version 24'
        if h and 'From Abstention to Action' in h.get_text():a.find('p').string='Manuscript · analysis ongoing'
    return str(s)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for x in ['input','research','cv','outdir']:a.add_argument('--'+x,type=Path,required=True)
    x=a.parse_args();x.outdir.mkdir(parents=True,exist_ok=True)
    for name,fn,src in [('index',web,x.input),('research',research,x.research),('cv',cv,x.cv)]:
        result=fn(src.read_text())
        assert not any(v in BeautifulSoup(result,'html.parser').get_text() for v in ['g = 0.542','−0.077','10.5 percentage points','۱۰٫۵ واحد درصدی','final working version v6','Khorsand et al. & Dadashi'])
        (x.outdir/(name+'.html')).write_text(result)
    print('V13 candidates validated')
