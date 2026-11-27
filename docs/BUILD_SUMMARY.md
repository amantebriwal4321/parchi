# Parchi: build summary

Everything runs on AWS in ap-south-1 (Mumbai), deployed with AWS SAM / CloudFormation, on the AWS Free Tier.

## Architecture

```
Phone browser
   │  HTTPS
   ▼
AWS Amplify Hosting  (static web app, /api/* rewrite)
   │
   ▼
Amazon API Gateway (HTTP API, throttled 10 rps)
   │
   ▼
AWS Lambda  parchi-api  (Python 3.12, arm64, 1 GB)
   ├── Amazon Textract          detect_document_text: print + handwriting
   ├── Amazon Comprehend Medical detect_entities_v2: medicine, strength, dose, frequency, duration
   ├── matcher.py               salts + strength + form vs 2,097 PMBJP products (bundled JSON)
   ├── Amazon Translate         schedule in 10 Indian languages
   ├── Amazon Polly             Kajal neural voice, Hindi and Indian English
   ├── DynamoDB  parchi-kendras 21,868 Kendras, PK geohash-4, GSI on pincode
   └── DynamoDB  parchi-scans   share links, TTL 7 days
CloudWatch Logs for every invocation
```

## AWS services and why

| Service | What it does in Parchi | Why this one |
|---|---|---|
| AWS Lambda (arm64) | The whole API in one function | Pay per request, scales to zero, Graviton is cheaper. 1M free requests a month |
| Amazon API Gateway (HTTP API) | Public HTTPS API with route throttling | Cheapest API Gateway flavour, built in CORS and rate limits |
| Amazon Textract | OCR for prescriptions, bills, strips | Reads handwriting, returns line geometry so bill columns can be stitched back into rows |
| Amazon Comprehend Medical | Finds medicines and their dose, frequency, duration, form | Purpose built medical NER. No prompt, no hallucinated drugs |
| Amazon Translate | Dose schedule in Hindi, Kannada, Tamil, Telugu, Marathi, Bengali, Gujarati, Malayalam, Punjabi | One API call per summary, 2M free characters a month |
| Amazon Polly (neural) | Reads the schedule aloud | Kajal speaks Hindi and Indian English, which covers most users who can't read the strip |
| Amazon DynamoDB | Kendra directory and share links | Geohash partition key gives nearest stores in 9 small queries. TTL deletes old scans for free. On demand, inside the 25 GB free tier |
| AWS Amplify Hosting | Serves the web app over HTTPS with a rewrite to the API | Zip deploy, free tier, same origin for the browser |
| AWS SAM / CloudFormation | Infrastructure as code | One template, one command to rebuild |
| Amazon CloudWatch | Logs and errors | Default for Lambda |
| AWS IAM | Least privilege role for the function | Only the 4 AI actions plus the 2 tables |

## Key engineering choices

- **No general LLM.** Medicine names are high stakes. Comprehend Medical extracts entities, a 148 entry brand table maps Indian brands to salts, and a deterministic scorer decides the match. Strength mismatch or an extra salt drops the match from exact to close.
- **Row stitching.** Textract returns bill columns as separate lines. Parchi groups lines by vertical centre so "Telma 40 Tab 30 8.95 268.50" stays one row, then checks qty × rate ≈ amount before trusting a price.
- **Indian shorthand.** 1-0-1, BD, TDS, OD, HS, SOS, AC, PC and "x 5 days" are parsed into a morning, afternoon, night schedule and a course length, so savings are for the full course.
- **Privacy.** Images are never written to disk or S3. Only the structured result is saved, and only for 7 days.
- **Cost.** One scan is 1 Textract page, a few Comprehend Medical units, one Translate call and a few DynamoDB reads. The rest is inside always free limits.

## Data

- PMBJP product list, Nov 2026: 2,097 priced products with drug code, pack and MRP.
- PMBJP Kendra directory: 21,868 stores with coordinates and pincode. Contact person names are not loaded.

## Numbers from the live stack

- Sample chemist bill: 5 of 5 medicines matched exactly, ₹1,091 branded vs ₹275 Jan Aushadhi, saving ₹815 (75 percent).
- Textract about 0.8 s, Comprehend Medical about 1 to 2 s per scan, measured in the API response.
- 8 unit tests cover matching, brand lookup, dose shorthand, bill parsing and geohash.
