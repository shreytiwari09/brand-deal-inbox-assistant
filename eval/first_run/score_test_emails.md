# Evaluation

7 hand-labelled emails, saved Gemini responses.

| What | Score |
|---|---|
| **Category** | **7/7** |
| Category, accepting a second answer noted beforehand | 7/7 |
| Category, simple keyword rules | 5/7 |
| Next step, per deal | 6/6 |
| Email pairs correctly grouped | 1/1 |
| Wrong merges / wrong splits | 0 / 0 |
| Flags caught / missed / false | 4 / 0 / 0 |

With so few emails, the true category accuracy could be anywhere from 65% to 100%.

## Serious mistakes

None found in these emails.

## Fields

| Field | correct | correctly blank | missing | invented | wrong |
|---|---|---|---|---|---|
| brand | 6 | 0 | 1 | 0 | 0 |
| platform | 6 | 0 | 1 | 0 | 0 |
| deliverables | 7 | 0 | 0 | 0 | 0 |
| fee | 6 | 1 | 0 | 0 | 0 |
| currency | 6 | 1 | 0 | 0 | 0 |
| payment_type | 6 | 1 | 0 | 0 | 0 |
| deadline | 6 | 1 | 0 | 0 | 0 |
| usage_rights | 5 | 1 | 0 | 0 | 1 |

## Every mistake

| Email | What | Expected | Got |
|---|---|---|---|
| `T-04` | usage_rights (wrong) | `3 months, paid ads` | `paid-ad use` |
| `T-05` | brand (missing) | `Cobalt Bottles` | `none` |
| `T-05` | platform (missing) | `Instagram` | `none` |
