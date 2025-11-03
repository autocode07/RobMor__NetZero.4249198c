import datetime


def time_intervals(start_date, end_date, days=1, seconds=0, microseconds=0,
    milliseconds=0, minutes=0, hours=0, weeks=0):
    """A generator that produces inclusive time intervals from start to end date"""
    """TODO: Implement this function"""
    
    # Create the time interval using timedelta
    interval = datetime.timedelta(
        days=days,
        seconds=seconds,
        microseconds=microseconds,
        milliseconds=milliseconds,
        minutes=minutes,
        hours=hours,
        weeks=weeks
    )
    
    # Start from the start_date
    current_date = start_date
    
    # Generate dates until we exceed the end_date
    while current_date <= end_date:
        yield current_date
        current_date += interval