# Liberty Dog Spa: what it offers and what new customers book

Read this when you need the evidence behind Liberty Dog Spa's services, prices and what first-time customers book, or before you change `growth-agent-runtime/shops/liberty-dog-spa/services.yaml`.

Written 2026-12-22. Chinese twin: `services-research.zh.md` (for the user only). Structured version for the runtime: `growth-agent-runtime/shops/liberty-dog-spa/services.yaml`.

| | |
|---|---|
| Sources | The local snapshot (`snapshot.sqlite`, pulled 2026-12-22 17:43 to 18:10 UTC) and the shop's public menu page (`libertydogspa.com/dog-spa-menu`, read 2026-12-22). Redshift was not queried |
| Sales window | Finished appointments dated 2025-12-22 to 2026-12-21: 8,455 appointments, 9,506 pet visits, 13,484 service rows, 2,146 customers |
| Row filter | `appointment_pet_services` with `pet_detail_status_name = 'Normal'`, `appt_is_block = 2`, `appt_is_deprecate = 0` |
| Privacy | Counts only. Staff appear by id and role |

## Summary

| Finding | Detail |
|---|---|
| The catalog is small | 12 services and 16 add-ons are active, out of 292 rows. All are grooming; there is no boarding or daycare |
| Price depends on weight only | Two families (groom, bath) in five weight bands, plus two flat-price nail services. Breed, coat, groomer and weekday do not move the price paid |
| List price is what is charged | Since 2026-05, 98% of service rows are at list price. Prices rose in early 2026, so older rows show lower prices |
| The website agrees | Every service price on the public menu equals the snapshot |
| New leads book a groom first | 55% groom, 34% bath, 11% nails only. Coat type and weight shift this strongly |
| Two questions settle service and price | The dog's weight, and haircut or bath or nails |
| One real staff rule | Bathers never do grooms. Groomers do grooms and baths; nails go to bathers |
| Descriptions exist | Every active service says what it includes. Policy questions (vaccines, deposits, matting cost, puppies) are not in the data |

## 1. Active catalog

`services.status_name = 'Normal'` gives 28 rows (12 services, 16 add-ons). The other 264 are 253 Inactive and 11 Delete. The table has no category column; "family" below is ours.

### Services

| Service | Weight | List price | Minutes | Includes |
|---|---|---|---|---|
| Small Liberty Groom | 0-24 lbs | $80 | 90 | Bath, blow dry, brush out, nail grind, ear cleaning, full haircut |
| Medium Liberty Groom | 25-49 lbs | $100 | 120 | Same |
| Large Liberty Groom | 50-74 lbs | $125 | 120 | Same |
| XL Liberty Groom | 75-99 lbs | $150 | 180 | Same |
| XXL Liberty Groom | 100+ lbs | $180 | 180 | Same |
| Small Liberty Bath | 0-24 lbs | $45 | 60 | Bath, blow dry, brush out, nail grind, ear cleaning. No haircut |
| Medium Liberty Bath | 25-49 lbs | $55 | 60 | Same |
| Large Liberty Bath | 50-74 lbs | $70 | 90 | Same |
| XL Liberty Bath | 75-99 lbs | $90 | 120 | Same |
| XXL Liberty Bath | 100+ lbs | $120 | 120 | Same |
| Nail Clip or Grind | any | $20 | 20 | Nail clip or nail grind, the customer's choice |
| Pawdicure | any | $25 | 20 | Nail clip and grind, ear cleaning, paw pad cream |

Booked durations in `booked_services` average the list duration (for example Small Groom 91 minutes, XL Bath 112), with a range around it set by staff.

### Add-ons

All add 0 minutes in the system except Biohazard (30).

| Add-on | Price | Sold with | On website | Note |
|---|---|---|---|---|
| Liberty Deluxe | $10 | groom, bath | yes | Teeth brushing, paw pad cream, blueberry facial. Not sold on its own |
| De-Shed Treatment | $10 | bath, some grooms | as "Furminator" | Pre-blowout, de-shed shampoo and conditioner. The name match is our assumption |
| Teeth Brushing | $5 | groom, bath, nails | no | Teeth brushing and breath spray |
| Trim - Paw Pads / Feet | $10 | bath only | no | |
| Trim - Sani Area | $10 | bath only | no | |
| Trim - Face Trim | $15 | bath only | no | |
| Trim - Booty/Legs | $20 | bath only | no | |
| Trim - Visor | $5 | bath only | no | Above the eyes |
| Small or Medium Medicated Chlorhexidine Bath | $10 | groom, bath | yes | Antiseptic shampoo |
| Large or XL Medicated Chlorhexidine Bath | $20 | groom, bath | yes | |
| Flea & Tick Shampoo Treatment | $20 | groom, bath | no | For dogs that have fleas |
| De-Skunk Shampoo Treatment | $20 | bath | no | |
| De-Matting FEE | $40 | groom | no | Staff decision |
| Biohazard | $20 | none sold | no | Clean-up, multiple baths |
| NO CALL NO SHOW FEE | $25 | | no | A fee |
| Customer Prepay | -$25 | none sold | no | "PrePay Deposit"; an accounting line |

The five trims were never sold with a groom in 12 months (a groom already includes the haircut): they are the way to add a partial trim to a bath.

### Where price varies

| Question | Answer from the data |
|---|---|
| By weight? | Yes, and only by weight. Of 7,892 groom and bath rows whose pet has a weight, 7,746 (98%) are in the band that matches the weight |
| By breed or coat? | No price column and no pattern in the price paid. The pet field `hair_length` is empty on 10,927 of 11,090 pets |
| By groomer or weekday? | No |
| Paid versus list, since 2026-05 | 6,110 service rows: 5,995 at list (98%), 92 below, 21 at $0, 2 above |
| Price rise | Rows below list: 98% in 2026-01, 86% in 02, 68% in 03, 10% in 04, 3% in 05. Old prices seen: groom $70 / 85 / 105 / 125 / 160, bath $40 / 50 / 60 / 70 / 90, nails $15 |
| Add-ons | 99 to 100% at list |
| Website notice | "Grooming prices are based on time, coat condition, breed, and individual care needs"; matting, breed-specific cuts, behaviour or comfort accommodations "may incur additional charges". In the data this shows up only as the De-Matting fee (4 times in 12 months) |

### Website compared with the snapshot

| Point | Website | Snapshot |
|---|---|---|
| Service prices and weight bands | Same for all 12 | Medium Bath text says 25-50 lbs; website says 25-49 |
| Bath nails | "Nails clipping" | "Nail grind" |
| Add-ons listed | 4: Furminator, Liberty Deluxe, two medicated baths | 16; the trims and teeth brushing are not on the website |
| Nail services | "All nail trims must be booked online" | Not stated |
| Extra-charge notice | Present | Not stated |

## 2. What is sold (12 months, finished)

| Service | Rows | Share of services |
|---|---|---|
| Small Liberty Groom | 3,272 | 34% |
| Medium Liberty Groom | 1,284 | 14% |
| Nail Clip or Grind | 1,199 | 13% |
| Large Liberty Bath | 816 | 9% |
| Medium Liberty Bath | 712 | 7% |
| Small Liberty Bath | 648 | 7% |
| Large Liberty Groom | 632 | 7% |
| XL Liberty Bath | 297 | 3% |
| Pawdicure | 229 | 2% |
| XL Liberty Groom | 223 | 2% |
| XXL Liberty Bath | 127 | 1% |
| XXL Liberty Groom | 66 | 1% |

Per pet visit (9,506):

| Main service | Pet visits | Share | With an add-on | Average total per pet |
|---|---|---|---|---|
| Groom | 5,476 | 58% | 28% | $92.77 |
| Bath | 2,599 | 27% | 58% | $70.71 |
| Nails only | 1,427 | 15% | 5% | $20.44 |

The averages cover the whole 12 months, so they include the old prices. Average total since 2026-05 by size: groom S $82, M $103, L $128, XL $152, XXL $188; bath S $54, M $65, L $79, XL $97, XXL $130.

Add-on pairings (share of that main service's pet visits):

| With a bath | Share | With a groom | Share |
|---|---|---|---|
| De-Shed Treatment | 22% | Liberty Deluxe | 19% |
| Liberty Deluxe | 22% | Teeth Brushing | 6% |
| Trim - Paw Pads / Feet | 11% | De-Shed Treatment | 3% |
| Trim - Sani Area | 8% | Medicated bath (S or M) | 1% |
| Teeth Brushing | 6% | | |
| Trim - Face Trim | 5% | | |
| Trim - Booty/Legs | 5% | | |

12% of appointments have two or more dogs (995 of 8,455).

## 3. What first-time customers book

Group used: leads created from online booking or an intake form since 2026-07-17 (578, not deleted), with merged records followed. 346 have a first appointment, the same count as the lead monitor; that is 361 pets. Any status counts, cancelled included, because the question is what they wanted.

| Split | Pets | Groom | Bath | Nails only |
|---|---|---|---|---|
| All | 361 | 55% | 34% | 11% |
| Online booking | 313 | 55% | 33% | 12% |
| Intake form | 48 | 58% | 42% | 0% |
| Poodle mix or curly coat | 119 | 82% | 15% | 3% |
| Long or silky coat | 64 | 89% | 8% | 3% |
| Double coat, heavy shedder | 82 | 37% | 56% | 7% |
| Short or smooth coat | 79 | 10% | 59% | 30% |
| Other or unclear | 17 | 47% | 41% | 12% |
| 0-24 lbs | 158 | 76% | 14% | 10% |
| 25-49 lbs | 62 | 42% | 52% | 6% |
| 50-74 lbs | 76 | 28% | 51% | 21% |
| 75-99 lbs | 25 | 36% | 64% | 0% |
| 100+ lbs | 6 | 4 pets | 0 | 2 pets |
| No weight on file | 34 | 59% | 41% | 0% |

| Point | Detail |
|---|---|
| Source hardly matters | Online booking and intake form leads book nearly the same mix. The finer attribution (referral, search, paid) has too few rows to split |
| Coat and weight matter a lot | A curly or long coat means a groom about 85% of the time; a short coat means a bath or nails 90% of the time |
| Coat groups are ours | The breed field is free text (444 spellings in the sales window). The grouping is a keyword match, good for a default guess, not for a rule |
| Add-ons on the first visit | Groom: 89 of 200 pets had one (teeth brushing 20%, Liberty Deluxe 19%). Bath: 72 of 123 (de-shed 16%, Liberty Deluxe 15%, paw trim 15%) |
| Median first-visit total per pet | Groom $85, bath $70, nails $20 |
| Cross-check | All customers whose first appointment was created in the last 12 months (567 appointments): 52% groom, 33% bath, 15% nails. Same picture |
| Is the wanted service recorded anywhere? | No, for 0 of the 232 open leads. Intake forms (106) hold the pet's name and breed only: no service, no weight, no answers. Abandoned online bookings hold the step where the person left, not the service; 116 of the 232 have such a row. Booking requests exist only for leads who already have an appointment |
| Can a first-time dog book everything? | Nothing in the catalog restricts a service to existing customers, and first visits cover every family and size |
| Leads without a booking | 232. A pet is on file for 144, a breed for 144, a weight for 98. So for more than half, the agent must ask the weight |

## 4. Who does what

Finished appointments, 2026-06-22 to 2026-12-21.

| Role | Staff | Grooms | Baths | Nail services |
|---|---|---|---|---|
| Groomer | 9 (ids 156567, 156572, 156573, 156574, 156580, 163632, 170842, 199378, 260110) | 2,776 | 880 | 34 |
| Bather | 4, of whom 3 active (156575, 156578, 277387) | 0 | 416 | 477 |
| Reception | 1, now deleted | 0 | 2 | 152 |

| Rule | Evidence |
|---|---|
| A groom needs a groomer | No bather did a groom |
| Every groomer takes every size | Each of the 9 did small through XL or XXL grooms |
| Baths are shared | Groomers did 880; one bather (156575) did 365 |
| Nails go to bathers | Two bathers (156578, 277387) do almost only nails |
| No service is tied to one person | Nothing in the data restricts a service to a named groomer |

## 5. What the agent must ask

| # | Question | Why | Needed |
|---|---|---|---|
| 1 | About how much does the dog weigh? | The only thing price and duration depend on | Always |
| 2 | A full haircut, a bath with no haircut, or only nails? | Picks the family | Always |
| 3 | What breed? | A default guess when the customer is unsure; not for price | If unsure |
| 4 | Any matting? When was the last groom? | For the "may cost more" line and a note to the shop; there is no fixed price | Optional |
| 5 | One dog or more? | One service per dog | Optional |

Quoting, from what the data supports: the listed price for the weight band, said as "from $X", with one line that matting, behaviour or special cuts can add to it on the day. Near a band edge, give both prices. With no weight, give the family's range ($80 to $180 groom, $45 to $120 bath) and do not book a tier.

## 6. Gaps

| A customer may ask | What the data has |
|---|---|
| Vaccination or paperwork rules | Nothing |
| Puppies, seniors, anxious or aggressive dogs | Nothing |
| Cats | No cat service; 2 cats among 11,090 pets |
| Breed-specific cuts, hand stripping, styles | Nothing beyond "full haircut" |
| What matting costs | A $40 fee line used 4 times; no rule |
| Deposit, prepayment, cancellation and no-show policy | A -$25 prepay line and a $25 no-show fee; no rule text |
| Discounts, packages, memberships, multi-dog price | None in the catalog |
| Pick-up time, waiting, express service | Only the service duration |
| Whether XXL dogs can have the medicated bath | The add-on is named "Large or XL" |
| Which service a given lead wanted | Not on the lead record; learned in the conversation |
| Tipping, payment methods, products used | Nothing |

For all of these the agent should say the shop will confirm, or hand off.

## What to change in the plan

| Plan section | Change |
|---|---|
| 1.5 Tools: `get_service_prices(service)` | Make it `get_service_prices(family, weight_lbs)`, reading `services.yaml`. It returns the service, price, duration, what it includes and the add-ons allowed with it. With no weight it returns the family's range and a flag that the tier is unknown |
| 1.5 Tools: `book_slot(token, staff, start, service)` | Take a service key from `services.yaml`. Code refuses a groom assigned to a bather. Length comes from the catalog duration |
| 1.5 Price rule (decided 2026-12-22: listed price only, as "from $X"; unknown service or size means the shop confirms and the agent hands off) | The catalog holds one price per weight band and 98% of rows are charged at it, so "from $X" can use the catalog price of the band; no lower real price exists. One point for the user: service and size are unknown for every lead at the start, so a hand-off on "unknown" would end every conversation. Suggested reading of the rule: the agent first asks weight and haircut-or-bath, then quotes; it hands off only if the customer cannot say, or asks something in the gaps list |
| 1.3 Step 3 and 1.5 `get_lead_card` | "Service asked for" is unknown for every lead at the start. The first timed message should not name a service; the card gets `wanted_service` once the conversation settles it |
| New: intake questions | The conversation prompt carries the questions of section 5, in that order, and stops asking once weight and family are known. `intake_questions` in `services.yaml` |
| 1.8 Simulator persona | Code gives each simulated customer a hidden "wanted service": family drawn from `first_visit.by_coat_group` (or `by_weight` when no breed), tier from the pet's weight, add-ons from `addon_rate`. When the lead has no pet on file, code draws a weight band from `by_weight`. The persona also knows the weight and reveals it only when asked |
| 1.8 Coverage | Add service coverage to the 20: at least one groom, one bath, one nails-only, one dog near a band edge, one owner who does not know the weight |
| 1.7 Guardrails | Add: a quoted price must equal a catalog price for a named service or add-on; a booking's service must exist in the catalog; no add-on marked `staff` or `fee` is offered |
| 1.11 Content and files | Add `shops/liberty-dog-spa/services.yaml` to the list |
| 2 Model calls | The catalog is shop data, not customer data: it can go to both agents whole. The simulator gets only the public part (services, prices, what they include), not `first_visit` or `staff_rules` |
| 3 Data notes | Add: prices rose 2026-02 to 2026-04, so price history before 2026-05 is not a guide; the breed field is free text; weight is missing for many open leads |
