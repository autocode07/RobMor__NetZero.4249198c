import sqlite3
import datetime
import requests
import json

from netzero.sources.base import DataSource
from netzero.sources import util


class Weather(DataSource):
    default_start = datetime.datetime(2014, 1, 1)
    default_end = datetime.datetime.today()

    def __init__(self, config, conn):
        super().validate_config(config,
                                entry="weather",
                                fields=["api_key", "stations"])

        self.api_key = config["weather"]["api_key"]
        self.stations = json.loads(config["weather"]["stations"])

        self.conn = conn

        with self.conn:
            # Create the table for the raw data
            # We collect data from multiple stations for each day so date cant be primary key
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS weather_raw (
                    time TIMESTAMP, 
                    value REAL,
                    station TEXT,
                    PRIMARY KEY (time, station)
                )
            """)

            # Create the table for the processed data
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS weather_day(date DATE PRIMARY KEY, value REAL)
            """)

    def collect_data(self, start_date=None, end_date=None):
        """Collect the raw weather data from NCDC API

        Parameters
        ----------
        start_date: datetime.date, optional
            The start of the time interval to collect data for
        end_date: datetime.date, optional
            The end of the time interval to collect data for
        """
        # Use default dates if not provided
        if start_date is None:
            start_date = self.default_start.date()
        if end_date is None:
            end_date = self.default_end.date()
    
        # Query the API for data
        data = self.query_api(start_date, end_date)
    
        if data and "results" in data:
            # Insert the data into the weather_raw table
            with self.conn:
                for record in data["results"]:
                    # Parse the datetime string
                    time_str = record["date"]
                    time_obj = datetime.datetime.fromisoformat(time_str.replace("T", " "))
                
                    self.conn.execute("""
                        INSERT OR IGNORE INTO weather_raw (time, value, station)
                        VALUES (?, ?, ?)
                    """, (time_obj, record["value"], record.get("station", "")))

    def query_api(self, start_date, end_date):
        """Query the NCDC API for average daily temperature data

        Parameters
        ----------
        start_date : datetime.date
            Start of time range to collect data for
        end_date : datetime.date
            End of time range to collect data for

        Returns
        -------
        A python dict containing the data in the format:
            {
                "results":[
                    {
                        "date":"YYYY-MM-DDTHH:MM:SS",
                        "value":_
                    }, ...
                ]
            }
        """
        headers = {"token": self.api_key}
        params = {
            "datasetid": "GHCND",  # Daily weather
            "stationid": self.stations,
            "datatypeid": "TAVG",  # Average Temperature
            "units": "standard",  # Fahrenheit
            "limit": 1000,  # Maximum request size
            "startdate": start_date.strftime("%Y-%m-%d"),
            "enddate": end_date.strftime("%Y-%m-%d")
        }

        response = requests.get(
            "https://www.ncdc.noaa.gov/cdo-web/api/v2/data",
            headers=headers,
            params=params)
        if response.ok:
            return response.json()
        else:
            print(response.text)
            return None

    def process_data(self):
        self.conn.execute("""
            INSERT OR IGNORE INTO weather_day
            SELECT
                DATE(time) as realday,
                AVG(value)
            FROM weather_raw GROUP BY realday
        """)
