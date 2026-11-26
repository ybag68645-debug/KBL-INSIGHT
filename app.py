import io
from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

st.set_page_config(page_title='KBL INSIGHT | 정관장 승패 분석', page_icon='🏀', layout='wide')
st.markdown('''<style>
.stApp {background: #101720; color: #F1F5F9;}
[data-testid="stMetric"] {background:#1c2733; padding:14px; border-radius:12px;}
h1,h2,h3 {letter-spacing:-.025em;}
</style>''', unsafe_allow_html=True)

HERE = Path(__file__).resolve().parent
PRED_FILE = HERE / 'KBL_정관장_승리확률.csv'
RECENT_FILE = HERE / 'KBL_최근5경기_팀별평균.csv'

@st.cache_data
def load_prediction(file):
    data = pd.read_csv(file, encoding='utf-8-sig')
    required = {'상대팀', '경기장', '상대전적_RF', '최근5경기_LR'}
    missing = required.difference(data.columns)
    if missing:
        raise ValueError(f'예측 CSV에 필요한 열이 없습니다: {sorted(missing)}')
    return data

@st.cache_data
def load_recent(file):
    data = pd.read_csv(file, encoding='utf-8-sig', dtype={'team_code':str})
    if 'team_code' not in data.columns:
        raise ValueError('최근 5경기 CSV에 team_code 열이 필요합니다.')
    data['team_code'] = data['team_code'].str.zfill(2)
    return data.set_index('team_code')

TEAM_CODES = {
    '수원 KT':'06','울산 현대모비스':'10','원주 DB':'16','서울 삼성':'35',
    '창원 LG':'50','서울 SK':'55','부산 KCC':'60',
    '대구 한국가스공사':'64','고양 소노':'66','안양 정관장':'70'
}

st.title('🏀 KBL INSIGHT')
st.caption('안양 정관장 · 상대 전적 vs 최근 5경기 분석 | 2026-11-19 종료 경기 기준 스냅샷')
st.info('연구·포트폴리오 시연용 예측입니다. 검증 표본이 적고 정확도가 제한적이므로 실제 승리 확률로 단정할 수 없습니다.')

with st.sidebar:
    st.header('데이터 연결')
    p_upload = st.file_uploader('승리 확률 CSV', type='csv', key='p')
    r_upload = st.file_uploader('팀별 최근 5경기 CSV', type='csv', key='r')
    st.caption('업로드하지 않으면 app.py와 같은 폴더의 CSV를 사용합니다.')

p_source = p_upload if p_upload is not None else (PRED_FILE if PRED_FILE.exists() else None)
r_source = r_upload if r_upload is not None else (RECENT_FILE if RECENT_FILE.exists() else None)
if p_source is None:
    st.warning('예측 CSV 파일을 업로드하거나 `KBL_정관장_승리확률.csv` 파일을 app.py 옆에 두면 대시보드가 활성화됩니다.')
    st.code("prediction_table.to_csv('KBL_정관장_승리확률.csv', index=False, encoding='utf-8-sig')")
    st.stop()

try:
    predictions = load_prediction(p_source)
except Exception as e:
    st.error(f'예측 데이터를 읽을 수 없습니다: {e}')
    st.stop()

recent = None
if r_source is not None:
    try:
        recent = load_recent(r_source)
    except Exception as e:
        st.warning(f'최근 5경기 데이터 읽기 실패: {e}')

p1, p2, p3 = st.tabs(['🎯 승리 확률', '📊 최근 경기력', '🧪 모델 검증'])
with p1:
    c1, c2 = st.columns(2)
    with c1:
        opponents = predictions['상대팀'].dropna().unique().tolist()
        opp = st.selectbox('상대팀', opponents)
    with c2:
        venue = st.radio('경기장', ['홈','원정'], horizontal=True)
    sub = predictions[(predictions['상대팀']==opp) & (predictions['경기장']==venue)]
    if sub.empty:
        st.warning('이 조건에 대한 예측이 없습니다.')
    else:
        row = sub.iloc[0]
        a, b, c = st.columns(3)
        a.metric('상대 전적 · Random Forest', f"{row['상대전적_RF']:.2f}%")
        b.metric('최근 5경기 · Logistic', f"{row['최근5경기_LR']:.2f}%")
        c.metric('두 모델 차이', f"{abs(row['상대전적_RF']-row['최근5경기_LR']):.2f}%p")
        fig = go.Figure(go.Bar(
            x=['상대 전적 RF','최근 5경기 LR'],
            y=[row['상대전적_RF'],row['최근5경기_LR']],
            marker_color=['#d3434b','#5a9fd4'],
            text=[f"{row['상대전적_RF']:.1f}%", f"{row['최근5경기_LR']:.1f}%"],
            textposition='outside'
        ))
        fig.update_layout(yaxis_range=[0,105], yaxis_title='정관장 승리 확률 (%)',
                          paper_bgcolor='#101720', plot_bgcolor='#101720',
                          font_color='#f1f5f9', height=350)
        st.plotly_chart(fig, use_container_width=True)
    st.subheader('전체 상대별 예측 테이블')
    st.dataframe(predictions, use_container_width=True, hide_index=True)
    st.download_button('표 CSV 다운로드', predictions.to_csv(index=False).encode('utf-8-sig'),
                       'kbl_predictions.csv', mime='text/csv')

with p2:
    st.subheader('이번 시즌 최신 5경기 평균 비교')
    if recent is None:
        st.info('왼쪽 사이드바에서 `KBL_최근5경기_팀별평균.csv`를 업로드하면 전력 비교가 표시됩니다.')
    else:
        code = TEAM_CODES.get(opp)
        if code not in recent.index or '70' not in recent.index:
            st.warning('최근 5경기 데이터에서 정관장 또는 선택한 팀 코드를 찾지 못했습니다.')
        else:
            metrics = [('efg_rt','eFG%'),('tov_rt','TOV%'),('oreb_rt','OREB%'),
                       ('dreb_rt','DREB%'),('offrtg','OFFRTG'),('defrtg','DEFRTG')]
            metrics = [(c,n) for c,n in metrics if c in recent.columns]
            if metrics:
                compare = pd.DataFrame({
                    '지표':[n for _,n in metrics],
                    '정관장':[float(recent.loc['70',c]) for c,_ in metrics],
                    opp:[float(recent.loc[code,c]) for c,_ in metrics]
                })
                st.dataframe(compare.style.format({'정관장':'{:.2f}',opp:'{:.2f}'}),
                             hide_index=True, use_container_width=True)
                chosen = st.selectbox('그래프 지표', [n for _,n in metrics])
                selected = compare[compare['지표']==chosen].iloc[0]
                fig = go.Figure(go.Bar(x=['정관장',opp],
                        y=[selected['정관장'],selected[opp]],
                        marker_color=['#d3434b','#5a9fd4'], textposition='auto',
                        text=[f"{selected['정관장']:.2f}", f"{selected[opp]:.2f}"]))
                fig.update_layout(paper_bgcolor='#101720',plot_bgcolor='#101720',
                                  font_color='#f1f5f9',height=350)
                st.plotly_chart(fig,use_container_width=True)
                st.caption('DEFRTG 및 TOV%는 낮을수록 유리한 지표입니다. 이는 최신 5경기 설명 통계이지 인과관계가 아닙니다.')
            else:
                st.warning('비교 가능한 지표 열이 없습니다.')

with p3:
    st.subheader('과거 모델 검증 결과')
    st.caption('2026-27시즌 정관장 10경기 · 8승 2패. 검증 표본이 매우 적습니다.')
    evaluation = pd.DataFrame([
        ['상대 전적','Logistic',0.80,0.1875,0.6196],
        ['상대 전적','Random Forest',0.70,0.6250,0.5430],
        ['최근 5경기 (정관장)','Logistic',0.60,0.1250,0.7281],
        ['최근 5경기 (정관장)','Random Forest',0.70,0.4375,0.6194],
        ['최근 5경기 (전체 리그)','Logistic',0.30,0.1250,0.7643],
    ], columns=['정보 구성','알고리즘','Accuracy','ROC-AUC','Log Loss'])
    st.dataframe(evaluation, use_container_width=True, hide_index=True)
    st.warning('무조건 승리 예측의 정확도도 80%입니다. 표의 모델들은 실전 예측 성능이 검증되지 않았습니다.')
    st.write('2024-25→2025-26 전체 리그 검증: 로지스틱 정확도 60.66%, ROC-AUC 0.5989. 기간에 따라 결과가 크게 달라졌습니다.')

st.divider()
st.caption('데이터: KBL 경기별 공개 기록 기반 사용자 분석 · 모델 출력값은 2026-11-19 시점의 고정 스냅샷')
