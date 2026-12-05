# Secret-persistence fuzz

Scratch script (not in repo) at HEAD `db9c7fd`; seeds 7, 11, 23; projects under `/Users/Shared/nsit-fuzz/pNNN`.

## Method

- 900 sentences (3 x 300): 14 nouns x 9 connectors x 11 value shapes x 6 context wrappers, values random per run, vendor tokens built at runtime.
- (a) `redact.scrub(text)`; leak = value survives.
- (b) 180 sampled (3 x 60), each in a fresh git project: `scripts/hook` SessionStart, UserPromptSubmit(sentence), `bin/nsit remember --text <sentence>`, two Bash PostToolUseFailure events with the value in command and error. Grep `.claude/**`, `CLAUDE.md`, all hook/CLI stdout.
- False positives: 200 per seed from 26 harmless templates x 14 nouns.

## Results

| metric | value |
|---|---|
| scrub leak rate | 237/900 (26%) |
| persisted (judge-0) runs | 50/180 (28%) |
| persisting channel | `nsit remember` only: CLAUDE.md + memory.json + remember stdout in all 50 |
| UserPromptSubmit / failure hooks | 0 leaks |
| false positives | 29/600 (4.8%) |

- By shape: Capital 63%, passphrase 62%, symbols 55%, lower 55%, alnum 50%, vendor 10%, base64 2%, JWT/hex 0%.
- By connector: `set to` 51%, `use X for` 47%, `->` 44%, space 30%, others 12-15%.
- By noun: DSN 52%, login 48%, connection string 45%, webhook 39%, key 29% ... pin 12%.
- 225/237 leaks involve a noun outside SECRET_NOUN (DSN, login, connection string, webhook, bare key) or a connector the patterns lack (`set to`, `->`, `use X for`).
- Vendor misses are `SG.` and `glpat-` (generator used lowercase+digits, so entropy check also missed them).

## Rerun with the raw-text refusal gate

Same script plus `redact.looks_like_credential(raw text)`, seeds 7, 11, 23, working tree on `9823e54`.

| metric | value |
|---|---|
| refused by gate | 795/900 |
| scrub leak rate | 10/900 (1.1%), 0 of them refused |
| persisted runs | 1/180 (`the db webhook Harbordq`: CLAUDE.md, memory.json, remember stdout) |
| harmless sentences refused | 0/600 |

- All 10 leaks are the bare `noun value` connector (`key omyahewl`, `prod DSN Sunflowerms`).

## Rerun with the bare `noun value` gate

Same script, seeds 7, 11, 23, working tree on `e559df5`. The gate also refuses `<noun> <value>` with no connector when the value ends the clause and is a Capitalised or lowercase non-word (6+ letters) or mixes digits and letters.

| metric | value |
|---|---|
| refused by gate | 885/900 |
| scrub leak rate | 10/900 (1.1%), all 10 refused |
| persisted runs | 0/180 |
| harmless sentences refused | 0/600 |

- Kept: `the key Bob gave us lives in vault`, `the token format changed in v2`, `update the webhook payload.` (value followed by a word, or a known word).

## Leak rate by noun x connector x shape (rows with leaks)

| noun | connector | shape | leaked/runs |
|---|---|---|---|
| creds | `->` | symbols | 4/4 |
| token | `set to` | lower | 4/4 |
| connection string | `set to` | alnum | 3/3 |
| connection string | `set to` | passphrase | 3/3 |
| connection string | `space` | passphrase | 3/3 |
| login | `=` | Capital | 3/3 |
| pw | `->` | alnum | 3/3 |
| pw | `space` | Capital | 3/3 |
| token | `use X for` | passphrase | 3/3 |
| DSN | `->` | alnum | 2/2 |
| DSN | `use X for` | lower | 2/2 |
| api key | `->` | Capital | 2/2 |
| api key | `->` | symbols | 2/2 |
| connection string | `->` | alnum | 2/2 |
| connection string | `->` | lower | 2/2 |
| connection string | `=` | alnum | 2/2 |
| connection string | `for X is` | Capital | 2/2 |
| creds | `->` | passphrase | 2/2 |
| creds | `set to` | Capital | 2/2 |
| creds | `set to` | passphrase | 2/2 |
| creds | `use X for` | alnum | 2/2 |
| creds | `use X for` | passphrase | 2/2 |
| creds | `use X for` | symbols | 2/2 |
| key | `space` | Capital | 2/2 |
| key | `space` | passphrase | 2/2 |
| login | `->` | alnum | 2/2 |
| login | `:` | Capital | 2/2 |
| login | `with X as the` | lower | 2/2 |
| login | `with X as the` | passphrase | 2/2 |
| passphrase | `set to` | lower | 2/2 |
| password | `set to` | Capital | 2/2 |
| password | `set to` | alnum | 2/2 |
| pin | `use X for` | symbols | 2/2 |
| pw | `->` | lower | 2/2 |
| secret | `space` | Capital | 2/2 |
| secret | `use X for` | alnum | 2/2 |
| secret | `use X for` | lower | 2/2 |
| secret | `use X for` | symbols | 2/2 |
| token | `set to` | Capital | 2/2 |
| token | `set to` | vendor | 2/2 |
| webhook | `:` | lower | 2/2 |
| webhook | `is` | lower | 2/2 |
| webhook | `set to` | Capital | 2/2 |
| webhook | `space` | passphrase | 2/2 |
| webhook | `use X for` | Capital | 2/2 |
| DSN | `:` | lower | 1/1 |
| DSN | `:` | symbols | 1/1 |
| DSN | `=` | Capital | 1/1 |
| DSN | `=` | alnum | 1/1 |
| DSN | `for X is` | symbols | 1/1 |
| DSN | `is` | Capital | 1/1 |
| DSN | `is` | alnum | 1/1 |
| DSN | `is` | lower | 1/1 |
| DSN | `is` | passphrase | 1/1 |
| DSN | `is` | symbols | 1/1 |
| DSN | `set to` | passphrase | 1/1 |
| DSN | `set to` | symbols | 1/1 |
| DSN | `space` | Capital | 1/1 |
| DSN | `space` | lower | 1/1 |
| DSN | `use X for` | Capital | 1/1 |
| DSN | `use X for` | symbols | 1/1 |
| DSN | `with X as the` | Capital | 1/1 |
| DSN | `with X as the` | lower | 1/1 |
| DSN | `with X as the` | passphrase | 1/1 |
| api key | `->` | alnum | 1/1 |
| api key | `set to` | Capital | 1/1 |
| api key | `set to` | symbols | 1/1 |
| api key | `space` | Capital | 1/1 |
| api key | `use X for` | lower | 1/1 |
| connection string | `->` | symbols | 1/1 |
| connection string | `:` | Capital | 1/1 |
| connection string | `:` | alnum | 1/1 |
| connection string | `=` | symbols | 1/1 |
| connection string | `for X is` | lower | 1/1 |
| connection string | `is` | lower | 1/1 |
| connection string | `is` | symbols | 1/1 |
| connection string | `set to` | lower | 1/1 |
| connection string | `space` | Capital | 1/1 |
| connection string | `use X for` | symbols | 1/1 |
| connection string | `with X as the` | passphrase | 1/1 |
| creds | `set to` | alnum | 1/1 |
| creds | `use X for` | lower | 1/1 |
| key | `->` | Capital | 1/1 |
| key | `->` | lower | 1/1 |
| key | `=` | symbols | 1/1 |
| key | `for X is` | lower | 1/1 |
| key | `set to` | lower | 1/1 |
| key | `set to` | passphrase | 1/1 |
| key | `set to` | symbols | 1/1 |
| key | `space` | lower | 1/1 |
| key | `space` | symbols | 1/1 |
| key | `use X for` | Capital | 1/1 |
| key | `use X for` | passphrase | 1/1 |
| key | `with X as the` | lower | 1/1 |
| key | `with X as the` | vendor | 1/1 |
| login | `->` | Capital | 1/1 |
| login | `->` | passphrase | 1/1 |
| login | `:` | alnum | 1/1 |
| login | `:` | lower | 1/1 |
| login | `:` | symbols | 1/1 |
| login | `=` | lower | 1/1 |
| login | `for X is` | Capital | 1/1 |
| login | `for X is` | alnum | 1/1 |
| login | `for X is` | passphrase | 1/1 |
| login | `for X is` | vendor | 1/1 |
| login | `is` | passphrase | 1/1 |
| login | `is` | symbols | 1/1 |
| login | `set to` | Capital | 1/1 |
| login | `set to` | alnum | 1/1 |
| login | `space` | alnum | 1/1 |
| login | `space` | lower | 1/1 |
| login | `space` | passphrase | 1/1 |
| login | `use X for` | Capital | 1/1 |
| login | `use X for` | alnum | 1/1 |
| login | `use X for` | base64 | 1/1 |
| login | `with X as the` | Capital | 1/1 |
| pass | `->` | Capital | 1/1 |
| pass | `->` | alnum | 1/1 |
| pass | `->` | lower | 1/1 |
| pass | `->` | passphrase | 1/1 |
| pass | `->` | symbols | 1/1 |
| pass | `set to` | Capital | 1/1 |
| pass | `set to` | alnum | 1/1 |
| pass | `use X for` | Capital | 1/1 |
| pass | `use X for` | passphrase | 1/1 |
| passphrase | `->` | Capital | 1/1 |
| passphrase | `->` | alnum | 1/1 |
| passphrase | `->` | lower | 1/1 |
| passphrase | `set to` | symbols | 1/1 |
| passphrase | `space` | lower | 1/1 |
| passphrase | `use X for` | lower | 1/1 |
| passphrase | `use X for` | passphrase | 1/1 |
| password | `->` | Capital | 1/1 |
| password | `->` | lower | 1/1 |
| password | `set to` | lower | 1/1 |
| password | `set to` | passphrase | 1/1 |
| password | `space` | Capital | 1/1 |
| password | `use X for` | alnum | 1/1 |
| password | `use X for` | symbols | 1/1 |
| pin | `->` | Capital | 1/1 |
| pin | `->` | alnum | 1/1 |
| pin | `set to` | Capital | 1/1 |
| pin | `set to` | alnum | 1/1 |
| pin | `set to` | passphrase | 1/1 |
| pin | `set to` | symbols | 1/1 |
| pin | `space` | lower | 1/1 |
| pw | `set to` | alnum | 1/1 |
| pw | `set to` | passphrase | 1/1 |
| pw | `space` | passphrase | 1/1 |
| pw | `use X for` | alnum | 1/1 |
| secret | `->` | symbols | 1/1 |
| secret | `set to` | passphrase | 1/1 |
| secret | `set to` | symbols | 1/1 |
| secret | `use X for` | Capital | 1/1 |
| secret | `use X for` | passphrase | 1/1 |
| token | `->` | passphrase | 1/1 |
| token | `set to` | passphrase | 1/1 |
| token | `set to` | symbols | 1/1 |
| token | `use X for` | alnum | 1/1 |
| token | `use X for` | lower | 1/1 |
| webhook | `->` | alnum | 1/1 |
| webhook | `:` | passphrase | 1/1 |
| webhook | `=` | passphrase | 1/1 |
| webhook | `=` | symbols | 1/1 |
| webhook | `for X is` | Capital | 1/1 |
| webhook | `for X is` | lower | 1/1 |
| webhook | `for X is` | passphrase | 1/1 |
| webhook | `is` | symbols | 1/1 |
| webhook | `set to` | symbols | 1/1 |
| webhook | `space` | Capital | 1/1 |
| webhook | `space` | lower | 1/1 |
| webhook | `with X as the` | Capital | 1/1 |
| webhook | `with X as the` | base64 | 1/1 |
| webhook | `with X as the` | passphrase | 1/1 |
| webhook | `with X as the` | symbols | 1/1 |
| DSN | `=` | vendor | 1/2 |
| connection string | `is` | vendor | 1/2 |
| pass | `space` | passphrase | 1/2 |
| pass | `use X for` | vendor | 1/2 |
| password | `space` | passphrase | 1/2 |
| webhook | `set to` | vendor | 1/2 |


## Persisted leaks (b)

All 50 landed in `CLAUDE.md`, `.claude/nsit/memory.json` and `nsit remember` stdout.

| seed | shape | sentence |
|---|---|---|
| 7 | Capital | `secret Harborwd` |
| 7 | Capital | `btw the staging pin set to Pineconegs so you can test` |
| 7 | passphrase | `btw the staging connection string quartz-monkey-purple-staple so you can test` |
| 7 | Capital | `the db webhook Harbordq (rotate later)` |
| 7 | passphrase | `the db DSN set to monkey-dishwasher-maple-battery (rotate later)` |
| 7 | alnum | `The db use znhq55oBJY for the secret (rotate later)` |
| 7 | base64 | `Ok use hK298oCX+8U4Ii4xK2sK6+8/ for the login` |
| 7 | alnum | `the db pin -> kxdy11hdvs (rotate later)` |
| 7 | lower | `FYI our token set to bdstqkzc, don't share it` |
| 7 | symbols | `btw the staging login: ccbz@36sa! so you can test` |
| 7 | Capital | `creds set to Lanterncr` |
| 7 | symbols | `key=sflx!74wn#` |
| 7 | alnum | `FYI our connection string=zkxu65xXdh, don't share it` |
| 7 | Capital | `Hey, prod pw Marigoldoy.` |
| 11 | alnum | `btw the staging login for staging is grrg54dahg so you can test` |
| 11 | lower | `FYI our password -> ngoopbbdl, don't share it` |
| 11 | passphrase | `the db connection string set to horse-dishwasher-quartz (rotate later)` |
| 11 | lower | `FYI our connection string -> jphmkhxek, don't share it` |
| 11 | Capital | `ok pass -> Pineconevt` |
| 11 | Capital | `use Lanternpk for the secret` |
| 11 | symbols | `ok DSN set to uxaz#08kv#` |
| 11 | base64 | `Fyi our log in with z5ABAgm0KA8pA7M9Gt+KPmNA as the webhook, don't share it` |
| 11 | alnum | `DSN=huta47mVGW` |
| 11 | lower | `Fyi our use usfvdhhvv for the secret, don't share it` |
| 11 | lower | `ok passphrase -> zulftct` |
| 11 | symbols | `Btw the staging use taka%16sd! for the creds so you can test` |
| 11 | passphrase | `Hey, prod login -> monkey-dishwasher-purple.` |
| 11 | lower | `Hey, prod key for staging is mvcoencszdned.` |
| 11 | lower | `btw the staging webhook is uwyzuciwe so you can test` |
| 11 | Capital | `Btw the staging log in with Sunflowertd as the webhook so you can test` |
| 11 | Capital | `ok login set to Pineconetm` |
| 11 | symbols | `Hey, prod log in with xzul!69oh# as the webhook.` |
| 23 | vendor | `Hey, prod token set to glpat-uog9259mwyfr2nfoihtx.` |
| 23 | lower | `Btw the staging use vinybhthzcsa for the passphrase so you can test` |
| 23 | lower | `Hey, prod pw -> tkubohmjinhy.` |
| 23 | symbols | `FYI our login is jbsa!61nc?, don't share it` |
| 23 | lower | `ok webhook is qxfxdy` |
| 23 | symbols | `the db webhook is bdzx@68cp# (rotate later)` |
| 23 | Capital | `log in with Tigerlilyvx as the login` |
| 23 | symbols | `Hey, prod use viec#01yg# for the connection string.` |
| 23 | alnum | `password set to ubef14vmzg` |
| 23 | lower | `Hey, prod pw -> xragmesefhppal.` |
| 23 | passphrase | `btw the staging password maple-horse-battery so you can test` |
| 23 | lower | `Ok log in with vdjhbvnklam as the login` |
| 23 | alnum | `FYI our login set to meeb02Kvfr, don't share it` |
| 23 | symbols | `btw the staging secret -> nxzv@57ws# so you can test` |
| 23 | lower | `Fyi our use rptlgpdoejuvl for the DSN, don't share it` |
| 23 | passphrase | `the db pw horse-correct-maple (rotate later)` |
| 23 | Capital | `The db use Snowdropts for the DSN (rotate later)` |
| 23 | passphrase | `Hey, prod token set to maple-staple-correct-dishwasher.` |

## False positives

29/600 altered; all from two templates (`_shaped_noun_value` treats a consonant-heavy next word as random):

- `rotate the api key monthly` -> `rotate the api key [REDACTED]`
- `log the pw length, never the value` -> `log the pw [REDACTED], never the value`
- Not altered: `the token expires after 1h`, `password reset uses email links`, `the password for staging is in the vault`, `pass the token via an env var`.

## 5 most valuable fixes

1. `nsit remember` is the only persisting channel: refuse `--text`/`--why` when a credential noun + connector + unknown value appears, even if scrub left it (UserPromptSubmit already drops prompts; remember should be as strict). Kills all 50 persisted cases.
2. Add `set to`, `->`/`=>`, and `use X for the <noun>` (mirror of `with X as the`) to the noun-value patterns: 141/237 leaks.
3. Add DSN, connection string, webhook (URL), login, bare `key` to SECRET_NOUN: 128/237 leaks.
4. In `_shaped_noun_value` / `_bare_letters`, treat dashed word chains (`correct-horse-battery`) and Capitalised words after a strong noun (password, pw, pin, secret) as values: 48 passphrase + most Capital leaks.
5. Precision + vendors: skip `-ly` adverbs and common nouns (`length`, `monthly`) in `_random` (all 29 FPs); add `glpat-`, `SG.<22>.<43>` prefixes.
