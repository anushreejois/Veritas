# Design System Specification — Veritas AI PM Copilot

## 1. Design Direction & Principles
* **Style**: Clean, high-trust Analytical Enterprise SaaS (inspired by Linear, Productboard, and Notion).
* **Mood**: Calm, authoritative, transparent, and data-dense without visual clutter.
* **Evidence Over Decoration**: Every AI-generated insight must visually display its supporting data count and clickable citation pills.
* **Progressive Disclosure**: Keep dashboards clean; reveal raw customer quotes inside a slide-over Evidence Drawer on click.

---

## 2. Color Palette & Tokens

| Token Name | Hex Code | Tailwind Equivalent | Usage Rule |
|:---|:---|:---|:---|
| **Primary** | `#0F172A` | `slate-900` | Primary navigation, primary CTA buttons, dark headers, key metric figures. |
| **Secondary / Accent** | `#0F766E` | `teal-700` | Active tabs, verified citation badges (`[ID: #402]`), positive trend indicators. |
| **Background** | `#F8FAFC` | `slate-50` | Main application canvas background. |
| **Surface** | `#FFFFFF` | `white` | Cards, tables, PRD editor canvas, slide-over Evidence Drawer. |
| **Text Primary** | `#1E293B` | `slate-800` | Headings, PRD body copy, primary table values. |
| **Text Muted** | `#64748B` | `slate-500` | Timestamps, metadata labels, helper descriptions. |
| **Border** | `#E2E8F0` | `slate-200` | 1px hairline borders separating cards, table rows, and drawers. |
| **Warning (Conflict)** | `#D97706` / `#FEF3C7` bg | `amber-600` / `amber-100` | 'Say vs. Do Conflict' badges and 'Loud User Outlier' warnings. |
| **Error** | `#DC2626` / `#FEE2E2` bg | `red-600` / `red-100` | Validation failures, missing citation alerts, failed uploads. |

---

## 3. Typography, Spacing & Radius

### Typography Scale
* **Primary UI & Body Font**: `Inter`, sans-serif
* **Monospace Font**: `JetBrains Mono`, monospace (used for feedback IDs, formulas, API endpoints, JSON payloads, and user hashes)
* **Scale**:
  * **H1**: `24px` / font-weight `700` (line-height `32px`)
  * **H2**: `18px` / font-weight `600` (line-height `26px`)
  * **H3**: `15px` / font-weight `600` (line-height `22px`)
  * **Body**: `14px` / font-weight `400` (line-height `1.5` / `21px`)
  * **Small / Badge**: `12px` / font-weight `500` (line-height `16px`)
  * **Code / Mono**: `12px` / font-weight `400`

### Spacing Scale
Built on a strict **4px base unit**:
* `4px` (`space-1`), `8px` (`space-2`), `12px` (`space-3`), `16px` (`space-4`), `24px` (`space-6`), `32px` (`space-8`), `48px` (`space-12`).

### Border Radius Scale
* **Small (Inputs, Badges, Tags)**: `6px` (`rounded-md`)
* **Medium (Cards, Modals, Drawers)**: `8px` (`rounded-lg`)
* **Pill (Citation Tags, Status Badges)**: `9999px` (`rounded-full`)

---

## 4. Signature Domain Components

### 4.1. Citation Pill (`[ID: #402]`)
* **Visual Styling**: Inline interactive pill. Background `#F0FDFA` (`teal-50`), text `#0F766E` (`teal-700`), 1px solid `#99F6E4` (`teal-200`) border.
* **Interactions**:
  * **Hover**: Displays an inline tooltip preview of the scrubbed customer verbatim.
  * **Click**: Opens the right-hand Evidence Drawer focused on the specific citation record.

### 4.2. Evidence Drawer (Click-to-Verify Slide-Over)
* **Dimensions**: `420px` fixed width slide-over anchored to the right viewport boundary.
* **Header**: Displays Theme Title, `unique_user_count` vs. `total_mentions` ratio bar, and average sentiment severity.
* **Body**: Vertically scrollable feed of raw customer quotes. Each card displays:
  * Anonymized `user_id_hash` (truncated monospace pill, e.g., `user_a1b2c3...`).
  * Source badge (e.g., `Zendesk`, `G2 Review`, `Sales Call`).
  * Sentiment severity score (`1.0` to `5.0`).
  * Scrubbed verbatim text.

### 4.3. Conflict Alert Banner ("Say vs. Do")
* **Visual Styling**: Amber callout card (`#FEF3C7` fill with a `4px` solid left border in `#D97706`).
* **Content**: Explicitly states the divergence between qualitative user requests and quantitative product usage telemetry (e.g., *"Users loudly requested CSV export optimizations (48 mentions), but telemetry indicates feature usage dropped by 18.2% over the last 30 days."*).

### 4.4. Priority Weight Sliders
* **Visual Styling**: Smooth numeric sliders for Reach, Severity, and Effort.
* **Behavior**: Dragging any slider triggers client-side optimistic recalculation of all visible theme scores (<150ms) followed by debounced server persistence.

---

## 5. Mandatory UI States

Every asynchronous view across Themes, Prioritization Matrix, PRD Viewer, and Copilot Chat must implement three mandatory states:
1. **Skeleton Loading State**: Animated neutral slate skeletons mirroring the exact dimensions of final cards and tables. Never display a blank white page or generic spinning loader.
2. **Empty State**: Friendly analytical illustration, concise explanation, and a primary call-to-action button (e.g., *"Upload Sample Dataset"* or *"Ingest Customer Feedback"*).
3. **Error Retry State**: Card displaying the specific error message, an actionable remediation tip, and a prominent *"Retry Action"* button.
