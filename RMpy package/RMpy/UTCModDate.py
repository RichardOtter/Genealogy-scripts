import datetime


MS_MJD_EPOCH = datetime.datetime(
    1899, 12, 30, tzinfo=datetime.timezone.utc)


# ===================================================DIV60==
def ms_mjd_to_datetime(mjd: float, to_local: bool = False) -> datetime.datetime:
    """Convert Microsoft Modified Julian Date to Python datetime."""
    dt_utc = MS_MJD_EPOCH + datetime.timedelta(days=mjd)

    if to_local:
        return dt_utc.astimezone()

    return dt_utc


# ===================================================DIV60==
def datetime_to_ms_mjd(dt: datetime.datetime) -> float:
    """Convert a Python datetime to Microsoft Modified Julian Date."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    else:
        dt = dt.astimezone(datetime.timezone.utc)

    delta = dt - MS_MJD_EPOCH
    return delta.total_seconds() / 86400.0
