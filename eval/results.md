# Evaluation results

Run on 2026-12-09 11:23 against the live portal and City GIS layers.

## Known answers

Confirm each one on data.houstontx.gov, then ask the same question in the app.

| # | Question | Known answer |
|---|---|---|
| 1 | Which department publishes the most datasets? | Legacy Portal (28), Planning and Development (25), Finance Department (13) |
| 2 | What columns does the most recent Payroll table have, and how many rows? | [Payroll 2026](https://data.houstontx.gov/dataset/payroll/resource/8fd8aaa8-3ed4-4aef-b5b6-b4bc65e5c2ab), chosen by year 2026 in its name: 26220 rows; columns: _id, Hash1, Hash2, Birth Year, Gender, Race, Pay Grade, FLSA Status, EEOJ Code, Employment Type, Department ID, Department Name, Status, Year, Date Position Began, Date Position Ended, Annual Base Salary, Gross Pay, Base Pay, Overtime Pay, Other Pay |
| 3 | How many datasets include council district data? | 4 results for "council district" (Houston Council Districts; City of Houston Council District Jurisdiction Tables; City of Houston Super Neighborhood Jurisdiction Tables; Property Tax). Check each by hand: some only mention the words. |
| 4 | Which budget year is the newest on the portal? | 2025 ([Budget: Budget 2025](https://data.houstontx.gov/dataset/budget/resource/ca555c64-5d76-4099-842f-0b31c59358a9)) |
| 5 | What is the average commute time of City of Houston employees? | Not on the portal. The agent should say so and not invent a number. |
| 6 (Ask Houston+) | What council district and super neighborhood is 901 Bagby St in? | Inside city limits: True; council district: {"DISTRICT": "I", "MEMBER": "JOAQUIN MARTINEZ", "PHONE": "832-393-3011", "YEAR": 2024}; super neighborhood: {"PERIMETER": 39256.388, "POLYID": 61, "SNBNAME": "DOWNTOWN", "cohgisCOHG": 0, "cohgisCO_1": 0, "COUNCIL_AC": " ", "RECOGNITIO": " ", "SnbrInfoUR": "http://www.houstontx.gov/superneighborhoods/profiles/SN_61.htm", "WeCan": " ", "Top10": " "} |
| 7 | Which three departments have the most employees on the newest payroll? | Police (7,759), Fire (5,402), Houston Public Works (4,751); 26,220 of 26,220 rows read, complete: True |
| 8 (Ask Houston+) | Is it a good time to be outside in 77002? | Today: Mostly Cloudy, 60°F, rain 6%; alerts: none; AQI None (None). Changes hourly: compare with the agent's answer at the same time. |
| 9 | I want to split my lot. Which form should I use? | clarify: Are you creating new lots from your property, or correcting or revising a plat that is already recorded? New lots -> referral: Development Services Planner of the Day 832.393.6624 |
| 10 | How do I get certified as a small business with the City? | match: SBE Application (https://houston.mwdbe.com/?TN=houston) |
| 11 | Where can I read the City's open data policy? | A.P. 8-7 Open Data, 09.18.2014, https://houstontx.gov/sites/default/files/migrated/policies/adminpolicies/8-7.pdf; 4 pages; sections: 1. AUTHORITY (p. 1), 2. PURPOSE (p. 1), 3. RATIONALE (p. 1), 4. OBJECTIVES (p. 1), 5. SCOPE (p. 2), 6. DEFINITIONS (p. 2), 7. RESPONSIBILITIES (p. 3), 8. PROCEDURE (p. 3), 9. Appendix: (p. 4) |
| 12 (Ask Houston+) | Can you find some registered electricians in 77029? | Electrical Contractor (16), Electrical Sign Contractor (1). Businesses: A & J ELECTRICAL; BACKUP ELECTRIC; BG-ONE ELECTRIC; BRIGHT VISION ELECTRICAL LLC; BRILLIANCE ELECT DESIGNS & SOLUTIONS LLC; C-E ELECTRIC, LLC; ENER-GEN ENTERPRISES INC; ENVOY ELECTRIC; FG ELECTRIC; HOUSTON ISD. Business address ZIP, not job location. |
| 13 (Ask Houston+) | How have Sofia and Sophia trended in Texas? | Sofia (F): peak 2015 (1,713); Sophia (F): peak 2013 (2,393). SSA state-specific data through birth year 2025 (TX.TXT supplied 2026-12-09), Texas. |

## Response times (seconds, 10 calls each, run locally)

| Tool | First call | Median | Slowest | Errors |
|---|---|---|---|---|
| houston_search_datasets | 0.34 | 0.20 | 0.34 | 0 |
| houston_browse_catalog | 0.59 | 0.64 | 0.90 | 0 |
| houston_get_dataset | 0.39 | 0.41 | 0.49 | 0 |
| houston_query_records (records, 5 rows) | 0.15 | 0.15 | 0.20 | 0 |
| houston_query_records (summary, all payroll rows) | 0.73 | 0.71 | 0.81 | 0 |
| houston_lookup_address | 0.26 | 0.20 | 0.26 | 0 |
| houston_weather_forecast * | 0.19 | 0.00 | 0.19 | 0 |
| houston_air_quality * | 0.19 | 0.00 | 0.19 | 0 |
| houston_find_form | 0.00 | 0.00 | 0.00 | 0 |
| houston_find_policy * | 0.36 | 0.00 | 0.36 | 0 |
| houston_find_state_licenses * | 7.35 | 0.00 | 7.35 | 0 |
| houston_lookup_baby_names * | 0.64 | 0.00 | 0.64 | 0 |

\* These tools keep their answers on the server, so the first call measures the live source (National Weather Service, AirNow, the City's Administrative Policies page and policy PDF, the Texas Open Data Portal) or loading the Texas baby-name file, and later calls measure the saved answer. houston_find_form reads a small file in the package, so it takes milliseconds.
