# Chapter 1: Onboarding, Authentication & Account Security (Exhaustive Manual)

This chapter is the complete, page-by-page, control-by-control reference for entering NexLab, creating an Individual or Institution account, completing email OTP and two-factor authentication (TOTP 2FA), resetting passwords, clearing first-login temporary password gates, handling session expiry and admin impersonation, verifying public certificates, viewing public developer portfolios, and inspecting/forking public playground snapshots.

> **Cookie & Role Architecture:** NexLab uses server-managed **HttpOnly session cookies** paired with a `csrf_access_token` cookie hint checked by `PortalAuthGuard`. Every authenticated account belongs to one of five backend roles, each mapped to its own home dashboard:
>
> | Role | Home Route |
> | :--- | :--- |
> | `platform_admin` | `/admin/dashboard` |
> | `institution_admin` | `/institution/dashboard` |
> | `instructor` | `/instructor/dashboard` |
> | `student` | `/student/dashboard` |
> | `platform_user` | `/practice/dashboard` |

---

## 1. Root Entry Page (`/`)

**Source:** `frontend/app/page.tsx`

### 1.1 Route & Access
- **URL:** `/`
- **Who Can Access:** Public (unauthenticated and authenticated users).
- **Behavior / Redirect:** Immediately executes a server-side redirect (`redirect('/login')`) to **`/login`**.

### 1.2 UI Controls, Fields & Options
There are **no** interactive controls, forms, or buttons on `/`; it exists solely to route visitors to the sign-in screen.

### 1.3 Step-by-Step Playbook
1. Open the NexLab root URL in your browser.
2. You are automatically redirected to `/login`.

### 1.4 Error States & Troubleshooting
| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| Browser stays on a blank or error page instead of redirecting | Frontend server unavailable or reverse proxy issue. | Wait a few seconds and refresh, or navigate directly to `/login`. |

---

## 2. Sign In Page (`/login`)

**Source:** `frontend/app/(auth)/login/page.tsx`

### 2.1 Route & Access
- **URL:** `/login` (also supports optional `?next=/relative/path` return URL)
- **Who Can Access:** Public (unauthenticated users; authenticated users may also visit `/login` to sign in as another account).
- **Post-Login Redirect Rules:**
  - If a valid `?next=` query parameter is present, NexLab redirects there after login. To prevent open-redirect attacks and auth loops, `?next=` is accepted **only** if it starts with `/` (not `//`), contains no `\` or ASCII control characters (`\u0000–\u001f`, `\u007f`), resolves to the same origin, and does **not** point to `/login`, `/login/*`, `/register`, or `/register/*`.
  - Otherwise, NexLab routes you to your role's home dashboard (`ROLE_ROUTES` table above; fallback `/practice/dashboard`).

### 2.2 Every UI Control, Field & Option

#### Left Showcase Pane *(hidden at viewport widths `<= 1080px`)*
| Element | Exact Label / Content | Interactive? | Notes |
| :--- | :--- | :--- | :--- |
| Brand Header | `NexLab` · `Learn · Experiment · Grow` · pill `For Students, Educators & Institutions` | No | Brand identity and audience badge. |
| Hero & Features | `Practice Today / Build Tomorrow` + 4 feature cards: `Interactive Coding Labs`, `Hands-on Experiments`, `Track Your Progress`, `Learn Collaboratively` | No | Decorative overview cards. |
| Bottom Metrics Bar | Fetches `/platform/public-stats`. If `active_students >= 100`, displays `Active Students`, `Experiments` (if `> 0`), `Institutions` (if `> 0`), plus `AI` (`Guided Code Mastery`). Otherwise displays `13+` (`Languages & Sandboxes`), `Live` (`Proctored Lab Sessions`), and `AI` (`Guided Code Mastery`). | No | Values `>= 1000` are abbreviated (`K+`). Missing values render as `—`. |

#### Right Authentication Form (`Welcome back`)
| Control / Field | Exact Label | Type / HTML Attrs | Placeholder | Validation Rules & Default | Required? | Action / Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Email** | `Email` | `input[type="email"]`, `id="login-email"`, `name="email"`, `autoComplete="username"` | `student@nexlab.demo` | Trimmed on submit. Pre-populated from `localStorage.getItem('nexlab_remembered_email')` on mount if previously saved. | Yes | Stores user email for sign-in. |
| **Password** | `Password` | `input[type="password" \| "text"]`, `id="login-password"`, `name="password"`, `autoComplete="current-password"` | `••••••••` | Must be non-empty on submit. | Yes | Stores user password. |
| **Show / Hide Password** | `aria-label="Show password"` / `"Hide password"` | Button (eye icon) | — | Toggle | No | Switches password input between masked (`password`) and visible (`text`). |
| **Remember me** | `Remember me` | `input[type="checkbox"]` | — | Checked (`true`) by default. | No | **Checked:** saves email to `localStorage['nexlab_remembered_email']` on submit. **Unchecked:** removes `nexlab_remembered_email` from `localStorage`. *(Does not store your password.)* |
| **Forgot password?** | `Forgot password?` | Button (text link) | — | Always enabled | No | Opens the **Reset your password** modal pre-filled with the trimmed value of the `Email` field. |
| **Authenticator 6-Digit Code** *(shown only after server responds `mfa_required`)* | `Authenticator 6-Digit Code` | `input[type="text"]`, `id="login-totp"`, `name="totp_code"`, `inputMode="numeric"`, `autoComplete="one-time-code"`, `maxLength={6}`, `autoFocus` | `000000` | Strips non-digits automatically (`\D`), capped at 6 digits. Must be **exact length 6** before submitting. | Yes (when MFA active) | Submits `totp_code` alongside email and password to complete 2FA login. |
| **Submit Button** | `Sign In` (changes to `Verify & Sign In` when MFA is active; `Signing in…` while loading) | `button[type="submit"]`, `id="signInBtn"` | — | Disabled while `loading === true`. | — | Calls `authService.login()`. Handles `mfa_required`, sets auth store, redirects to safe `?next=` or role home. |
| **Create Account Link** | `New to NexLab?` → `Create account →` | Link (`href="/register"`) | — | — | — | Navigates to `/register` (Individual tab). |
| **Register Institution Link** | `Registering an institution?` → `Register institution →` | Link (`href="/register?type=institution"`) | — | — | — | Navigates to `/register?type=institution` (Institution tab). |

#### Forgot Password Modal (`role="dialog"`, 3 Steps: `email` → `otp` → `done`)
| Step | Control / Field | Exact Label | Type / Placeholder | Validation & Rules | Action / Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **All** | **Close (`×`)** | `aria-label="Close"` | Button | — | Closes modal (also closes when clicking backdrop). |
| **Step 1: `email`** (`Reset your password`) | **Account email** | `Account email *` | `input[type="email"]`, `id="reset-email"`, placeholder `you@example.com`, `autoFocus` | Trimmed; must be non-empty. | Pre-filled with main login email. |
| **Step 1: `email`** | **Cancel** | `Cancel` | Button | — | Closes modal. |
| **Step 1: `email`** | **Send reset code** | `Send reset code` (while loading: `Sending…`) | `button[type="submit"]` | Disabled while sending. | Calls `authService.requestPasswordReset(email)`. Sends 6-digit OTP & notifies admin as backup. Advances to Step 2 **only if `res.otp_sent` is true**. |
| **Step 2: `otp`** (`Enter reset code`) | **6-digit verification code** | `6-digit verification code *` | `id="reset-otp"`, `inputMode="numeric"`, `maxLength={6}`, placeholder `000000`, `autoFocus` | Strips non-digits; exact length **6** required. | Code emailed to the user. |
| **Step 2: `otp`** | **New password** | `New password *` | `id="reset-new-pw"`, `type="password" \| "text"`, placeholder `8+ chars, uppercase, lowercase, number` | Minimum **8 characters**, at least **1 uppercase (`A–Z`)**, **1 lowercase (`a–z`)**, and **1 number (`0–9`)**. | Sets new password. |
| **Step 2: `otp`** | **Show / Hide Password** | `aria-label="Show password"` / `"Hide password"` | Button (eye icon) | Toggle | Toggles visibility for **both** `New password` and `Confirm new password`. |
| **Step 2: `otp`** | **Confirm new password** | `Confirm new password *` | `id="reset-confirm-pw"`, placeholder `Re-enter new password` | Must exactly match `New password`. | Confirmation input. |
| **Step 2: `otp`** | **← Change email** | `← Change email` | Button | — | Returns to Step 1 (`email`) and clears `resetError`. |
| **Step 2: `otp`** | **Cancel** | `Cancel` | Button | — | Closes modal. |
| **Step 2: `otp`** | **Reset password** | `Reset password` (while loading: `Updating…`) | `button[type="submit"]` | Disabled if sending, OTP length `!= 6`, `New password` empty, or passwords do not match. | Calls `authService.resetPassword(email, otp, newPw)`. Pre-fills login `Email` field and advances to Step 3 (`done`). |
| **Step 3: `done`** (`Password updated`) | **Back to sign in** | `Back to sign in` | Button | — | Closes modal so you can sign in with your new password. |

### 2.3 Step-by-Step Playbooks

#### Playbook A: Standard Role-Based Login
1. Go to `/login`.
2. Enter your registered email in **Email** (if you checked **Remember me** previously, it is already filled).
3. Enter your password in **Password**. Click the eye icon if you want to verify what you typed.
4. Leave **Remember me** checked to remember your email on this browser (uncheck on shared/lab computers).
5. Click **Sign In**.
6. NexLab authenticates your credentials and automatically redirects you to your role dashboard (or the safe `?next=` URL if you arrived from a protected link).

#### Playbook B: Two-Factor Authentication (TOTP 2FA) Login
1. Enter your **Email** and **Password** and click **Sign In**.
2. If 2FA is enabled on your account, the **Authenticator 6-Digit Code** field appears and auto-focuses, and the submit button changes to **Verify & Sign In**.
3. Open your authenticator app (Google Authenticator, Authy, 1Password, etc.) and read the current 6-digit code.
4. Type the 6 digits into **Authenticator 6-Digit Code** (non-digits are automatically stripped).
5. Click **Verify & Sign In**.

#### Playbook C: Forgot / Reset Password (Self-Service OTP)
1. On `/login`, click **Forgot password?**.
2. Enter your **Account email** and click **Send reset code**.
3. Check your inbox for the 6-digit verification code. *(Note: The system also notifies your administrator as a backup if email OTP cannot be sent.)*
4. When the **Enter reset code** step appears, enter the **6-digit verification code**.
5. Enter a **New password** (8+ characters, with uppercase, lowercase, and a number) and repeat it in **Confirm new password**.
6. Click **Reset password**.
7. On the **Password updated** confirmation screen, click **Back to sign in**. Your email is already pre-filled in the login form.

### 2.4 Error States & Troubleshooting
| Exact Error Message | Trigger / Cause | Resolution |
| :--- | :--- | :--- |
| `Please enter both your email and password.` | Submitted with empty email or password. | Fill in both fields before clicking **Sign In**. |
| `Please enter the 6-digit code from your authenticator app.` | MFA step is active but fewer than 6 digits were entered. | Enter the full 6-digit TOTP code from your authenticator app. |
| `Cannot reach the NexLab server. It may be restarting — wait a few seconds and try again.` | Network error, `ERR_NETWORK`, `ECONNABORTED`, or no HTTP status returned. | Check internet connection or wait 10–30 seconds and retry. |
| `The server is temporarily unavailable (HTTP {status}). This is not a password problem — please retry shortly.` | Backend returned HTTP `5xx` (e.g., 502, 503, 530). | Do **not** reset your password; wait a moment and try signing in again. |
| `Too many login attempts. Please wait a minute and try again.` *(or server message)* | HTTP `429` rate limit triggered. | Wait 60 seconds before attempting to sign in again. |
| `Login failed. Please verify your credentials and try again.` *(or server message)* | HTTP `401` or `403` (wrong email/password, invalid TOTP, or suspended account). | Double-check credentials or TOTP clock sync; use **Forgot password?** if needed. |
| `Please enter your email address.` | Reset modal Step 1 submitted empty. | Enter the email associated with your NexLab account. |
| `Could not submit password reset request. Please try again.` | Reset request API failed. | Retry in a moment or contact your administrator. |
| `Enter the 6-digit verification code sent to your email.` | Reset modal Step 2 OTP length `!= 6`. | Enter all 6 digits from your reset email. |
| `Password must be 8+ characters with uppercase, lowercase, and a number.` | New password failed complexity check. | Include at least 8 chars, 1 `A–Z`, 1 `a–z`, and 1 `0–9`. |
| `Passwords do not match.` | `New password` and `Confirm new password` differ. | Re-enter both fields identically. |
| `Could not reset password. Check the code and try again.` | Invalid or expired OTP code. | Double-check the latest code or click **← Change email** to request a new code. |

---

## 3. Registration Page (`/register`)

**Source:** `frontend/app/(auth)/register/page.tsx`

### 3.1 Route & Access
- **URL:** `/register` (Individual tab default) or `/register?type=institution` (Institution tab pre-selected).
- **Who Can Access:** Public (new individual learners and new institution administrators).
- **Post-Registration Redirect:** Automatically sets the authenticated user and redirects to the role's home dashboard (`/practice/dashboard` for Individual `platform_user`, `/institution/dashboard` for `institution_admin`).

### 3.2 Every UI Control, Field & Option

#### Account Type Switcher (`role="tablist"`, `aria-label="Account type"`)
| Tab Button | Exact Label | Effect When Clicked |
| :--- | :--- | :--- |
| Individual Tab | `Individual` | Sets heading to `Create Account` (`Practice DSA, Python & C++ — no institution required.`), sets OTP purpose to `individual_register`, and resets all OTP state (`otpSent`, `otpVerified`, `otpReceipt`, `otpValue`, errors/messages). |
| Institution Tab | `Institution` | Sets heading to `Register Institution` (`Set up your NexLab institution and start managing your labs.`), sets OTP purpose to `institution_register`, and resets all OTP state. |

#### Institution-Only Fields *(shown when `Institution` tab is active)*
| Field | Exact Label | Type / Placeholder | Validation & Normalization | Required? |
| :--- | :--- | :--- | :--- | :--- |
| **Institution Name** | `Institution Name *` | `input`, `id="reg-inst-name"`, placeholder `e.g. St. Xavier's Engineering College`, `autoComplete="organization"` | Strips characters outside `[A-Za-z0-9\s.'&,-]`. Must be non-empty on submit. | Yes |
| **Institution Type** | `Institution Type *` | `select`, `id="reg-inst-type"` | Options: `Select type…` (empty), `University`, `College`, `School`, `Coaching Institute` (value `Coaching`), `Other`. Must select a non-empty option. | Yes |
| **Unique ID** | `Unique ID (optional)` | `input`, placeholder `e.g. ABC123` | Automatically uppercased on input (`toUpperCase()`). | No |
| **Institution Phone** | `Institution Phone (optional)` | `input[type="tel"]`, placeholder `+91 98765 43210` | Optional free-form phone input. | No |
| **Website** | `Website (optional)` | `input[type="url"]`, placeholder `https://your-institution.edu` | If provided, must start with `http://` or `https://`. | No |
| **Physical Address** | `Physical Address (optional)` | `textarea` (`rows={2}`), placeholder `Street, city, state, PIN code` | Optional address. | No |
| **Admin First Name** | `Admin First Name *` | `input`, `id="reg-first-name"`, placeholder `e.g. Dr. Kavita`, `autoComplete="given-name"` | Strips characters outside `[A-Za-z\s.'-]`. Must be non-empty on submit. | Yes |
| **Admin Last Name** | `Admin Last Name *` | `input`, `id="reg-last-name"`, placeholder `Last name`, `autoComplete="family-name"` | Strips characters outside `[A-Za-z\s.'-]`. Must be non-empty on submit. | Yes |
| **Admin Employee/Staff ID** | `Admin Employee/Staff ID (optional)` | `input`, placeholder `e.g. EMP1001` | Optional staff identifier. | No |

#### Individual-Only Fields *(shown when `Individual` tab is active)*
| Field | Exact Label | Type / Placeholder | Validation & Normalization | Required? |
| :--- | :--- | :--- | :--- | :--- |
| **Full Name** | `Full Name *` | `input`, `id="reg-full-name"`, placeholder `e.g. Alex Johnson`, `autoComplete="name"` | Must be non-empty (trimmed) to enable submit. | Yes |
| **Phone** | `Phone (optional)` | `input[type="tel"]`, placeholder `+91 98765 43210` | Optional free-form phone input. | No |

#### Shared Fields (Email OTP & Passwords)
| Control / Field | Exact Label | Type / Placeholder | Validation & Rules | Required? | Action / Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Email Address** | `Email Address *` | `input[type="email"]`, `id="reg-email"`, placeholder `you@example.com` (Individual) or `admin@institution.edu` (Institution), `autoComplete="email"` | Changing email resets all OTP state. Disabled once `otpVerified` is true. | Yes | Target email for OTP verification and login. |
| **Send Code / Resend / Verified Button** | `Send Code` → `Sending…` → `Resend` → `Verified` | `button[type="button"]` | Disabled while sending, after verified, or if email is empty. Must contain `@` to send. | — | Calls `authService.sendOtp(email, otpPurpose)`. Reveals the 6-digit `Verification Code` input. |
| **Verification Code** *(shown after `otpSent` and before `otpVerified`)* | `Verification Code *` | `input`, `id="reg-otp"`, `inputMode="numeric"`, `maxLength={6}`, placeholder `6-digit code`, `autoComplete="one-time-code"` | Strips non-digits, capped at 6 digits. | Yes | Holds the emailed OTP code. |
| **Verify Button** | `Verify` (while verifying: `Verifying…`) | `button[type="button"]` | Disabled while verifying or when code length `!= 6`. | — | Calls `authService.verifyOtp()`. Stores `otp_receipt` required for final registration submit. |
| **Password** | `Password *` | `input[type="password" \| "text"]`, `id="reg-password"`, placeholder `Min. 8 characters`, `autoComplete="new-password"` | Minimum **8 characters**. Live strength meter: `<8` = `Too short` (`20%` red); `>=8` with 0/1/2/3 of `[uppercase, digit, !@#$%^&*]` = `Weak` (`40%`), `Fair` (`65%`), `Good` (`80%`), `Strong` (`100%`). | Yes | Account password. |
| **Show / Hide Password** | `aria-label="Show password"` / `"Hide password"` | Button (eye icon) | Toggle | No | Shows/hides `Password`. |
| **Confirm Password** | `Confirm Password *` | `input[type="password" \| "text"]`, `id="reg-confirm-password"`, placeholder `Re-enter password`, `autoComplete="new-password"` | Shows inline `Passwords do not match` (red) or `✓ Passwords match` (green when length `>= 8`). | Yes | Confirms password match. |
| **Show / Hide Confirm Password** | `aria-label="Show confirm password"` / `"Hide confirm password"` | Button (eye icon) | Toggle | No | Shows/hides `Confirm Password`. |
| **Submit Button** | `Create Account` (`Creating account…`) or `Register Institution` (`Setting up…`) | `button[type="submit"]` | Disabled if loading, required names/institution fields missing, email empty, password `< 8`, passwords don't match, or email OTP not verified. | — | Calls `authService.register()` with `otp_receipt` and navigates to the role dashboard. |
| **Sign In Link** | `Sign in →` | Link (`href="/login"`) | — | — | Returns to `/login`. |

### 3.3 Step-by-Step Playbooks

#### Playbook A: Individual Learner Registration
1. Open `/register` and ensure the **Individual** tab is selected.
2. Enter your **Full Name**.
3. Enter your **Email Address** and click **Send Code**.
4. Enter the 6-digit OTP from your email into **Verification Code** and click **Verify**. Wait until the button changes to **Verified** (green badge) and the email field locks.
5. Create a **Password** (8+ characters; aim for **Good** or **Strong** on the strength meter) and re-type it in **Confirm Password**.
6. Optionally enter your **Phone**.
7. Click **Create Account**. You are logged in and redirected to `/practice/dashboard`.

#### Playbook B: Institution Registration
1. Open `/register?type=institution` (or click the **Institution** tab on `/register`).
2. Enter **Institution Name** and choose **Institution Type** (`University`, `College`, `School`, `Coaching Institute`, or `Other`).
3. Optionally fill **Unique ID** (auto-uppercased), **Institution Phone**, **Website** (must begin with `http://` or `https://`), and **Physical Address**.
4. Enter **Admin First Name**, **Admin Last Name**, and optionally **Admin Employee/Staff ID**.
5. Enter the administrator **Email Address**, click **Send Code**, enter the 6-digit OTP in **Verification Code**, and click **Verify**.
6. Create and confirm your **Password** (8+ characters).
7. Click **Register Institution**. You are logged in as `institution_admin` and redirected to `/institution/dashboard`.

### 3.4 Error States & Troubleshooting
| Exact Error Message | Cause | Fix |
| :--- | :--- | :--- |
| `Enter a valid email first.` | Clicked **Send Code** with missing `@` or blank email. | Type a valid email address before clicking **Send Code**. |
| `Failed to send verification code.` *(or server error)* | OTP delivery endpoint failed or rate-limited. | Check email spelling and retry in a few seconds. |
| `Enter the 6-digit code.` | Clicked **Verify** with fewer than 6 digits. | Enter all 6 digits from your verification email. |
| `Invalid or expired code.` *(or server error)* | Wrong OTP or code timed out. | Click **Resend** to get a fresh 6-digit code and enter it carefully. |
| `Passwords do not match.` | `Password` and `Confirm Password` differ. | Make both password fields match exactly. |
| `Password must be at least 8 characters.` | Password length `< 8`. | Use at least 8 characters. |
| `Please enter your institution name.` | Institution name blank. | Enter the organization name. |
| `Please select an institution type.` | Institution Type dropdown still at `Select type…`. | Pick one of the 5 institution types. |
| `Please enter the admin's first and last name.` | Either `Admin First Name` or `Admin Last Name` blank. | Fill both admin name fields. |
| `Website URL must start with http:// or https://` | Website field filled without protocol. | Prefix the URL with `https://` or `http://` (or clear it since it is optional). |
| `Please verify your email with the code sent to it first.` | Attempted submit without completing OTP verification. | Complete **Send Code** → enter 6-digit code → **Verify**. |
| `Registration failed. Please try again.` *(or server error)* | Server rejected registration (e.g., duplicate email). | If you already have an account, use **Sign in →** instead. |

---

## 4. First-Login Password Gate (`PasswordGate`)

**Source:** `frontend/components/layout/PasswordGate.tsx`

### 4.1 Route & Access
- **Where It Appears:** Wraps every authenticated portal shell.
- **Trigger Condition:** Appears automatically whenever `user.must_change_password === true` (for accounts created with an administrator-issued temporary password). Blocks access to the entire workspace until resolved.

### 4.2 Every UI Control, Field & Option
| Control / Field | Exact Label | Type / Placeholder | Validation Rules | Required? | Action / Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Account Summary Card** | User initials, `full_name`, `email` | Read-only display | — | — | Confirms which account you are updating. |
| **Onboarding Steps** | `1. Sign in with temporary password` (done), `2. Choose your permanent password` (active), `3. Enter your NexLab workspace` | Read-only progress list | — | — | Tracks completion. |
| **Sign out & switch account** | `Sign out & switch account` *(mobile header: `Sign out`)* | Button | — | — | Calls `authService.logout()`, clears auth state, redirects to `/login`. |
| **Temporary password** | `Temporary password *` | `input[type="password" \| "text"]`, `id="pg-current"`, placeholder `Paste the temporary password`, `autoFocus` | Non-empty. | Yes | Current admin-issued password. |
| **New password** | `New password *` | `input[type="password" \| "text"]`, `id="pg-next"`, placeholder `Create a strong password` | Live checklist (all 4 required): `At least 8 characters`, `One uppercase letter (A–Z)`, `One lowercase letter (a–z)`, `One number (0–9)`. Also must differ from temporary password. | Yes | New permanent password. |
| **Confirm new password** | `Confirm new password *` | `input[type="password" \| "text"]`, `id="pg-confirm"`, placeholder `Type it once more` | Shows inline `✓ Passwords match` or `Passwords do not match`. | Yes | Confirmation input. |
| **Eye Toggle Buttons** (3 independent) | `Hide/Show temporary password`, `Hide/Show new password`, `Hide/Show confirm password` | Button | Toggle | No | Reveals or masks each field independently. |
| **Submit Button** | `Save password & continue` (busy: `Saving password…`) | `button[type="submit"]` | Disabled unless all 4 rules pass, temporary password is entered, new differs from current, and confirmation matches. | — | Calls `authService.changePassword()`, sets `must_change_password: false`, revokes older sessions, and unlocks the workspace. |

### 4.3 Step-by-Step Playbook
1. Sign in using the temporary password provided by your administrator.
2. When **Set your own password** appears, enter or paste your temporary password into **Temporary password**.
3. Type a permanent password into **New password** until all four green checkmarks appear (`8+ chars`, `A–Z`, `a–z`, `0–9`).
4. Re-type the exact same password into **Confirm new password** (`✓ Passwords match`).
5. Click **Save password & continue**. Your workspace unlocks immediately and older sessions are revoked.

### 4.4 Error States & Troubleshooting
| Exact Error Message | Cause | Fix |
| :--- | :--- | :--- |
| `Password must be at least 8 characters with uppercase, lowercase, and a number.` | One or more complexity rules unmet. | Satisfy all four checklist rules. |
| `Passwords do not match.` | `New password` and `Confirm new password` differ. | Re-type matching values. |
| `New password must be different from your temporary password.` | Re-entered the temporary password as the new password. | Choose a brand-new password. |
| `Failed to change password. Try again.` *(or server error)* | Current temporary password incorrect or server error. | Re-check the temp password issued by your admin or click **Sign out & switch account**. |

---

## 5. Two-Factor Authentication Setup Modal (`TwoFactorSetupModal`)

**Source:** `frontend/components/shared/TwoFactorSetupModal.tsx`

### 5.1 Route & Access
- **Where It Appears:** Opened from your portal's Profile / Security settings page when enabling Authenticator 2FA.
- **Role Compatibility:** Any authenticated user enabling TOTP 2FA (compatible with Google Authenticator, Authy, 1Password, or any TOTP app).

### 5.2 Every UI Control, Field & Option
| Control / Field | Exact Label | Type / Details | Action / Behavior |
| :--- | :--- | :--- | :--- |
| **Close (`×`)** | `aria-label="Close"` | Button | Closes modal (also closes on backdrop click). |
| **Manual Setup Key (Base32)** | `1. Manual Setup Key (Base32)` | Read-only monospace secret (`userSelect: 'all'`) | Secret key for manual entry into an authenticator app. |
| **Copy Key** | `Copy Key` → `Copied` | Button | Copies Base32 secret to clipboard and shows toast `Setup key copied to clipboard.`. |
| **Authenticator URI** | `Authenticator URI (otpauth://)` | Read-only scrollable monospace URI | Full `otpauth://` provisioning URI. |
| **Copy URI** | `Copy URI` → `Copied` | Button | Copies URI to clipboard and shows toast `Authenticator URI copied.`. |
| **6-digit Verification Code** | `2. Enter the 6-digit code from your authenticator app` | `input[type="text"]`, `id="twofa-verify-code"`, `inputMode="numeric"`, `autoComplete="one-time-code"`, `maxLength={6}`, placeholder `000000`, `autoFocus` | Automatically strips non-digits and caps at 6 digits. |
| **Cancel** | `Cancel` | Button | Dismisses modal without enabling 2FA. |
| **Verify & Enable 2FA** | `Verify & Enable 2FA` (busy: `Verifying…`) | `button[type="submit"]` | Disabled while verifying or when code length `!= 6`. Calls `authService.verify2FASetup(clean)`. On success shows toast `Two-factor authentication is now enabled.` and closes modal. |

### 5.3 Step-by-Step Playbook
1. Launch **Set Up Authenticator 2FA** from your Account/Security settings.
2. Click **Copy Key** (or **Copy URI**) and add the account to Google Authenticator, Authy, 1Password, or your preferred TOTP app.
3. Read the 6-digit code generated by your authenticator app.
4. Enter it into **2. Enter the 6-digit code from your authenticator app**.
5. Click **Verify & Enable 2FA**. From your next login onward, `/login` will prompt for **Authenticator 6-Digit Code**.

### 5.4 Error States & Troubleshooting
| Exact Error Message | Cause | Fix |
| :--- | :--- | :--- |
| `Enter the 6-digit code from your authenticator app.` | Fewer than 6 digits entered. | Type the full 6-digit code. |
| `Invalid 6-digit verification code. Please try again.` *(or server error)* | Code expired or device clock skewed. | Wait for the next 30-second code and ensure your phone's clock is set to automatic time. |
| `Could not copy automatically — select and copy manually.` | Browser blocked clipboard access. | Highlight the Base32 key text and press `Ctrl+C` / `Cmd+C`. |

---

## 6. Session Guards, Expiry, Impersonation & Maintenance Banners

**Sources:** `frontend/components/layout/PortalAuthGuard.tsx`, `frontend/services/api-client.ts`, `frontend/components/shared/ImpersonationBanner.tsx`, `frontend/components/shared/MaintenanceBanner.tsx`

### 6.1 Portal Auth Guard (`PortalAuthGuard`)
- Checks for the `csrf_access_token` cookie hint and auth store hydration (with a `1500 ms` hydration timeout).
- **If unauthenticated (no cookie hint and not signed in):** Redirects immediately to `/login`.
- **If cookie hint exists but user object missing:** Calls `authService.getMe()`. On failure, clears auth and redirects to `/login`.
- **If role mismatches `requiredRole`:** Automatically redirects to the user's actual role home (`ROLE_HOME`).
- Displays loading skeleton (`loadingLabel` or `Redirecting…`) while verifying.

### 6.2 Session Expiry (Automatic Interceptor)
- In `services/api-client.ts`, every API response is inspected for HTTP `401` or HTTP `422` containing `token_expired`.
- When detected, the client automatically runs `useAuthStore.getState().clearAuth()` and redirects the browser to **`/login`** (unless you are already on `/login`).

### 6.3 Admin Impersonation Banner (`ImpersonationBanner`)
- Mounted inside learner shells. Visible only when `/me` includes `impersonation.active === true`.
- **Text Displayed:** `Read-only — viewing as {full_name} · started by {impersonator_name} · {reason}` (amber sticky top bar).
- **Control:** **`End session`** button (busy: `Ending…`) → calls `adminGovernanceService.endImpersonation()`, re-fetches `/me`, and returns `platform_admin` to **`/admin/users`** (or redirects to **`/login`** if no admin session remains).

### 6.4 Maintenance Mode Banner (`MaintenanceBanner`)
- Fetches `/platform/config/maintenance/status` on load and listens for real-time `maintenance_mode` socket events when authenticated.
- **Text Displayed:** Server message or fallback `NexLab is undergoing scheduled maintenance.`
- **Control:** Dismiss button (`aria-label="Dismiss maintenance notice"`, `×` icon) hides the banner until the next maintenance socket event.

---

## 7. Public Certificate Verification (`/verify/[code]`)

**Source:** `frontend/app/verify/[code]/page.tsx`

### 7.1 Route & Access
- **URL:** `/verify/[code]` (URL-decoded safely before lookup; queries `GET {apiBase}/certificates/verify/{encodedCode}`).
- **Who Can Access:** Public — no login required. Designed for employers, registrars, and learners verifying credential authenticity.

### 7.2 Every UI Control, Field & Option
| Control / Element | Exact Label | Type / Details | Action / Behavior |
| :--- | :--- | :--- | :--- |
| **Brand Link** | NexLab Logo | Link (`href="/"`) | Navigates back to `/`. |
| **Header Badge** | `Credential Verification` | Read-only pill | Page context indicator. |
| **Status Badge** | `Verified Authentic` (valid) / `Certificate Revoked` (revoked) / `Not Found` (missing) | Read-only pill | Reflects live registry lookup. |
| **Certificate Code Chip** | `{certificate_code}` | Read-only chip | Unique credential identifier. |
| **Certificate Canvas** | Rendered certificate graphic (`layout_style`, recipient name, course title, issued date, issuer, signatory, optional revoked stamp) | Visual display | Printable visual certificate. |
| **Metadata Grid** | `Issued Date`, `Issuing Organization`, `Track Type`, `Signatory` | Read-only 4-field grid | Official record details. |
| **Copy link** | `Copy link` → `Copied` (resets after `1800 ms`) | Button (`noPrint`) | Copies the current verification URL to clipboard. |
| **Print** | `Print` | Button (`noPrint`) | Calls `window.print()` to print or save as PDF. |
| **Return to NexLab** *(Not Found state)* | `Return to NexLab` | Link (`href="/"`) | Navigates to `/`. |

### 7.3 Step-by-Step Playbook
1. Open the certificate verification link `/verify/<code>`.
2. Wait for `Verifying credential authenticity…` to complete.
3. Confirm the badge reads **`Verified Authentic`** and inspect the rendered certificate, **Issued Date**, **Issuing Organization**, **Track Type**, and **Signatory**.
4. If the badge reads **`Certificate Revoked`**, check the amber/red banner directly below the certificate for the revocation date and reason.
5. Click **Copy link** to share the verification record, or **Print** to print/export a clean PDF copy.

### 7.4 Error States & Troubleshooting
| Exact Message | Cause | Fix |
| :--- | :--- | :--- |
| `No verification code provided.` | Route opened with empty/whitespace code. | Use the complete URL printed on the certificate. |
| `Certificate not found` / `We couldn't find a credential matching "{code}". Double-check the ID on the certificate or contact the issuing organization.` | Code does not exist in the registry or mistyped. | Verify every character of the certificate code (case/hyphens) and retry. |
| `Unable to verify certificate right now.` | Network error or API unreachable. | Refresh the page in a few moments. |

---

## 8. Public Developer Profile Showcase (`/u/[slug]`)

**Source:** `frontend/app/u/[slug]/page.tsx`

### 8.1 Route & Access
- **URL:** `/u/[slug]`
- **Who Can Access:** Public when the learner's showcase profile is public. Returns **Private Profile** on HTTP `403`, **Profile Not Found** on HTTP `404`, or error state otherwise.

### 8.2 Every UI Control, Field & Option
| Control / Section | Exact Label | Type / Details | Action / Behavior |
| :--- | :--- | :--- | :--- |
| **Header Brand Link** | `NexLab` + `Verified Portfolio` (if `totalSolved > 0`) or `Public Portfolio` | Link (`href="/"`) | Returns to `/`. |
| **Copy Link** | `Copy Link` → `Copied` (2s) | Button | Copies profile URL to clipboard. |
| **Export PDF** | `Export PDF` (`aria-label="Export PDF"`) | Button | Calls `window.print()` to print or save portfolio as PDF. |
| **Join Free** | `Join Free` *(error state: `Join NexLab Free` / `Explore NexLab`)* | Link (`href="/register"`) | Opens registration page. |
| **Hero Banner & XP Ring** | Avatar/initials, `display_name`, `Verified Developer` / `NexLab Member` tag, `@slug`, level & location, bio, rank pill (`Top X% Globally` / `Rank #X`), streak pill, courses completed pill, **XP Progress** ring (`% to Lv.N+1`) | Read-only display | Summarizes verified identity and standing. |
| **4-Column KPI Strip** | `Total XP`, `Problems Solved`, `Platform Rating`, `Best Streak` | Read-only cards | High-level achievement metrics. |
| **Coding Activity Heatmap** | 16-week (`112-day`) grid with hover tooltips (`{date}: {count} submissions`), `Less`→`More` legend, plus side rail (`Active Days`, `Best Streak`, `Submissions`, `Courses Done`) | Read-only interactive tooltips | Shows recent verified submission consistency. |
| **Problem Solving & Topic Proficiencies** | `Easy` / `Medium` / `Hard` counts and stacked percentage bar; `Courses`, `Badges Earned`, `Avg / Day`; per-topic mastery bars & accuracy | Read-only cards | Skill breakdown by difficulty and topic. |
| **Verified Credentials** *(shown when `certs.length > 0`)* | Certificate cards with title, code, issued date, and **`Verify Credential`** link (`href="/verify/{code}"` or safe `verify_url`) | Link per certificate | Opens `/verify/[code]` to authenticate each certificate. |
| **Earned Achievements & Recent Verified Solves** | Unlocked badge rows and latest accepted problem solves (`title`, `topic`, `time_ms`, difficulty pill) | Read-only lists | Highlights milestones and recent solutions. |
| **Footer CTA** | `Create your own verified developer portfolio →` | Link (`href="/register"`) | Opens registration page. |

### 8.3 Step-by-Step Playbook
1. Visit `/u/<slug>`.
2. Review the learner's identity banner, **XP Progress** ring, and 4 KPI cards.
3. Hover over squares in the **Coding Activity** 16-week heatmap to view daily submission counts.
4. Inspect **Problem Solving** difficulty splits and **Verified Topic Proficiencies**.
5. Under **Verified Credentials**, click **Verify Credential** on any certificate to open its live registry record on `/verify/[code]`.
6. Use **Copy Link** to share the portfolio or **Export PDF** to print/save it.

### 8.4 Error States & Troubleshooting
| Exact Message | Cause | Fix |
| :--- | :--- | :--- |
| `Private Profile` — `This learner has set their showcase profile to private.` | API returned HTTP `403`. | Ask the learner to toggle their public showcase visibility on in their profile settings. |
| `Profile Not Found` — `No public NexLab developer profile matches "/u/{slug}".` | API returned HTTP `404` or invalid slug. | Double-check the spelling of the `@slug` in the URL. |

---

## 9. Public Shared Playground Snapshot (`/u/playground/[slug]`)

**Source:** `frontend/app/u/playground/[slug]/page.tsx`

### 9.1 Route & Access
- **URL:** `/u/playground/[slug]`
- **Who Can Access:** Public — read-only code preview for any shared playground snippet (`practiceExtraService.getSharedPlayground(slug)`).

### 9.2 Every UI Control, Field & Option
| Control / Element | Exact Label | Type / Details | Action / Behavior |
| :--- | :--- | :--- | :--- |
| **Brand Link** | NexLab Logo | Link (`href="/practice/playground"`) | Opens the interactive Playground. |
| **Share Link** | `Share Link` → `Link Copied!` (2s) | Button | Copies the current snapshot URL to clipboard. |
| **Fork in Playground** | `Fork in Playground` | Primary Button | Writes `code` to `localStorage['nexlab.compiler.draft.<lang>']`, `stdin_data` (if present) to `localStorage['nexlab.compiler.stdin.<lang>']`, and `language` to `localStorage['nexlab.compiler.lang']`, then navigates to `/practice/playground?fork=<slug>`. |
| **Metadata Card** | Title (`Untitled Session` fallback), uppercase language badge, `Shared by {author}`, `{lines} lines ({KB})`, `Updated {date}` | Read-only display | Snapshot provenance and size. |
| **Copy Code** | `Copy Code` → `Copied Code!` (2s) | Button | Copies full source code to clipboard. |
| **Code Preview Card** | Filename derived by `slugifyFilename(title, language)` + `READ-ONLY PREVIEW` badge + syntax-highlighted read-only `CodeEditor` (height clamped `120–720 px`) | Read-only editor | Supports Python, JS/TS, SQL, Shell, Ruby, PHP, R, and C-like syntax modes. |
| **Standard Input (`stdin`)** *(shown only when `session.stdin_data` is present)* | `STANDARD INPUT (STDIN)` | Read-only `<pre>` block | Displays sample input saved with the snippet. |
| **Open Playground / Open NexLab Playground** *(error state)* | `Open Playground` / `Open NexLab Playground` | Link (`href="/practice/playground"`) | Opens an empty Playground workspace. |

### 9.3 Step-by-Step Playbook
1. Open the shared URL `/u/playground/<slug>`.
2. Review the snapshot title, language badge, author, line count, and **READ-ONLY PREVIEW** code.
3. Scroll down to view **Standard Input (stdin)** if the author included sample input.
4. Click **Copy Code** to copy the source, or **Share Link** to copy the permalink.
5. To edit or run the code yourself, click **Fork in Playground**. Your browser pre-loads the code, language, and stdin into `/practice/playground?fork=<slug>`.

### 9.4 Error States & Troubleshooting
| Exact Message | Cause | Fix |
| :--- | :--- | :--- |
| `Session Not Found or Private` — `This playground code session may have been deleted, unshared by the author, or never existed.` | API failed, returned empty session, or snapshot was unshared/deleted. | Verify the link with the author or click **Open NexLab Playground** to start fresh. |
