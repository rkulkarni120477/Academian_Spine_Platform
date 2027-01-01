/** Bolt CLUSTER_TAXONOMY / PATHWAY_CODES as frontend select constants (UI-PARITY-D16). */

export type ClusterTaxonomy = {
  cluster: string;
  clusterCode: string;
  pathways: string[];
};

export const CLUSTER_TAXONOMY: ClusterTaxonomy[] = [
  {
    cluster: "Agriculture",
    clusterCode: "AG",
    pathways: [
      "Food Production & Processing",
      "Environmental Service Systems",
      "Plant Systems",
    ],
  },
  {
    cluster: "Arts, AV Tech, & Communications",
    clusterCode: "ART",
    pathways: ["Visual Arts"],
  },
  {
    cluster: "Business Management & Administration",
    clusterCode: "BMA",
    pathways: [
      "General Management",
      "Entrepreneurship",
      "Business Finance",
      "Project Management",
    ],
  },
  {
    cluster: "Education & Training",
    clusterCode: "EDU",
    pathways: ["Early Childhood Education", "Teaching & Training"],
  },
  {
    cluster: "Engineering & STEM",
    clusterCode: "ENG",
    pathways: ["Engineering & Technology", "Robotics"],
  },
  {
    cluster: "Health & Human Services",
    clusterCode: "HHS",
    pathways: [
      "Therapeutics",
      "Health Informatics",
      "Diagnostics",
      "Support Services",
      "Biotechnology",
      "Community & Social Services",
    ],
  },
  {
    cluster: "Hospitality & Tourism",
    clusterCode: "HOS",
    pathways: ["Restaurants & Food/Beverage Services", "Hotel & Lodging"],
  },
  {
    cluster: "Information Technology",
    clusterCode: "IT",
    pathways: [
      "Programming",
      "Game Design",
      "Network Systems & Cybersecurity",
      "Information Support & Services",
      "Web & Digital Communications",
      "Data Science & AI",
    ],
  },
  {
    cluster: "Manufacturing & The Trades",
    clusterCode: "MFG",
    pathways: [
      "Heavy Machine Operators PA",
      "Logistics & Supply Chain",
      "Architecture",
      "HVAC",
      "Electrical",
      "Clean Energy",
    ],
  },
  {
    cluster: "Marketing",
    clusterCode: "MKT",
    pathways: ["Marketing & Advertising"],
  },
  {
    cluster: "Law, Public Safety & Security",
    clusterCode: "PSS",
    pathways: ["Public Safety"],
  },
];

export const PATHWAY_CODES: Record<string, string> = {
  Programming: "PROG",
  "Game Design": "GAME",
  "Network Systems & Cybersecurity": "NET",
  "Information Support & Services": "SUP",
  "Web & Digital Communications": "WEB",
  "Data Science & AI": "DSAI",
  "Heavy Machine Operators PA": "HMOP",
  "Logistics & Supply Chain": "LSC",
  Architecture: "ARCH",
  HVAC: "HVAC",
  Electrical: "ELEC",
  "Clean Energy": "CLEN",
  Therapeutics: "THER",
  "Health Informatics": "HINF",
  Diagnostics: "DIAG",
  "Support Services": "SUPP",
  Biotechnology: "BIO",
  "Community & Social Services": "CSS",
  "General Management": "GM",
  Entrepreneurship: "ENT",
  "Business Finance": "FIN",
  "Project Management": "PM",
  "Food Production & Processing": "FPP",
  "Environmental Service Systems": "ESS",
  "Plant Systems": "PLANT",
  "Early Childhood Education": "ECE",
  "Teaching & Training": "TT",
  "Engineering & Technology": "ET",
  Robotics: "ROBO",
  "Restaurants & Food/Beverage Services": "RFB",
  "Hotel & Lodging": "HL",
  "Marketing & Advertising": "MA",
  "Public Safety": "PS",
  "Visual Arts": "VA",
};

export const COURSE_LEVELS = [
  "Introductory",
  "Concentrator",
  "Capstone",
] as const;

export const BLOOM_LEVELS = [
  "Remember",
  "Understand",
  "Apply",
  "Analyze",
  "Evaluate",
  "Create",
] as const;

export type CourseLevelOption = (typeof COURSE_LEVELS)[number];

export function deriveSpineName(cluster: string, pathway: string): string {
  return `${cluster || "Untitled"} – ${pathway || "Unspecified"}`;
}
