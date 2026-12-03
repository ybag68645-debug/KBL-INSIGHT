from pathlib import Path
from urllib.parse import quote, urlparse
from urllib.request import urlopen, Request
import xml.etree.ElementTree as ET
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

st.set_page_config(page_title='KBL INSIGHT | RED BOOSTERS', page_icon='🏀', layout='wide')
HERE = Path(__file__).resolve().parent
RED = '#B5122B'
OFFICIAL = 'https://kgc.kbl.or.kr/'
STATS = 'https://statgg.com/ko/kbl/teams/70'
PRED_FILE = HERE / 'KBL_정관장_승리확률.csv'
RECENT_FILE = HERE / 'KBL_최근5경기_팀별평균.csv'
st.markdown('''<style>
.stApp {background:#fff; color:#20212a;}
[data-testid="stSidebar"] {background:#f8f1f2;}
[data-testid="stMetric"] {background:#fff5f6;border:1px solid #f0d3d8;border-radius:12px;padding:16px;}
h1,h2,h3 {letter-spacing:-.035em;color:#20212a;}
.hero {background:linear-gradient(115deg,#850c20,#c41735);color:white;padding:32px;border-radius:18px;margin-bottom:20px;}
.hero h1 {color:white;font-size:2.5rem;margin:0;}.hero p {color:#ffe5e8;margin:8px 0;}
</style>''', unsafe_allow_html=True)

TEAM_CODES = {'수원 KT':'06','울산 현대모비스':'10','원주 DB':'16','서울 삼성':'35','창원 LG':'50','서울 SK':'55','부산 KCC':'60','대구 한국가스공사':'64','고양 소노':'66','안양 정관장':'70'}
METRICS = {'efg_rt':'eFG%','tov_rt':'TOV%','oreb_rt':'OREB%','dreb_rt':'DREB%','offrtg':'OFFRTG','defrtg':'DEFRTG'}

def read_csv(source, required=(), **kwargs):
    df = pd.read_csv(source, encoding='utf-8-sig', **kwargs)
    missing = set(required)-set(df.columns)
    if missing: raise ValueError(f'필수 열 누락: {sorted(missing)}')
    return df

def load_optional(filename, required=(), **kwargs):
    path = HERE / filename
    if not path.exists(): return None
    try: return read_csv(path, required, **kwargs)
    except Exception as e:
        st.warning(f'{filename}: {e}')
        return None

def chart(names, values, suffix='', ceiling=None):
    fig = go.Figure(go.Bar(x=names,y=values,marker_color=[RED,'#707987'],text=[f'{v:.2f}{suffix}' for v in values],textposition='outside',cliponaxis=False))
    fig.update_layout(template='plotly_white',paper_bgcolor='white',plot_bgcolor='white',height=350,margin=dict(t=30,b=20),font_color='#20212a')
    if ceiling: fig.update_yaxes(range=[0,ceiling])
    st.plotly_chart(fig,use_container_width=True)

@st.cache_data(ttl=900, show_spinner=False)
def get_news():
    q=quote('안양 정관장 레드부스터스 농구 when:14d')
    url=f'https://news.google.com/rss/search?q={q}&hl=ko&gl=KR&ceid=KR:ko'
    req=Request(url,headers={'User-Agent':'Mozilla/5.0'})
    with urlopen(req,timeout=8) as response:
        root=ET.fromstring(response.read(2_000_000))
    result=[]
    for item in root.findall('./channel/item')[:12]:
        link=item.findtext('link','')
        if urlparse(link).scheme=='https':
            result.append((item.findtext('title','기사'),link,item.findtext('pubDate',''),item.findtext('source','')))
    return result

@st.cache_data(ttl=600, show_spinner=False)
def live_schedule():
    from sportsdataverse.basketball.kbl import kbl_schedule
    d = kbl_schedule(season=2027, return_as_pandas=True)
    d = d.loc[d['season_category_name'].eq('정규시즌')].copy()
    home = d['home_team_code'].astype(str).str.zfill(2).eq('70')
    away = d['away_team_code'].astype(str).str.zfill(2).eq('70')
    d = d.loc[home | away].copy()
    home = home.loc[d.index]
    ended = d['is_ended'].astype(str).str.lower().isin(['1','1.0','true'])
    hs = pd.to_numeric(d['home_score'], errors='coerce')
    aws = pd.to_numeric(d['away_score'], errors='coerce')
    ended = ended & hs.notna() & aws.notna()
    own = hs.where(home, aws)
    other = aws.where(home, hs)
    result = pd.Series('예정', index=d.index)
    result.loc[ended & (own > other)] = '승'
    result.loc[ended & (own < other)] = '패'
    result.loc[ended & (own == other)] = '결과 확인 필요'
    scores = pd.Series('—', index=d.index)
    scores.loc[ended] = own.loc[ended].astype(int).astype(str) + ' : ' + other.loc[ended].astype(int).astype(str)
    out = pd.DataFrame({'날짜':pd.to_datetime(d['game_date']).dt.strftime('%Y-%m-%d'), '상대팀':d['away_team_name'].where(home,d['home_team_name']), '경기장':home.map({True:'홈',False:'원정'}), '스코어 (정관장 : 상대)':scores, '결과':result})
    return out.sort_values('날짜').reset_index(drop=True)

@st.cache_data(ttl=600, show_spinner=False)
def live_standings():
    from sportsdataverse.basketball.kbl import kbl_standings
    d = kbl_standings(season=2027, return_as_pandas=True)
    cols = {'rank':'순위','team_name':'팀','wins':'승','losses':'패','win_diff':'승차','conti_win':'연승','conti_loss':'연패'}
    out = d[list(cols)].rename(columns=cols).copy()
    out['승률'] = (100*out['승']/(out['승']+out['패']).replace(0,float('nan'))).round(1)
    return out[['순위','팀','승','패','승률','승차','연승','연패']].sort_values('순위').reset_index(drop=True)

def live_or_csv(loader, filename, required):
    try:
        d = loader()
        if d.empty: raise ValueError('조회 결과 없음')
        st.caption('출처: KBL 공개 경기 기록 · 방문 시 조회, 10분 캐시')
        return d
    except Exception as e:
        st.warning('KBL 자동 조회 실패. 기존 분석 기능은 계속 이용할 수 있습니다.')
        with st.expander('조회 오류 상세'):
            st.write(str(e))
        d = load_optional(filename, required)
        if d is not None: st.caption('백업 CSV 기준 · 최신 기록이 아닐 수 있습니다.')
        return d

with st.sidebar:
    st.title('🏀 KBL INSIGHT')
    st.caption('RED BOOSTERS · 비공식 팬 분석 프로젝트')
    page=st.radio('메뉴',['홈','경기 일정','팀 순위','선수 기록','승리 확률','최근 경기력','모델 검증','뉴스 · SNS'])
    with st.expander('분석 데이터 연결'):
        p_upload=st.file_uploader('승리 확률 CSV',type='csv',key='p')
        r_upload=st.file_uploader('최근 5경기 CSV',type='csv',key='r')
        st.caption('업로드하지 않으면 app.py 옆의 기존 CSV를 읽습니다.')
    st.markdown('[구단 공식 홈페이지](https://kgc.kbl.or.kr/)')

st.markdown('<div class="hero"><small>ANYANG JUNG KWAN JANG · 2026–2027</small><h1>RED BOOSTERS</h1><p>KBL INSIGHT · 경기와 데이터를 함께 보는 정관장 분석 플랫폼</p></div>',unsafe_allow_html=True)

if page=='홈':
    a,b=st.columns([3,1])
    with a:
        st.header('안양 정관장 레드부스터스')
        st.write('경기 일정, 순위, 선수 기록과 자체 승리 예측을 한 곳에서 확인하세요.')
        st.caption('공식 구단 서비스가 아닌 학생 연구·포트폴리오입니다.')
        st.link_button('구단 공식 홈페이지',OFFICIAL)
    with b:
        for name in ['emblem.png','mascot.png']:
            if (HERE/name).exists(): st.image(str(HERE/name),use_container_width=True)
        if not (HERE/'mascot.png').exists():
            st.markdown('🏀 **마스코트 · 레드부**')
            st.markdown('[공식 구단 디자인 확인](https://kgc.kbl.or.kr/team/emblem)')
            st.caption('사용 허가를 받은 mascot.png 및 emblem.png를 app.py 옆에 두면 표시됩니다.')
    rank=live_or_csv(live_standings,'standings.csv',['팀','순위','승','패'])
    if rank is not None:
        r=rank[rank['팀'].astype(str).str.contains('정관장')]
        if not r.empty:
            r=r.iloc[0]; c=st.columns(4)
            c[0].metric('순위',r['순위']); c[1].metric('승',r['승']); c[2].metric('패',r['패'])
            total = float(r['승']) + float(r['패'])
            c[3].metric('승률', f"{100*float(r['승'])/total:.1f}%" if total else '—')
    else: st.info('시즌 순위와 성적은 공식 홈페이지 또는 팀 기록 페이지에서 확인할 수 있습니다.')
    st.link_button('팀 기록 · 일정 · 선수 스탯',STATS)

elif page=='경기 일정':
    st.header('경기 일정 및 결과')
    d=live_or_csv(live_schedule,'schedule.csv',['날짜','상대팀','경기장'])
    if d is not None:
        if '결과' in d:
            choice=st.radio('경기 구분',['전체','종료 경기','예정 경기'],horizontal=True)
            if choice=='종료 경기': d=d[d['결과'].isin(['승','패'])]
            elif choice=='예정 경기': d=d[d['결과'].eq('예정')]
        st.dataframe(d,hide_index=True,use_container_width=True)
    else: st.info('일정 CSV가 아직 연결되지 않았습니다.')
    st.link_button('구단 공식 경기 일정 확인',OFFICIAL)
    st.link_button('전체 일정 및 결과 확인',STATS)

elif page=='팀 순위':
    st.header('KBL 팀 순위')
    d=live_or_csv(live_standings,'standings.csv',['팀','순위','승','패'])
    if d is not None:
        st.dataframe(d.sort_values('순위').style.apply(lambda r: ['background-color: #ffe6eb; color: #851024; font-weight: bold' if '정관장' in str(r['팀']) else '' for _ in r],axis=1),hide_index=True,use_container_width=True)
    else: st.info('순위 CSV가 아직 연결되지 않았습니다.')
    st.link_button('KBL 공식 홈페이지', 'https://www.kbl.or.kr/')
    st.link_button('팀 순위 확인',STATS)

elif page=='선수 기록':
    st.header('선수 개인 스탯')
    d=load_optional('players.csv',['선수','득점','리바운드','어시스트'])
    if d is not None and not d.empty:
        st.dataframe(d,hide_index=True,use_container_width=True)
        names=st.multiselect('비교할 선수',d['선수'].dropna().unique().tolist(),max_selections=2)
        metric=st.selectbox('비교 지표',[x for x in ['득점','리바운드','어시스트','스틸','블록','야투율'] if x in d])
        if names:
            s=d[d['선수'].isin(names)].copy(); s[metric]=pd.to_numeric(s[metric],errors='coerce'); s=s.dropna(subset=[metric]);
            if not s.empty: chart(s['선수'].tolist(),s[metric].tolist())
        st.caption('players.csv에 입력된 기록 기준 · 평균/누적 단위는 원본 자료에서 확인하세요.')
    else: st.info('선수 기록 CSV가 아직 연결되지 않았습니다. 아래 링크에서 현재 선수별 기록을 확인할 수 있습니다.')
    st.link_button('정관장 선수별 기록 확인',STATS)
    st.link_button('공식 선수단 확인',OFFICIAL)

elif page=='승리 확률':
    st.header('상대별 승리 확률')
    st.caption('기존 모델 · 2026-11-19 종료 경기 기준 고정 스냅샷')
    st.warning('연구용 추정치이며 실제 승리 확률로 단정할 수 없습니다.')
    source=p_upload if p_upload is not None else PRED_FILE
    try:
        d=read_csv(source,['상대팀','경기장','상대전적_RF','최근5경기_LR'])
        if d.empty: raise ValueError('빈 CSV입니다.')
        a,b=st.columns(2); opp=a.selectbox('상대팀',d['상대팀'].dropna().unique()); venue=b.radio('경기장',['홈','원정'],horizontal=True)
        sub=d[(d['상대팀']==opp)&(d['경기장']==venue)]
        if not sub.empty:
            r=sub.iloc[0]; p=float(r['상대전적_RF']); q=float(r['최근5경기_LR']); c=st.columns(3)
            c[0].metric('상대 전적 RF',f'{p:.2f}%'); c[1].metric('최근 5경기 LR',f'{q:.2f}%'); c[2].metric('모델 차이',f'{abs(p-q):.2f}%p')
            chart(['상대 전적 RF','최근 5경기 LR'],[p,q],'%',110)
        else: st.info('선택한 대진의 예측값이 없습니다.')
        st.dataframe(d,hide_index=True,use_container_width=True)
        st.download_button('CSV 다운로드',d.to_csv(index=False).encode('utf-8-sig'),'kbl_predictions.csv')
    except Exception as e: st.warning(f'예측 CSV 연결 필요: {e}')

elif page=='최근 경기력':
    st.header('최근 5경기 전력 비교')
    st.caption('기존 CSV · 2026-11-19 기준 스냅샷')
    try:
        d=read_csv(r_upload if r_upload is not None else RECENT_FILE,['team_code'],dtype={'team_code':str})
        d['team_code']=d['team_code'].str.zfill(2); d=d.set_index('team_code')
        opp=st.selectbox('상대팀',[x for x in TEAM_CODES if x!='안양 정관장'])
        code=TEAM_CODES[opp]; cols=[x for x in METRICS if x in d]
        if not cols or code not in d.index or '70' not in d.index: raise ValueError('비교할 팀 또는 지표가 없습니다.')
        comp=pd.DataFrame({'지표':[METRICS[x] for x in cols],'정관장':[float(d.loc['70',x]) for x in cols],opp:[float(d.loc[code,x]) for x in cols]})
        st.dataframe(comp.round(2),hide_index=True,use_container_width=True)
        m=st.selectbox('지표',comp['지표']); r=comp[comp['지표']==m].iloc[0]; chart(['정관장',opp],[r['정관장'],r[opp]])
        st.caption('DEFRTG 및 TOV%는 낮을수록 유리합니다. 설명 통계이며 인과관계는 아닙니다.')
    except Exception as e: st.warning(f'최근 경기력 CSV 연결 필요: {e}')

elif page=='모델 검증':
    st.header('모델 검증')
    st.caption('기존 연구 결과 · 2026-27시즌 정관장 10경기(8승 2패)')
    d=pd.DataFrame([['상대 전적','Logistic',.80,.1875,.6196],['상대 전적','Random Forest',.70,.625,.543],['최근 5경기 (정관장)','Logistic',.60,.125,.7281],['최근 5경기 (정관장)','Random Forest',.70,.4375,.6194],['최근 5경기 (전체 리그)','Logistic',.30,.125,.7643]],columns=['정보 구성','알고리즘','Accuracy','ROC-AUC','Log Loss'])
    st.dataframe(d,hide_index=True,use_container_width=True)
    st.warning('항상 승리 예측 기준선도 정확도 80%입니다. 표본이 작아 일반화 성능은 제한적입니다.')
    st.write('2024-25→2025-26 전체 리그 로지스틱: 정확도 60.66%, ROC-AUC 0.5989.')
    updated=load_optional('model_results.csv',['모델','F1','ROC_AUC'])
    if updated is not None: st.subheader('개선 모델 평가'); st.dataframe(updated,hide_index=True,use_container_width=True)
    else: st.info('추가 모델 및 F1 평가 결과는 새 모델 학습 후 연결 예정입니다.')

else:
    st.header('정관장 뉴스 · SNS')
    a,b,c=st.columns(3)
    a.link_button('Instagram','https://www.instagram.com/red_boosters/')
    b.link_button('YouTube','https://www.youtube.com/channel/UCbWGo9Q8CoBVqIk-Z99YZfA')
    c.link_button('공식 홈페이지',OFFICIAL)
    st.subheader('관련 뉴스')
    st.caption('Google 뉴스 RSS · 최근 14일 검색 · 15분 캐시 · 기사 원문은 외부 사이트에서 열립니다.')
    if st.button('뉴스 새로고침'): get_news.clear()
    try:
        news=get_news()
        for title,link,date,source in news:
            st.write(title); st.caption(f'{source} · {date}'); st.link_button('기사 보기',link); st.divider()
        if not news: st.info('검색 결과가 없습니다.')
    except Exception as e: st.warning('뉴스 자동 조회에 실패했습니다. 아래 검색 링크를 이용하세요.')
    st.link_button('뉴스 검색','https://news.google.com/search?q='+quote('안양 정관장 레드부스터스 농구')+'&hl=ko&gl=KR&ceid=KR:ko')

st.divider()
st.caption('KBL 공개 기록 기반 학생 연구 · 비공식 서비스 · 외부 기록 및 콘텐츠의 권리는 각 제공자에게 있습니다.')
