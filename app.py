import streamlit as st
import pandas as pd
from pathlib import Path
import requests
from datetime import datetime, timedelta, timezone

# 1. 홈페이지 기본 설정
st.set_page_config(
    page_title="KBL INSIGHT | 안양 정관장",
    page_icon="🏀",
    layout="wide"
)

BASE = Path(__file__).resolve().parent
RESULT = BASE / "KBL_results"

# 2. 홈페이지 디자인
st.markdown("""
<style>
.stApp {
    background-color: #FFFFFF;
    color: #222222;
}
[data-testid="stSidebar"] {
    background-color: #F5F5F5;
}
h1, h2, h3 {
    color: #B9102C !important;
}
[data-testid="stMetricValue"] {
    color: #B9102C;
}
[data-testid="stMetric"] {
    background-color: #F8F8F8;
    padding: 20px;
    border-radius: 12px;
    border-top: 4px solid #B9102C;
}
</style>
""", unsafe_allow_html=True)

# 3. 분석 결과 불러오기
def load_csv(name):
    df = pd.read_csv(
        RESULT / name,
        encoding="utf-8-sig"
    )
    return df

season = load_csv("시즌별_승률.csv")
opponent = load_csv("상대팀별_승률.csv")
prediction = load_csv("상대팀별_승리확률.csv")
actual = load_csv("2627시즌_실제경기_예측.csv")
importance = load_csv("변수_중요도.csv")
performance = load_csv("최종모델_성능.csv")
win_stats = load_csv("승패별_경기지표.csv")
home_away = load_csv("홈원정_승률.csv")

# KBL 최신 경기 데이터 자동 수집
@st.cache_data(ttl=300)
def load_live_schedule():

    url = "https://api.kbl.or.kr/match/list"

    headers = {
        "accept": "application/json, text/plain, */*",
        "channel": "WEB",
        "lang": "ko",
        "origin": "https://www.kbl.or.kr",
        "referer": "https://www.kbl.or.kr/",
        "teamcode": "XX",
        "x-requested-with": "XMLHttpRequest",
        "user-agent": "Mozilla/5.0"
    }

    today = datetime.now(
        timezone(timedelta(hours=9))
    ).strftime("%Y%m%d")

    params = {
        "fromDate": "20261001",
        "toDate": today,
        "seasonCategory": "R",
        "tcodeList": "all",
        "seasonGrade": "1"
    }

    try:
        res = requests.get(
            url,
            headers=headers,
            params=params,
            timeout=15
        )

        res.raise_for_status()

        data = pd.DataFrame(res.json())

        data = data[
            data["isEnded"].astype(str) == "1"
        ].copy()

        if data.empty:
            raise ValueError("완료 경기 없음")

        data["tcodeH"] = data["tcodeH"].astype(str).str.zfill(2)
        data["tcodeA"] = data["tcodeA"].astype(str).str.zfill(2)

        return data, "KBL API 연동 정상"

    except Exception:

        data = pd.read_csv(
            BASE / "KBL_2627_경기일정.csv",
            encoding="utf-8-sig",
            dtype={"tcodeH": str, "tcodeA": str}
        )

        return data, "저장된 경기 데이터 사용"


schedule, api_status = load_live_schedule()
# 19. 최신 상세 경기 기록 자동 수집
@st.cache_data(ttl=300)
def load_live_records(schedule):

    records = pd.read_csv(
        BASE / "KBL_2627_상세기록.csv",
        encoding="utf-8-sig",
        dtype={"tcode": str, "gmkey": str}
    )

    saved_keys = set(records["gmkey"].astype(str))
    current_keys = set(schedule["gmkey"].astype(str))

    new_keys = sorted(current_keys - saved_keys)

    headers = {
        "accept": "application/json, text/plain, */*",
        "channel": "WEB",
        "lang": "ko",
        "origin": "https://www.kbl.or.kr",
        "referer": "https://www.kbl.or.kr/",
        "teamcode": "XX",
        "x-requested-with": "XMLHttpRequest",
        "user-agent": "Mozilla/5.0"
    }

    new_records = []
    failed = []

    for gmkey in new_keys:

        url = f"https://api.kbl.or.kr/match/{gmkey}/team-record"

        try:

            res = requests.get(
                url,
                headers=headers,
                timeout=10
            )

            res.raise_for_status()

            game = pd.json_normalize(res.json())

            game.columns = game.columns.str.replace(
                "records.", "", regex=False
            )

            if len(game) != 2 or "tcode" not in game.columns:
                raise ValueError("상세 기록 미등록")

            game["gmkey"] = gmkey

            new_records.append(game)

        except Exception:
            failed.append(gmkey)

    if new_records:

        records = pd.concat(
            [records] + new_records,
            ignore_index=True
        )

    records["tcode"] = (
        records["tcode"].astype(str).str.zfill(2)
    )

    records = records.drop_duplicates(
        subset=["gmkey", "tcode"]
    )

    return records, len(new_records), len(failed)


live_records, added_games, failed_games = load_live_records(
    schedule
)


# 20. 최근 5경기 평균 자동 계산
features = [
    "efgRt",
    "tovRt",
    "orebRt",
    "drebRt",
    "offrtg",
    "defrtg"
]

record_data = live_records.copy()

game_info = schedule[
    ["gmkey", "gameDate"]
].copy()

record_data["gmkey"] = record_data["gmkey"].astype(str)
game_info["gmkey"] = game_info["gmkey"].astype(str)

record_data = record_data.merge(
    game_info.drop_duplicates("gmkey"),
    on="gmkey",
    how="inner"
)

record_data["gameDate"] = pd.to_datetime(
    record_data["gameDate"].astype(str),
    format="%Y%m%d",
    errors="coerce"
)

for col in features:

    record_data[col] = pd.to_numeric(
        record_data[col],
        errors="coerce"
    )

record_data = record_data.dropna(
    subset=["gameDate"] + features
)

recent_games = (
    record_data
    .sort_values(["gameDate", "gmkey"])
    .groupby("tcode")
    .tail(5)
)

recent_avg = (
    recent_games
    .groupby("tcode")[features]
    .mean()
)


# 21. XGBoost 승리 확률 자동 계산
import joblib

@st.cache_resource
def load_model():

    model = joblib.load(
        RESULT / "KBL_XGBoost.pkl"
    )

    input_cols = joblib.load(
        RESULT / "입력변수.pkl"
    )

    return model, input_cols


final_model, input_cols = load_model()

team_names = {
    "55": "서울 SK",
    "50": "창원 LG",
    "16": "원주 DB",
    "06": "수원 KT",
    "60": "부산 KCC",
    "10": "울산 현대모비스",
    "64": "대구 한국가스공사",
    "66": "고양 소노",
    "35": "서울 삼성"
}

live_predictions = []

game_counts = recent_games.groupby("tcode").size()

for code, team in team_names.items():

    if "70" not in recent_avg.index:
        continue

    if code not in recent_avg.index:
        continue

    if game_counts.get("70", 0) < 5:
        continue

    if game_counts.get(code, 0) < 5:
        continue

    for location in ["홈", "원정"]:

        diff = recent_avg.loc["70"] - recent_avg.loc[code]

        if location == "원정":
            diff = -diff

        X = pd.DataFrame(
            [diff.values],
            columns=[f"diff_{col}" for col in features]
        )

        X = X[input_cols]

        prob = float(
            final_model.predict_proba(X)[0, 1]
        )

        if location == "원정":
            prob = 1 - prob

        live_predictions.append({

            "상대팀": team,

            "경기장": location,

            "승리확률(%)": round(prob * 100, 2),

            "패배확률(%)": round((1 - prob) * 100, 2),

            "예측승패": "승리" if prob >= 0.5 else "패배"

        })

prediction_live = pd.DataFrame(live_predictions)


# 22. 정관장 다음 경기 일정 조회
@st.cache_data(ttl=300)
def load_next_games():

    now = datetime.now(
        timezone(timedelta(hours=9))
    )

    url = "https://api.kbl.or.kr/match/list"

    headers = {
        "accept": "application/json, text/plain, */*",
        "channel": "WEB",
        "lang": "ko",
        "origin": "https://www.kbl.or.kr",
        "referer": "https://www.kbl.or.kr/",
        "teamcode": "XX",
        "x-requested-with": "XMLHttpRequest",
        "user-agent": "Mozilla/5.0"
    }

    params = {
        "fromDate": now.strftime("%Y%m%d"),
        "toDate": (
            now + timedelta(days=30)
        ).strftime("%Y%m%d"),
        "seasonCategory": "R",
        "tcodeList": "all",
        "seasonGrade": "1"
    }

    try:

        res = requests.get(
            url,
            headers=headers,
            params=params,
            timeout=15
        )

        res.raise_for_status()

        games = pd.DataFrame(res.json())

        games["tcodeH"] = (
            games["tcodeH"].astype(str).str.zfill(2)
        )

        games["tcodeA"] = (
            games["tcodeA"].astype(str).str.zfill(2)
        )

        games = games[
            (
                (games["tcodeH"] == "70") |
                (games["tcodeA"] == "70")
            ) &
            (games["isEnded"].astype(str) == "0")
        ]

        return games.sort_values("gameDate")

    except Exception:

        return pd.DataFrame()


next_games = load_next_games()


# 23. 실제 경기 예측 자동 검증
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    roc_auc_score
)

validation_data = record_data.copy()

validation_data = validation_data.sort_values(
    ["gameDate", "gmkey"]
)

for col in features:

    validation_data[f"last5_{col}"] = (
        validation_data.groupby("tcode")[col]
        .transform(
            lambda x: x.shift(1).rolling(5).mean()
        )
    )

validation_results = []

anyang_schedule = schedule[
    (schedule["tcodeH"] == "70") |
    (schedule["tcodeA"] == "70")
].copy()

for _, game in anyang_schedule.iterrows():

    gmkey = str(game["gmkey"])

    match = validation_data[
        validation_data["gmkey"] == gmkey
    ]

    if len(match) != 2:
        continue

    home = match[
        match["tcode"] == game["tcodeH"]
    ]

    away = match[
        match["tcode"] == game["tcodeA"]
    ]

    if home.empty or away.empty:
        continue

    values = {}

    for col in features:

        values[f"diff_{col}"] = (
            home.iloc[0][f"last5_{col}"] -
            away.iloc[0][f"last5_{col}"]
        )

    X = pd.DataFrame([values])[input_cols]

    if X.isna().any().any():
        continue

    prob = float(
        final_model.predict_proba(X)[0, 1]
    )

    is_home = game["tcodeH"] == "70"

    if is_home:

        actual_win = int(
            game["scoreH"] > game["scoreA"]
        )

        opponent_code = game["tcodeA"]

    else:

        prob = 1 - prob

        actual_win = int(
            game["scoreA"] > game["scoreH"]
        )

        opponent_code = game["tcodeH"]

    pred_win = int(prob >= 0.5)

    validation_results.append({

        "경기날짜": game["gameDate"],

        "상대팀": team_names.get(
            opponent_code, opponent_code
        ),

        "경기장": "홈" if is_home else "원정",

        "정관장_승리확률": round(prob * 100, 2),

        "실제승패": "승리" if actual_win else "패배",

        "예측승패": "승리" if pred_win else "패배",

        "예측결과": (
            "적중" if actual_win == pred_win
            else "실패"
        ),

        "actual_win": actual_win,
        "pred_win": pred_win,
        "probability": prob

    })

actual_live = pd.DataFrame(validation_results)

live_accuracy = None
live_f1 = None
live_auc = None

if not actual_live.empty:

    live_accuracy = accuracy_score(
        actual_live["actual_win"],
        actual_live["pred_win"]
    )

    live_f1 = f1_score(
        actual_live["actual_win"],
        actual_live["pred_win"],
        zero_division=0
    )

    if actual_live["actual_win"].nunique() == 2:

        live_auc = roc_auc_score(
            actual_live["actual_win"],
            actual_live["probability"]
        )


# 24. 데이터 수집 및 모델 운영 상태
with st.sidebar.expander(
    "데이터 시스템 운영 현황",
    expanded=False
):

    st.markdown("**데이터 수집 상태**")

    if api_status == "KBL API 연동 정상":
        st.success("KBL API 연결 정상")
    else:
        st.warning("저장된 데이터 사용 중")

    st.caption(
        f"전체 수집 경기: {540 + len(schedule)}경기"
    )

    st.caption(
        f"현 시즌 상세 기록: "
        f"{live_records['gmkey'].nunique()}경기"
    )

    st.caption(f"추가 수집: {added_games}경기")
    st.caption(f"수집 실패: {failed_games}경기")

    st.divider()

    st.markdown("**자동 분석 상태**")

    st.caption(
        f"최근 5경기 분석: {len(recent_avg)}개 구단"
    )

    st.caption(
        f"승패 예측: {len(prediction_live)}개 대진"
    )

    st.caption(
        f"향후 30일 경기: {len(next_games)}경기"
    )

    st.divider()

    st.markdown("**현 시즌 모델 검증**")

    st.caption(
        f"검증 경기: {len(actual_live)}경기"
    )

    if live_accuracy is not None:
        st.caption(f"정확도: {live_accuracy:.2%}")

    if live_f1 is not None:
        st.caption(f"F1-score: {live_f1:.4f}")

    if live_auc is not None:
        st.caption(f"ROC-AUC: {live_auc:.4f}")

    if failed_games > 0:
        st.warning("일부 최신 경기 기록 수집 실패")

    st.caption("자동 갱신 주기: 5분")
    


# 4. 불필요한 인덱스 제거
def clean(df):
    return df.loc[
        :, ~df.columns.str.startswith("Unnamed")
    ]

prediction = clean(prediction)
actual = clean(actual)
importance = clean(importance)
performance = clean(performance)

# 5. 사이드바
with st.sidebar:

    if (BASE / "emblem.png").exists():
        st.image(str(BASE / "emblem.png"), width=180)

    st.title("KBL INSIGHT")
    st.caption("안양 정관장 레드부스터스")

    menu = st.radio(
        "메뉴",
        [
            "홈",
            "경기 일정 및 결과",
            "구단 순위",
            "선수단",
            "코칭스태프",
            "팀 경기력 분석",
            "상대팀 전적",
            "승패 예측",
            "실제 경기 예측 검증",
            "모델 성능 분석",
            "구단 소식"
        ]
    )

    st.divider()

    if (BASE / "mascot.png").exists():
        st.image(str(BASE / "mascot.png"), width=150)

    st.caption("통계데이터사이언스 캡스톤디자인")

    if api_status == "KBL API 연동 정상":
        st.success("KBL API 연결 정상")
    else:
        st.warning("저장된 경기 데이터 사용")

    st.caption("데이터 캐시 주기: 5분")
# 6. 상단 제목
st.html("""
<div style="background:linear-gradient(120deg,#90001F,#D70029,#181818);
padding:45px 35px;border-radius:18px;margin-bottom:25px;">

<p style="color:white;letter-spacing:4px;">
2026-2027 KBL SEASON
</p>

<h1 style="color:white !important;font-size:38px;">
안양 정관장 레드부스터스
</h1>

<p style="color:white;font-size:20px;">
ANYANG JUNG KWAN JANG RED BOOSTERS
</p>

<p style="color:#EEEEEE;">
BASKETBALL DATA & ANALYTICS
</p>

</div>
""")

st.divider()


# 7. 정관장 경기 추출
anyang = schedule[
    (schedule["tcodeH"] == "70") |
    (schedule["tcodeA"] == "70")
].copy()

anyang["승리"] = (
    ((anyang["tcodeH"] == "70") &
     (anyang["scoreH"] > anyang["scoreA"])) |
    ((anyang["tcodeA"] == "70") &
     (anyang["scoreA"] > anyang["scoreH"]))
)

# 8. 홈 화면
if menu == "홈":

    st.header("정관장 데이터 분석 센터")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("전체 수집 경기", 540 + len(schedule))
    c2.metric("모델 학습 경기", "487경기")
    c3.metric("과거 정관장 분석 경기", "108경기")
    c4.metric("최종 모델", "XGBoost")

    st.divider()

    st.subheader("NEXT MATCH | 다음 경기")

    if not next_games.empty:

        game = next_games.iloc[0]

        is_home = game["tcodeH"] == "70"

        location = "홈" if is_home else "원정"

        opponent_code = (
            game["tcodeA"] if is_home
            else game["tcodeH"]
        )

        opponent_name = team_names.get(
            opponent_code, "상대팀"
        )

        match_date = pd.to_datetime(
            str(game["gameDate"]),
            format="%Y%m%d"
        ).strftime("%Y년 %m월 %d일")

        st.markdown(
            f"### 안양 정관장 VS {opponent_name}"
        )

        c1, c2, c3 = st.columns(3)

        c1.metric("경기 날짜", match_date)
        c2.metric("홈·원정", location)
        c3.metric("경기장", game["stadiumname"])

        if not prediction_live.empty:

            pred = prediction_live[
                (prediction_live["상대팀"] == opponent_name) &
                (prediction_live["경기장"] == location)
            ]

            if not pred.empty:

                win = float(
                    pred.iloc[0]["승리확률(%)"]
                )

                lose = 100 - win

                c1, c2 = st.columns(2)

                c1.metric(
                    "정관장 예상 승리 확률",
                    f"{win:.2f}%"
                )

                c2.metric(
                    "정관장 예상 패배 확률",
                    f"{lose:.2f}%"
                )

                st.progress(win / 100)

                st.caption(
                    "최근 5경기 기반 XGBoost 예측"
                )

    else:
        st.info("조회 가능한 다음 경기 일정이 없습니다.")

    st.divider()

    st.subheader("2026-27 시즌 정관장 현황")

    games = len(anyang)
    wins = int(anyang["승리"].sum())
    losses = games - wins
    rate = wins / games * 100 if games else 0

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("경기 수", games)
    c2.metric("승리", wins)
    c3.metric("패배", losses)
    c4.metric("승률", f"{rate:.2f}%")

    st.divider()

    c1, c2 = st.columns([3, 1])

    with c1:

        st.subheader("시즌별 승률")

        st.bar_chart(
            season.set_index("season")["mean"],
            color="#B9102C"
        )

    with c2:

        if (BASE / "mascot.png").exists():
            st.image(str(BASE / "mascot.png"))

    st.info(
        "KBL 경기 데이터와 XGBoost를 활용한 "
        "정관장 경기력 분석 및 승패 예측 시스템"
    )


# 9. 경기 일정 및 결과
elif menu == "경기 일정 및 결과":

    st.header("2026-27 시즌 경기 결과")

    target = st.radio(
        "조회 범위",
        ["정관장 경기", "전체 리그"],
        horizontal=True
    )

    data = anyang if target == "정관장 경기" else schedule

    data = data[
        [
            "gameDate", "tnameH", "scoreH",
            "scoreA", "tnameA", "stadiumname"
        ]
    ].copy()

    data.columns = [
        "경기날짜", "홈팀", "홈팀 점수",
        "원정팀 점수", "원정팀", "경기장"
    ]

    st.dataframe(
        data.sort_values("경기날짜", ascending=False),
        use_container_width=True,
        hide_index=True
    )

# 10. 구단 순위
elif menu == "구단 순위":

    st.header("2026-27 시즌 구단 순위")

    home = schedule[
        ["tnameH", "scoreH", "scoreA"]
    ].copy()

    home["승리"] = home["scoreH"] > home["scoreA"]
    home = home.rename(columns={"tnameH": "구단"})

    away = schedule[
        ["tnameA", "scoreH", "scoreA"]
    ].copy()

    away["승리"] = away["scoreA"] > away["scoreH"]
    away = away.rename(columns={"tnameA": "구단"})

    teams = pd.concat([home, away])

    ranking = teams.groupby("구단")["승리"].agg(
        경기수="count",
        승리="sum"
    ).reset_index()

    ranking["패배"] = ranking["경기수"] - ranking["승리"]

    ranking["승률(%)"] = (
        ranking["승리"] / ranking["경기수"] * 100
    ).round(2)

    ranking = ranking.sort_values(
        "승률(%)", ascending=False
    ).reset_index(drop=True)

    ranking.insert(0, "순위", range(1, len(ranking) + 1))

    st.dataframe(
        ranking,
        use_container_width=True,
        hide_index=True
    )

    st.bar_chart(
        ranking.set_index("구단")["승률(%)"],
        color="#B9102C"
    )

    st.caption("저장된 경기 결과 기반 승률순이며 공식 동률 처리 기준은 미반영")

# 11. 팀 경기력 분석
elif menu == "팀 경기력 분석":

    st.header("정관장 경기력 분석")

    st.subheader("시즌별 승률")
    st.bar_chart(
        season.set_index("season")["mean"],
        color="#B9102C"
    )

    st.subheader("홈·원정 경기 성적")
    st.dataframe(
        home_away,
        use_container_width=True,
        hide_index=True
    )

    st.subheader("승리 경기와 패배 경기 지표 비교")
    st.dataframe(
        win_stats,
        use_container_width=True,
        hide_index=True
    )
# 선수단 소개
elif menu == "선수단":

    st.header("2026-27 시즌 선수단")
    st.caption("ANYANG RED BOOSTERS PLAYERS")

    players = {
        "가드": [
            "김진영", "김세창", "한재혁",
            "박정웅", "변준형", "박지훈",
            "아반도", "문유현"
        ],
        "포워드": [
            "표승빈", "허일영", "주현우",
            "이대헌", "김준형", "한승희"
        ],
        "센터": [
            "박찬호", "김종규", "존 무니"
        ]
    }

    for position, names in players.items():

        st.subheader(position)

        cols = st.columns(4)

        for i, name in enumerate(names):

            with cols[i % 4]:

                with st.container(border=True):

                    photo = BASE / "players" / f"{name}.png"

                    if photo.exists():
                        st.image(
                            str(photo),
                            use_container_width=True
                        )
                    else:
                        st.caption("프로필 사진 준비 중")

                    st.subheader(name)
                    st.caption(position)

    st.link_button(
        "공식 선수단 정보 확인",
        "https://kgc.kbl.or.kr/"
    )


# 코칭스태프 소개
elif menu == "코칭스태프":

    st.header("코칭스태프")
    st.caption("RED BOOSTERS COACHING STAFF")

    coaches = [
        ("유도훈", "감독"),
        ("최승태", "수석코치"),
        ("양희종", "코치"),
        ("변영재", "스카우팅 코치")
    ]

    cols = st.columns(4)

    for i, (name, role) in enumerate(coaches):

        with cols[i]:

            with st.container(border=True):

                photo = BASE / "players" / f"{name}.png"

                if photo.exists():
                    st.image(
                        str(photo),
                        use_container_width=True
                    )
                else:
                    st.caption("프로필 사진 준비 중")

                st.subheader(name)
                st.caption(role)


# 12. 상대팀 전적
elif menu == "상대팀 전적":

    st.header("상대팀별 역대 승률")

    st.bar_chart(
        opponent.set_index("opponent")["win_rate"],
        color="#B9102C"
    )

    st.dataframe(
        opponent,
        use_container_width=True,
        hide_index=True
    )

# 13. 승패 예측
elif menu == "승패 예측":

    st.header("XGBoost 기반 승패 예측")

    st.caption("각 구단의 최근 5경기 경기력 반영")

    if prediction_live.empty:

        st.warning("예측에 필요한 경기 기록이 부족합니다.")

    else:

        team = st.selectbox(
            "상대팀 선택",
            prediction_live["상대팀"].unique()
        )

        location = st.radio(
            "경기 장소",
            ["홈", "원정"],
            horizontal=True
        )

        selected = prediction_live[
            (prediction_live["상대팀"] == team) &
            (prediction_live["경기장"] == location)
        ].iloc[0]

        win = float(selected["승리확률(%)"])
        lose = float(selected["패배확률(%)"])

        c1, c2, c3 = st.columns(3)

        c1.metric("정관장 승리 확률", f"{win:.2f}%")
        c2.metric("정관장 패배 확률", f"{lose:.2f}%")
        c3.metric("예측 결과", selected["예측승패"])

        st.progress(win / 100)

        st.divider()

        st.subheader("상대 구단별 홈·원정 승리 확률")

        chart = prediction_live.pivot(
            index="상대팀",
            columns="경기장",
            values="승리확률(%)"
        )

        st.bar_chart(
            chart,
            color=["#B9102C", "#333333"]
        )

        st.subheader("전체 18개 대진 예측 결과")

        st.dataframe(
            prediction_live,
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "최근 반영 경기 날짜: "
            + record_data["gameDate"].max().strftime(
                "%Y-%m-%d"
            )
        )

        if failed_games > 0:
            st.warning("일부 최신 경기 기록이 반영되지 않았습니다.")

        st.info(
            "새로운 경기 기록이 수집되면 "
            "승리 확률도 자동으로 재계산됩니다."
        )

        st.caption(
            "예측 확률은 실제 경기 결과를 보장하지 않습니다."
        )


# 14. 실제 경기 예측 검증
elif menu == "실제 경기 예측 검증":

    st.header("2026-27 시즌 실제 경기 예측 검증")

    st.caption(
        "경기 이전 최근 5경기 기록을 활용한 자동 검증"
    )

    if actual_live.empty:

        st.warning("검증 가능한 경기 기록이 부족합니다.")

    else:

        total = len(actual_live)

        correct = (
            actual_live["예측결과"] == "적중"
        ).sum()

        c1, c2, c3 = st.columns(3)

        c1.metric("검증 경기", f"{total}경기")
        c2.metric("예측 적중", f"{correct}경기")
        c3.metric("예측 실패", f"{total-correct}경기")

        st.divider()

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Accuracy",
            f"{live_accuracy:.2%}"
        )

        c2.metric(
            "F1-score",
            f"{live_f1:.4f}"
        )

        c3.metric(
            "ROC-AUC",
            f"{live_auc:.4f}"
            if live_auc is not None else "산출 불가"
        )

        st.subheader("예측 적중 및 실패")

        result_chart = (
            actual_live["예측결과"].value_counts()
        )

        st.bar_chart(
            result_chart,
            color="#B9102C"
        )

        st.subheader("경기별 예측 검증 결과")

        display_data = actual_live.drop(
            columns=[
                "actual_win",
                "pred_win",
                "probability"
            ]
        )

        st.dataframe(
            display_data.sort_values(
                "경기날짜",
                ascending=False
            ),
            use_container_width=True,
            hide_index=True
        )

        st.info(
            "경기 이전 기록만 사용하여 "
            "과거 경기의 예측을 재현한 결과입니다."
        )

        st.caption(
            "새로운 경기 기록이 수집되면 "
            "검증 결과와 평가지표도 자동으로 갱신됩니다."
        )

# 15. 모델 성능 분석
elif menu == "모델 성능 분석":

    st.header("머신러닝 모델 성능 분석")

    c1, c2, c3 = st.columns(3)

    c1.metric("교차검증 평균 정확도", "57.50%")
    c2.metric("평균 F1-score", "0.6504")
    c3.metric("평균 ROC-AUC", "0.5917")

    st.subheader("모델별 성능 비교")

    st.dataframe(
        performance.round(4),
        use_container_width=True,
        hide_index=True
    )

    st.subheader("XGBoost 변수 중요도")

    st.bar_chart(
        importance.set_index("변수")["중요도"],
        color="#B9102C"
    )

    st.caption("기존 학습 모델의 변수 중요도 분석 결과")

    st.warning(
        "모델의 예측 성능에는 한계가 있으며 "
        "실제 경기 결과를 보장하지 않습니다."
    )

# 16. 구단 소식
elif menu == "구단 소식":

    st.header("정관장 구단 소식")

    st.link_button(
        "KBL 공식 홈페이지",
        "https://www.kbl.or.kr/"
    )

    st.link_button(
        "안양 정관장 최신 뉴스",
        "https://search.naver.com/search.naver?where=news&query=안양+정관장+농구"
    )

# 17. 하단 정보
st.divider()

st.caption(
    "KBL INSIGHT | 통계데이터사이언스 캡스톤디자인 "
    "| 비공식 데이터 분석 프로젝트"
)
# 18. 5분마다 홈페이지 자동 갱신
@st.fragment(run_every="5m")
def auto_refresh():

    now = datetime.now(timezone(timedelta(hours=9)))

    if "last_refresh" not in st.session_state:
        st.session_state["last_refresh"] = now

    elapsed = (
        now - st.session_state["last_refresh"]
    ).total_seconds()

    if elapsed >= 300:
        st.session_state["last_refresh"] = now
        load_live_schedule.clear()
        st.rerun()

    st.caption(
        "최근 자동 갱신 기준: "
        + st.session_state["last_refresh"].strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    )

auto_refresh()




