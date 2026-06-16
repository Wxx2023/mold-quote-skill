---
name: mold-quote
description: Factory-specific injection mold quotation workflow for Chinese mold shops. Use when Codex needs to prepare, review, calculate, standardize, or explain a plastic injection mold quotation, mold modification, spare insert quote, tooling cost breakdown, or injection mold quote comparison from customer drawings, BOMs, part data, emails, spreadsheets, screenshots, or rough requirements.
---

# Mold Quote

## Overview

Use this skill to produce factory-style mold quotations in Chinese or bilingual Chinese/English. Treat quotation as an engineering estimate first, then a commercial document: clarify assumptions, separate cost drivers, and expose risks instead of hiding them inside one lump sum.

## Workflow

1. Collect inputs:
   - Part name, material, annual volume, target cycle time, product size/weight, tolerance, surface requirement, drawing revision, and sample deadline.
   - Mold type, cavity count, mold base standard, steel grade, hot runner/cold runner, slider/lifter/insert count, ejection method, texture/polish, trial requirements, and export requirement.
   - Commercial terms: currency, tax, payment terms, delivery term, lead time, validity period, packing, shipping responsibility, and whether spare parts are included.

2. If pricing details are missing, use the configurable factory defaults in `references/factory-pricing.json`, then clearly mark assumptions in the quotation.

3. For deterministic calculations, run `scripts/mold_quote_calculator.py` with an input JSON file. The script validates required fields before calculating and generates a Markdown quotation with cost breakdown, assumptions, risks, and terms.

4. For narrative or manual quoting, read `references/pricing-guide.md` and follow the section order there.

5. Before finalizing, check:
   - Steel and mold base are consistent with expected life and resin.
   - Complexity adders are justified by visible features.
   - Trial, design, CAM, CNC roughing, CNC finishing, EDM, wire cutting, grinding, fitting, polishing, heat treatment, inspection, management, margin, and tax are not accidentally omitted.
   - Lead time matches steel purchase, machining, fitting, texture/polish, T0/T1, and customer approval time.

## Factory Rate Rules

Use these factory defaults unless the user gives project-specific values:

- Mold design: 80 RMB/hour.
- CAM programming: 80 RMB/hour.
- CNC roughing: 35 RMB/hour; consider machining area, perimeter, stock allowance, and setup difficulty.
- CNC finishing: 60 RMB/hour.
- EDM: 30 RMB/hour.
- Wire cutting: distinguish fast wire, middle wire, and slow wire; default middle wire is 30 RMB/hour. Adjust by perimeter, area, round holes, knife count, and difficulty; difficult work can double.
- Grinding: 50-60 RMB/hour; default 55 RMB/hour.
- Fitting/assembly: 50-60 RMB/hour; default 55 RMB/hour.
- Polishing: 60 RMB/hour; consider polishing area and per-part requirement.
- Trial/injection machine configured cost rates: 90T = 110 RMB/hour, 120T = 110 RMB/hour, 160T = 110 RMB/hour, 250T = 140 RMB/hour, 280T = 140 RMB/hour, 380T = 170 RMB/hour.
- Unknown machine tonnage must be added to `trial_machine_rates` or supplied with `extras.trial_hourly_rate_override`; do not silently use a nearby tonnage.
- Historical calibration examples may use `trial_hourly_rate_override` to preserve the original quoted price. New quotes should use the current machine cost table unless the user gives a project-specific override.
- Heat treatment: 6.5 RMB/kg.
- Material costs are factory cost prices in `references/factory-pricing.json`: common steels, Fushun/Tiangong/Beizhong variants, German Groditz imports, aluminum plate, S136 hard material with 18 RMB/kg processing fee, and PVD process rates.
- Do not treat open-to-submarine/open-to-horn gate descriptions as purchased hot runner points unless the user explicitly specifies a hot runner brand/system. See the left-light-guide calibration case in `references/pricing-guide.md`: PMMA light guide, 408.0 x 4.2 x 66.0 mm, 2 cavities, S136, 1,000,000-shot life, 45 days, actual quote 58,760 RMB tax-included.

## Quote Output Standard

Use this order unless the user provides a required template:

1. Quotation header: customer, project, drawing revision, date, quote number if known.
2. Technical summary: product, mold type, cavities, steel, mold base, runner, expected life, surface, lead time.
3. Price table: itemized mold cost, optional parts, sample fee, spare parts, tax, total.
4. Included scope.
5. Exclusions and assumptions.
6. Key risks or points needing confirmation.
7. Commercial terms.

Keep the tone professional and factory-practical. Avoid overpromising precision when drawings are incomplete.

## Resources

- `references/pricing-guide.md`: detailed quoting logic, cost categories, lead-time rules, and quotation wording.
- `references/factory-pricing.json`: editable factory default rates and multipliers.
- `references/sample-input.json`: example input for the calculator script.
- `scripts/mold_quote_calculator.py`: generate a Markdown quotation from input JSON and pricing config.
- `tests/test_mold_quote_calculator.py`: regression checks for configured rates, validation errors, and historical calibration examples.

## Calculator Quick Start

Run from the skill folder:

```bash
python scripts/mold_quote_calculator.py --input references/sample-input.json --pricing references/factory-pricing.json --output quote.md
```

If the user gives data in natural language, convert it to the input JSON structure first, then run the script when a numeric quotation is needed.
