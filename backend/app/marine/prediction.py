from datetime import date, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from app.marine.history import archived_history
from app.models.prediction import PredictionDay, PredictionEvaluation, Score

MODELS = ("persistence", "moving-average", "linear-trend")
HORIZON = 7
MIN_DAYS = 50
MIN_TEST_SAMPLES = 12
MAE_LIMIT = 2.5


def candidates(series, origin):
    recent = series.iloc[max(0, origin - 13):origin + 1]
    short = recent.iloc[-7:].dropna()
    valid = recent.notna().to_numpy()
    current = recent.iloc[-1]
    if pd.isna(current) or len(short) < 5 or valid.sum() < 10:
        return None
    x = np.arange(len(recent))
    fitted = LinearRegression().fit(x[valid].reshape(-1, 1), recent.to_numpy()[valid])
    return {
        "persistence": np.repeat(float(current), HORIZON),
        "moving-average": np.repeat(float(short.mean()), HORIZON),
        "linear-trend": fitted.predict(np.arange(len(recent), len(recent) + HORIZON).reshape(-1, 1)),
    }


def errors(series, origins):
    output = {(name, h): [] for name in MODELS for h in range(1, HORIZON + 1)}
    for index in origins:
        predictions = candidates(series, index)
        if predictions is None:
            continue
        for h in range(1, HORIZON + 1):
            actual = series.iloc[index + h]
            if pd.isna(actual):
                continue
            for name in MODELS:
                output[name, h].append(float(predictions[name][h - 1] - actual))
    return output


@lru_cache(maxsize=32)
def evaluate(points, station_code, name, today):
    frame = pd.Series(dict(points), dtype=float)
    frame.index = pd.to_datetime(frame.index)
    frame = frame.sort_index().asfreq("D")
    first, last = frame.index[0].date(), frame.index[-1].date()
    output = PredictionEvaluation(stationCode=station_code, stationName=name, dataStart=first, dataEnd=last,
                                  samples=int(frame.count()), missingDays=int(frame.isna().sum()))
    if frame.count() < MIN_DAYS:
        output.limitations = ["유효한 일별 수온이 50일 미만으로 예측을 보류합니다."]
        return output

    # 각 구간의 마지막 목표일은 다음 구간 시작보다 앞섭니다.
    cutoff = len(frame) * 3 // 4
    calibration = errors(frame, range(25, cutoff - HORIZON))
    test = errors(frame, range(cutoff, len(frame) - HORIZON))
    output.testStart, output.testEnd = frame.index[cutoff].date(), last
    if any(len(calibration["persistence", h]) < 8 for h in range(1, HORIZON + 1)):
        output.limitations = ["모델 선택에 필요한 시간순 검증 표본이 부족합니다."]
        return output

    output.selected = min(MODELS, key=lambda model: np.mean([
        np.mean(np.abs(calibration[model, h])) for h in range(1, HORIZON + 1)
    ]))
    for (model, h), values in test.items():
        if values:
            vector = np.asarray(values)
            output.scores.append(Score(model=model, horizon=h, mae=round(float(np.mean(np.abs(vector))), 4),
                                       rmse=round(float(np.sqrt(np.mean(vector ** 2))), 4), samples=len(values)))

    output.limitations = [
        "인근 조위관측소의 일평균 수온을 예측합니다. 양식장 직접 측정 또는 순간 수온과 차이가 날 수 있습니다.",
        "범위는 모델 선택 구간의 절대 오차 90백분위에 근거한 참고 범위입니다. 확률 보장 구간은 아닙니다.",
        "독립 검증 표본 12개 미만 또는 MAE 2.5°C 초과에 해당하는 예측일은 보류합니다.",
    ]
    predicted = candidates(frame, len(frame) - 1)
    if (today - last).days > 2 or predicted is None:
        output.limitations.append("최신 일평균이 오래됐거나 최근 학습 구간에 결측이 많아 예측을 보류합니다.")
        return output

    for h in range(1, HORIZON + 1):
        day = last + timedelta(days=h)
        val = test[output.selected, h]
        valid = len(val) >= MIN_TEST_SAMPLES and np.mean(np.abs(val)) <= MAE_LIMIT and day >= today
        width = float(np.quantile(np.abs(calibration[output.selected, h]), .90))
        value = float(predicted[output.selected][h - 1])
        output.days.append(PredictionDay(day=day, horizon=h, value=round(value, 2) if valid else None,
                                         lower=round(value - width, 2) if valid else None,
                                         upper=round(value + width, 2) if valid else None,
                                         halfWidth=round(width, 2) if valid else None, validationSamples=len(val)))
    return output


def forecast_for(farm, now):
    readings = archived_history(farm, now, days=91)
    if not readings:
        return None
    site = readings[0].station
    points = tuple((item.observedAt.date(), item.value) for item in readings)
    return evaluate(points, site.code, site.name, now.date())
