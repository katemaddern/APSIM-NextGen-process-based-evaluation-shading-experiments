#!/usr/bin/env python3
"""
TEST FIGURE: what happens during the shading window itself, for one cultivar
(cfg.EXAMPLE_CULTIVAR). One panel per site; same layout and statistics as Figure 5 by site.

Variables (all over the 14-day shading window, START_SHADING_DOY to END_SHADING_DOY inclusive):
  MEAN_RADIATION_INCOMING_SHADING_PERIOD     mean daily incoming radiation      (raw WEATHER_RADN)
  MEAN_RADIATION_INTERCEPTED_SHADING_PERIOD  mean daily intercepted radiation   (raw WHEAT_LEAF_RADIATIONINTERCEPTED)
  MEAN_RUE_SHADING_PERIOD                    mean daily radiation use efficiency (raw WHEAT_LEAF_PHOTOSYNTHESIS_RUEACT)
  CROP_GROWTH_IN_SHADING_PERIOD              BIOMASS_KGHA_END_SHADING - BIOMASS_KGHA_START_SHADING
                                             (raw WHEATABOVEGROUNDWTKGHA on the last minus the first day)
  COVERGREEN_START_SHADING                   green cover on the first day of the window,
                                             START_SHADING_DOY = SHIFT_DOY - 7 (raw WHEAT_LEAF_COVERGREEN)
  COVERGREEN_END_SHADING                     green cover on the last day of the window,
                                             END_SHADING_DOY = SHIFT_DOY + 6 (raw WHEAT_LEAF_COVERGREEN)
Means use only days the crop is alive (WHEAT_PHENOLOGY_CURRENTPHASENAME not empty), as in the
processing script; the biomass and green cover values are taken on the window's first and/or
last day.

Shaded runs: values from the processed results file.
Control runs have no shading window, so the same quantities are calculated from the raw daily
CONTROL run of the same site and year, over each shaded run's window. Each shaded value is then
expressed as % of that control value.

x  = thermal time (°Cd) from anthesis to the middle of the shading window
y  = % of the same-site, same-year unshaded control over the same days
Markers = mean across years per pf.DD_BIN_WIDTH °Cd bin (filled if significant, Holm-adjusted),
bars = 95% CI (t, n - 1 df, n = years). One figure per test (pf.TESTS).

Variable names and colours are set in this script (not in paper_1_functions.py).

Run from the command line:
    python fig_test_shading_period_rue_radiation_growth_by_site.py
"""
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import numpy as np                        # noqa: E402
import pandas as pd                       # noqa: E402
import pyarrow.parquet as pq              # noqa: E402

SCRIPTS_BASE = Path(__file__).resolve().parents[1]
if str(SCRIPTS_BASE) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_BASE))
from config_loader import cfg             # noqa: E402
import paper_1_functions as pf            # noqa: E402

# ══════════════════════════ SETTINGS ══════════════════════════
# APSIM results: the full file if it exists, otherwise the limited file for upload
DATA_PATH_FULL = Path(cfg.ALL_DATA_SHADED_DF)
DATA_PATH_LIMITED = Path(cfg.LIMITED_SHADED_DF)
if DATA_PATH_FULL.is_file():
    DATA_PATH = DATA_PATH_FULL
    print(f'APSIM data: full file {DATA_PATH}')
elif DATA_PATH_LIMITED.is_file():
    DATA_PATH = DATA_PATH_LIMITED
    print(f'APSIM data: full file not found, using the limited file {DATA_PATH}')
else:
    raise FileNotFoundError(f'No APSIM data file found:\n  {DATA_PATH_FULL}\n  {DATA_PATH_LIMITED}')

# Raw daily files (one parquet per simulation); only the CONTROL runs of CULTIVAR are read
RAW_DAILY_DIR = Path(cfg.SHADING_RAW_DATA_PARQUET_DIR)
CULTIVAR = cfg.EXAMPLE_CULTIVAR

# Copy of the daily control values, so the figure can be remade without the raw files.
# Raw files found  -> read from them and this file (over)written.
# Raw files absent -> read from this file.
CONTROL_DAILY_FILE = (Path(cfg.ANALYSIS_DATA_FILES_IN_SCRIPTS_DIR)
                      / f'control_daily_shading_period_variables_{CULTIVAR}.parquet')
SAVE_CONTROL_DAILY = True      # False = never overwrite CONTROL_DAILY_FILE

FILE_BASE = f'supp_figure_1_shading_period_rue_radiation_growth_{CULTIVAR}'

# Variables: name -> settings (drawn in this order: first = bottom, last = on top)
#   raw:  daily column in the raw files (after upper-casing and '.' -> '_')
#   how:  'mean' = mean over the window days the crop is alive
#         'change' = value on the last day minus value on the first day
#         'start' = value on the first day of the window (START_SHADING_DOY = SHIFT_DOY - 7)
#         'end' = value on the last day of the window (END_SHADING_DOY = SHIFT_DOY + 6)
#   shaded: column(s) in the processed file for the shaded runs
VARIABLES = {
    'MEAN_RADIATION_INCOMING_SHADING_PERIOD': {
        'label': 'Mean shaded period incoming radiation', 'short': 'Rinc', 'color': '#E69F00', 'marker': 'o',
        'raw': 'WEATHER_RADN', 'how': 'mean',
        'shaded': ['MEAN_RADIATION_INCOMING_SHADING_PERIOD']},
    'MEAN_RADIATION_INTERCEPTED_SHADING_PERIOD': {
        'label': 'Mean shading period intercepted radiation', 'short': 'Rint', 'color': '#D55E00', 'marker': 's',
        'raw': 'WHEAT_LEAF_RADIATIONINTERCEPTED', 'how': 'mean',
        'shaded': ['MEAN_RADIATION_INTERCEPTED_SHADING_PERIOD']},
    'MEAN_RUE_SHADING_PERIOD': {
        'label': 'Mean shading period Radiation Use Efficiency', 'short': 'RUE', 'color': '#0072B2', 'marker': '^',
        'raw': 'WHEAT_LEAF_PHOTOSYNTHESIS_RUEACT', 'how': 'mean',
        'shaded': ['MEAN_RUE_SHADING_PERIOD']},
    'CROP_GROWTH_IN_SHADING_PERIOD': {
        'label': 'Aboveground biomass gain over shaded period', 'short': 'Growth', 'color': '#009E73', 'marker': 'D',
        'raw': 'WHEATABOVEGROUNDWTKGHA', 'how': 'change',
        'shaded': ['BIOMASS_KGHA_END_SHADING', 'BIOMASS_KGHA_START_SHADING']},
    'COVERGREEN_START_SHADING': {
        'label': 'CoverGreen (end of first shaded day)', 'short': 'CoverS', 'color': '#CC79A7', 'marker': 'v',
        'raw': 'WHEAT_LEAF_COVERGREEN', 'how': 'start',
        'shaded': ['COVERGREEN_START_SHADING']},
    'COVERGREEN_END_SHADING': {
        'label': 'CoverGreen (end of last shaded day)', 'short': 'CoverE', 'color': '#882255', 'marker': 'P',
        'raw': 'WHEAT_LEAF_COVERGREEN', 'how': 'end',
        'shaded': ['COVERGREEN_END_SHADING']},
}
PLOT_VARS = list(VARIABLES)
PHASE_COL = 'WHEAT_PHENOLOGY_CURRENTPHASENAME'   # crop alive = this is not empty

# Control values at or below this make the percentage meaningless (e.g. no growth after
# maturity, no green cover); those shaded runs are left out for that variable only.
# Variables not listed use 0 (control value must be above zero).
MIN_CONTROL_VALUE = {'CROP_GROWTH_IN_SHADING_PERIOD': 1.0}   # kg ha-1 over the window
WINDOW_DAYS = 14

N_COLS = 2
FIG_HEIGHT_MM = pf.MAX_FIG_HEIGHT_MM
Y_LIM = (0, 130)          # e.g. (0, 130); None = automatic, the same on every panel
X_LIM = None          # e.g. (-800, 600); None = each site's own data range
X_MAJOR, X_MINOR = pf.DD_MAJOR, pf.DD_MINOR
SHOW_RAW = True
SHOW_CI = True

# The figure functions in pf look variables up in pf.VARIABLE_STYLES: add these variables
# for this run only (paper_1_functions.py itself is not changed)
for _var, _s in VARIABLES.items():
    pf.VARIABLE_STYLES.setdefault(_var, {k: _s[k] for k in ('label', 'short', 'color', 'marker')}
                                  | {'units': _s['label']})


# ══════════════════════════ RAW CONTROL DATA ══════════════════════════
# Raw APSIM output: SIM_FILE = site_year_variable_shift_percentchange_doy_cultivar
SIM_PATTERN = re.compile(r'^([^_]+)_(\d{4})_([^_]+)_([^_]+)_([^_]+)_([^_]+)_([^_]+)$')
SIM_COLS = ['SITE', 'YEAR', 'VARIABLE', 'SHIFT', 'PERCENTCHANGE', 'SHIFT_DOY', 'CULTIVAR']
RAW_VALUE_COLS = list(dict.fromkeys(v['raw'] for v in VARIABLES.values()))


def format_raw(df):
    """Column names, experimental variables from SIM_FILE, and DOY_CONT, as in the processing script."""
    df.columns = [col.upper() for col in df.columns]
    df.columns = df.columns.str.replace('.', '_', regex=False)
    df = df.rename(columns={'CLOCK_TODAY': 'DATE'})
    extracted = df['SIM_FILE'].astype(str).str.extract(SIM_PATTERN)
    extracted.columns = SIM_COLS
    bad = extracted.isna().all(axis=1)
    if bad.any():
        raise ValueError(f'{bad.sum()} row(s) have an invalid SIM_FILE name, e.g. '
                         f'{df.loc[bad, "SIM_FILE"].iloc[0]}')
    df[SIM_COLS] = extracted
    for c in ['YEAR', 'SHIFT_DOY', 'PERCENTCHANGE']:
        df[c] = pd.to_numeric(df[c], errors='coerce')
    df['DATE'] = pd.to_datetime(df['DATE'], errors='coerce')
    year_date = df['DATE'].dt.year
    doy = df['DATE'].dt.dayofyear
    # DOY continues into the next year (+365, +1 if the experiment's first year is a leap year)
    df['DOY_CONT'] = np.where(year_date > df['YEAR'],
                              doy + 365 + pd.to_datetime(df['YEAR'].astype(int).astype(str)).dt.is_leap_year,
                              doy)
    return df


def load_control_daily_raw():
    """Daily SITE, YEAR, DOY_CONT, GROWING and the raw variables from the CONTROL runs of CULTIVAR."""
    files = sorted(RAW_DAILY_DIR.glob(f'*_control_*_{CULTIVAR}.parquet'))
    wanted = {'SIM_FILE', 'CLOCK_TODAY', 'DATE', PHASE_COL, *RAW_VALUE_COLS}
    frames = []
    for f in files:
        names = pq.read_schema(f).names           # read only the columns needed (any case, '.' or '_')
        cols = [n for n in names if n.upper().replace('.', '_') in wanted]
        df = pq.read_table(f, columns=cols).to_pandas()
        if 'SIM_FILE' not in [c.upper() for c in df.columns]:
            df['SIM_FILE'] = f.stem
        df = format_raw(df)
        missing = [c for c in RAW_VALUE_COLS + [PHASE_COL] if c not in df.columns]
        if missing:
            raise KeyError(f'{f.name}: columns not found {missing}')
        df = df[(df['VARIABLE'] == pf.CONTROL_LABEL) & (df['CULTIVAR'] == CULTIVAR)]
        phase = df[PHASE_COL]
        df['GROWING'] = phase.notna() & (phase.astype(str).str.strip() != '')
        frames.append(df[['SITE', 'YEAR', 'DOY_CONT', 'GROWING'] + RAW_VALUE_COLS])
    daily = pd.concat(frames, ignore_index=True).dropna(subset=['SITE', 'YEAR', 'DOY_CONT'])
    daily['YEAR'] = daily['YEAR'].astype(int)
    dup = daily.duplicated(['SITE', 'YEAR', 'DOY_CONT'])
    if dup.any():
        raise ValueError(f'{dup.sum()} duplicated control days (more than one control run per site-year?)')
    print(f'Control daily data: {len(files)} raw control files, '
          f'{daily.groupby(["SITE", "YEAR"]).ngroups} site-years, {len(daily)} days')
    return daily


def get_control_daily():
    """From the raw files if present (and saved to CONTROL_DAILY_FILE), otherwise from CONTROL_DAILY_FILE."""
    if RAW_DAILY_DIR.is_dir() and any(RAW_DAILY_DIR.glob(f'*_control_*_{CULTIVAR}.parquet')):
        print(f'Control daily data: reading raw files in {RAW_DAILY_DIR}')
        daily = load_control_daily_raw()
        if SAVE_CONTROL_DAILY:
            CONTROL_DAILY_FILE.parent.mkdir(parents=True, exist_ok=True)
            daily.to_parquet(CONTROL_DAILY_FILE, index=False)
            print(f'Control daily data: saved to {CONTROL_DAILY_FILE}')
        return daily
    if CONTROL_DAILY_FILE.is_file():
        print(f'Control daily data: raw files not found, using the saved file {CONTROL_DAILY_FILE}')
        return pd.read_parquet(CONTROL_DAILY_FILE)
    raise FileNotFoundError(f'No control daily data: no raw files *_control_*_{CULTIVAR}.parquet in '
                            f'{RAW_DAILY_DIR}, and no saved file {CONTROL_DAILY_FILE}')


def value_on_day(doy, x, days):
    """x on each of `days` (DOY_CONT); NaN where that day is not in the control run."""
    i = np.minimum(np.searchsorted(doy, days), len(doy) - 1)
    return np.where(doy[i] == days, x[i], np.nan)


def control_window_values(shaded, daily):
    """For every shaded run: each variable over its window (START_SHADING_DOY to END_SHADING_DOY
    inclusive, or on its first or last day) in the control run of the same site and year."""
    n = len(shaded)
    out = {v: np.full(n, np.nan) for v in VARIABLES}
    n_days = np.zeros(n, dtype=int)
    start = shaded['START_SHADING_DOY'].to_numpy(dtype=float)
    end = shaded['END_SHADING_DOY'].to_numpy(dtype=float)
    groups = {k: g.sort_values('DOY_CONT') for k, g in daily.groupby(['SITE', 'YEAR'])}
    keys = pd.DataFrame({'SITE': shaded['SITE'].to_numpy(), 'YEAR': shaded['YEAR'].astype(int).to_numpy()})
    for k, idx in keys.groupby(['SITE', 'YEAR']).indices.items():
        g = groups.get(k)
        if g is None:
            continue
        doy = g['DOY_CONT'].to_numpy(dtype=float)
        growing = g['GROWING'].to_numpy(dtype=bool)
        lo = np.searchsorted(doy, start[idx], side='left')     # first day in the window
        hi = np.searchsorted(doy, end[idx], side='right')      # one past the last day
        n_days[idx] = hi - lo
        for var, s in VARIABLES.items():
            x = g[s['raw']].to_numpy(dtype=float)
            if s['how'] == 'mean':                             # mean over days the crop is alive
                ok = growing & np.isfinite(x)
                csum = np.concatenate([[0.0], np.cumsum(np.where(ok, x, 0.0))])
                cnt = np.concatenate([[0], np.cumsum(ok)])
                k_days = cnt[hi] - cnt[lo]
                out[var][idx] = np.where(k_days > 0, (csum[hi] - csum[lo]) / np.maximum(k_days, 1), np.nan)
            elif s['how'] == 'change':                         # last day minus first day of the window
                out[var][idx] = value_on_day(doy, x, end[idx]) - value_on_day(doy, x, start[idx])
            elif s['how'] == 'start':                          # first day of the window (SHIFT_DOY - 7)
                out[var][idx] = value_on_day(doy, x, start[idx])
            elif s['how'] == 'end':                            # last day of the window (SHIFT_DOY + 6)
                out[var][idx] = value_on_day(doy, x, end[idx])
            else:
                raise ValueError(f"{var}: unknown 'how' = {s['how']!r}")
    short = int(((n_days > 0) & (n_days != WINDOW_DAYS)).sum())
    if short:
        print(f'WARNING: {short} shading windows have a number of control days other than {WINDOW_DAYS}')
    return pd.DataFrame(out, index=shaded.index)


# ══════════════════════════ DATA ══════════════════════════
def prepare():
    shaded_cols = list(dict.fromkeys(c for s in VARIABLES.values() for c in s['shaded']))
    df = pf.load_shading_data(DATA_PATH, shaded_cols, filters={'CULTIVAR': CULTIVAR},
                              extra=['START_SHADING_DOY', 'END_SHADING_DOY'])
    df['CROP_GROWTH_IN_SHADING_PERIOD'] = df['BIOMASS_KGHA_END_SHADING'] - df['BIOMASS_KGHA_START_SHADING']
    stages = pf.stage_summary(df, ['SITE', 'CULTIVAR'])

    shaded = pf.add_dd_from_anthesis(df[df['VARIABLE'] == pf.SHADED_LABEL].copy())
    control = control_window_values(shaded, get_control_daily())
    for var in VARIABLES:
        ctrl = control[var]
        shaded[f'CONTROL_{var}'] = ctrl
        pct = 100 * shaded[var] / ctrl
        bad = ctrl.isna() | (ctrl <= MIN_CONTROL_VALUE.get(var, 0))
        if bad.any():
            print(f'{var}: {bad.sum()} of {len(shaded)} shaded runs left out '
                  f'(control value missing or <= {MIN_CONTROL_VALUE.get(var, 0)})')
        shaded[pf.pct_col(var)] = pct.where(~bad)

    sites = [s for s in pf.site_order if s in set(shaded['SITE'])]
    print(f'{CULTIVAR}: {len(sites)} sites {sites}')
    shaded = shaded[shaded['SITE'].isin(sites)]
    per_year, summary = pf.summarise_shading(shaded, PLOT_VARS, ['SITE', 'CULTIVAR'])
    return shaded, per_year, summary, stages, sites


# ══════════════════════════ FIGURE ══════════════════════════
def make_figure(test, shaded, summary, stages, sites):
    fig, axes = pf.panel_grid(len(sites), N_COLS, FIG_HEIGHT_MM, sharey=True)
    used = set()
    for k, (ax, site) in enumerate(zip(axes, sites)):
        for var in PLOT_VARS:
            s = summary[(summary['SITE'] == site) & (summary['VAR'] == var)]
            raw = shaded[shaded['SITE'] == site]
            used |= pf.draw_series(ax, s, test, VARIABLES[var]['color'], marker=VARIABLES[var]['marker'],
                                   raw=raw, raw_y=pf.pct_col(var), show_raw=SHOW_RAW, show_ci=SHOW_CI)
        pf.draw_control_line(ax)
        ax.set_xlim(*(X_LIM or pf.x_limits(shaded.loc[shaded['SITE'] == site, pf.X_COL])))
        pf.format_dd_axis(ax, X_MAJOR, X_MINOR)
        ax.tick_params(labelbottom=True)
        pf.panel_title(ax, k, pf.format_site_name(site))

    pf.shared_ylim(axes, summary[summary['SITE'].isin(sites)], Y_LIM, include_ci=SHOW_CI)
    for ax, site in zip(axes, sites):                       # stages last: limits are final
        pf.draw_stages(ax, pf.stages_for(stages, SITE=site, CULTIVAR=CULTIVAR))

    fig.supylabel('Percentage of unshaded control over the same days (%)', fontsize=pf.FONT_SIZE_NORMAL)
    pf.figure_legend(fig, [
        ('Variable (shading window)', pf.handles_series([(VARIABLES[v]['label'], VARIABLES[v]['color'],
                                                          VARIABLES[v]['marker']) for v in PLOT_VARS[::-1]])),
        (pf.TEST_SHORT[test].capitalize(), pf.handles_stats(test, used)),
        ('Data', pf.handles_data()),
        ('Growth stage', pf.handles_stages()),
    ], xlabel=pf.XLABEL_DD)
    return fig


def main():
    start = pf.start_script(__file__)
    shaded, per_year, summary, stages, sites = prepare()
    for test in pf.TESTS:
        pf.save(make_figure(test, shaded, summary, stages, sites), f'{FILE_BASE}_{test}')
    pf.save_table(summary, f'{FILE_BASE}_bin_summary_tests')
    pf.save_table(per_year, f'{FILE_BASE}_per_year_bins')
    keep = (['SITE', 'YEAR', 'SHIFT_DOY', 'START_SHADING_DOY', 'END_SHADING_DOY', pf.X_COL]
            + [c for v in PLOT_VARS for c in (v, f'CONTROL_{v}', pf.pct_col(v))])
    pf.save_table(shaded[keep].round(4), f'{FILE_BASE}_shaded_vs_control_per_run')
    pf.print_stage_caption()
    pf.finish_script(start)


if __name__ == '__main__':
    main()