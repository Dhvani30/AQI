# India hourly cleaning report

Input: `data\india\india_hourly.parquet` (6,515,509 rows). All source batches were limited to 500,000 rows; processing after staging materialized one station at a time.

## Before and after

| Stage | Rows | Stations |
|---|---:|---:|
| Input | 6,515,509 | 622 |
| After timestamp cutoff | 6,511,871 | 622 |
| Final hourly grid | 7,859,876 | 584 |

Rows removed before 2025-02-01: **3,638**.
Rows excluded with stations by the three rules: **76,940 source rows** (38 station exclusions; stages are sequential).
Rule 1 removed 9,770 source rows across 24 stations; rule 2 removed 4,826 across 2; rule 3 removed 62,344 across 12.

## Station exclusion rules

### Fewer than 1,000 post-cutoff rows (24 stations)
- Station 10912: 33 rows
- Station 3409309: 1 rows
- Station 3409327: 1 rows
- Station 3409517: 744 rows
- Station 4720578: 553 rows
- Station 5929186: 424 rows
- Station 6061085: 594 rows
- Station 6119271: 920 rows
- Station 6193521: 862 rows
- Station 6229179: 1 rows
- Station 6297968: 1 rows
- Station 6356035: 3 rows
- Station 6514356: 1 rows
- Station 6551004: 934 rows
- Station 6551572: 432 rows
- Station 6551576: 845 rows
- Station 6551581: 854 rows
- Station 6551641: 610 rows
- Station 6551706: 675 rows
- Station 6551848: 406 rows
- Station 6551992: 363 rows
- Station 6552019: 314 rows
- Station 6552084: 167 rows
- Station 6552226: 32 rows

### More than 25% of original non-null PM2.5 above 500 (2 stations)
- Station 3409335: 36.7% of original non-null PM2.5 > 500
- Station 44514: 67.8% of original non-null PM2.5 > 500

### More than 40% PM2.5 missing after validation and stuck-run removal (12 stations)
- Station 12039: 42.2% PM2.5 missing after validation and stuck-run removal
- Station 12043: 40.1% PM2.5 missing after validation and stuck-run removal
- Station 220353: 43.1% PM2.5 missing after validation and stuck-run removal
- Station 3409341: 88.9% PM2.5 missing after validation and stuck-run removal
- Station 3409345: 67.3% PM2.5 missing after validation and stuck-run removal
- Station 3409497: 66.5% PM2.5 missing after validation and stuck-run removal
- Station 3409516: 95.4% PM2.5 missing after validation and stuck-run removal
- Station 358457: 95.0% PM2.5 missing after validation and stuck-run removal
- Station 60657: 77.2% PM2.5 missing after validation and stuck-run removal
- Station 6146655: 81.0% PM2.5 missing after validation and stuck-run removal
- Station 6458520: 48.2% PM2.5 missing after validation and stuck-run removal
- Station 6982: 69.1% PM2.5 missing after validation and stuck-run removal

Invalid pollutant values (negative values and PM2.5 above 500), humidity outside 0–100, and temperature outside −10–55 were set to null. Wind speed was dropped. No values were interpolated or filled.

## Stuck PM2.5 sensors

Values removed in runs of at least 48 consecutive hourly readings with exactly equal PM2.5: **42,739**.
Stations with more than 20% of valid PM2.5 readings removed this way:
- 3409414 (Vijay Nagar Scheme-78, Indore - Glenmark): 2,964 values (38.4%)
- 3409341 (Manipur University, Imphal - Manipur PCB): 2,808 values (88.9%)
- 3409500 (Maguda Nagar, Indore - IMC): 2,669 values (25.4%)
- 5661 (Karve Road Pune, Pune - MPCB): 697 values (34.7%)

Per-station count of PM2.5 values removed (nonzero stations; all others had zero):
- 10725 (Mini Secretariat, Charkhi Dadri - HSPCB): 364
- 10825 (Sector-51, Gurugram - HSPCB): 280
- 10844 (Ghusuri, Howrah - WBPCB): 60
- 10895 (Lumpyngngad, Shillong - Meghalaya PCB): 1,419
- 10900 (Teri Gram, Gurugram - HSPCB): 119
- 10917 (Sahilara, Maihar - KJS Cements): 72
- 11613 (Revenue Colony-Shivajinagar, Pune - IITM): 142
- 12040 (Mulund West, Mumbai - MPCB): 107
- 12044 (Kandivali East, Mumbai - MPCB): 398
- 220265 (Rajbagh, Srinagar - JKSPCB): 72
- 227386 (B R Ambedkar University, Lucknow - UPPCB): 154
- 227387 (Motilal Nehru NIT, Prayagraj - UPPCB): 57
- 227533 (Rakhial, Ahmedabad - IITM): 65
- 227931 (Sector-3B Avas Vikas Colony, Agra - UPPCB): 100
- 228301 (IIPHG Lekawada, Gandhinagar - IITM): 132
- 228352 (Shastripuram, Agra - UPPCB): 55
- 228397 (IESD Banaras Hindu University, Varanasi - UPPCB): 735
- 228403 (Bhelupur, Varanasi - UPPCB): 246
- 229195 (Maldahiya, Varanasi - UPPCB): 194
- 229252 (NSI Kalyanpur, Kanpur - UPPCB): 106
- 229404 (Kukrail Picnic Spot-1, Lucknow - UPPCB): 146
- 229729 (Nagla Bhau, Firozabad - UPPCB): 687
- 2583 (Sector-6, Panchkula - HSPCB): 322
- 2596 (Solapur, Solapur - MPCB): 502
- 270725 (Mariam Nagar, Purnia - BSPCB): 69
- 270729 (Darshan Nagar, Chhapra - BSPCB): 255
- 278159 (Rohta, Agra - UPPCB): 55
- 301 (Vikas Sadan, Gurugram - HSPCB): 160
- 301390 (Bardowali, Agartala - Tripura SPCB): 249
- 313411 (JN Stadium, Shillong - Meghalaya PCB): 172
- 317035 (Doon University, Dehradun - UKPCB): 72
- 3409312 (BWSSB Kadabesanahalli, Bengaluru - CPCB): 116
- 3409319 (Alandur Bus Depot, Chennai - CPCB): 297
- 3409323 (Worli, Mumbai - MPCB): 62
- 3409328 (Bandra Kurla Complex, Mumbai - IITM): 88
- 3409329 (Deonar, Mumbai - IITM): 49
- 3409340 (Zero Point GICI, Gangtok - SSPCB): 443
- 3409341 (Manipur University, Imphal - Manipur PCB): 2,808
- 3409353 (Kilambi, Kanchipuram - TNPCB): 82
- 3409356 (Bharathidasan University, Palkalaiperur - TNPCB): 69
- 3409359 (Kalabhavan, Dharwad - KSPCB): 2,159
- 3409360 (IITG, Guwahati - PCBA): 2,489
- 3409365 (Rampur, Korba - CECB): 424
- 3409366 (Urja Nagar, Korba - CECB): 50
- 3409379 (Divisional Forest Office, Rairangpur - OSPCB): 393
- 3409380 (Tata Township, Bileipada - OSPCB): 532
- 3409381 (Dabuna, Nayagarh - OSPCB): 121
- 3409385 (RVCE-Mailasandra, Bengaluru - KSPCB): 288
- 3409393 (Shivapura_Peenya, Bengaluru - KSPCB): 49
- 3409394 (Fertilizer Township, Rourkela - OSPCB): 74
- 3409395 (Sector-2, Rourkela - OSPCB): 1,390
- 3409400 (Yerramukkapalli, Kadapa - APPCB): 181
- 3409408 (Shivaji Nagar, Rishikesh - UKPCB): 1,987
- 3409414 (Vijay Nagar Scheme-78, Indore - Glenmark): 2,964
- 3409415 (Sardar Patel Nagar, Dhanbad - JSPCB): 421
- 3409446 (Vijay Nagar, Sangli - MPCB): 53
- 3409460 (MIDC Chilkalthana, Aurangabad - MPCB): 73
- 3409463 (Old MIDC, Jalna - MPCB): 48
- 3409475 (Tondare-Taloja, Navi Mumbai - MPCB): 68
- 3409485 (Gokul Nagar, Bhiwandi - MPCB): 78
- 3409498 (Residency Area, Indore - IMC): 50
- 3409499 (Regional Park, Indore - MPPCB): 413
- 3409500 (Maguda Nagar, Indore - IMC): 2,669
- 3409501 (Airport Area, Indore - IMC): 367
- 3409509 (SVSPA Campus, Barrackpore - WBPCB): 51
- 3409511 (Shivaji Nagar, Mumbai - BMC): 336
- 3409512 (Kandivali West, Mumbai - BMC): 548
- 3409518 (Rajiv Nagar, Vijayawada - APPCB): 370
- 3409520 (PCBL Residential Complex, Durgapur - WBPCB): 108
- 3409522 (Mahabir Colliery, Asansol - WBPCB): 52
- 3409523 (Bhumkar Nagar, Pune - IITM): 57
- 3409527 (SIPCOT Industrial Park, Perundurai - TNPCB): 1,100
- 3409529 (Mahishkapur Road_B-Zone, Durgapur - WBPCB): 186
- 344144 (IITH Kandi, Hyderabad - TSPCB): 54
- 346439 (Kalindi Kunj, Khurja - UPPCB): 73
- 352777 (Kashiram Nagar, Moradabad - UPPCB): 48
- 353715 (Transport Nagar, Moradabad - UPPCB): 53
- 358453 (Mendonsa Colony, Dindigul - TNPCB): 112
- 358467 (Civil Lines, Bareilly - UPPCB): 49
- 5546 (Tata Stadium - Jorapokhar - JSPCB): 839
- 5565 (MIDC Khutala, Chandrapur - MPCB): 64
- 5586 (Sirifort, Delhi - CPCB): 65
- 5607 (Peenya, Bengaluru - CPCB): 84
- 5608 (GM Office, Brajrajnagar - OSPCB): 72
- 5613 (ITO, New Delhi - CPCB): 253
- 5622 (NSIT Dwarka, Delhi - CPCB): 65
- 5642 (More Chowk Waluj, Aurangabad - MPCB): 51
- 5655 (Velachery Res. Area, Chennai - CPCB): 2,063
- 5659 (Lalbagh, Lucknow - CPCB): 184
- 5661 (Karve Road Pune, Pune - MPCB): 697
- 6167988 (Khrew, Pampore - JKPCC): 68
- 6221295 (Katargam, Surat - Nexteng Enviro): 78
- 6244030 (Auroville): 78
- 6290075 (15th Mile-Nongthymmai, Byrnihat - Meghalaya PCB): 292
- 6404323 (Pali Dungra, Mathura - UPPCB): 349
- 6936 (Arya Nagar, Bahadurgarh - HSPCB): 431
- 6942 (Phase-4 GIDC, Vatva - GPCB): 170
- 6945 (Kurla, Mumbai - MPCB): 353
- 6948 (Chhatrapati Shivaji Intl. Airport (T2), Mumbai - MPCB): 196
- 6951 (Murthal, Sonipat - HSPCB): 308
- 6952 (F-Block, Sirsa - HSPCB): 49
- 6953 (Sector-2 IMT, Manesar - HSPCB): 111
- 6955 (Lal Bahadur Shastri Nagar, Kalaburagi - KSPCB): 267
- 6956 (Powai, Mumbai - MPCB): 132
- 6959 (Siddharth Nagar-Worli, Mumbai - IITM): 55
- 6961 (Shrivastav Colony, Damoh - MPPCB): 54
- 6963 (Police Lines, Jind - HSPCB): 135
- 6964 (Patti Mehar, Ambala - HSPCB): 82
- 6965 (Borivali East, Mumbai - MPCB): 133
- 6966 (Udyogamandal, Eloor - Kerala PCB): 252
- 6970 (Shastri Nagar, Narnaul - HSPCB): 72
- 6981 (Fort William, Kolkata - WBPCB): 335
- 7752 (Khadakpada, Kalyan - MPCB): 210
- 7880 (Sikulpuikawn, Aizawl - Mizoram PCB): 1,974

## Monthly rows and mean AQI

| Month (UTC) | Rows | Mean AQI PM2.5 |
|---|---:|---:|
| 2025-02 | 115,044 | 120.55 |
| 2025-03 | 354,465 | 113.48 |
| 2025-04 | 346,466 | 107.24 |
| 2025-05 | 357,639 | 93.47 |
| 2025-06 | 346,143 | 85.38 |
| 2025-07 | 359,460 | 72.42 |
| 2025-08 | 360,041 | 72.24 |
| 2025-09 | 347,569 | 78.69 |
| 2025-10 | 371,480 | 113.26 |
| 2025-11 | 361,479 | 152.49 |
| 2025-12 | 373,388 | 159.25 |
| 2026-01 | 373,497 | 148.50 |
| 2026-02 | 342,957 | 133.58 |
| 2026-03 | 390,603 | 113.36 |
| 2026-04 | 381,283 | 104.74 |
| 2026-05 | 392,861 | 96.94 |
| 2026-06 | 379,414 | 90.51 |
| 2026-07 | 397,498 | 80.93 |
| 2026-08 | 402,750 | 79.11 |
| 2026-09 | 392,324 | 85.07 |
| 2026-10 | 405,195 | 114.26 |
| 2026-11 | 308,320 | 150.60 |

## Stations per city

Top 30 by distinct station count from post-cutoff source metadata:

| City | Stations |
|---|---:|
| Unknown | 63 |
| Delhi | 27 |
| Mumbai | 26 |
| Hyderabad | 14 |
| Bengaluru | 12 |
| Pune | 11 |
| Ahmedabad | 9 |
| Chennai | 8 |
| Kolkata | 7 |
| Moradabad | 7 |
| New Delhi | 7 |
| Ghaziabad | 6 |
| Indore | 6 |
| Jaipur | 6 |
| Lucknow | 6 |
| Patna | 6 |
| Agra | 5 |
| Howrah | 5 |
| Jodhpur | 5 |
| Navi Mumbai | 5 |
| Asansol | 4 |
| Aurangabad | 4 |
| Gurugram | 4 |
| Guwahati | 4 |
| Gwalior | 4 |
| Jabalpur | 4 |
| Meerut | 4 |
| Nagpur | 4 |
| Nashik | 4 |
| Raipur | 4 |

## Stations per agency

| Agency | Stations |
|---|---:|
| MPCB | 73 |
| Unknown | 63 |
| UPPCB | 59 |
| RSPCB | 48 |
| KSPCB | 36 |
| BSPCB | 35 |
| TNPCB | 31 |
| IITM | 30 |
| HSPCB | 27 |
| WBPCB | 21 |
| OSPCB | 20 |
| APPCB | 19 |
| MPPCB | 19 |
| DPCC | 18 |
| CPCB | 14 |
| TSPCB | 14 |
| CECB | 13 |
| IMD | 9 |
| PCBA | 7 |
| PPCB | 7 |
| BMC | 5 |
| GPCB | 5 |
| Nexteng Enviro | 5 |
| Kerala PCB | 4 |
| CPCC | 3 |
| IMC | 3 |
| Meghalaya PCB | 3 |
| UKPCB | 3 |
| APCB | 2 |
| JKPCC | 2 |
| JMC | 2 |
| Manipur PCB | 2 |
| Tripura SPCB | 2 |
| ANPCC | 1 |
| APSPCB | 1 |
| Bhilai Steel Plant | 1 |
| Glenmark | 1 |
| HPPCB | 1 |
| JKSPCB | 1 |
| JSPCB | 1 |
| KJS Cements | 1 |
| Kerala ELWOIC | 1 |
| LPCC | 1 |
| MHUA | 1 |
| Mizoram PCB | 1 |
| Mondelez Ind. Food | 1 |
| NPCB | 1 |
| NTPC Unchahar | 1 |
| PPCC | 1 |
| SMC | 1 |
| SSPCB | 1 |

## Training windows

Input: `data\india\clean` (584 station parquet files). Windows with any missing required input or target values were discarded; no values were filled.
Input/target lengths: 24 / 24 hours. Arrays are raw float32 and are not scaled.

### Split windows and coverage

| Feature set | Split | Candidate windows | Saved windows | Stations | Cities | Mean target AQI | B loss vs A |
|---|---|---:|---:|---:|---:|---:|---:|
| A | train | 550,041 | 300,000 | 554 | 288 | 108.583 | — |
| A | val | 54,538 | 54,538 | 524 | 267 | 84.644 | — |
| A | test | 44,806 | 44,806 | 533 | 272 | 136.851 | — |
| B | train | 479,052 | 300,000 | 521 | 277 | 108.150 | 12.91% |
| B | val | 42,000 | 42,000 | 425 | 224 | 83.966 | 22.99% |
| B | test | 34,512 | 34,512 | 413 | 224 | 136.324 | 22.97% |

Candidate counts are complete, stride-aligned windows before caps. B loss is (A candidates − B candidates) / A candidates, before caps; it measures windows lost because temperature or humidity is missing.

### Windows by first target month

#### Feature set A

| Split | Month (UTC) | Windows |
|---|---|---:|
| train | 2025-02 | 10,522 |
| train | 2025-03 | 34,460 |
| train | 2025-04 | 18,502 |
| train | 2025-05 | 19,433 |
| train | 2025-06 | 12,175 |
| train | 2025-07 | 23,178 |
| train | 2025-08 | 20,514 |
| train | 2025-09 | 19,592 |
| train | 2025-10 | 22,832 |
| train | 2025-11 | 17,008 |
| train | 2025-12 | 19,623 |
| train | 2026-01 | 16,446 |
| train | 2026-02 | 10,919 |
| train | 2026-03 | 19,614 |
| train | 2026-04 | 11,749 |
| train | 2026-05 | 14,076 |
| train | 2026-06 | 9,357 |
| val | 2026-07 | 18,466 |
| val | 2026-08 | 12,193 |
| val | 2026-09 | 23,879 |
| test | 2026-10 | 20,425 |
| test | 2026-11 | 24,381 |
#### Feature set B

| Split | Month (UTC) | Windows |
|---|---|---:|
| train | 2025-02 | 10,880 |
| train | 2025-03 | 35,524 |
| train | 2025-04 | 19,086 |
| train | 2025-05 | 20,243 |
| train | 2025-06 | 12,791 |
| train | 2025-07 | 23,286 |
| train | 2025-08 | 19,416 |
| train | 2025-09 | 19,409 |
| train | 2025-10 | 21,922 |
| train | 2025-11 | 16,443 |
| train | 2025-12 | 18,776 |
| train | 2026-01 | 15,952 |
| train | 2026-02 | 11,070 |
| train | 2026-03 | 19,568 |
| train | 2026-04 | 11,887 |
| train | 2026-05 | 14,270 |
| train | 2026-06 | 9,477 |
| val | 2026-07 | 14,901 |
| val | 2026-08 | 9,391 |
| val | 2026-09 | 17,708 |
| test | 2026-10 | 15,867 |
| test | 2026-11 | 18,645 |

### Split date bounds

All 24 input hours and all 24 target hours must be inside the split, inclusive in UTC.

- train: 2025-02-01T00:00:00+00:00 through 2026-06-30T23:00:00+00:00; stride 3; cap 300,000.
- val: 2026-07-02T00:00:00+00:00 through 2026-09-30T23:00:00+00:00; stride 6; cap 60,000.
- test: 2026-10-02T00:00:00+00:00 through 2026-11-24T23:00:00+00:00; stride 6; cap 100,000.

When a candidate split exceeded its cap, each station received an equal quota with unused quota redistributed to stations with remaining candidates. Sampling within station used the configured seed.

Scaler statistics are in `ml\outputs\india_scalers.json` and were calculated from retained training windows only. `last_input_aqi` is stored in each metadata file; delta targets are future AQI minus that value.
