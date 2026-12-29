"""
====================================================================================================
⚙️ GPW Pulse · Shared Settings: companies and AWS locations
One place for the values used by every script in the pipeline.
====================================================================================================
The file contains:
- ticker: companies in the pipeline, with the same symbols as in Yahoo Finance.
- BUCKET, REGION: the S3 bucket and the AWS region.
- BAZA, WYNIKI_ATHENY: the Athena database and the location for query results.

To add a company, start by adding it here. Its partition in Athena has to be added separately.
====================================================================================================
"""
ticker = ["CBF.WA", "XTB.WA", "SNT.WA"]
BUCKET = "gpw-tracker-bucket"
REGION = "eu-north-1"
BAZA = "gpw-tracker_db"
WYNIKI_ATHENY = f"s3://{BUCKET}/athena-results/"