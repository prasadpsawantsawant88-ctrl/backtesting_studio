"""Data-quality summary shown before a backtest runs and saved with every report."""
import numpy as np
import pandas as pd


def data_quality_report(df, meta, interval="1d", requested_start=None, requested_end=None):
    warnings = []
    n = len(df)
    rep = {
        "first_date": str(df.index.min()), "last_date": str(df.index.max()), "observations": n,
        "duplicate_timestamps_removed": meta.get("cleaning", {}).get("duplicates_removed", 0),
        "invalid_rows_removed": meta.get("cleaning", {}).get("invalid_rows_removed", 0),
        "provider": meta.get("provider"), "retrieved_at": meta.get("retrieved_at"), "from_cache": meta.get("from_cache"),
        "price_convention": meta.get("price_convention"),
        "timezone": "Asia/Kolkata (NSE/BSE)" if str(meta.get("symbol", "")).upper().endswith((".NS", ".BO")) or str(meta.get("symbol", "")).startswith("^NSE") else "as reported by the provider",
    }
    nonpos = int((df[["Open", "High", "Low", "Close"]] <= 0).any(axis=1).sum())
    bad_ohlc = int(((df["High"] < df[["Open", "Close", "Low"]].max(axis=1)) | (df["Low"] > df[["Open", "Close", "High"]].min(axis=1))).sum())
    vol = df["Volume"] if "Volume" in df.columns else pd.Series(np.nan, index=df.index)
    rep.update({
        "non_positive_price_rows": nonpos, "inconsistent_ohlc_rows": bad_ohlc,
        "missing_volume_rows": int(vol.isna().sum()), "zero_volume_rows": int((vol == 0).sum()),
        "has_usable_volume": bool(vol.fillna(0).abs().sum() > 0),
    })
    if interval in ("1d", "1wk") and n > 2:
        gaps = df.index.to_series().diff().dt.days.dropna()
        long_gaps = gaps[gaps > 5]
        expected = len(pd.bdate_range(df.index.min(), df.index.max()))
        rep["business_days_without_a_bar"] = max(expected - n, 0)
        rep["gaps_longer_than_5_days"] = [{"after": str(d.date()), "days": int(v)} for d, v in long_gaps.head(10).items()]
        rep["missing_bar_note"] = "Counts weekdays without a bar; exchange holidays are included, so this overstates true missing data."
        if len(long_gaps):
            warnings.append(f"{len(long_gaps)} gap(s) longer than 5 calendar days in the price history.")
    if nonpos:
        warnings.append(f"{nonpos} row(s) with non-positive prices were found.")
    if bad_ohlc:
        warnings.append(f"{bad_ohlc} row(s) have High/Low inconsistent with Open/Close; the engine will see them as supplied.")
    if not rep["has_usable_volume"]:
        warnings.append("No usable volume data: volume indicators are unavailable.")
    if meta.get("synthetic"):
        warnings.append("SYNTHETIC DEMO DATA: random-walk prices for testing the interface only. Results say nothing about any real instrument.")
    if requested_start:
        gap_days = (df.index.min() - pd.Timestamp(requested_start)).days
        rep["history_complete"] = gap_days <= 7
        if gap_days > 7:
            warnings.append(f"Requested start {requested_start} but data begin {df.index.min().date()}: the history is shorter than requested.")
    rep["corporate_actions"] = ("Prices are adjusted for splits/dividends by the provider; adjustments can vary between downloads."
                                if meta.get("price_convention", "").startswith("adjusted") else "Corporate actions are not adjusted by this app.")
    if n < 250 and interval == "1d":
        warnings.append(f"Only {n} daily observations: results will be statistically weak.")
    if meta.get("stale_warning"):
        warnings.insert(0, meta["stale_warning"])
    rep["warnings"] = warnings
    return rep
