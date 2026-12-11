# Normalization — `locations` and `equipment_categories` (İsmail Al Hamdosh, Milestone 4)

Result: both tables are in **1NF, 2NF, 3NF and BCNF** (and 4NF, since no table holds two independent
multi-valued facts). Evidence: `tests/test_normalization_catalog.py` (10 tests against PostgreSQL).

## 1. `locations`

```
locations(location_id PK, organization_id, manager_id, name, address, opening_time, closing_time)
  PK  location_id
  AK  UNIQUE (organization_id, name)                    -- uq_locations_org_name
  FK  organization_id -> organizations                  -- CASCADE
  FK  (manager_id, organization_id) -> users(user_id, organization_id)   -- fk_locations_manager_same_org
```

**Functional dependencies** (everything that holds because of the meaning of the data and the constraints):

| # | Dependency | Why it holds | Determinant is a superkey? |
|---|---|---|---|
| F1 | `location_id → organization_id, manager_id, name, address, opening_time, closing_time` | surrogate primary key | yes (PK) |
| F2 | `(organization_id, name) → location_id` (hence → all columns) | `uq_locations_org_name` | yes (alternate key) |

No other dependency holds. The candidates one might suspect are all refuted by the schema, because PostgreSQL accepts rows
that would violate them (tests `test_address_hours_and_manager_are_not_determinants`, `test_opening_and_closing_time_are_independent_attributes`,
`test_same_name_may_repeat_in_another_organization`):

* `address → name` — two locations may share one room/address (different names, same address).
* `address → opening_time, closing_time` and `manager_id → address / hours` — hours and managers are set per location.
* `opening_time → closing_time` and `closing_time → opening_time` — independent (only `closing_time > opening_time` is checked).
* `name → organization_id` — the same lab name can exist in two organizations.

**Normal forms**

* **1NF** — every column is atomic and single-valued. Opening hours are two `TIME` columns, not a text such as `"09:00-17:00"`;
  there are no repeating groups.
* **2NF** — the primary key is a single column, so no non-key attribute can depend on part of a key. The alternate key
  `(organization_id, name)` is composite, but all non-key columns depend on all of it (F2).
* **3NF** — there is no transitive dependency `key → A → B` with `A` non-key (no non-key column determines another).
* **BCNF** — the only determinants (F1, F2) are keys, so every non-trivial dependency has a superkey on the left.

**Redundancy that was deliberately avoided**

* The manager's name, e-mail or the organization's name are **not** copied into `locations`; they are read with a JOIN.
* `organization_id` is stored in `locations` (a root table of the schema). The manager's organization is not stored a
  second time: the composite foreign key `(manager_id, organization_id) → users(user_id, organization_id)` *checks* that both
  agree. This is a constraint, not a duplicated fact — if `manager_id` is NULL nothing is repeated.
* Which equipment is housed in a location is not stored here; it is the foreign key `equipment.location_id`.

## 2. `equipment_categories`

```
equipment_categories(category_id PK, organization_id, name, description,
                     max_session_hours, requires_training, maintenance_interval_hours)
  PK  category_id
  AK  UNIQUE (organization_id, name)                    -- uq_categories_org_name
  FK  organization_id -> organizations                  -- CASCADE
```

| # | Dependency | Why it holds | Determinant is a superkey? |
|---|---|---|---|
| F1 | `category_id → organization_id, name, description, max_session_hours, requires_training, maintenance_interval_hours` | primary key | yes (PK) |
| F2 | `(organization_id, name) → category_id` (hence → all columns) | `uq_categories_org_name` | yes (alternate key) |

The three rule columns are **independent business settings** chosen per category, so none determines another
(tests `test_limits_are_independent_of_each_other`, `test_same_category_name_may_have_different_rules_in_another_organization`):

* `requires_training → max_session_hours` does not hold (laser cutter 2 h and resin printer 8 h both require training);
* `max_session_hours → maintenance_interval_hours` does not hold (4 h categories have intervals 500, 300, 150 or none);
* `name → rules` does not hold across organizations (each organization defines its own limits for "Laser Cutter").

**Normal forms** — 1NF (atomic columns; `maintenance_interval_hours` is one number, `NULL` = no periodic maintenance, which is
the meaning of "unknown/none" and not a repeating group), 2NF (single-column PK), 3NF (no non-key → non-key dependency) and
BCNF (only keys are determinants) all hold, for the same reasons as above.

**Redundancy that was deliberately avoided**

* Derived values are computed, not stored: the number of items in a category (`JOIN` + `COUNT`), hours of use since the last
  maintenance (Q-04) and whether a member is certified (`user_certifications`).
* The many-to-many "member is certified for category" fact has its own table `user_certifications` (composite PK
  `(user_id, category_id)`); it is not stored as a list of member ids in the category (which would break 1NF).
* The category of an item is stored once, in `equipment.category_id`; items do not repeat the category's limits.

## 3. Checks that can be repeated

```bash
python -m pytest -q tests/test_normalization_catalog.py      # the executable evidence
python -m pytest -q                                           # the whole suite stays green
```

Note on evidence: sample data alone cannot prove that a dependency is absent (a few rows may satisfy it by chance), which is why the
argument above rests on the constraints and on tests that insert rows a dependency would forbid.
