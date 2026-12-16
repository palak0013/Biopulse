# BioPulse — SDE Concepts (Hinglish) & Interview Q&A (English)

Yeh file tumhare personal revision/env notes ke liye hai. Isme **SDE Concepts** ko **Hinglish** mein alag rakha gaya hai, aur **Interview Questions + Answers** ko **English** mein alag section mein rakha gaya hai—saath mein **Tech Stack rationale**, **How BioPulse differs from existing projects**, aur **Real Engineering Hygiene Under the Hood**.

---

## PART 1: SDE Concepts (Hinglish Mein)

### 1. Why I Used This Tech Stack
- **FastAPI + Pydantic v2:** FastAPI automatically OpenAPI docs banata hai, dependency injection (`Depends`) clean rakhta hai, aur Pydantic incoming/outgoing data ko type-check aur validate karta hai (jaise `HttpUrl`, length limits, aur `PATCH` mein `exclude_unset=True`).
- **PostgreSQL 16 + SQLAlchemy 2.0:** Real relational data (`users`, `links`, `click_events`), foreign keys, `UNIQUE` constraints, aur SQL aggregations (`COUNT`, `GROUP BY`, `JOIN`) ke liye PostgreSQL aur SQLAlchemy 2.0 strong aur standard combo hai.
- **PyJWT + bcrypt:** Passwords ko plain text mein store nahi kar sakte—`bcrypt` salt ke saath one-way hashing karta hai, aur `PyJWT` stateless bearer tokens se Creator Studio routes ko protect karta hai.
- **Vanilla HTML/CSS/JS:** Over-engineering ke bina `/dashboard` aur `/@{handle}` ko fast, lightweight, aur directly FastAPI se served rakhne ke liye clean vanilla frontend use kiya.
- **Docker + Docker Compose + Pytest:** Environment mismatch (`"mere laptop pe chal raha tha"`) hatane ke liye Docker Compose (`web` + `db` + healthcheck + named volume) aur fast logic verification ke liye `pytest` (`dependency_overrides` ke saath in-memory SQLite) use kiya.

### 2. Why This App Is Different From Existing Link-in-Bio Clones
- **Aam clones sirf static list of buttons dikhate hain:** Unme link kab live hoga ya kab expire hoga iska time-aware control nahi hota. BioPulse mein `starts_at` aur `expires_at` ke basis par links dynamically `scheduled`, `active`, `expired`, ya `disabled` hote hain.
- **Campaign attribution + bot/double-click protection:** Sirf total click count dikhane ke bajay `?src=` campaign tags (`ig_reel`, `yt_short`, `linkedin`, `resume`, ya custom) track hote hain, aur `IP + User-Agent` ka `SHA-256` hash nikal kar 5-second window mein duplicate clicks deduplicate kiye jaate hain.
- **Slug rotation without losing analytics:** Agar koi short URL (`/r/{slug}`) leak ho jaye ya rotate karna ho, toh naya slug banate hi purana `404` deta hai, par purani click history `link.id` ke saath safe rehti hai.

### 3. Core Backend, Database & API Concepts
- **`302 Found` vs `301 Moved Permanently`:** `301` browser ko permanently redirect cache karne bol sakta hai, jisse baad ke clicks backend pe nahi aate aur expired/paused link bhi open ho sakta hai. `302` temporary redirect hai, isliye har click `/r/{slug}` se route hota hai.
- **Query-Time Scheduling (No Cron Jobs):** Background cron job chalane ke bajay request ke waqt current UTC time ko `starts_at` aur `expires_at` se compare karke status calculate karte hain. Isse background worker lag ya missed runs ka risk kam hota hai.
- **UTC Normalization & `offset-naive` vs `offset-aware`:** Timestamps ko UTC mein handle karte hain. SQLite mein tests chalate waqt `DateTime(timezone=True)` se wapas aane wale datetimes kabhi-kabhi `tzinfo=None` (`offset-naive`) hote hain, jabki `datetime.now(timezone.utc)` `offset-aware` hota hai. Dono ko compare karne se pehle `_ensure_utc()` se normalize karna padta hai taaki `TypeError` na aaye.
- **Privacy-Safe Visitor Fingerprinting (`SHA-256` + 5s Window):** Raw IP address store karne ke bajay `IP + User-Agent` ko SHA-256 hash mein convert karte hain aur check karte hain ki kya same `link_id` aur `visitor_hash` ka click pichhle 5 seconds mein aaya tha.
- **Slug Rotation (`link.id` vs `link.slug`):** Internal primary key `link.id` fixed rehti hai aur `click_events.link_id` usko point karti hai. `/links/{id}/regenerate` se `slug` badalne par purana slug `404` deta hai, lekin analytics preserved rehti hai.
- **Auth & Ownership (`401` vs `403` / IDOR Check):** `401` ka matlab authentication fail (missing/invalid/expired token ya wrong password). `403` ka matlab user logged-in hai, par kisi aur ke resource (`link.user_id != current_user.id`) ko access/modify/delete karne ki koshish kar raha hai.
- **SQL Aggregations (`GROUP BY` & `JOIN`):** Analytics mein total clicks, last 24h clicks, aur `source_tag` breakdown ke liye SQL queries use hoti hain instead of loading raw rows into Python loops.

### 4. Real Engineering Hygiene Under the Hood
- **Relational Schema, Constraints & Indexes:** `users`, `links`, aur `click_events` ke beech foreign keys + `ondelete="CASCADE"`, `handle` aur `slug` par `UNIQUE` constraints, aur lookup/timestamp columns (`handle`, `slug`, `link_id`, `visitor_hash`, `clicked_at`) par indexes hone chahiye. *(Note: Agar tum schema ko aur granular dikhana chahte ho toh profile metadata ke liye `bio_profiles` table ya `users` ke normalized columns design-wise explain kar sakte ho.)*
- **Automated Tests (`Pytest`):** Active vs scheduled vs expired time windows, duplicate handle (`409`) aur invalid credentials (`401`), cross-user ownership (`403`), `302` redirects + 5s deduplication, aur slug regeneration + analytics continuity ko `pytest` se automatically verify kiya gaya hai.
- **Honest Engineering Trade-Offs:**
  - **SQL aggregation vs. Redis/caching or background worker:** Current scale par direct SQL aggregation + synchronous `302` flow simple, consistent, aur easy to debug hai—isliye extra infrastructure (Redis/Celery/Kafka) add nahi kiya.
  - **What breaks at 100,000 concurrent clicks:** Har redirect par synchronous DB write + deduplication query chalegi, jisse DB connection pool/write latency bottleneck ban sakti hai, shared IPs par collision ho sakta hai, aur single-instance rate/burst traffic mein p99 latency badh sakti hai.

---

## PART 2: Interview Questions & Answers (English)

### Q1. How is BioPulse different from a standard link-in-bio clone?
**Answer:**  
Most basic clones just render a static list of URLs and increment a counter. BioPulse adds time-window scheduling (`starts_at` and `expires_at`) evaluated dynamically at request time, campaign source tracking (`?src=`), SHA-256 visitor hashing with a 5-second deduplication window, and slug rotation (`/r/{slug}`) that invalidates the old short URL while keeping click history attached to `link.id`.

### Q2. Why did you choose FastAPI, SQLAlchemy, and PostgreSQL for this project?
**Answer:**  
FastAPI gives clean dependency injection, automatic request/response validation via Pydantic v2, and built-in OpenAPI documentation. PostgreSQL with SQLAlchemy 2.0 provides strong relational integrity—foreign keys, `UNIQUE` constraints on handles and slugs, indexes on lookup/timestamp fields, and server-side `GROUP BY` and `JOIN` aggregations for analytics.

### Q3. Why return HTTP `302` instead of `301` on `/r/{slug}`?
**Answer:**  
A `301` redirect can be cached permanently by browsers, which would bypass the backend on future visits—breaking click attribution and allowing paused or expired links to keep resolving from browser cache. A `302` temporary redirect ensures requests hit the redirect service so status checks and click tracking remain accurate.

### Q4. How does time-based link scheduling work, and why avoid a cron job?
**Answer:**  
Instead of running a background cron job to mutate link statuses on a schedule, BioPulse evaluates `is_active`, `starts_at`, and `expires_at` against the current UTC timestamp at query/request time. This avoids background scheduler lag or missed jobs and guarantees real-time accuracy for both `/public/{handle}` and `/r/{slug}`. The API also validates that `expires_at` is later than `starts_at` (`400 Bad Request`).

### Q5. How do you handle click deduplication and visitor privacy?
**Answer:**  
On a redirect request, the service builds a fingerprint from client IP and `User-Agent`, hashes it with SHA-256 so raw IP addresses are not stored in plain text, and checks whether a `ClickEvent` for that same `link_id` and `visitor_hash` already occurred within the last 5 seconds. If so, the duplicate click is skipped.

### Q6. What happens when a creator regenerates a link's slug?
**Answer:**  
`ClickEvent` records reference `link.id` rather than `link.slug`. Regenerating a slug replaces `link.slug` with a new unique value, so requests to the old `/r/{old_slug}` return `404 Not Found`, while all historical click counts and source breakdowns remain intact.

### Q7. How do you differentiate `401` and `403`, and prevent IDOR?
**Answer:**  
`401 Unauthorized` indicates failed or missing authentication (invalid credentials, missing token, or expired/invalid JWT). `403 Forbidden` indicates the caller is authenticated, but does not own the target resource (`link.user_id != current_user.id` or accessing another handle's private routes). Every mutation and private read enforces explicit ownership checks.

### Q8. Why use in-memory SQLite in Pytest when PostgreSQL is used with Docker?
**Answer:**  
Overriding `get_db` with an in-memory SQLite engine lets `pytest` run fast, isolated tests without touching a live PostgreSQL instance or leaving test state behind. Because SQLite handles timezones differently than PostgreSQL `TIMESTAMPTZ`, normalizing datetimes with a UTC helper (`_ensure_utc`) keeps comparisons safe across both environments.

### Q9. Why use direct SQL aggregation instead of caching or a background worker, and what would break at 100,000 simultaneous clicks?
**Answer:**  
For an application of this scope, direct SQL aggregation keeps the architecture simple, consistent, and easy to reason about without introducing extra distributed moving parts. However, if **100,000 users clicked at once**, synchronous database writes on every redirect, deduplication lookups on `click_events`, and connection pool saturation would become primary bottlenecks—alongside potential shared-IP collisions and higher tail latency. To scale for that load, I would cache hot active slugs/metadata in Redis, buffer or asynchronously ingest click events via a queue/batch writer, and tune indexing and connection pooling.
