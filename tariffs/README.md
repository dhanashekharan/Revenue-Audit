# Hospital-Wise Tariff Folder System (`tariffs/`)

Each Apollo hospital unit has its own isolated subfolder under `tariffs/<unit_code>/`.

## How to Add / Update a Hospital's Tariff (Zero Code Changes)
1. Open the **Tariff Ingester** tab in the web portal (`revenue-audit.apollohospitals.com`).
2. Select the target **Hospital Unit** (e.g., `chennai_greams`, `kolkata`, `excelcare`, `hyderabad_jubilee`).
3. Upload the payer/hospital Excel or PDF tariff (all unit-specific bed & ICU categories are auto-mapped and customizable).
4. Click **Download Hospital Tariff JSON**.
5. Upload that `.json` file into the matching hospital folder on GitHub:
   - Example: `tariffs/chennai_greams/niva_bupa_2026.json`
   - Optionally add the filename to `tariffs/<unit_code>/manifest.json` (the portal also auto-discovers any `.json` file uploaded directly into the folder!).

## Strict Isolation Guarantee
- Each hospital ONLY loads tariff JSON files from its own `tariffs/<unit_code>/` folder.
- Cross-hospital fallback is completely disabled — Chennai will never pull Guwahati or Kolkata rates.
