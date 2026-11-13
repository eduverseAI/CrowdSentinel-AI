export interface Feature {
  number: string;
  title: string;
  description: string;
  icon: "signal" | "flow" | "map";
}

export const features: Feature[] = [
  {
    number: "01",
    title: "Crowd insights",
    description:
      "Explore estimated crowd counts and density indicators from authorised demonstration video.",
    icon: "signal",
  },
  {
    number: "02",
    title: "Movement patterns",
    description:
      "Understand aggregate movement trends with temporary, anonymous analysis.",
    icon: "flow",
  },
  {
    number: "03",
    title: "Venue awareness",
    description:
      "Bring venue context and illustrative pathway simulations into one clear view.",
    icon: "map",
  },
];
