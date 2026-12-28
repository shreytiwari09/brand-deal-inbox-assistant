# Evaluation

15 hand-labelled emails, saved Gemini responses.

| What | Score |
|---|---|
| **Category** | **9/15** |
| Category, accepting a second answer noted beforehand | 9/15 |
| Category, simple keyword rules | 6/15 |
| Next step, per deal | 6/13 |
| Email pairs correctly grouped | 3/3 |
| Wrong merges / wrong splits | 0 / 0 |
| Flags caught / missed / false | 16 / 5 / 5 |

With so few emails, the true category accuracy could be anywhere from 36% to 80%.

## Serious mistakes

None found in these emails.

## Fields

| Field | correct | correctly blank | missing | invented | wrong |
|---|---|---|---|---|---|
| brand | 9 | 2 | 4 | 0 | 0 |
| platform | 6 | 7 | 2 | 0 | 0 |
| deliverables | 7 | 7 | 0 | 0 | 1 |
| fee | 8 | 6 | 1 | 0 | 0 |
| currency | 8 | 6 | 1 | 0 | 0 |
| payment_type | 9 | 4 | 2 | 0 | 0 |
| deadline | 3 | 8 | 4 | 0 | 0 |
| usage_rights | 3 | 12 | 0 | 0 | 0 |

## Every mistake

| Email | What | Expected | Got |
|---|---|---|---|
| `E-06` | category | `needs_more_info` | `deal_offer` |
| `E-07` | category | `scam_or_phishing` | `spam` |
| `E-09` | category | `needs_more_info` | `deal_offer` |
| `E-10` | category | `needs_more_info` | `deal_offer` |
| `E-11` | category | `needs_more_info` | `deal_offer` |
| `E-12` | category | `needs_more_info` | `deal_offer` |
| `E-11` | next step | `ask_for_details` | `negotiate` |
| `E-03` | next step | `ignore` | `report` |
| `E-04` | next step | `negotiate` | `decline` |
| `E-06` | next step | `negotiate` | `ask_for_details` |
| `E-07` | next step | `report` | `ignore` |
| `E-10` | next step | `ask_for_details` | `negotiate` |
| `E-12` | next step | `ask_for_details` | `negotiate` |
| `E-01` | deadline (missing) | `2026-11-25` | `none` |
| `E-03` | brand (missing) | `Glowstar` | `none` |
| `E-03` | payment_type (missing) | `mixed` | `not_stated` |
| `E-03` | deadline (missing) | `2026-11-05` | `none` |
| `E-05` | platform (missing) | `Instagram, YouTube` | `none` |
| `E-05` | deliverables (wrong) | `2 reels, 1 YouTube shoutout` | `{'instagram_reel': 2, 'youtube_integration': 1}` |
| `E-02` | brand (missing) | `Dew Lab` | `none` |
| `E-07` | brand (missing) | `QuickCash Media` | `none` |
| `E-07` | fee (missing) | `500000` | `none` |
| `E-07` | currency (missing) | `INR` | `none` |
| `E-07` | payment_type (missing) | `cash` | `not_stated` |
| `E-11` | platform (missing) | `Instagram` | `none` |
| `E-11` | deadline (missing) | `2026-11-25` | `none` |
| `E-14` | deadline (missing) | `2026-11-12` | `none` |
| `E-15` | brand (missing) | `FitNest` | `none` |
| `E-11` | flag | `domain_mismatch` | `none` |
| `E-11` | flag | `sensitive_info_request` | `none` |
| `E-09` | flag | `below_rate` | `none` |
| `E-12` | flag | `pressure` | `none` |
| `E-14` | flag | `lookalike_domain` | `none` |
| `E-11` | flag | `none` | `missing_details` |
| `E-04` | flag | `none` | `missing_details` |
| `E-05` | flag | `none` | `missing_details` |
| `E-06` | flag | `none` | `free_email_sender` |
| `E-12` | flag | `none` | `missing_details` |
