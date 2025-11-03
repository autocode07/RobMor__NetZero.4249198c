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
        if start_date is None:
            start_date = self.default_start
        if end_date is None:
            end_date = self.default_end

        # Maximum return is 1000 entries
        num_days = 1000 // len(self.stations)
        # Maximum date-range is 1 year
        if num_days > 365:
            num_days = 365

        for interval in util.time_intervals(start_date,
                                            end_date,
                                            days=num_days):
            # TODO -- REMOVE ASSUMPTION THAT LEN(DATA) < LIMIT
            raw_data = self.query_api(interval[0], interval[1])

            if raw_data is None:
                print("Error querying NCDC API")
                continue

            with self.conn:
                for entry in raw_data.get("results", []):
                    # Insert the weather data to the table, to be averaged later
                    date = datetime.datetime.fromisoformat(entry["date"])
                    value = entry["value"]
                    station = entry["station"]

                    self.conn.execute(
                        """
                        INSERT OR IGNORE INTO weather_raw (time, value, station) 
                        VALUES (?, ?, ?)
                    """, (date, value, station))

                    print("WEATHER:", date, "--", value, ">", station)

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
        # Format dates for API (NCDC expects YYYY-MM-DD format)
        start_str = start_date.strftime('%Y-%m-%d')
        end_str = end_date.strftime('%Y-%m-%d')
    
        # Build station list string
        station_list = ','.join(self.stations)
    
        # NCDC API endpoint and parameters
        url = "https://www.ncdc.noaa.gov/cdo-web/api/v2/data"
    
        params = {
            'datasetid': 'GHCND',  # Global Historical Climatology Network Daily
            'datatypeid': 'TAVG',  # Average temperature
            'stationid': station_list,
            'startdate': start_str,
            'enddate': end_str,
            'units': 'metric',
            'limit': 1000
        }
    
        headers = {
            'token': self.api_key
        }
    
        try:
            response = requests.get(url, params=params, headers=headers)
            response.raise_for_status()
        
            data = response.json()
        
            # Transform the NCDC response format to match expected format
            results = []
            for item in data.get('data', []):
                results.append({
                    'date': item['date'],  # NCDC returns date in ISO format
                    'value': item['value'],
                    'station': item['station']
                })
        
            return {'results': results}
        
        except requests.exceptions.RequestException as e:
            print(f"API request failed: {e}")
            return None
        except (KeyError, json.JSONDecodeError) as e:
            print(f"Error parsing API response: {e}")
            return None

    def process_data(self):
        self.conn.execute("""
            INSERT OR IGNORE INTO weather_day
            SELECT
                DATE(time) as realday,
                AVG(value)
            FROM weather_raw GROUP BY realday
        """)
