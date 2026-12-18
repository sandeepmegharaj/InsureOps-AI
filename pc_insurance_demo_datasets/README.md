# Fictional P&C insurance policy catalogs

Four standalone CSV datasets contain 12 synthetic policy options each (48 total). All products, terms, limits, premiums, and profiles are invented for a prototype. They are not insurer products, actual quotations, or evidence of legal or mandatory coverage.

Files:
- 01_motor_auto.csv: private cars, two-wheelers, delivery vans and taxis.
- 02_homeowners_renters.csv: apartment and house owners and renters.
- 03_commercial_business.csv: retail, office, technology consultancy and manufacturing.
- 04_general_umbrella_liability.csv: personal and business general and umbrella liability.

Each row is one policy document; policy_id and policy_version uniquely identify it. Coverage is limited to what is explicitly listed. A zero limit means the specific limit field is not applicable or has no coverage; other named sublimits appear in conditions_and_sublimits. Premiums are fixed fictional examples for the stated example_customer_profile only, not pricing rules. Do not estimate a premium for a different profile using these rows. If information is missing, ask the customer or say it is unavailable rather than inventing terms.

Motor deductible applies to covered own-damage claims, not liability-only protection. Home structure caps, business interruption/cyber limits, and other sublimits are explicitly stated in conditions. Umbrella policies apply above a required underlying policy, subject to the given conditions. Read exclusions and conditions alongside coverage before making comparisons.

The files are UTF-8 CSV with a byte-order mark for Excel compatibility. Nothing in this folder has been loaded into the application or database. The existing application ingests PDF policies; CSV ingestion or a conversion step will be needed later.
