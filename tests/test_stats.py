import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu
from experiments.stats import summarize, significance, ALPHA


def frame():
    return pd.DataFrame([dict(track='circle',method=method,valid=i!=0,best_lap_time=(10+i+shift if i else None),
        centreline_time=30,runtime_s=i+1,best_value=20+i,violation=0,evaluations=12)
        for method,shift in [('genetic',0),('hill_climbing',20),('annealing',1)] for i in range(7)])


def test_raw_valid_summary_and_sample_sd():
    table = summarize(frame(),['track','method']).set_index('method')
    ga = table.loc['genetic']
    assert ga.valid_runs == 6 and ga.runs == 7 and ga.valid_rate == 6/7
    assert ga.median_lap_time == 13.5 and ga.best_lap_time == 11
    assert ga.std_lap_time == np.std(np.arange(11,17),ddof=1)
    assert ga.improvement_pct == 55


def test_two_sided_bonferroni_and_insufficient():
    table = significance(frame())
    row = table.iloc[0]
    expected = mannwhitneyu(np.arange(11,17),np.arange(31,37),alternative='two-sided')
    assert row.p_value == expected.pvalue and row.u_statistic == expected.statistic
    assert row.alpha_bonferroni == ALPHA == .05/3
    assert row.median_difference_a_minus_b == -20
    assert row.significant == (row.p_value < ALPHA)
    data = frame()
    data.loc[data.method=='genetic','valid'] = False
    unavailable = significance(data).iloc[0]
    assert unavailable.status == 'unavailable' and pd.isna(unavailable.p_value)


def test_track_filtering_and_missing_time():
    data = frame()
    other = data.copy()
    other['track'] = 'other'
    other['best_lap_time'] += 100
    combined = pd.concat([data,other],ignore_index=True)
    summary = summarize(combined,['track','method']).set_index(['track','method'])
    assert summary.loc[('circle','genetic'),'mean_lap_time']==13.5
    assert summary.loc[('other','genetic'),'mean_lap_time']==113.5
    tests = significance(combined)
    assert len(tests)==6
    assert tests.groupby('track').size().eq(3).all()
