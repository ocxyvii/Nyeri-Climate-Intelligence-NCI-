/**
 * Crop reference evidence for Nyeri County.
 *
 * These are crop requirements and county-level reports, not a ward crop map.
 * No crop is assumed to be grown in every ward, and no entry is used to infer
 * a local planting date, yield or loss. Distribution statements name the
 * source and its geographic limit.
 */

export type CropSource = {
  label: string;
  url: string;
  note?: string;
};

export type HorticultureRequirement = {
  crop: string;
  water: string;
  criticalStage: string;
  note: string;
};

export type CropProfile = {
  id: string;
  name: string;
  type: "Cash crop" | "Food crop" | "Horticulture" | "Dairy fodder";
  distribution: string;
  calendar: string;
  water: string;
  temperature: string;
  soil: string;
  criticalStages: string[];
  risks: string[];
  horticulture?: HorticultureRequirement[];
  sources: CropSource[];
};

export const countyProduction = [
  { crop: "Tea", millionKg: 40.5 },
  { crop: "Coffee", millionKg: 23.4 },
  { crop: "Maize", millionKg: 16.0 },
  { crop: "Irish potato", millionKg: 8.9 },
  { crop: "Beans", millionKg: 3.1 },
] as const;

export const productionSource: CropSource = {
  label: "Nyeri County Annual Progress Report FY 2023/24, Table 10",
  url: "https://www.nyeri.go.ke/wp-content/uploads/2024/11/CAPR-FY-2023-24.pdf",
  note: "County-level reported production, not ward area or yield.",
};

export const cropProfiles: CropProfile[] = [
  {
    id: "coffee",
    name: "Coffee (Arabica)",
    type: "Cash crop",
    distribution:
      "A county cash crop and a main coffee-zone crop. County reports name coffee support in Kirimukuyu and Ruguru wards; those projects are examples, not a complete ward distribution. No ward crop-area register is held.",
    calendar:
      "Perennial. Flowering and berry development follow the bimodal rains; harvesting is seasonal and staggered. NCI holds no verified farm-level calendar.",
    water:
      "About 900–1,400 mm a year in the Kenya coffee yearbook; the sustainability manual gives at least 1,000 mm for east-of-Rift Valley coffee. Distribution matters more than the annual total.",
    temperature:
      "About 15–24 °C in the Kenya coffee yearbook; the sustainability manual gives an optimal range of 15–27 °C and warns that days above 30 °C are damaging.",
    soil:
      "Deep, well-drained volcanic soil, acidic, about pH 5.3–6.0 according to the Kenya Coffee Sustainability Manual.",
    criticalStages: [
      "Flowering and fruit set",
      "Berry development through the dry interval",
      "Harvest and post-harvest handling",
    ],
    risks: [
      "Coffee berry disease and coffee leaf rust are established risks; rust epidemics follow wet periods and temperature.",
      "Prolonged water deficit during berry development and hot, dry conditions are production constraints.",
    ],
    sources: [
      {
        label: "Kenya Coffee Year Book 2022/23",
        url: "https://www.kenyacoffee.co.ke/resources/2023/Coffee%20Book%20Year%202023-24-compressed.pdf",
      },
      {
        label: "Kenya Coffee Sustainability Manual",
        url: "https://www.globalcoffeeplatform.org/wp-content/uploads/2021/03/KCS-MANUAL-review-03112020.pdf",
      },
      {
        label: "Nyeri County Annual Progress Report FY 2023/24",
        url: "https://www.nyeri.go.ke/wp-content/uploads/2024/11/CAPR-FY-2023-24.pdf",
      },
    ],
  },
  {
    id: "tea",
    name: "Tea",
    type: "Cash crop",
    distribution:
      "A county cash crop. County reports name tea seedling support in Ragati and Chinga wards and a buying-centre rehabilitation in Dedan Kimathi ward; those are project records, not a complete distribution map.",
    calendar:
      "Perennial, plucked through the year. Growth and recovery depend on rainfall distribution; no farm-level plucking calendar is held.",
    water:
      "At least 1,200 mm a year without irrigation, and at least 1,400 mm across Kenya in the Tea Board manual; 1,200–2,200 mm with good distribution in the growers' guide.",
    temperature:
      "13–30 °C, with 1,500–2,250 m altitude in the Tea Board growers' guide.",
    soil:
      "Deep, well-drained soil at least 2 m deep, pH about 4.0–5.6; avoid waterlogged sites.",
    criticalStages: [
      "Establishment and young-plant survival",
      "Recovery after plucking",
      "Sustained dry periods when evapotranspiration exceeds rainfall",
    ],
    risks: [
      "Drought and uneven rainfall distribution reduce growth; the Tea Board notes 120–180 mm of monthly water loss by evapotranspiration.",
      "Frost and waterlogging are site constraints in highland tea areas; confirm local exposure with extension staff.",
    ],
    sources: [
      {
        label: "Tea Growers' Manual, 5th edition (Tea Board of Kenya)",
        url: "https://www.teaboard.or.ke/images/downloads/manuals-handbooks/tea-growers-manual-5th-edition.pdf",
      },
      {
        label: "Tea Growers' Guide 2019 (Tea Board of Kenya)",
        url: "https://www.teaboard.or.ke/images/downloads/manuals-handbooks/Tea_Growers_Guide_%202019.pdf",
      },
      {
        label: "Nyeri County Annual Progress Report FY 2023/24",
        url: "https://www.nyeri.go.ke/wp-content/uploads/2024/11/CAPR-FY-2023-24.pdf",
      },
    ],
  },
  {
    id: "maize",
    name: "Maize",
    type: "Food crop",
    distribution:
      "A county food crop reported across Nyeri. County seed distributions have named Mukurweini Central and Chinga wards; that is a programme record, not evidence that maize is absent elsewhere.",
    calendar:
      "Rain-fed crops follow the long rains (March–May) and short rains (October–December). Planting is timed to effective onset, not a fixed calendar date.",
    water:
      "About 600–900 mm, well distributed through the season; the KCEP manual stresses the first five weeks and flowering.",
    temperature:
      "Warm conditions, broadly 15–30 °C; cold high-altitude conditions lengthen the crop cycle.",
    soil:
      "Deep, well-drained, well-aerated soil with pH about 5.0–7.0; avoid waterlogging.",
    criticalStages: [
      "First five weeks after sowing",
      "Flowering and silking",
      "Grain filling",
    ],
    risks: [
      "Drought at flowering interferes with pollination and can sharply reduce yield.",
      "Waterlogging for more than about two days can kill stands.",
    ],
    sources: [
      {
        label: "KCEP Maize Extension and Training Manual",
        url: "https://www.kcepcral.go.ke/wp-content/uploads/2017/04/KCEP-Maize-Extension-and-Training-Manual.pdf",
      },
      {
        label: "KALRO maize agronomy",
        url: "https://kalro.org/maize/maize-agronomy",
      },
    ],
  },
  {
    id: "beans",
    name: "Common beans",
    type: "Food crop",
    distribution:
      "A county food crop. County reports describe bean-seed distribution county-wide and in named wards; they do not establish a ward-level crop map.",
    calendar:
      "Rain-fed, mainly in the long and short rains; planting follows effective onset.",
    water:
      "About 600–1,500 mm a year, well distributed; the national bean strategy gives a minimum of 300–500 mm per growing season.",
    temperature:
      "About 18–24 °C; temperatures above 30 °C at flowering can cause flower drop and poor pod set.",
    soil:
      "Well-drained soil with pH about 6.0–7.0 and good organic matter.",
    criticalStages: [
      "Establishment",
      "Flowering",
      "Pod filling",
    ],
    risks: [
      "Heat above 30 °C at flowering and drought during pod filling reduce yield.",
      "Long wet spells and waterlogging also reduce yields; avoid poorly drained fields.",
    ],
    sources: [
      {
        label: "KALRO TIMPs: dry beans",
        url: "https://kalrotimps.com/timps/29",
      },
      {
        label: "Kenya Bean National Value Chain Strategy",
        url: "https://fsrp.go.ke/sites/default/files/2026-11/Bean%20National%20VCD%20Strategy_compressed.pdf",
      },
    ],
  },
  {
    id: "potato",
    name: "Irish potato",
    type: "Food crop",
    distribution:
      "A county food crop; Nyeri is listed among Kenya's potato-growing counties. County seed programmes are recorded, but no ward area or production map is held.",
    calendar:
      "Two rain-fed windows are possible in the bimodal rainfall pattern; county seed distribution is timed to the short rains. Local variety and altitude determine the exact window.",
    water:
      "About 500–700 mm over the growing period (FAO indicative value); the NPCK handbook identifies moisture at tuber initiation and bulking as important.",
    temperature:
      "Cool conditions, about 15–20 °C; tuberization is poor when soil around the stolon is above about 21 °C.",
    soil:
      "Deep, well-drained soil; avoid waterlogging and steep erodible slopes. The NPCK handbook gives 1,500–3,000 m as the main altitude range.",
    criticalStages: [
      "Tuber initiation",
      "Tuber bulking",
      "Harvest and storage",
    ],
    risks: [
      "Late blight and bacterial wilt are established potato constraints in Kenya; confirm current local pressure with extension staff.",
      "Heat and water stress around tuber initiation reduce tuber set.",
    ],
    sources: [
      {
        label: "NPCK Potato Production Handbook",
        url: "https://npck.org/Books/PotatoProductionHandbook2019(002).pdf",
      },
      {
        label: "FAO crop water needs",
        url: "https://www.fao.org/4/s2022e/s2022e02.htm",
      },
    ],
  },
  {
    id: "horticulture",
    name: "Horticultural vegetables",
    type: "Horticulture",
    distribution:
      "Nyeri is a horticultural county. County and participatory reports name cabbage, kales, carrots, onions and tomatoes among important vegetables; they do not provide ward areas for each crop.",
    calendar:
      "Varies by crop and market window; irrigation is used on some farms. No verified county planting calendar exists for these crops.",
    water:
      "Crop-specific. FAO indicative seasonal needs are shown per crop below; these are ranges, not a Nyeri irrigation schedule.",
    temperature:
      "Crop- and variety-specific. Do not transfer a requirement from one vegetable to another.",
    soil:
      "Generally well-drained, fertile soil with adequate organic matter; test pH and nutrients rather than assuming one value fits all vegetables.",
    criticalStages: [
      "Cabbage: head formation",
      "Onion: bulbing",
      "Tomato: flowering and fruit set",
    ],
    risks: [
      "Cabbage pests include diamondback moth, cabbage webworm, looper and aphids; diseases include black rot and clubroot.",
      "Onion moisture stress at bulbing can split bulbs; tomato water stress at flowering and fruit set reduces yield.",
    ],
    horticulture: [
      { crop: "Cabbage", water: "350–500 mm per season", criticalStage: "Head formation", note: "Shallow-rooted and sensitive to dry soil; avoid waterlogging." },
      { crop: "Onion", water: "350–550 mm per season", criticalStage: "Bulbing", note: "Avoid excess moisture during growth; reduce water near maturity." },
      { crop: "Tomato", water: "400–800 mm per season", criticalStage: "Flowering and fruit set", note: "Requirement varies strongly with climate and variety." },
    ],
    sources: [
      {
        label: "Nyeri County Participatory Climate Risk Assessment",
        url: "https://kcckp.go.ke/api/media/file/NYERI%20PCRA.pdf",
      },
      {
        label: "FAO crop water needs",
        url: "https://www.fao.org/4/s2022e/s2022e02.htm",
      },
      {
        label: "Agroecological vegetable production field manual for Kenya",
        url: "https://worldveg.org/wp-content/uploads/2024/06/24-1077_Agroecology-Kenya_compressed-82.pdf",
      },
    ],
  },
  {
    id: "fodder",
    name: "Dairy fodder (Napier grass)",
    type: "Dairy fodder",
    distribution:
      "Dairy is a county livelihood and Napier grass is the dominant smallholder fodder in medium-altitude Kenya. NCI holds no ward fodder-area or livestock-feed balance.",
    calendar:
      "Perennial; plant at the start of the rains. With good moisture it can be cut several times a year; dry-season growth and feed gaps are the key management issue.",
    water:
      "Does best above about 1,500 mm a year; drought tolerant but production falls in dry periods. The forage literature notes high yields need both water and nitrogen.",
    temperature:
      "Grows from low altitude to about 2,000 m; above 2,000 m growth slows and frost can kill it.",
    soil:
      "Deep, fertile, well-drained soil; it can grow on a wide range of soils but responds to manure and nitrogen.",
    criticalStages: [
      "Establishment",
      "Regrowth after cutting",
      "Dry-season feed gap",
    ],
    risks: [
      "Napier stunt and smut are established diseases; use recommended resistant planting material and clean canes.",
      "Rain-fed fodder production is seasonal, so a dry spell can reduce feed before it is visible in rainfall totals.",
    ],
    sources: [
      {
        label: "Napier grass feed resource: production, constraints and implications",
        url: "https://ir-library.mmust.ac.ke/xmlui/bitstream/handle/190/314/Muyekho%20July%202015%20Book%20on%20Napier%20Grass%20ISBN%20978-9970-9269-1-6.pdf?isAllowed=y&sequence=1",
      },
      {
        label: "Quick Scan of Kenya's Forage Sub-Sector",
        url: "https://livestock.africa/wp-content/uploads/2023/06/Quick-Scan-of-Kenyas-Forage-Sub-Sector.pdf",
      },
    ],
  },
];

export const cropDistributionCaveat =
  "These profiles describe crop requirements and county-level evidence. They do not show that a crop is grown in a particular ward, and they do not provide a variety, planting date, input rate or yield forecast.";

export const cropEvidenceGaps = [
  "No ward-level crop-area, variety or planting-date register is held.",
  "No farm-level soil test, soil-water measurement or irrigation record is held.",
  "No validated local pest or disease observation feed is integrated.",
  "No crop-specific yield model has been calibrated for Nyeri.",
  "Seasonal forecasts and official agricultural advisories are not integrated.",
] as const;
