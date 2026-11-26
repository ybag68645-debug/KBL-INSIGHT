# KBL INSIGHT — Streamlit 시연 대시보드

## 준비
Google Colab에서 만든 다음 CSV 두 파일을 `app.py`와 같은 폴더에 놓으세요.

- `KBL_정관장_승리확률.csv`: 열 `상대팀`, `경기장`, `상대전적_RF`, `최근5경기_LR`
- `KBL_최근5경기_팀별평균.csv`: 인덱스 `team_code` 와 `efg_rt`, `tov_rt`, `oreb_rt`, `dreb_rt`, `offrtg`, `defrtg` 열. `recent_avg.to_csv(...)` 기본 저장 형태.

CSV를 같은 폴더에 두지 않아도 웹사이트 사이드바에서 업로드할 수 있습니다.

## 로컬 실행
```bash
pip install -r requirements.txt
streamlit run app.py
```

## 배포
GitHub 저장소에 `app.py`, `requirements.txt`, CSV 두 파일을 업로드한 뒤 Streamlit Community Cloud에서 `app.py`를 메인 파일로 선택하세요. CSV가 공개 저장소에 공개된다는 점을 확인하세요.

## 제한
사용자 제공 예측 결과표를 표시하는 **스냅샷 앱**입니다. 저장한 `.pkl` 모델을 직접 호출하지 않습니다. 새로운 경기 데이터를 반영하려면 코랩에서 두 CSV를 갱신하세요. 모델의 실전 예측력은 검증되지 않았습니다.
