"""Wspólne ustawienia potoku: lista spółek i miejsca w AWS.

Nowa spółka zaczyna się od dopisania jej tutaj, ale w Athenie trzeba jeszcze dodać partycję.
"""
ticker = ["CBF.WA", "XTB.WA", "SNT.WA"]
BUCKET = "gpw-tracker-bucket"
REGION = "eu-north-1"
BAZA = "gpw-tracker_db"
WYNIKI_ATHENY = f"s3://{BUCKET}/athena-results/"