# Chapter 04 — Billing, Announcements, Notifications, Help & Support, Institution Settings, and Admin Profile

This chapter is the complete, page-by-page, option-by-option operational manual for the six administrative governance and account pages in the NexLab **Institution Admin Portal**.

All six routes are protected by `<PortalAuthGuard requiredRole="institution_admin" loadingLabel="Loading institution portal…" />`, use the `<InstitutionShell>` navigation frame, and inherit the page title template `%s · Institution | NexLab`.

## Pages Covered in This Chapter

| # | Page | Route | Sidebar Label (`activePage`) | Primary Purpose |
|---|------|-------|------------------------------|-----------------|
| 1 | Billing & Plan | `/institution/billing` | `Billing & Plan` | Manage subscription tier, billing cycle, seat quotas, invoices, payment cards, auto-renewal, and Enterprise inquiries. |
| 2 | Announcements | `/institution/announcements` | `Announcements` | Compose, target, attach files to, pin, schedule, preview, send, resend, and analyze campus-wide or scoped notices. |
| 3 | Notifications | `/institution/notifications` | `Notifications` | Triage the in-app admin notification inbox, filter by category/status, trigger deep links, send test alerts, and configure alert routing rules. |
| 4 | Help & Support | `/institution/help` | `Help & FAQ` | Search the knowledge base, rate FAQs, chat with the FAQ Assistant, view helpful resources, and create/reply/close/reopen support tickets. |
| 5 | Institution Settings | `/institution/settings` | `Institution Settings` | Configure campus logo/branding, verified email domain, onboarding rules, academic/lab defaults, exam integrity policies, and identity change requests. |
| 6 | Profile & Settings | `/institution/profile` | `Profile` | Manage your personal admin profile, avatar, password, TOTP 2FA, data export, active session view, public preview, and account decommission request. |

---

## 1. Billing & Plan (`/institution/billing`)

### 1.1 Route, Sidebar Path & Access

- **URL:** `/institution/billing`
- **Sidebar / Shell Label:** `Billing & Plan`
- **Header Title / Subtitle:** `Billing & Plan` — *"Manage your subscription, view usage, invoices and payment methods."*
- **Access Requirement:** Authenticated user with role `institution_admin`.
- **Data Caching & Refresh:** Loads via React Query key `['institution', 'billing-overview']` (`staleTime: 60s`) calling `institutionService.getBillingOverview()`. Shows a 4-KPI + 5×5 table skeleton while loading and an `ErrorRetryBanner` on fetch failure.

### 1.2 Complete UI & Options Reference

#### A. Top Highlight Banner & Sub-Navigation Tabs

| UI Element | Exact Label / Options | Default / Condition | Behavior |
|------------|----------------------|---------------------|----------|
| **Amber Highlight Banner** | `"You're on NexLab <name>!"` (uses `plan.name` directly if it already starts with `NexLab`) | Always visible after load | Displays active plan status headline. |
| **Banner CTA Button** | Enterprise: `Manage Enterprise` \| Pro: `Explore Enterprise` \| Free/Starter: `Upgrade Plan` | Depends on active plan | Enterprise/Pro opens the **Contact Enterprise Sales** modal. Free/Starter smooth-scrolls to **Choose the Right Plan**. |
| **Sub-Tab: `Overview`** | `Overview` (`overview`) | Default active tab | Keeps view anchored at the top overview. |
| **Sub-Tab: `Plans`** | `Plans` (`plans`) | — | Smooth-scrolls to the **Choose the Right Plan** section. |
| **Sub-Tab: `Invoices`** | `Invoices` (`invoices`) | — | Smooth-scrolls to the **Recent Invoices** section. |
| **Sub-Tab: `Payment Methods`** | `Payment Methods` (`payment_methods`) | — | Smooth-scrolls to the **Payment Methods** card. |
| **Sub-Tab: `Usage & Limits`** | `Usage & Limits` (`usage`) | — | Opens the **Detailed Usage & Limits** modal. |
| **Sub-Tab: `Billing Settings`** | `Billing Settings` (`settings`) | — | Opens the **Edit Billing Information** modal. |

#### B. Left Column Cards

| Card / Control | Exact Label / Columns / Options | Defaults / Validation | Behavior |
|----------------|----------------------------------|-----------------------|----------|
| **Current Plan Card** | Badge `Current Plan`, `plan.name`, `plan.description`, price, `Next billing date: <date>`, status pill (`Active` / `Inactive`) | Enterprise price shows `Custom`. Yearly non-Enterprise also shows `({currency}{Math.round(price/12)}/mo billed annually)`. Date formats in `en-IN` (or `No renewal (Free Tier)` / `Not scheduled`). | Summarizes active subscription. |
| **Current Plan Button: `Manage Plan`** | `Manage Plan` | Always visible | Opens **Edit Billing Information** modal. |
| **Current Plan Button: `Contact Sales`** | `Contact Sales` | Visible only on Enterprise plan | Opens **Contact Enterprise Sales** modal. |
| **Plan Usage Card** | Subtitle: `Resets on ${usage.resets_on \|\| '1st of next month'}`; button `View Detailed Usage >` | Meters: `Students`, `Instructors`, `Subjects`, plus optional `AI Tokens (Monthly)` when `usage.ai_tokens` is returned. | Any limit `>= 9999` renders as `Unlimited` / `∞` and hides the progress bar. Clicking `View Detailed Usage >` opens the **Detailed Usage & Limits** modal. |
| **Billing Cycle Toggle** | `Monthly` \| `Yearly` (with `Save 20%` badge) | Default: current/API cycle | Switches pricing displayed across the 4-tier plan catalog and sends selected `billing_cycle` on plan change requests. |
| **Pending Request Banner** | `"Pending Plan Request: Upgrade from <CURRENT> to <REQUESTED> (<billing_cycle>) is awaiting Platform Admin approval."` + `Cancel Request` | Shown only when `pendingRequests.length > 0` | Clicking `Cancel Request` opens a danger `confirmDialog` and calls `institutionService.cancelPlanChangeRequest(reqId)`. |
| **Plan Catalog Grid (4 Tiers)** | `Free Tier` (`₹0`, 100 students, 10 instructors), `Starter` (`₹1,999`/mo, `₹1,599`/mo yearly, 250 students, 25 instructors), `NexLab Pro` (`Most Popular` badge, `₹4,999`/mo, `₹3,999`/mo yearly, 500 students, 50 instructors), `Enterprise` (`Custom`, Unlimited students, Dedicated support) | Fallback catalog used if API returns empty tiers | Each card displays one action button: `Current Plan` (disabled), `Pending Approval` (disabled amber), `Switch to Free` (`key === 'free'`), or `Request Plan` (disabled while updating or when another non-free request is pending). Clicking opens `confirmDialog` → `institutionService.updateBillingPlan({ plan, billing_cycle })`. |
| **Recent Invoices Table** | Columns: `Invoice #`, `Date`, `Plan`, `Amount` (`INR ` formatted as `₹`), `Status` (`paid`, `pending`, or red error/overdue badge), `Actions` (`Download`) | Pagination (`TablePagination`): default `5` rows/page, options `[5, 10, 20]`, `itemLabel="invoices"`, `compact`, `hideIfSinglePage` | Empty state: `"No recent invoices found."` Clicking `Download` calls `institutionService.downloadInvoice(inv.id, inv.invoice_number)`. |
| **Plan & Subscription History** | Card list showing `action`, `details`, `date`, `status` pill | Shown only when `planHistory.length > 0`. Pagination default `8`, options `[8, 16, 32]`, `itemLabel="events"`, `compact`, `hideIfSinglePage`. | Chronological audit log of subscription upgrades, downgrades, and requests. |

#### C. Right Column Cards

| Card / Control | Exact Label / Fields / Options | Defaults / Behavior |
|----------------|--------------------------------|---------------------|
| **Billing Information** | Button `Edit`; fields: `Institution Name`, `Billing Email` (fallback `Not provided`), `Contact Person` (fallback `user?.full_name \|\| 'Institution Admin'`), `Phone Number`, `Address` | Read-only summary; click `Edit` to open the **Edit Billing Information** modal. |
| **Payment Methods** | Button `+ Add New`; card tiles show `card_brand` (default `VISA`), `•••• {last4}`, `Expires {expiry}`, `Default` pill | Empty state text varies for Enterprise, paid, and free plans. Click `+ Add New` to open the **Add Payment Method** modal. *(Note: `handleDeletePaymentMethod` exists in source code, but the rendered card tile currently displays only the `Default` pill without a visible delete button.)* |
| **Auto-Renewal Toggle** | Switch with `aria-label="Toggle auto-renewal"` | Prompts a confirmation dialog (`Enable` / `Disable`) before calling `institutionService.toggleAutoRenewal(newStatus)`. |
| **Quick Actions Card** | 4 clickable rows: `Download Invoices`, `Update Billing Information`, `View Usage Reports`, `Contact Support` | `Download Invoices` downloads `recentInvoices[0]` (or shows toast `"No invoices to download."`). The other 3 open Edit Billing Info, Detailed Usage, and Contact Sales modals respectively. |

#### D. Modals on `/institution/billing`

| Modal | Form Fields & Exact Labels | Defaults & Validation Rules | Buttons & Backend Action |
|-------|----------------------------|-----------------------------|--------------------------|
| **Edit Billing Information** | `Billing Email Address` (`email`), `Contact Person` (`text`), `Phone Number` (`text`), `Registered Billing Address` (`textarea`, `rows={3}`) | All 4 fields are `required`. | `Cancel` \| `Save Changes` → persists billing contact profile. |
| **Add Payment Method** | `Cardholder Name` (`text`), `Card Number` (`text`, placeholder `4242 •••• •••• 4242`), `Expiry Month` (`MM`), `Expiry Year` (`YYYY`) | All required. Defaults: Cardholder `'Institution Admin'`, Month `'04'`, Year `'2028'`. Card number requires `digits.length >= 12`. **Client-side masking:** only `last4` is transmitted; brand auto-detected (`4`→`VISA`, `51–55`→`Mastercard`, `60/65`→`RuPay`, `34/37`→`Amex`, default `VISA`). | `Cancel` \| `Add Card` → stores masked card metadata. |
| **Contact Enterprise Sales** | `Institution Requirements` (`textarea`, `rows={4}`) | Required. | `Cancel` \| `Submit Inquiry` → creates a **real support ticket** with `subject: 'Enterprise plan inquiry'`, `category: 'billing'`, `priority: 'high'`. |
| **Detailed Usage & Limits** | Read-only cards: `Student Seats`, `Instructor Seats`, `Subjects & Course Labs` | Displays `Unlimited` whenever `limit >= 9999`. | `Close` |

### 1.3 Step-by-Step "How to Use" Workflows

#### Workflow 1A: Request a Plan Upgrade or Switch to Free
1. Navigate to **Billing & Plan** (`/institution/billing`).
2. Click the **`Plans`** sub-tab (or click **`Upgrade Plan`** in the top amber banner).
3. Select either **`Monthly`** or **`Yearly`** (Save 20%) using the billing cycle toggle pills.
4. Locate your target tier (`Free Tier`, `Starter`, `NexLab Pro`, or `Enterprise`).
5. Click **`Request Plan`** (or **`Switch to Free`** for the Free Tier).
6. In the confirmation dialog, review the change and confirm to submit via `updateBillingPlan`.
7. Wait for Platform Admin approval if a **Pending Plan Request** banner appears. To withdraw it, click **`Cancel Request`** in the banner and confirm the danger dialog.

#### Workflow 1B: Download an Invoice
1. Click the **`Invoices`** sub-tab to scroll to **Recent Invoices** (or click **`Download Invoices`** under **Quick Actions** to grab the most recent invoice immediately).
2. Use the pagination controls (`5`, `10`, or `20` per page) to find the target invoice row.
3. Click **`Download`** in the `Actions` column to trigger `institutionService.downloadInvoice`.

#### Workflow 1C: Update Billing Information
1. Click the **`Billing Settings`** sub-tab, **`Manage Plan`**, **`Edit`** on the Billing Information card, or **`Update Billing Information`** under **Quick Actions**.
2. Fill in **`Billing Email Address`**, **`Contact Person`**, **`Phone Number`**, and **`Registered Billing Address`**.
3. Click **`Save Changes`**.

#### Workflow 1D: Add a Payment Method & Manage Auto-Renewal
1. Click the **`Payment Methods`** sub-tab and click **`+ Add New`**.
2. Enter **`Cardholder Name`**, **`Card Number`** (at least 12 digits), **`Expiry Month`**, and **`Expiry Year`**.
3. Click **`Add Card`**. Only the last 4 digits and detected brand are sent.
4. To change renewal behavior, flip the **`Toggle auto-renewal`** switch and confirm **Enable** or **Disable** in the confirmation dialog.

#### Workflow 1E: Inspect Seat Quotas or Contact Enterprise Sales
1. Click **`Usage & Limits`** (or **`View Detailed Usage >`** / **`View Usage Reports`**) to inspect **Student Seats**, **Instructor Seats**, and **Subjects & Course Labs**. Click **`Close`** when done.
2. For custom quotas or Enterprise pricing, click **`Manage Enterprise`**, **`Explore Enterprise`**, **`Contact Sales`**, or **`Contact Support`**.
3. Enter your requirements in **`Institution Requirements`** and click **`Submit Inquiry`**. Track the resulting high-priority ticket in **Help & Support → My Support Tickets**.

### 1.4 Edge Cases, Guards & Troubleshooting

| Symptom / Edge Case | Cause / Guard | Resolution |
|---------------------|---------------|------------|
| `Request Plan` button is disabled on paid tiers | Another plan change request is already pending (`pendingRequests.length > 0 && tier.key !== 'free'`), or an update is in flight. | Wait for Platform Admin review or click **`Cancel Request`** in the amber pending banner. |
| No progress bar shown on a usage meter | The quota limit is `>= 9999`, so NexLab displays `Unlimited` / `∞`. | Normal behavior for unlimited/Enterprise quotas. |
| `Add Card` rejects card number | Fewer than 12 numeric digits entered. | Enter a valid card number containing at least 12 digits. |
| No delete button visible on saved payment card | Although `handleDeletePaymentMethod` exists in code, the rendered card tile currently displays only the `Default` pill. | To remove or swap a default card, add a new card or submit a **Billing & Invoices** ticket via `/institution/help`. |
| `Download Invoices` shows toast `"No invoices to download."` | `recentInvoices` list is empty (typical on Free Tier or new tenants). | No invoices have been generated yet. |

---

## 2. Announcements (`/institution/announcements`)

### 2.1 Route, Sidebar Path & Access

- **URL:** `/institution/announcements`
- **Sidebar / Shell Label:** `Announcements`
- **Header Title / Subtitle:** `Announcements` — *"Keep your students and instructors informed with important updates, schedules, and alerts."*
- **Hero Banner:** *"Communicate. Engage. Keep Everyone Updated."* — *"Send targeted announcements to specific departments, years, batches, sections, or everyone."*
- **Access Requirement:** Authenticated `institution_admin`.
- **Keyboard Shortcut:** Pressing `Escape` closes whichever modal is open (Details, Analytics, or Delivery Channels).

### 2.2 Complete UI & Options Reference

#### A. KPI Metric Cards Bar (5 Tiles)

| Card / Button | Metric / Value Shown | Badge / Subtitle | Behavior |
|---------------|----------------------|------------------|----------|
| **Total Announcements** | `stats.total_announcements` | `↑ +${stats.new_this_month} this month` | Read-only metric. |
| **Recipient Deliveries** | `stats.students_reached.toLocaleString()` | `Across sent notices` | Total targeted recipients across sent announcements. |
| **Total Views** | `stats.total_views.toLocaleString()` | `${stats.open_rate_pct}% open rate` (neutral if `0`, green `↑` if `> 0`) | Read-only metric. |
| **Scheduled** | `stats.scheduled_count` | `● Upcoming queue` | Count of queued future notices. |
| **View Analytics** (button tile) | `View Analytics` | Icon button | Opens the **Announcements Performance & Reach Analytics** modal. |

#### B. Tab Navigation Bar

| Tab / Button | Exact Label | Synced `statusFilter` | What It Shows |
|--------------|-------------|-----------------------|---------------|
| `create` | `Create Announcement` (becomes `Edit Announcement` while editing) | `all` | Shows the 2-column Compose + Live Preview/Templates grid above the announcements table. |
| `scheduled` | `Scheduled (${stats.scheduled_count})` | `scheduled` | Hides composer; shows **Scheduled Announcements** table. |
| `sent` | `Sent (${stats.total_announcements})` | `sent` | Hides composer; shows **Recent Announcements** table filtered to `sent`. |
| `drafts` | `Drafts (${stats.drafts_count})` | `draft` | Hides composer; shows **Draft Announcements** table. |
| `templates` | `Templates` | `all` | Shows the 2-column Compose + Quick Templates grid above the table. |
| **Delivery Channels Button** | `Delivery Channels` | — | Opens the **Delivery Channels & Security** informational modal. |

#### C. Compose Announcement Form (Left Column)

| Field / Control | Exact Label / Options | Default / Validation | Behavior |
|-----------------|----------------------|----------------------|----------|
| **Send To (4 Radio Cards)** | `Everyone` (`all` — All students + instructors), `Students Only` (`students`), `Instructors Only` (`instructors`), `Custom` (`custom` — Dept, year, batch, section) | Default: `Students Only` (`students`) | Switching away from `Custom` clears all 4 scope dropdowns. |
| **Custom Audience: Department** | `Department (optional)` — `All departments` + dynamic departments | Shown only when `target === 'custom'` | Changing department clears batch/section if the selected batch does not belong to that department. |
| **Custom Audience: Academic Year** | `Academic Year (optional)` — `All years` + dynamic academic years | Shown only when `target === 'custom'` | Changing year clears batch & section and reloads batches for that year (or active year if cleared). |
| **Custom Audience: Batch** | `Batch (optional)` — `All batches` + `visibleBatches` | Disabled when no batches are available | Changing batch clears section and loads sections for that batch. |
| **Custom Audience: Section** | `Section (optional)` — `All sections` + dynamic sections | Disabled when no sections are loaded | When sending non-draft `Custom`, at least one of Dept, Year, Batch, or Section is required. |
| **Priority Chips** | `Normal` (`normal`), `! Important` (`important`), `🔥 Urgent` (`urgent`) | Default: `Normal` | Sets urgency badge and instructor preview left-border color (`#dc2626` urgent, `#f59e0b` important, `#8b5cf6` normal). |
| **Category Chips** | `General` (`general`), `Cancellation` (`cancellation`), `Schedule` (`schedule`), `Exam` (`exam`), `Event` (`event`) | Default: `General` | Categorizes the notice and renders a category pill on the preview card. |
| **Title Input** | `Title *` (`id="admin-ann-title"`, placeholder `e.g. Lab cancelled tomorrow`) | Required, `maxLength={255}` | Required even for saving drafts. |
| **Rich Text Toolbar** | `Bold` (`**text**`), `Italic` (`*text*`), `Underline` (`__text__`), `Bullet List` (`- item`), `Numbered List` (`1. item`), `Insert Link` (`[text](https://)`), `Attach Media or File`, `Expand Editor` / `Collapse Editor` | Inserts markdown wrappers at selection/cursor; expanded height sets `minHeight: 260`. | Clicking `Attach Media or File` triggers the hidden file input. |
| **Message Textarea** | `Message *` (`id="admin-ann-message"`, placeholder `Write your announcement here...`) | Required to send/schedule (optional for draft), `maxLength={2000}`, live counter `${message.length}/2000` | Truncates toolbar insertions at 2000 chars. |
| **Attachment Uploader** | `Attach File or Media (optional)` / `Upload File` (shows `Uploading…` spinner while busy) | Accepts `ACCEPTED_ANNOUNCEMENT_FILES` (PDF, images, video, audio, Office docs, CSV, ZIP); max `${MAX_ANNOUNCEMENT_FILE_MB} MB`. | Real backend upload via `institutionService.uploadAnnouncementFile(file)`. Once uploaded, shows pill with `name (size)` and `X` remove button. |
| **Pin Toggle** | `Pin to top of feed` (`checkbox`) | Default: unchecked (`false`) | Keeps announcement highlighted at top of recipient feeds. |
| **Schedule Toggle & Datetime** | `Schedule for later` (`checkbox`) + `datetime-local` input | Hidden when editing an already-`sent` announcement. When checked, `sendAtLocal` is required and must be strictly in the future (`> Date.now()`). | Converts local timestamp to ISO UTC string (`send_at`) for automated dispatch. |
| **Cancel Edit Button** | `Cancel Edit` | Shown only when `editingId` is set | Calls `resetForm()` to exit edit mode. |
| **Draft Button** | `Save as Draft` (or `Save Draft` when editing) | Hidden when editing an already-`sent` announcement. Disabled when `sending \|\| uploading \|\| !title.trim()`. | Saves with `status: 'draft'`. |
| **Primary Submit Button** | Dynamic label: `Processing...` \| `Save Changes` (editing sent) \| `Update Schedule` / `Schedule Announcement` (`isScheduled`) \| `Publish Now` / `Send Announcement` | Disabled when `sending \|\| uploading \|\| !title.trim() \|\| !message.trim()`. | Creates or updates the announcement and refreshes stats + list. |

#### D. Right Sidebar: Live Preview & Quick Templates

- **Preview Box:** Role toggle buttons **`Student View`** (`Student Portal card view`, action label `Mark as Read`) and **`Instructor View`** (`Instructor Portal feed view`, adds priority-colored left border & tinted background, action label `Mark Read`). Live-renders author initials, audience pill, `Pinned`, priority pill, category pill, title, body, attachment preview (`AttachmentPreview compact`), `Like`, and read buttons.
- **Quick Templates (4 One-Click Presets):**
  1. `Lab Cancellation` → Title: *"Lab Cancelled Tomorrow"*, Category: `cancellation`, Priority: `important`.
  2. `Schedule Update` → Title: *"Schedule Update: Revised Lab Timings"*, Category: `schedule`, Priority: `normal`.
  3. `Exam Notice` → Title: *"Mid-Sem Practical Examination Guidelines"*, Category: `exam`, Priority: `important`.
  4. `General Notice` → Title: *"General Notice: Compiler Cloud Environment Upgrade"*, Category: `general`, Priority: `normal`.
  *(Note: Applying a template clears any active edit state and clears any attached file.)*

#### E. Announcements Table & Row Actions

- **Toolbar:** Search box (`Search announcements...`, debounced 250ms, matches title, message, or audience label) + Status dropdown (`aria-label="Filter announcements by status"`): `All Status` (`all`), `Sent` (`sent`), `Scheduled` (`scheduled`), `Draft` (`draft`).
- **Columns:** `Title` (shows pin icon, 🔥 urgent icon, clip icon, and message preview), `Target Audience`, `Sent / Scheduled`, `Reach` (`—` if not sent), `Views` (shows count + open rate `%`), `Status` (`Sent`, `Scheduled`, `Draft`), `Actions`.
- **Pagination:** `TablePagination`, default `10` rows/page, `itemLabel="announcements"`.
- **Row Actions:**

| Action / Icon | Shown For | Exact Tooltip / Label | Behavior |
|---------------|-----------|-----------------------|----------|
| `Publish` | `draft` only | `Publish Draft Now` | Immediately updates status to `'sent'` and notifies recipients. |
| Pin icon | All rows | `Pin to Top` / `Unpin Announcement` | Toggles `is_pinned` via `updateAnnouncement`. |
| Pencil icon | All rows | `Edit Announcement` | Loads announcement into Composer, switches to `Create Announcement` tab, scrolls to top. |
| Refresh icon | `sent` only | `Resend Notification Alert` | Opens confirmation dialog → calls `resendAnnouncement(ann.id)`. |
| XCircle icon | `scheduled` only | `Cancel Scheduled Delivery` | Opens danger confirmation dialog → calls `cancelScheduledAnnouncement(ann.id)`. |
| Eye icon | All rows | `View Details & Analytics` | Fetches full details (including `readers`) and opens Details modal. |
| Trash icon | All rows | `Delete Announcement` | Opens danger confirmation dialog → permanently deletes via `deleteAnnouncement`. |

#### F. Modals on `/institution/announcements`

1. **Announcement Details & Reader List:** Displays title, audience badge, 4 metric tiles (`Reach`, `Total Views`, `Open Rate`, `Likes`), full `Announcement Body`, optional `AttachmentPreview`, and **`Recipient Interactions (${length})`** showing each reader's name, role, optional thumbs-up icon, and `Read on <date>` or `Unread`.
2. **Announcements Performance & Reach Analytics:** Displays `Recipient Deliveries`, `Average Open Rate`, and **`Top Viewed Announcements`** (top 5 sent announcements sorted by `views_count`).
3. **Delivery Channels & Security:** Read-only truthfulness modal detailing three active systems: **Scoped Real-Time Alerts (Active)** (Socket.IO), **Authenticated Media & File Delivery (Active)** (tenant-isolated attachments up to `${MAX_ANNOUNCEMENT_FILE_MB} MB`), and **Automated Scheduled Dispatch (Active)** (dispatched in UTC). Includes link **`Open Institution Settings`** (`/institution/settings`) and **`Close`**.

### 2.3 Step-by-Step "How to Use" Workflows

#### Workflow 2A: Send an Immediate Scoped Announcement
1. Go to **Announcements** (`/institution/announcements`) on the **`Create Announcement`** tab.
2. Under **Send To**, select **`Custom`**.
3. Pick one or more filters: **`Department`**, **`Academic Year`**, **`Batch`**, and/or **`Section`**.
4. Choose a **Priority** (`Normal`, `! Important`, `🔥 Urgent`) and **Category** (`General`, `Cancellation`, `Schedule`, `Exam`, `Event`).
5. Enter **`Title *`** (max 255 chars) and **`Message *`** (max 2000 chars). Use toolbar buttons to insert bold/italic/underline/lists/links.
6. Optionally click **`Upload File`** to attach a PDF/image/doc/video/audio/CSV/ZIP.
7. Optionally check **`Pin to top of feed`**.
8. Toggle **`Student View`** / **`Instructor View`** in the right preview pane to verify appearance.
9. Click **`Send Announcement`**.

#### Workflow 2B: Schedule an Announcement for Future Delivery
1. Compose the announcement as above.
2. Check **`Schedule for later`**.
3. Pick a future date and time in the `datetime-local` field.
4. Click **`Schedule Announcement`**.
5. Monitor it under the **`Scheduled`** tab. To stop dispatch, click the **Cancel Scheduled Delivery** (`XCircle`) icon in its row and confirm.

#### Workflow 2C: Use a Quick Template or Manage Drafts
1. Click any of the 4 cards under **Quick Templates** (`Lab Cancellation`, `Schedule Update`, `Exam Notice`, `General Notice`). It switches to **`Create Announcement`** and pre-fills Title, Message, Category, and Priority.
2. Edit as needed, then click **`Save as Draft`** (only Title is required) to park it under **`Drafts`**.
3. Later, open **`Drafts`** and click **`Publish`** directly in the row—or click the **Pencil** icon to refine and publish.

### 2.4 Edge Cases, Guards & Troubleshooting

| Symptom / Edge Case | Cause / Guard | Resolution |
|---------------------|---------------|------------|
| `Send Announcement` fails with `"Choose at least one department, academic year, batch, or section..."` | `Custom` target selected with all 4 dropdowns left at "All". | Select at least one scope filter or switch target to `Everyone`, `Students Only`, or `Instructors Only`. |
| Scheduled send blocked with `"Scheduled delivery must be in the future."` | Chosen `datetime-local` value is `<= Date.now()`. | Pick a timestamp strictly after the current time. |
| `Schedule for later` and `Save Draft` disappear while editing | Editing an announcement whose `status` is already `'sent'`. | Sent notices can only be updated with **`Save Changes`**; use **Resend** to re-alert recipients. |
| Applying a Quick Template wiped an uploaded attachment | `applyTemplate` intentionally resets `attachment` to `null`. | Re-upload the attachment after selecting the template. |
| File upload rejected | Exceeds `${MAX_ANNOUNCEMENT_FILE_MB} MB` or unsupported file type. | Compress/convert file to an accepted format under the size limit. |

---

## 3. Notifications (`/institution/notifications`)

### 3.1 Route, Sidebar Path & Access

- **URL:** `/institution/notifications`
- **Sidebar / Shell Label:** `Notifications`
- **Header Title / Subtitle:** `Notifications` — *"Track campus alerts, filter by category, and control which in-app notifications are delivered to your admin team."*
- **Access Requirement:** Authenticated `institution_admin`.

### 3.2 Complete UI & Options Reference

#### A. Tabs

| Tab | Exact Label | Badge | Purpose |
|-----|-------------|-------|---------|
| `inbox` | `Inbox` | Unread count badge (shown if `unread > 0`) | View, filter, search, expand, read/unread, delete, and jump to deep-linked pages. |
| `preferences` | `Alert Preferences` | `${activePrefCount}/6` | Enable/disable the 6 in-app alert routing rules. |

#### B. Inbox Tab Controls

| Control | Exact Label / Options | Default | Behavior |
|---------|----------------------|---------|----------|
| **Header Summary** | `In-app notification inbox` — `${unread} unread · ${total} matching notices` | Live counts | Updates on filter/refresh/mutations. |
| **Action Buttons** | `Refresh` \| `Mark all read` (visible when `unread > 0`) \| `Clear read` (visible when any loaded row is read) | — | Refreshes list, marks all notices read, or removes read notices. |
| **Status Filter Pills** | `all`, `unread` (shows count when `> 0`), `read` | `all` | Filters inbox by read state. |
| **Search Box** | Placeholder `Search notices...`, `aria-label="Search notifications"` | Empty | Filters inbox notices by text. |
| **Category Filter Pills** | `All Types` (`all`), `Support` (`support`), `Alerts` (`alert`), `Announcements` (`announcement`), `Environments` (`environment`), `Billing` (`billing`), `Sessions` (`sessions` — aggregates `session_reminder`, `session_scheduled`, `session_started`, `session_ended`, `catchup_available`) | `all` | Filters inbox by category group. |
| **Row Interactions & Actions** | Click notice body (expand/collapse full message), `Mark as read` / `Mark as unread` icon, `Delete notification` trash icon, Deep Link button | `20` items/page (`per_page: 20`) | Deep links map by type: `support` → `/institution/help?tab=tickets` (`Open Support Tickets`), `announcement` → `/institution/announcements` (`View Announcements`), `billing` → `/institution/billing` (`Open Billing & Plan`), `environment` → `/institution/environments` (`View Environments`), session types → `/institution/sessions` (`Open Sessions`), `security` → `/institution/security` (`Open Security`). Default `Alert` has no link. |
| **Pagination** | `Previous` / `Next` (`Page {page} of {pages}`) | Hidden if single page | Navigates 20-item pages. |

#### C. Alert Preferences Tab Controls

- **Header Buttons:** **`Reset Defaults`** (calls `resetInAppAlertPreferences`) | **`Save Preferences`** / **`Saved`** (disabled when `!prefsDirty || savingPrefs`).
- **6 Toggle Switches (all default `true`):**
  1. `support_updates` — **Support Ticket Replies & Resolutions**
  2. `environment_updates` — **Environment Request Decisions**
  3. `billing_alerts` — **Billing, Plan & Quota Alerts**
  4. `session_alerts` — **Lab Session Activity**
  5. `announcements` — **Platform & Campus Announcements**
  6. `security_alerts` — **Security & User Onboarding Events**

#### D. Right Sidebar Cards (Visible on Both Tabs)

1. **Test the in-app bell:** Button **`Send test notification`** → calls `sendTestNotification('in_app', user?.email || '')`, dispatches `nexlab:notifications-updated` window event, switches to **Inbox**, resets filters to `all`, and refreshes.
2. **Inbox Summary:** Live counts for **`Unread Notices`**, **`Support Notices`**, and **`Active Alert Rules`** (`${activePrefCount} of 6`).
3. **Delivery channels:** Displays **`In-app bell`** (`ACTIVE`) and **`Email / SMS / Push`** (`NOT CONNECTED` — *"External SMTP/SMS gateways are not configured on this deployment."*).

### 3.3 Step-by-Step "How to Use" Workflows

#### Workflow 3A: Triage and Act on Inbox Alerts
1. Open **Notifications** (`/institution/notifications`).
2. Click **`unread`** to focus on new alerts, or pick a category pill (e.g., **`Support`**, **`Billing`**, **`Sessions`**).
3. Type keywords into **`Search notices...`** if needed.
4. Click a notification row to expand the full message body.
5. Click its deep-link button (e.g., **`Open Support Tickets`**) to jump straight to the relevant portal page.
6. Use the row check/mail icon to toggle read/unread, the trash icon to delete, or header buttons **`Mark all read`** / **`Clear read`** for bulk cleanup.

#### Workflow 3B: Configure Alert Routing Preferences
1. Switch to the **`Alert Preferences`** tab.
2. Toggle any of the 6 alert categories (`Support Ticket Replies & Resolutions`, `Environment Request Decisions`, `Billing, Plan & Quota Alerts`, `Lab Session Activity`, `Platform & Campus Announcements`, `Security & User Onboarding Events`) on or off.
3. Click **`Save Preferences`** (button enables only when changes are unsaved).
4. To restore all 6 defaults, click **`Reset Defaults`**.

#### Workflow 3C: Verify Live Bell Delivery
1. In the right sidebar under **Test the in-app bell**, click **`Send test notification`**.
2. The page switches to **Inbox**, clears active filters to `all`, refreshes, and updates the global bell counter.

### 3.4 Edge Cases, Guards & Troubleshooting

| Symptom / Edge Case | Cause / Guard | Resolution |
|---------------------|---------------|------------|
| `Save Preferences` button is disabled | No preference changed since last load/save (`!prefsDirty`) or save is in progress. | Toggle at least one alert rule before saving. |
| No emails/SMS arriving for alerts | **Email / SMS / Push** is `NOT CONNECTED` on this deployment. | Use the **In-app bell** and **Notifications Inbox**; external gateways are not configured. |
| `Clear read` button not visible | None of the currently loaded rows are marked read (`!rows.some(r => r.is_read)`). | Button appears automatically once at least one visible notice is read. |

---

## 4. Help & Support (`/institution/help`)

### 4.1 Route, Sidebar Path & Access

- **URL:** `/institution/help` (supports query param `?tab=tickets` to open **My Support Tickets** directly)
- **Sidebar / Shell Label:** `Help & FAQ`
- **Header Title / Subtitle:** `Help & Support` — *"Search the knowledge base, ask the FAQ assistant, or track live support tickets with NexLab Platform Support."*
- **Access Requirement:** Authenticated `institution_admin`.
- **Keyboard Shortcut:** Pressing `Escape` closes all modals (Raise Ticket, FAQ Assistant, Ticket Thread, Helpful Resource).

### 4.2 Complete UI & Options Reference

#### A. Tabs

| Tab | Exact Label | Badge | Purpose |
|-----|-------------|-------|---------|
| `kb` | `Knowledge Base & FAQ` | — | Search guides, browse topics, expand & rate FAQs. |
| `tickets` | `My Support Tickets` | `${ticketCounts.all}` (violet highlight when `open + in_progress > 0`) | View, filter, search, create, reply to, close, and reopen support tickets. |

#### B. Knowledge Base & FAQ Tab (`kb`)

| Section / Control | Exact Label / Options | Default / Behavior |
|-------------------|----------------------|--------------------|
| **Search Hero Card** | Headline `How can we help you?`, input placeholder `Search articles (students, billing, AI quotas…)`, submit button `Search` | Submits query to `getHelpOverview({ category, q })` and smooth-scrolls to FAQs. |
| **Popular Searches** | Dynamic from API; fallback tags: `Add students`, `Schedule session`, `AI usage`, `Billing issues`, `Reset password` | Clicking a tag fills the search box, runs search, and scrolls to FAQs. |
| **Browse Help Topics Grid** | Topic cards with icon, title, description, article count; header link `View All Articles` | Clicking a topic sets `selectedCategory` and scrolls to FAQs. `View All Articles` clears both category and search query. |
| **FAQ Category Dropdown** | `aria-label="Filter FAQ category"` — `All Categories` (`all`) + dynamic `topics` | Immediately re-fetches FAQs for the selected category. |
| **FAQ Accordion Items** | First 2 FAQs auto-expanded on initial load. Feedback row: `Was this helpful?` → `Yes (${helpful_count})` \| `No (${unhelpful_count})` | Ratings are persisted locally in `localStorage` (`nexlab_rated_faqs_v1`) to prevent duplicate voting. |
| **Empty Search State** | `No matching articles found` — buttons `Clear Filter` \| `Raise a Ticket` | Opens ticket modal or resets filters. |

#### C. My Support Tickets Tab (`tickets`)

| Control | Exact Label / Options | Default / Behavior |
|---------|----------------------|--------------------|
| **Header Actions** | `Refresh` \| `Raise New Ticket` | Reloads ticket list or opens **Raise a Support Ticket** modal. |
| **Status Filter Pills** | `All (${counts.all})`, `Open (${counts.open})`, `In Progress (${counts.in_progress})`, `Resolved (${counts.resolved})`, `Closed (${counts.closed})` | Default: `All` (`all`). |
| **Search Box** | Placeholder `Search tickets...` | Live-filters tickets via `getSupportTickets({ status, q })`. |
| **Ticket Cards** | Shows `#${ticket_number}`, uppercase `category` badge, `status` pill (`open`, `in progress`, `resolved`, `closed`), `subject`, 2-line `message` preview, `Priority: <PRIORITY>`, `${reply_count} replies`, and `Open Conversation →` | Click anywhere on a card to open the **Full Ticket Thread** modal. |
| **Pagination** | `TablePagination`, default `6`/page, options `[6, 12, 24]`, `itemLabel="tickets"`, `compact`, `hideIfSinglePage` | Paginates ticket cards. |

#### D. Right Sidebar Cards (Visible on Both Tabs)

1. **Contact Support:** Online status pill (`FAQ Assistant Active` fallback); 3 channel rows:
   - **`FAQ Assistant`** → **`Start Chat`** (opens Interactive FAQ Assistant modal).
   - **`Raise a Ticket`** → **`Create Ticket`** (opens Raise Support Ticket modal).
   - **`Email Support`** (`support@nexlab.io` fallback) → **`Send Email`** (`mailto:` link).
   - Hours box: `Mon - Sat 9:00 AM - 6:00 PM (IST)` + `Average response time: < 2 hours`.
   - Footer link: **`View My Support Tickets (${ticketCounts.all})`**.
2. **Helpful Resources:** Header **`View All`** (opens first resource modal) + list of resource guide items (clickable to open Resource Detail modal).
3. **Still need help?:** Promo card with **`Contact Support →`** button (opens Raise Support Ticket modal).

#### E. Modals on `/institution/help`

| Modal | Fields / Exact Options | Validation & Behavior |
|-------|------------------------|-----------------------|
| **Raise a Support Ticket** | `Subject *` (required), `Category` dropdown (`general` General Support, `account` Account & Identity, `ai` AI & Quotas, `billing` Billing & Invoices, `academic` Academic / Sessions, `technical` Technical Glitch, `bug` Bug Report, `security` Security & 2FA), `Priority` dropdown (`low` Low, `medium` Medium, `high` High, `urgent` Urgent), `Description *` (textarea, `rows={5}`, required) | Default Category `general`, Priority `medium`. Submitting creates ticket, switches to **My Support Tickets**, resets status filter to `all`, and opens the new ticket thread immediately. |
| **NexLab Assistant (FAQ Chatbot)** | Scrollable chat history + input `Type your question...` + Send button | Posts to `/institution/help/assistant`. Bot responses with `suggest_ticket` or `sourceQuestion` include an **`Escalate to Support Ticket`** button that pre-fills the Raise Ticket modal (`subject` max 120 chars, `message` prefixed with `"Question escalated from FAQ Assistant:\n\n"`). |
| **Full Ticket Thread & Two-Way Replies** | Shows `#ticket_number`, status badge, subject, category/priority/date, original message, optional green **Resolution Note**, chronological **Conversation** timeline (`· NexLab Support` vs `· Your Team`), reply textarea, **`Close Ticket`** (when not closed) / **`Reopen Ticket`** (when closed), and **`Send Reply`** | Replying to a `resolved` or `closed` ticket **automatically reopens** the ticket. |
| **Helpful Resource Guide** | Title, description, optional bulleted `content` lines, **`Close`**, and optional **`Open in NexLab`** button | **`Open in NexLab`** appears only when `resource.link` starts with `/institution/` and navigates via `router.push`. |

### 4.3 Step-by-Step "How to Use" Workflows

#### Workflow 4A: Search the Knowledge Base & Rate an Article
1. Open **Help & Support** (`/institution/help`) on **`Knowledge Base & FAQ`**.
2. Type keywords (e.g., `billing issues`) and click **`Search`**, click a **Popular searches** tag, or click a **Browse Help Topics** card.
3. Click an FAQ row to expand its answer.
4. Click **`Yes`** or **`No`** under **Was this helpful?** to record your rating once.

#### Workflow 4B: Ask the FAQ Assistant & Escalate to a Ticket
1. In the right sidebar under **Contact Support**, click **`Start Chat`**.
2. Type your question into **`Type your question...`** and press Enter or click the Send button.
3. If the answer isn't sufficient, click **`Escalate to Support Ticket`** inside the assistant bubble.
4. Review the pre-filled **Subject** and **Description**, adjust **Category** / **Priority**, and click **`Submit Ticket`**.

#### Workflow 4C: Reply to, Close, or Reopen a Support Ticket
1. Switch to **`My Support Tickets`** (or open `/institution/help?tab=tickets`).
2. Filter using the status pills or **`Search tickets...`**.
3. Click any ticket card to open its full conversation thread.
4. Type a follow-up in the reply box and click **`Send Reply`**. (If the ticket was Resolved or Closed, sending a reply automatically reopens it.)
5. Use **`Close Ticket`** or **`Reopen Ticket`** to change ticket status manually.

### 4.4 Edge Cases, Guards & Troubleshooting

| Symptom / Edge Case | Cause / Guard | Resolution |
|---------------------|---------------|------------|
| FAQ rating shows toast `"You have already submitted feedback for this article."` | Rated article ID is saved in `localStorage` (`nexlab_rated_faqs_v1`). | Normal duplicate-vote guard. |
| FAQ Assistant shows `"Could not reach the help assistant right now."` | `/institution/help/assistant` request failed or timed out. | Click **`Escalate to Support Ticket`** right inside the fallback message to open a ticket with your question pre-filled. |
| `Open in NexLab` button missing in a resource modal | `activeResource.link` does not start with `/institution/`. | Button intentionally renders only for internal Institution Portal routes. |

---

## 5. Institution Settings (`/institution/settings`)

### 5.1 Route, Sidebar Path & Access

- **URL:** `/institution/settings`
- **Sidebar / Shell Label:** `Institution Settings`
- **Header Title / Subtitle:** `Institution Settings` — *"Configure campus identity, user onboarding rules, academic defaults, and exam integrity policies."*
- **Access Requirement:** Authenticated `institution_admin`.
- **Header Action Bar:** Displays an **`Unsaved changes`** badge + **`Discard`** button whenever `isDirty` is true, plus the primary **`Save Settings`** button (disabled when `saving \|\| loading \|\| loadError`).
- **Identity Header Card:** Shows campus logo preview (falls back to `Building2` icon if broken), institution name, `Institution Code: <code> · <type>`, and `planPill`.

### 5.2 Complete UI & Options Reference

#### Tab 1: `Organization & Branding` (`org`)

| Field / Control | Exact Label / Options | Default / Validation | Behavior |
|-----------------|----------------------|----------------------|----------|
| **Campus Logo** | Hidden file input (`accept="image/png,image/jpeg,image/webp"`), **`Upload Logo`** button, **`Remove Logo`** button (when URL set), URL text input (`placeholder="https://college.edu/logo.png or uploaded path"`) | Max file size **2 MB**; URL `maxLength={500}` | Uploads image or accepts a direct URL/path. |
| **Institution Type** | Select options: `University`, `Engineering College`, `Polytechnic / Diploma`, `High School / K-12`, `Training Institute` | Default: `University` | Updates tenant institution classification. |
| **Verified Email Domain** | Text input (`placeholder="e.g. college.edu"`) | `maxLength={120}` | Used by **Enforce Verified Email Domain** on Tab 2. |
| **Primary Contact Email** | Email input (`placeholder="admin@college.edu"`) | `type="email"`, `maxLength={254}` | Campus primary admin contact email. |
| **Billing Email** | Email input (`placeholder="accounts@college.edu"`) | `type="email"`, `maxLength={254}` | Accounts/billing contact email. |
| **Campus Phone** | Text input (`placeholder="+91 80 1234 5678"`) | `maxLength={20}` | Official campus phone number. |
| **Website** | URL input (`placeholder="https://college.edu"`) | `type="url"`, `maxLength={300}` | Official institution website. |
| **Campus Address** | Text input (`placeholder="Street, City, State, Postal Code"`) | `maxLength={500}` | Physical campus address. |

#### Tab 2: `Access & Onboarding` (`access`)

| Field / Control | Exact Label / Options | Default / Validation | Behavior |
|-----------------|----------------------|----------------------|----------|
| **Enforce Verified Email Domain** | Toggle switch (shows badge `@<domain>` or `Set domain first`) | Default: `false`. Disabled when `!email_domain.trim() && !enforce_email_domain`. | Save guard blocks saving if enabled while `Verified Email Domain` is blank. |
| **Require Password Reset on First Login** | Toggle switch | Default: `true` | Forces newly onboarded users to change their temporary password at first sign-in. |
| **Default Institution Timezone** | Select: `(GMT+05:30) Asia/Kolkata`, `(GMT+00:00) UTC`, `(GMT-05:00) America/New_York`, `(GMT-08:00) America/Los_Angeles`, `(GMT+01:00) Europe/London`, `(GMT+04:00) Asia/Dubai`, `(GMT+08:00) Asia/Singapore` | Default: `(GMT+05:30) Asia/Kolkata` | Default timezone for lab schedules and reports. |
| **Default Portal Language** | Select: `English (India)`, `English (US)`, `English (UK)` | Default: `English (India)` | Default portal display language. |

#### Tab 3: `Academic & Lab Defaults` (`academic`)

| Field / Control | Exact Label / Options | Default / Validation | Behavior |
|-----------------|----------------------|----------------------|----------|
| **Default Lab Session Duration (minutes)** | Number input | Default: `90`; clamped `min=30`, `max=360` onBlur & save | Pre-fills duration when creating new lab sessions. |
| **Default Passing Score (%)** | Number input | Default: `40`; clamped `min=0`, `max=100` onBlur & save | Default passing grade threshold. |
| **Auto-Close Idle Live Sessions (minutes)** | Select: `0` (`Disabled (manual close only)`), `60` (`After 60 minutes`), `120` (`After 120 minutes`), `180` (`After 180 minutes (recommended)`), `240` (`After 240 minutes`), `360` (`After 360 minutes`) | Default: `180` | Automatically closes idle live lab sessions after selected timeout. |
| **Allow Late Lab Submissions** | Toggle switch | Default: `true` | Controls whether students can submit past session end time. |
| **Late Submission Grace Period (minutes)** | Number input | Shown **only when `Allow Late Lab Submissions` is ON**. Default: `30`; clamped `min=0`, `max=1440` onBlur & save | Defines grace window after deadline. |

#### Tab 4: `Integrity & Certificates` (`integrity`)

| Field / Control | Exact Label / Options | Default / Validation | Behavior |
|-----------------|----------------------|----------------------|----------|
| **Strict Exam Mode by Default** | Toggle switch | Default: `true` | Enables strict proctoring defaults for exam sessions. |
| **Plagiarism Flag Threshold** | Range slider | Default: `80%`; `min=50`, `max=100`, `step=5` | Minimum similarity percentage to flag a submission for plagiarism review. |
| **Allow Student Certificate Downloads** | Toggle switch | Default: `true` | Controls whether students can download completion certificates. |
| **Require Instructor Approval for Re-submissions** | Toggle switch | Default: `false` | Requires instructor sign-off before students can re-submit graded work. |

#### Footer Bar, Right Rail & Modal

- **Footer Bar Buttons:** **`Request Name / Code Change`** (opens modal), **`Reset Policy Defaults`** (shown on policy tabs, resets defaults via `handleResetDefaults`), and **`Save Settings`**.
- **Right Rail — `Active Policy Summary`:** 6 live summary rows: `Domain Enforcement` (`@<domain>` or `Off`), `First-Login PW Reset` (`Required` / `Optional`), `Default Lab Duration` (`<n> min`), `Passing Threshold` (`<n>%`), `Strict Exam Mode` (`On` / `Off`), `Plagiarism Flag` (`≥ <n>%`).
- **Right Rail — `Related Administration` (6 Quick Links):** `Billing & Plan` (`/institution/billing`), `Notifications` (`/institution/notifications`), `Environment Requests` (`/institution/environments`), `Security & Compliance` (`/institution/security`), `AI & Usage` (`/institution/ai-usage`), `Admin Profile` (`/institution/profile`).
- **Modal — `Request Institution Identity Change`:** Displays verified `identity.name` and `identity.code`, textarea **`Requested Change Details`** (`rows={4}`), **`Cancel`**, and **`Submit Support Request`** (disabled when empty). Creates a support ticket with `category: 'account'`, `priority: 'medium'`, `subject: 'Institution Identity Change Request (${identity.code})'`.

### 5.3 Step-by-Step "How to Use" Workflows

#### Workflow 5A: Update Campus Logo & Organization Details
1. Open **Institution Settings** (`/institution/settings`) → **`Organization & Branding`**.
2. Click **`Upload Logo`** and select a PNG, JPG, or WebP image (max 2 MB)—or paste a URL into the logo path input.
3. Update **`Institution Type`**, **`Verified Email Domain`**, **`Primary Contact Email`**, **`Billing Email`**, **`Campus Phone`**, **`Website`**, or **`Campus Address`**.
4. Click **`Save Settings`** in the header or footer.

#### Workflow 5B: Enforce Campus Email Domain on Onboarding
1. On **`Organization & Branding`**, enter your domain (e.g., `college.edu`) in **`Verified Email Domain`**.
2. Switch to **`Access & Onboarding`**.
3. Turn ON **`Enforce Verified Email Domain`**.
4. Review **`Require Password Reset on First Login`**, **`Default Institution Timezone`**, and **`Default Portal Language`**.
5. Click **`Save Settings`**.

#### Workflow 5C: Configure Academic Defaults & Exam Integrity
1. Open **`Academic & Lab Defaults`** to adjust session duration (`30–360` min), passing score (`0–100%`), idle auto-close, and late submission grace period (`0–1440` min).
2. Open **`Integrity & Certificates`** to set **`Strict Exam Mode by Default`**, slide **`Plagiarism Flag Threshold`** (`50–100%`), and toggle certificate downloads or re-submission approval.
3. Verify the live preview in the right-hand **`Active Policy Summary`** card, then click **`Save Settings`**.

#### Workflow 5D: Request an Official Institution Name or Code Change
1. Click **`Request Name / Code Change`** in the footer bar.
2. Describe the official name or code update inside **`Requested Change Details`**.
3. Click **`Submit Support Request`** to create a tracked `account` ticket with Platform Support.

### 5.4 Edge Cases, Guards & Troubleshooting

| Symptom / Edge Case | Cause / Guard | Resolution |
|---------------------|---------------|------------|
| `Enforce Verified Email Domain` toggle is disabled | `Verified Email Domain` is blank on the `Organization & Branding` tab. | Enter a valid domain first, then return to `Access & Onboarding`. |
| Number input snaps back on blur | Out-of-range values are clamped automatically (`30–360` duration, `0–100` passing score, `0–1440` grace period). | Enter a value within the permitted range. |
| `Late Submission Grace Period (minutes)` field is hidden | `Allow Late Lab Submissions` is turned OFF. | Turn ON `Allow Late Lab Submissions` to configure the grace period. |
| Logo upload rejected | File exceeds 2 MB or is not PNG/JPEG/WebP. | Resize/convert the image to PNG, JPG, or WebP under 2 MB. |

---

## 6. Profile & Settings (`/institution/profile`)

### 6.1 Route, Sidebar Path & Access

- **URL:** `/institution/profile`
- **Sidebar / Shell Label:** `Profile`
- **Header Title / Subtitle:** `Profile & Settings` — *"Manage your account, security, notifications and preferences."*
- **Header Action Button:** **`View as Public Profile`** (opens Public Profile Preview modal).
- **Access Requirement:** Authenticated `institution_admin`.

### 6.2 Complete UI & Options Reference

#### A. Tab Navigation Bar (1 Local Tab + 4 Cross-Page Links)

| Tab | Exact Label | Action |
|-----|-------------|--------|
| `profile` | `Profile & Security` | Active local view on `/institution/profile`. |
| `notifications` | `Notifications` | Navigates to `/institution/notifications`. |
| `billing` | `Plan & Billing` | Navigates to `/institution/billing`. |
| `ai` | `AI & Usage` | Navigates to `/institution/ai-usage`. |
| `faq` | `Help & FAQ` | Navigates to `/institution/help`. |

#### B. Left Column Cards

| Card | Controls / Fields / Exact Labels | Defaults & Validation | Behavior |
|------|----------------------------------|-----------------------|----------|
| **Profile Hero Banner** | Avatar circle (image or initials), camera badge button, **`Change Photo`** button, name + `Administrator` badge, institution name, email, phone (`No phone on file` fallback), bio quote | Accepts `image/png,image/jpeg,image/gif,image/webp`; max **5 MB**. | Calls `authService.uploadAvatar(file)` and updates React Query + Zustand auth store immediately. |
| **Personal Information** | Header button **`Edit Profile`** (becomes **`Cancel`** + **`Save Changes`** in edit mode). 8 fields: `Full Name` (editable, required non-empty), `Role` (read-only), `Email Address` (read-only), `Institution` (read-only), `Phone Number` (editable), `Time Zone` (editable, default `(GMT+05:30) Asia/Kolkata`), `Personal Bio / Mission` (editable), `Language` (editable, default `English (India)`) | All editable fields are disabled until **`Edit Profile`** is clicked. | Saves via `institutionService.updateProfile` and refreshes shared cache. |
| **Change Password** | `Current Password` (required), `New Password` (required), `Confirm New Password` (required), each with Eye/EyeOff visibility toggle; submit button **`Update Password`** | `>= 8` chars, `<= 72` UTF-8 bytes, must include **uppercase, lowercase, and a number**, and match `Confirm New Password`. | Calls `authService.changePassword(current, newPw)`. |
| **Multi-factor authentication (TOTP)** | Status icon & title (`Not configured` / `Authenticator 2FA Active`). Button: **`Set Up Authenticator 2FA`** or **`Disable 2FA`** | Uses `TwoFactorSetupModal` (QR/secret + verification). Disabling opens a `promptDialog` requiring **current password OR a 6-digit TOTP code**. | Calls `authService.setup2FA()` / `authService.toggle2FA()`. |

#### C. Right Column Cards

| Card | Exact Items / Labels | Behavior |
|------|----------------------|----------|
| **Account Summary** | 6 rows: `Member Since` (`D Mon YYYY`), `Last Login` (`D Mon YYYY, H:MM AM/PM`), `Account Status` (`● Active` / `● Suspended`), `Role`, `Multi-factor auth` (`● Active (TOTP)` / `● Not configured`), `Plan` + **`Manage`** button | Clicking **`Manage`** navigates to `/institution/billing`. |
| **Quick Actions** | 5 buttons: `Change Password`, `Set Up Authenticator 2FA` / `Disable Authenticator 2FA`, `Download My Data`, `Manage Sessions`, `Delete Account` (red danger style) | `Change Password` scrolls to & focuses the Current Password field. `Download My Data` calls `institutionService.exportUserData()`. `Manage Sessions` and `Delete Account` open their modals. |

#### D. Modals on `/institution/profile`

| Modal | Contents & Controls | Behavior |
|-------|---------------------|----------|
| **Manage Active Sessions** | Displays current device (`profileData.security.current_session.device` or `'Current browser session'`), IP address, last active timestamp, and green **`Current`** pill. | Read-only active session inspection. |
| **Delete Administrator Account** | Red warning banner, textarea for ownership transfer/decommission details, **`Close`**, and red **`Contact Support`** button (disabled when textarea empty). | Submits a high-priority support ticket (`subject: 'Administrator Account Ownership Transfer / Decommission'`, `category: 'account'`, `priority: 'high'`). Does **not** immediately wipe the tenant. |
| **Public Profile Preview** | Centered preview card showing avatar/initials, full name, `Institution Administrator`, institution name, bio quote, and **`Close Preview`**. | Shows how your admin card renders publicly. |
| **TwoFactorSetupModal** | Displays TOTP secret and `otpauth_uri` QR code setup + verification code input. | Upon verification, immediately flips `twoFactorEnabled` to `true` across local state, Zustand store, and React Query cache. |

### 6.3 Step-by-Step "How to Use" Workflows

#### Workflow 6A: Edit Personal Profile & Upload Avatar
1. Open **Profile & Settings** (`/institution/profile`).
2. Click **`Change Photo`** (or the camera badge on your avatar) and pick a PNG, JPG, GIF, or WebP image (max 5 MB).
3. Click **`Edit Profile`** in the **Personal Information** card.
4. Update **`Full Name`**, **`Phone Number`**, **`Time Zone`**, **`Personal Bio / Mission`**, or **`Language`**.
5. Click **`Save Changes`** (or **`Cancel`** to discard edits).

#### Workflow 6B: Change Your Password
1. Click **`Change Password`** in **Quick Actions** (or scroll to the **Change Password** card).
2. Enter **`Current Password`**.
3. Enter **`New Password`** (8+ chars, ≤ 72 bytes, with uppercase, lowercase, and a number) and re-enter it in **`Confirm New Password`**.
4. Use the eye icons to verify typing if needed, then click **`Update Password`**.

#### Workflow 6C: Enable or Disable Authenticator 2FA (TOTP)
1. **To enable:** Click **`Set Up Authenticator 2FA`**. Scan the QR code (or copy the secret) in Google Authenticator, Authy, or 1Password inside the modal, then enter the 6-digit verification code.
2. **To disable:** Click **`Disable 2FA`**, enter either your **current password** or a live **6-digit TOTP code** in the prompt dialog, and click **`Disable 2FA`**.

#### Workflow 6D: Export Data or Request Ownership Transfer / Account Decommission
1. Click **`Download My Data`** in **Quick Actions** to trigger an export of your account data.
2. To inspect your active browser session, click **`Manage Sessions`**.
3. To transfer institution admin ownership or decommission your account, click **`Delete Account`**, describe the transition details, and click **`Contact Support`** to file a high-priority `account` ticket.

### 6.4 Edge Cases, Guards & Troubleshooting

| Symptom / Edge Case | Cause / Guard | Resolution |
|---------------------|---------------|------------|
| `New password must be 72 bytes or fewer.` | Bcrypt hard limit enforced client-side using `TextEncoder().encode`. | Use a password between 8 characters and 72 UTF-8 bytes. |
| `Role`, `Email Address`, and `Institution` cannot be edited | Protected identity fields are read-only in Personal Information. | Submit an identity/account change request via **Institution Settings** or **Help & Support**. |
| Avatar upload fails | File exceeds **5 MB** or unsupported format. | Choose a PNG, JPEG, GIF, or WebP image ≤ 5 MB. |
| Clicking `Delete Account` doesn't delete immediately | Safety guard: admin deletion requires ownership transfer verification by Platform Support. | Submit the ticket in the modal and track progress under `/institution/help?tab=tickets`. |
| Clicking `Notifications`, `Plan & Billing`, `AI & Usage`, or `Help & FAQ` tabs leaves the page | Those 4 tabs are cross-page navigation shortcuts using `router.push(...)`. | Use the browser Back button or sidebar `Profile` link to return. |
