# Hospital-Wise & Global Tariff Folder System (`tariffs/`)

Each Apollo hospital unit has its own isolated subfolder under `tariffs/<unit_code>/`, plus a dedicated `tariffs/global/` folder for Pan-India / Corporate Global schedules.

## Folder Structure
- **`tariffs/<unit_code>/`** (e.g., `tariffs/chennai_greams/`, `tariffs/kolkata/`, `tariffs/excelcare/`, `tariffs/hyderabad_jubilee/`):
  - Strictly isolated to that specific hospital unit. No other hospital can see or pull rates from it.
- **`tariffs/global/`**:
  - For Corporate Global / Pan-India schedules (e.g., centrally negotiated national TPA tariffs) intended for **all** Apollo hospital locations.
  - Automatically appears across every hospital unit with a `🌐 Global` badge, listed alongside (never overwriting) that hospital's own unit-specific tariffs.

## How to Publish a Tariff (Directly from UI or Manual Upload)
1. Open the **Tariff Ingester** tab on `revenue-audit.apollohospitals.com`.
2. Select either a **specific Hospital Unit** or **🌐 Global — All Apollo Hospital Locations**.
3. Upload the Excel or PDF tariff (unit-specific room/ICU categories are auto-mapped and customizable).
4. Click **☁️ Publish Directly to GitHub Folder** (uploads directly from UI and updates `manifest.json`), **OR** click **📁 Download Hospital Tariff JSON** and upload it manually into `tariffs/<unit_code>/` or `tariffs/global/`.

## Large Tariff Support (No 2,000-Line or 5 MB Limits)
- Browser persistence uses **IndexedDB** (hundreds of MBs capacity — zero 5 MB `localStorage` crash, zero 2,000-line truncation).
- JSON payloads >500 rows are automatically compacted (removing redundant duplicate alias keys per row), keeping even a 15,000–25,000 line multi-bed SOC compact (~2–4 MB) for fast GitHub Pages CDN loading.
