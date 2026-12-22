// Keep the order stable for the patient selection grid.
export const communicationNeeds = [
    { id: "water", label: "I need water", category: "basic" },
    { id: "help", label: "Emergency", category: "emergency" },
    { id: "discomfort", label: "I am uncomfortable", category: "comfort" },
    { id: "reposition", label: "Change my position", category: "comfort" },
    { id: "toilet", label: "I need the toilet", category: "basic" },
    { id: "hunger", label: "I am hungry", category: "basic" },
];

export const needById = Object.fromEntries(communicationNeeds.map(need => [need.id, need]));
