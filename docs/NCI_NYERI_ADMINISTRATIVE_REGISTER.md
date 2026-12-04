# NCI Nyeri Administrative Register

**Edition:** Stage 16, 2026-12-03
**Coverage:** Nyeri County, Kenya (county code 019)
**Status:** 6 constituencies · 8 administrative sub-counties · 30 electoral wards, stored in `public.admin_areas` and verified by database guards.

---

## 1. What this register is

This is the authoritative list the application reads for selectors, search, map, forecasts and reports. It separates three units that Kenyan administrative practice distinguishes:

| Unit | System | Count |
|---|---|---|
| Constituency | Electoral representation | 6 |
| Administrative sub-county | County administration | 8 |
| Electoral ward | Electoral representation | 30 |

A constituency is **not** a sub-county. A ward belongs to one constituency and one sub-county, and those are two separate relationships stored in two separate places.

Official IEBC and county codes were not present in the acquired boundary edition. No code was invented. Each unit retains its source feature identifier (`external_id`) from geoBoundaries gbOpen 2026-11-02, and `code` remains null until an official register supplies one.

---

## 2. County

| Name | Code | Area | Geometry |
|---|---|---|---|
| Nyeri County | 019 | 3,335.59 km² (UTM 37S) | Published, valid |

---

## 3. Constituencies (6)

| # | Official name | Display name | Wards | Area km² | Source feature id | Verification |
|---|---|---|---|---|---|---|
| 1 | Kieni | Kieni | 8 | 1,782.7 | 3690345B61847449937296 | verified |
| 2 | Mathira | Mathira | 6 | 453.9 | 3690345B12350857551286 | verified |
| 3 | Tetu | Tetu | 3 | 358.7 | 3690345B96542987367119 | verified |
| 4 | Mukurwe-ini | Mukurwe-ini | 4 | 177.4 | 3690345B52369638144759 | verified |
| 5 | Nyeri Town | Nyeri Town | 5 | 169.3 | 3690345B58692620094819 | verified |
| 6 | Othaya | Othaya | 4 | 355.2 | 3690345B44721723206287 | verified |

Mukurwe-ini keeps the stored technical name `Mukurweni` so existing live-location slugs and stored forecast rows remain valid. Its official and display names are `Mukurwe-ini`; `Mukurweni` is a searchable alias.

---

## 4. Administrative sub-counties (8)

| # | Official name | Display name | Constituency context | Wards | Boundary |
|---|---|---|---|---|---|
| 1 | Kieni East | Kieni East | Kieni | 4 | withheld |
| 2 | Kieni West | Kieni West | Kieni | 4 | withheld |
| 3 | Mathira East | Mathira East | Mathira | 4 | withheld |
| 4 | Mathira West | Mathira West | Mathira | 2 | withheld |
| 5 | Tetu | Tetu | Tetu | 3 | withheld |
| 6 | Mukurwe-ini | Mukurwe-ini | Mukurwe-ini | 4 | withheld |
| 7 | Nyeri Town / Nyeri Central | Nyeri Town | Nyeri Town | 5 | withheld |
| 8 | Othaya / Nyeri South | Othaya | Othaya | 4 | withheld |

Sub-county → constituency context is derived from the wards each sub-county contains, not asserted as a separate boundary relationship. Kieni East and Kieni West are separate records and separate selections; neither is labelled "Kieni".

Boundary status: **withheld**, not missing by accident. `NCI_GEOGRAPHIC_DATA_PROVENANCE.md` records why no polygon is published.

---

## 5. Electoral wards (30)

### Kieni constituency (8)

| Ward | Sub-county | Area km² | Source feature id |
|---|---|---|---|
| Gakawa | Kieni East | 227.9 | 90231094B9975186557388 |
| Naromoru/Kiamathaga | Kieni East | 178.4 | 90231094B60560431782290 |
| Thegu River | Kieni East | 173.8 | 90231094B483013018213 |
| Kabaru | Kieni East | 204.5 | 90231094B43192057277099 |
| Gatarakwa | Kieni West | 462.8 | 90231094B95158778431935 |
| Mugunda | Kieni West | 243.5 | 90231094B35210169042305 |
| Endarasha/Mwiyogo | Kieni West | 118.6 | 90231094B63379762228644 |
| Mweiga | Kieni West | 71.2 | 90231094B44097608842403 |

### Mathira constituency (6)

| Ward | Sub-county | Area km² | Source feature id |
|---|---|---|---|
| Ruguru | Mathira West | 340.8 | 90231094B68304782568335 |
| Kirimukuyu | Mathira West | 54.2 | 90231094B95295041653070 |
| Iria-ini (Mathira) | Mathira East | 51.4 | 90231094B830970269406 |
| Karatina Town | Mathira East | 31.4 | 90231094B68019941894087 |
| Magutu | Mathira East | 36.1 | 90231094B89828583419438 |
| Konyu | Mathira East | 30.8 | 90231094B24276015994511 |

### Tetu constituency (3)

| Ward | Sub-county | Area km² | Source feature id |
|---|---|---|---|
| Aguthi/Gaaki | Tetu | 47.8 | 90231094B93816198604746 |
| Dedan Kimathi | Tetu | 116.5 | 90231094B42044837350210 |
| Wamagana | Tetu | 53.7 | 90231094B23815617945195 |

### Mukurwe-ini constituency (4)

| Ward | Sub-county | Area km² | Source feature id |
|---|---|---|---|
| Rugi | Mukurwe-ini | 49.2 | 90231094B43685782683045 |
| Gikondi | Mukurwe-ini | 41.2 | 90231094B38157813228123 |
| Mukurwe-ini Central | Mukurwe-ini | 56.6 | 90231094B88582582418647 |
| Mukurwe-ini West | Mukurwe-ini | 34.4 | 90231094B42440313681866 |

### Nyeri Town constituency (5)

| Ward | Sub-county | Area km² | Source feature id |
|---|---|---|---|
| Kamakwa/Mukaro | Nyeri Town | 25.2 | 90231094B77922073165483 |
| Kiganjo/Mathari | Nyeri Town | 76.7 | 90231094B26788057345847 |
| Rware | Nyeri Town | 6.5 | 90231094B77335206603137 |
| Ruring'u | Nyeri Town | 45.4 | 90231094B72034749891222 |
| Gatitu/Muruguru | Nyeri Town | 14.9 | 90231094B36450135346078 |

### Othaya constituency (4)

| Ward | Sub-county | Area km² | Source feature id |
|---|---|---|---|
| Chinga | Othaya | 59.5 | 90231094B62741533672735 |
| Mahiga | Othaya | 366.1 | 90231094B39967503958426 |
| Iria-ini (Othaya) | Othaya | 46.0 | 90231094B81781578605263 |
| Karima | Othaya | 33.1 | 90231094B51650165025264 |

---

## 6. Repeated names

`Iria-ini` is a ward in both Mathira and Othaya. Both records exist with:

- the same official name, `Iria-ini`;
- distinct identifiers;
- distinct source feature identifiers;
- distinct display names: `Iria-ini (Mathira)` and `Iria-ini (Othaya)`;
- distinct parents: Mathira constituency / Mathira East sub-county, and Othaya constituency / Othaya sub-county.

The table's uniqueness rule is `(county_id, level, display_name)`. Name uniqueness was deliberately removed because it made two real wards impossible to represent.

---

## 7. Aliases (27)

Aliases are stored in `public.geographic_aliases` and searched. They never create a duplicate area. Selected examples:

| Area | Alias | Type |
|---|---|---|
| Mukurwe-ini (constituency and sub-county) | Mukurweni | variant |
| Nyeri Town sub-county | Nyeri Central | common |
| Othaya sub-county | Nyeri South | common |
| Iria-ini (both wards) | Iriaini | variant |
| Dedan Kimathi | Dedan Kimanthi | misspelling |
| Endarasha/Mwiyogo | Mwiyogo/Endarasha | variant |
| Naromoru/Kiamathaga | Naromoru Kiamathaga | variant |
| Aguthi/Gaaki | Aguthi-Gaaki | variant |
| Ruring'u | Ruring'U | variant |

Older source names survive as searchable aliases rather than as competing records.

---

## 8. Name corrections applied

| Stored before | Official after | Reason |
|---|---|---|
| Dedan Kimanthi | Dedan Kimathi | spelling |
| Iriaini (Mathira) | Iria-ini | official form; disambiguated by display name |
| Iria-Ini (Othaya) | Iria-ini | official form; disambiguated by display name |
| Naromoru Kiamathaga | Naromoru/Kiamathaga | official separator |
| Mwiyogo/Endarasha | Endarasha/Mwiyogo | official order |
| Ruring'U | Ruring'u | official capitalisation |
| Aguthi-Gaaki | Aguthi/Gaaki | official separator |
| Mukurwe-Ini Central/West | Mukurwe-ini Central/West | official hyphenation |

No identifier changed; both Iria-ini records kept their original `external_id`.
