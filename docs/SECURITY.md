# ReceiptIQ — Security Architecture & Threat Model

## 1. Security Controls Overview

ReceiptIQ implements defense-in-depth across authentication, multi-tenant authorization, untrusted file ingestion, financial data exports, and runtime configuration:

| Control Domain | Implementation | Source Location |
| :--- | :--- | :--- |
| **Password Hashing** | `bcrypt` with automatic per-password random salt generation (`bcrypt.gensalt()`). Passwords require $\ge 8$ characters; hashes are never serialized in `UserResponse`. | `app/core/security.py`, `app/schemas/user.py` |
| **JWT Authentication** | HS256 signed JWTs carrying `sub` (User UUID), `iat`, `exp`, and `type="access"`. Accepted via `Authorization: Bearer <token>` or `HttpOnly` cookie `receiptiq_access_token`. | `app/core/security.py`, `app/api/deps.py` |
| **Production Secret Enforcement** | Startup `@model_validator` aborts boot when `ENVIRONMENT=production` if `DEBUG=True`, `SECRET_KEY` uses the dev default or is $<32$ characters, or `POSTGRES_PASSWORD` uses the dev default. | `app/core/config.py` |
| **Auth Brute-Force Rate Limiting** | Sliding-window per-IP rate limiter (`check_auth_rate_limit`) on `/api/v1/auth/login` and `/api/v1/auth/register` returning `429 Too Many Requests` with `Retry-After: 60`. | `app/api/v1/auth.py` |
| **Strict Tenant Isolation** | Every receipt, OCR, extraction, review, duplicate scan, category assignment, analytics query, and export filters on `Receipt.user_id == current_user.id`. Cross-tenant requests return `404 Not Found` to prevent ID enumeration. | `app/api/v1/receipts.py`, `app/services/*.py` |
| **Duplicate Detection Privacy** | SHA-256, perceptual dHash, and metadata duplicate scans filter strictly by `Receipt.user_id == owner_id` so uploading a file never reveals whether another tenant uploaded the same document. | `app/services/duplicates.py` |
| **Untrusted File Validation** | Inspects canonical magic-byte signatures (`JPEG`, `PNG`, `PDF`) rather than client MIME headers or extensions; enforces 15 MB size limit, $10000 \times 10000$ px dimension limit, 50 MP Pillow decompression-bomb ceiling, and 10-page unencrypted PDF limit. | `app/services/storage.py` |
| **Path Traversal Prevention** | Client filenames are stripped to alphanumeric basenames; disk storage uses generated `<receipt_uuid>/<random_uuid>.<ext>` paths; `read_file()` verifies `target.resolve().is_relative_to(base.resolve())`. | `app/services/storage.py` |
| **CSV Formula-Injection Protection** | `sanitize_csv_text()` prefixes any untrusted text field starting with `=`, `+`, `-`, `@`, `\t`, or `\r` (including after leading whitespace) with `'` to prevent CWE-1236 spreadsheet execution. | `app/services/exports.py` |
| **HTTP Security Headers & Envelope Limit** | `SecurityHardeningMiddleware` sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, and enforces a `Content-Length` ceiling (`413 Payload Too Large`). | `app/main.py` |
| **Container Privilege Drop** | Backend Dockerfile creates and runs as non-root user `appuser` (UID `10001`). | `apps/backend/Dockerfile` |

---

## 2. Threat Model & Mitigations

1. **Cross-Tenant Data Access / IDOR (Insecure Direct Object Reference)**
   - *Threat*: Authenticated Tenant B attempts to read, download, modify, approve, reject, or view audit logs of Tenant A's receipt by guessing or supplying Tenant A's `receipt_id`.
   - *Mitigation*: Every query combines `Receipt.id == receipt_id` with `Receipt.user_id == current_user.id`. Unauthorized access returns `404 Not Found`. Verified by `tests/test_isolation.py` and `tests/test_analytics_exports.py`.
2. **Cross-Tenant Duplicate Oracle Attack**
   - *Threat*: Tenant B uploads a known invoice image and queries `/duplicates` to discover if Tenant A has processed the same invoice.
   - *Mitigation*: `DuplicateDetectionService.find_duplicates` scopes all SHA-256, dHash, and metadata queries to `Receipt.user_id == owner_id`. Verified by `test_duplicate_privacy_cross_tenant_no_leak`.
3. **Malicious File Upload (Polyglots, Decompression Bombs, Path Traversal)**
   - *Threat*: Attacker uploads an executable renamed to `.jpg`, a corrupt image, a 200-megapixel zip/image bomb, or a filename like `../../etc/passwd`.
   - *Mitigation*: Magic-byte inspection, two-pass Pillow `img.verify()` + dimension checks, `Image.MAX_IMAGE_PIXELS = 50_000_000`, UUID-based storage paths outside any static web root, and `is_relative_to` boundary verification on file reads.
4. **Spreadsheet Formula Injection (CSV Export)**
   - *Threat*: A receipt contains a merchant name or address starting with `=CMD|' /C calc'!A0` or `+SUM(...)` which executes when an accountant opens the exported CSV in Excel.
   - *Mitigation*: All text columns in `receipts.csv` and `summary.csv` pass through `sanitize_csv_text()`. Verified by `test_exports_csv_json_summary_and_formula_injection_protection`.

---

## 3. Remaining Security Limitations & Operational Risks

ReceiptIQ does not claim a formal security certification (such as SOC 2 or ISO 27001). Operators deploying ReceiptIQ must account for the following known limitations:

1. **In-Memory Rate Limiter Scope**: The authentication rate limiter (`_AUTH_ATTEMPTS` in `app/api/v1/auth.py`) is stored in process memory. In a multi-worker Uvicorn deployment, rate-limit counters are per-worker process rather than globally shared, and rely on `request.client.host` (requiring a trusted reverse proxy in production).
2. **Frontend Token Storage**: The React SPA stores the JWT in `localStorage` (for `Authorization: Bearer` headers) in addition to the backend setting an `HttpOnly` (`SameSite=Lax`) cookie. While the backend escapes JSON responses and React escapes JSX by default, any third-party script XSS vulnerability could access `localStorage`.
3. **Stateless JWT Revocation**: Logout deletes the `HttpOnly` cookie and clears `localStorage`, but already-issued JWTs remain cryptographically valid until their `exp` timestamp (`ACCESS_TOKEN_EXPIRE_MINUTES`) unless the user account is deactivated (`is_active=False`, which is checked on every request in `get_current_user`).
4. **TLS Termination**: The backend container serves HTTP on port 8000; TLS (HTTPS) termination must be provided by an upstream reverse proxy (e.g., Nginx, Caddy, or cloud load balancer) in production.
