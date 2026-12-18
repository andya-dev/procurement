import type { ClientItemInput, SupplierOfferInput } from "./types";

export interface BuyerScenario {
  id: string;
  label: string;
  property: string;
  category: string;
  tag: string;
  summary: string;
  client_item: ClientItemInput;
  offers: SupplierOfferInput[];
}

export interface SellerRFQ {
  id: string;
  rfq_code: string;
  buyer_org: string;
  delivery_location: string;
  due_label: string;
  client_item: ClientItemInput;
  default_quote: SupplierOfferInput;
  quick_fix_quote?: SupplierOfferInput;
  quick_fix_label?: string;
}

export const BUYER_SCENARIOS: BuyerScenario[] = [
  {
    id: "case-01-vanilla",
    label: "Case #1 · Vanilla 55 ml vs per liter",
    property: "Canggu Pastry Kitchen",
    category: "Baking & Flavouring",
    tag: "Exact Unit Math",
    summary: "Real Buyamia Case #1: supplier quotes per liter — API converts exact Decimal price to 55 ml bottle (Rp 7.000, -21.4%).",
    client_item: {
      name: "Vanilla essence Red Bell 55ml",
      unit: "bottle 55 ml",
      quantity: 12,
      current_price: 8910,
    },
    offers: [
      {
        supplier_name: "PT Bali Baking Supply",
        product_name: "Vanili cair Red Bell",
        pack_description: "per liter",
        price: 127273,
      },
    ],
  },
  {
    id: "case-21-eggs",
    label: "Case #21 · Eggs tray 30 vs per kg",
    property: "Uluwatu Cliff Villas · Breakfast",
    category: "Zero Silent Guess",
    tag: "Never Guesses",
    summary: "Real Buyamia Case #21: count vs weight cannot convert without egg weight — returns null price & 1 clear HITL question.",
    client_item: {
      name: "Chicken eggs",
      unit: "tray 30",
      quantity: 15,
      current_price: 58000,
    },
    offers: [
      {
        supplier_name: "UD Tabanan Farm Direct",
        product_name: "Telur ayam negeri",
        pack_description: "per kg",
        price: 28000,
      },
    ],
  },
  {
    id: "case-27-chilli",
    label: "Case #27 · Bird's eye chilli -90% typo",
    property: "Uluwatu Cliff Villas · Main Kitchen",
    category: "Price Anomaly",
    tag: "Missing-Zero Guard",
    summary: "Real Buyamia Case #27: Rp 6.500 vs Rp 65.000/kg (-90% missing-zero typo) — confirmed match with price_looks_like_error alert.",
    client_item: {
      name: "Bird's eye chilli",
      unit: "kg",
      quantity: 8,
      current_price: 65000,
    },
    offers: [
      {
        supplier_name: "UD Bedugul Fresh Market",
        product_name: "Cabai rawit",
        pack_description: "per kg",
        price: 6500,
      },
    ],
  },
  {
    id: "case-09-beer",
    label: "Case #9 · Beer 330 ml vs 620 ml",
    property: "Canggu Beach Club · Bar",
    category: "Single-Serve Guard",
    tag: "Rejected Match",
    summary: "Real Buyamia Case #9: 620 ml sharing bottle is not a like-for-like match for single-serve 330 ml bottle.",
    client_item: {
      name: "Beer Bintang Pilsener bottle 330 ml",
      unit: "bottle 330 ml",
      quantity: 48,
      current_price: 19792,
    },
    offers: [
      {
        supplier_name: "PT Bali Beverage Dist.",
        product_name: "Bintang Pilsener botol 620 ml",
        pack_description: "krat isi 12 botol",
        price: 515000,
      },
    ],
  },
];

export const SELLER_RFQS: SellerRFQ[] = [
  {
    id: "rfq-case-22",
    rfq_code: "RFQ-CASE-22",
    buyer_org: "Uluwatu Cliff Villas",
    delivery_location: "Uluwatu, Bali",
    due_label: "Open · 3 days left",
    client_item: {
      name: "Cooking oil Bimoli 18 L",
      unit: "jerigen 18 L",
      quantity: 4,
      current_price: 285000,
    },
    default_quote: {
      supplier_name: "Bali Horizon Hospitality Group",
      product_name: "Minyak goreng Bimoli pouch 2 L",
      pack_description: "pouch 2 L",
      price: 38000,
    },
  },
  {
    id: "rfq-case-23",
    rfq_code: "RFQ-CASE-23",
    buyer_org: "Uluwatu Cliff Villas",
    delivery_location: "Uluwatu, Bali",
    due_label: "Open · 3 days left",
    client_item: {
      name: "Mineral water gallon 19 L",
      unit: "gallon 19 L",
      quantity: 20,
      current_price: 22000,
    },
    default_quote: {
      supplier_name: "Bali Horizon Hospitality Group",
      product_name: "Aqua galon 19 L",
      pack_description: "1 galon",
      price: 24000,
    },
  },
  {
    id: "rfq-case-29",
    rfq_code: "RFQ-CASE-29",
    buyer_org: "Uluwatu Cliff Villas",
    delivery_location: "Uluwatu, Bali",
    due_label: "Open · 3 days left",
    client_item: {
      name: "Dish soap Sunlight 5 L",
      unit: "jerigen 5 L",
      quantity: 6,
      current_price: 68000,
    },
    default_quote: {
      supplier_name: "Bali Horizon Hospitality Group",
      product_name: "Sunlight refill 755 ml",
      pack_description: "pouch 755 ml",
      price: 16900,
    },
  },
];
